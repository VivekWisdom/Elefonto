"""Clips rendered before they are needed. The cloned voice can only say the fixed opening, and a
message that the user approved after hearing it (`core/message.py`)."""

import array
import asyncio
import base64
import fcntl
import hashlib
import io
import logging
import os
import shutil
import wave
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from uuid import uuid4

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from .. import config, usage
from ..config import PRIVATE, app_name
from ..core import decisions, lines, own_voice
from ..core.age import USUAL_PACE
from ..core.language import Language, code
from ..core.message import Message
from ..core.openings import Style, Voice, pick_voice
from . import prism

logger = logging.getLogger("elefonto.voice")

COMPANION_MODEL = "bulbul:v4-flash"
# The AI is one character, so the same speaker everywhere. She has a voice of her own in three
# languages. In the others Sarvam lets the Hindi one speak: on 26 December 2026 Saaras understood it
# as well as the local voices.
_HINDI_VOICE = "roopa_hi_companion"
COMPANION_VOICE = dict.fromkeys(Language, _HINDI_VOICE) | {
    Language.ENGLISH: "roopa_en_conversational",
    Language.BENGALI: "roopa_bn_conversational",
}
# The made-up Mammi of a practice call (core/mammi.py), with the voices of the recorded one. Another
# woman than the AI, so that nobody takes one for the other.
MAMMI_VOICE = dict.fromkeys(Language, "suman_hi_companion") | {
    Language.ENGLISH: "sanchita_en_companion",
}
# For a family call: one for each person who speaks, so that everyone knows who said what. Stock voices,
# never a copy, and neither the AI's own nor Mammi's. We don't know who is a man or a woman, so they
# are given out in this order. On 28 December 2026 Saaras understood each of them in all 11 languages.
FAMILY_VOICES = (
    "kavya_hi_conversational",
    "aayan_hi_conversational",
    "shreya_hi_conversational",
    "amit_hi_conversational",
    "ritu_hi_conversation",
    "kabir_hi_conversational",
    "simran_hi_conversation",
    "rahul_hi_conversational",
    "sarika_hi_conversation",
    "sumit_hi_conversational",
    "shalini_hi_companion",
    "ashutosh_hi_conversational",
)
CLIPS = PRIVATE / "clips"
SECONDS = 20  # for one request


MIN_SECONDS, MAX_SECONDS = 5, 30  # of a voice to copy
MIN_SAID_SECONDS = 1  # of something said to be written down


class Problem(StrEnum):
    """Why a clip can't be used, so that the screens can translate it."""

    UNREADABLE = "unreadable"
    LENGTH = "length"
    NO_CONSENT = "no_consent"  # the sentence wasn't heard
    SILENT = "silent"  # nobody spoke
    REFUSED = "refused"  # by Sarvam, with its own reasons


class BadRecording(Exception):
    """The clip can't be used. `reasons` are plain sentences for the user."""

    def __init__(self, problem: Problem, *reasons: str) -> None:
        super().__init__("bad recording")
        self.problem = problem
        self.reasons = list(reasons)


@dataclass(frozen=True)
class Clip:
    text: str
    path: Path
    new: bool = field(default=False, compare=False)  # spoken now, not saved from before


def client() -> AsyncSarvamAI:
    """The only way to Sarvam's own package. What is used through it is noted, if anyone counts."""
    meter = usage.current()
    return AsyncSarvamAI(
        api_subscription_key=os.environ["SARVAM_API_KEY"],
        timeout=SECONDS,
        httpx_client=usage.watched(meter, SECONDS) if meter else None,
    )


def _digest(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:24]


def _paced(pace: float) -> list[str]:
    return [] if pace == USUAL_PACE else [str(pace)]


def bulbul_path(speaker: str, language: Language, text: str, pace: float = USUAL_PACE) -> Path:
    return CLIPS / f"{_digest(speaker, language, text, *_paced(pace))}.wav"


def _cloned_clips(voice_id: str) -> Path:
    """A folder for each cloned voice, so that deleting the voice deletes all it ever said."""
    return CLIPS / _digest(voice_id)


def _save(path: Path, audio: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{os.getpid()}.tmp")
    partial.write_bytes(base64.b64decode(audio))
    partial.replace(path)


LOOK_AGAIN = 0.05  # seconds


@asynccontextmanager
async def _alone(path: Path) -> AsyncIterator[None]:
    """One at a time for this file, also among the processes of other calls on this machine. The
    system lets go of the lock when a process dies, so nobody waits for one that is gone."""
    locks = path.parent / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / path.stem).open("w") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(LOOK_AGAIN)
        yield


