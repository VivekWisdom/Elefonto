"""One line for the film, in a stock voice of Sarvam's latest TTS model, with a feeling."""

import base64
import os

import httpx

from elefonto.core.language import Language, code
from elefonto.sarvam import voice

ADDRESS = "https://api.sarvam.ai/text-to-speech"


async def speak(
    speaker: str,
    text: str,
    language: Language,
    feeling: str = "",
    pace: float = 1.0,
    pitch: float = 0,
    take: int = 0,
) -> bytes:
    """Each is made once and then kept, so another cut costs nothing."""
    path = voice.bulbul_path(f"film 48 {speaker} {feeling} {pitch} {take}", language, text, pace)
    if not path.exists():
        wanted = {
            "model": os.environ["SARVAM_EXPRESSIVE_TTS_MODEL"],
            "text": f"<{feeling}>{text}" if feeling else text,
            "language_code": code(language),
            "speaker": speaker,
            "pace": pace,
            "pitch": pitch,
            "speech_sample_rate": 48000,  # it sounds dull without this
        }
        headers = {"api-subscription-key": os.environ["SARVAM_API_KEY"]}
        async with httpx.AsyncClient(timeout=60, headers=headers) as http:
            made = await http.post(ADDRESS, json=wanted)
        if made.is_error:  # its answer names the model
            raise RuntimeError(f"no speech: HTTP {made.status_code}")
        voice._save(path, made.json()["audios"][0])
    return path.read_bytes()


def as_text(clip: bytes) -> str:
    return base64.b64encode(clip).decode()