async def _companion(
    sarvam: AsyncSarvamAI, text: str, language: Language, pace: float, speaker: str
) -> str:
    response = await sarvam.text_to_speech.convert(
        text=text,
        language_code=code(language),
        model=COMPANION_MODEL,
        speaker=speaker,
        pace=pace,
    )
    return response.audios[0]


async def companion_says(sarvam: AsyncSarvamAI, text: str, language: Language) -> bytes:
    """The same voice, for a line with someone's name in it. It is never written to a disk."""
    return base64.b64decode(
        await _companion(sarvam, text, language, USUAL_PACE, COMPANION_VOICE[language])
    )


PIECE = 0.05  # seconds
# Sarvam doesn't take such a request. Asked for the whole sound it may still answer.
NOT_IN_PIECES = (400, 404, 405, 422)


async def family_says(
    sarvam: AsyncSarvamAI, text: str, language: Language, speaker: str, rate: int, pace: float
) -> AsyncIterator[bytes]:
    """What one of a family said, in another language: its sound in pieces, as soon as each is made.
    Nobody has to wait for the end of a long sentence, and it is never written to a disk."""
    wanted = {
        "text": text,
        "language_code": code(language),
        "model": COMPANION_MODEL,
        "speaker": speaker,
        "pace": pace,
        "speech_sample_rate": rate,
    }
    size, rest, begun = int(rate * PIECE) * 2, b"", False
    try:
        async for more in sarvam.text_to_speech.convert_stream(
            **wanted, output_audio_codec="linear16"
        ):
            rest += more
            while len(rest) >= size:
                begun = True
                yield rest[:size]
                rest = rest[size:]
    except ApiError as error:
        if begun or error.status_code not in NOT_IN_PIECES:
            raise
        logger.warning("no sound in pieces (%s), so all at once", error.status_code)
        response = await sarvam.text_to_speech.convert(**wanted)
        with wave.open(io.BytesIO(base64.b64decode(response.audios[0]))) as whole:
            rest = whole.readframes(whole.getnframes())
        while len(rest) >= size:
            yield rest[:size]
            rest = rest[size:]
    if len(rest) > 1:
        yield rest[: len(rest) // 2 * 2]


async def companion_clip(
    sarvam: AsyncSarvamAI,
    text: str,
    language: Language,
    pace: float = USUAL_PACE,
    speaker: str | None = None,
) -> Clip:
    """Spoken once, and then the same for every call. Calls that start together need the same lines,
    because new visitors have the same made-up names."""
    speaker = speaker or COMPANION_VOICE[language]
    path = bulbul_path(speaker, language, text, pace)
    if path.exists():
        return Clip(text, path)
    async with _alone(path):
        return await _companion_clip(sarvam, text, language, pace, path, speaker)


async def _companion_clip(
    sarvam: AsyncSarvamAI, text: str, language: Language, pace: float, path: Path, speaker: str
) -> Clip:
    if new := not path.exists():  # someone else may have made it meanwhile
        _save(path, await _companion(sarvam, text, language, pace, speaker))
    return Clip(text, path, new)


async def cloned_opening(
    sarvam: AsyncSarvamAI,
    user: str,
    person: str,
    chosen: Voice,
    language: Language,
    pace: float = USUAL_PACE,
) -> Clip:
    """The only thing the cloned voice says on a call, in whichever language that is."""
    text = lines.opening(user, person, language, chosen.style)
    # On a host the API can't reach the worker's disk to delete a clip with its voice. So each
    # call there gets its own copy, and `drop` deletes it straight after.
    own = f"-{uuid4()}" if config.HOSTED else ""
    path = _cloned_clips(chosen.voice_id) / f"{_digest(language, text, *_paced(pace))}{own}.wav"
    if new := not path.exists():
        response = await sarvam.voice_cloning.convert(
            voice_id=chosen.voice_id,
            text=text,
            language_code=code(language),
            pace=pace,
            enable_qc=True,
        )
        _save(path, response.audio_b64 or response.audio)
    return Clip(text, path, new)


async def in_own_voice(sarvam: AsyncSarvamAI, message: Message, pace: float) -> bytes:
    """A message in the user's cloned voice, word for word. It is never written to a disk."""
    response = await sarvam.voice_cloning.convert(
        voice_id=message.voice_id,
        text=message.says,
        language_code=code(message.language),
        pace=pace,
        enable_qc=True,
    )
    return base64.b64decode(response.audio_b64 or response.audio)


GAP_SECONDS = 0.6  # between the AI and the message


def _samples(clip: bytes) -> tuple[array.array, int]:
    with wave.open(io.BytesIO(clip)) as found:
        if found.getnchannels() != 1 or found.getsampwidth() != 2:
            raise ValueError("not 16-bit mono")
        return array.array("h", found.readframes(found.getnframes())), found.getframerate()


def _at_rate(samples: array.array, rate: int, wanted: int) -> array.array:
    if rate == wanted or len(samples) < 2:
        return samples
    step, last = rate / wanted, len(samples) - 1
    made = array.array("h")
    for n in range(int(last / step)):
        at = n * step
        low = int(at)
        made.append(round(samples[low] + (samples[low + 1] - samples[low]) * (at - low)))
    return made


def joined(first: bytes, then: bytes) -> bytes:
    """One clip from two, so that nobody can play the second without the first."""
    (before, rate), (after, other) = _samples(first), _samples(then)
    wanted = max(rate, other)
    made = io.BytesIO()
    with wave.open(made, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(wanted)
        clip.writeframes(_at_rate(before, rate, wanted).tobytes())
        clip.writeframes(bytes(2 * int(GAP_SECONDS * wanted)))
        clip.writeframes(_at_rate(after, other, wanted).tobytes())
    return made.getvalue()


def drop(clip: Clip) -> None:
    """On a host, the cloned voice's audio doesn't outlive its use."""
    if config.HOSTED and clip.path.parent != CLIPS:
        clip.path.unlink(missing_ok=True)


async def opening_clip(
    sarvam: AsyncSarvamAI,
    user: str,
    person: str,
    voices: Sequence[Voice],
    style: Style,
    language: Language,
    pace: float = USUAL_PACE,
) -> Clip:
    """The opening in the user's cloned voice, or in Bulbul."""
    if chosen := pick_voice(voices, style):
        try:
            return await cloned_opening(sarvam, user, person, chosen, language, pace)
        except (ApiError, httpx.HTTPError) as error:
            logger.warning("cloned opening failed (%s), using Bulbul", type(error).__name__)
    text = lines.opening(user, person, language, style)
    return await companion_clip(sarvam, text, language, pace)


# --- making and deleting a cloned voice


def check_recording(recording: bytes, shortest: float = MIN_SECONDS) -> None:
    try:
        with wave.open(io.BytesIO(recording)) as clip:
            seconds = clip.getnframes() / clip.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError):
        raise BadRecording(
            Problem.UNREADABLE, "That recording can't be read. Please record it again."
        ) from None
    if not shortest <= seconds <= MAX_SECONDS:
        raise BadRecording(
            Problem.LENGTH, "That recording is too short or too long. Please record it again."
        )


async def hear_reading(sarvam: AsyncSarvamAI, recording: bytes, language: Language) -> str:
    """Every word of it, also the ones that don't belong there. Keeps nothing."""
    response = await sarvam.speech_to_text.transcribe(
        file=("recording.wav", recording, "audio/wav"),
        model="saaras:v4",
        mode="verbatim",
        language_code=code(language),
    )
    return (response.transcript or "").strip()


async def heard_consent(sarvam: AsyncSarvamAI, recording: bytes, script: own_voice.Script) -> bool:
    """Whether they read the whole text and nothing else, and it still means yes: an added "not" is
    only one more word."""
    said = await hear_reading(sarvam, recording, script.language)
    if not own_voice.read_aloud(said, script):
        return False
    state = {"assistant_said": "", "person_replied": said}
    found = await prism.ask_safely(10, sarvam, decisions.CONSENT, state)
    return decisions.agreed_to_clone(found)


async def clone(sarvam: AsyncSarvamAI, recording: bytes, style: Style, language: Language) -> str:
    """Saves the voice at Sarvam and returns its ID. Only for a recording that `heard_consent`."""
    try:
        made = await sarvam.voice_cloning.create_voice(
            file=("reference.wav", recording, "audio/wav"),
            name=f"{app_name()} {style}",
            language=code(language),
            request_options={"timeout_in_seconds": 60},
        )
    except ApiError as error:
        body = error.body if isinstance(error.body, dict) else {}
        detail = body.get("error")
        reasons = detail.get("failure_reasons") if isinstance(detail, dict) else None
        if error.status_code == 422 and reasons:
            raise BadRecording(Problem.REFUSED, *reasons) from None
        raise
    return made.data.voice_id


async def forget(sarvam: AsyncSarvamAI, voice_id: str) -> None:
    """Deletes the voice at Sarvam and everything it said here. Raises if Sarvam refuses."""
    try:
        await sarvam.voice_cloning.delete_voice(voice_id)
    except ApiError as error:
        if error.status_code != 404:  # already gone
            raise
    shutil.rmtree(_cloned_clips(voice_id), ignore_errors=True)
