"""Speaks the lines of the recorded practice call, for the page /try.

The lines are in web/lib/practice/lines, and who says each in web/lib/practice/cast.json. Each one
becomes web/public/practice/<language>/<line>.mp3. Stock voices only: the AI has its own, and Mammi
another. What the visitor says is only shown.

Usage: uv run --project backend scripts/practice_sounds.py [--language ta] [--pretend]
Makes only what is missing or was changed since. `--pretend` calls nothing: it shows what is missing
and what it would cost. Ask first, and not during live calls. Then listen to all of it, build the
site again, and commit the sounds with web/lib/practice/made.json.
"""

import argparse
import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path

from elefonto.config import app_name
from elefonto.core.language import Language, code
from elefonto.sarvam import voice

WEB = Path(__file__).resolve().parents[1] / "web"
APART = 0.6  # seconds between requests
RUPEES = 2  # for 1,000 letters, on 27 December 2026
RATE, BITRATE = 22050, "32k"  # small, and enough for speech: a minute is about 240 KB
# An older woman in Hindi. We know of none in the other languages, so there she speaks as the AI does:
# with a Hindi voice, but her own.
MAMMI_VOICE = dict.fromkeys(Language, "suman_hi_companion") | {
    Language.ENGLISH: "sanchita_en_companion",
}
SPEAKERS = {"ai": voice.COMPANION_VOICE, "companion": voice.COMPANION_VOICE, "mammi": MAMMI_VOICE}


@dataclass(frozen=True)
class Wanted:
    language: Language
    line: str
    text: str
    speaker: str

    @property
    def path(self) -> Path:
        return WEB / "public/practice" / self.language / f"{self.line}.mp3"

    @property
    def name(self) -> str:
        return f"{self.language}/{self.line}"

    @property
    def digest(self) -> str:
        """Another text or voice needs another sound."""
        return hashlib.sha256(f"{self.speaker}\n{self.text}".encode()).hexdigest()[:12]


def _read(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def wanted(language: Language) -> Iterator[Wanted]:
    lines = _read(WEB / f"lib/practice/lines/{language}.json")
    for line, speaker in _read(WEB / "lib/practice/cast.json").items():
        if speaker in SPEAKERS:
            text = lines[line].replace("{app}", app_name())
            yield Wanted(language, line, text, SPEAKERS[speaker][language])


def made() -> Path:
    return WEB / "lib/practice/made.json"


def missing(language: Language) -> list[Wanted]:
    done = _read(made())
    every = wanted(language)
    return [one for one in every if done.get(one.name) != one.digest or not one.path.exists()]


class Sarvam:
    def __init__(self) -> None:
        self.client = voice.client()

    def speak(self, one: Wanted) -> AsyncIterator[bytes]:
        return self.client.text_to_speech.convert_stream(
            text=one.text,
            language_code=code(one.language),
            model=voice.COMPANION_MODEL,
            speaker=one.speaker,
            speech_sample_rate=RATE,
            output_audio_codec="mp3",
            output_audio_bitrate=BITRATE,
        )


async def make(one: Wanted, sarvam: Sarvam) -> None:
    sound = b"".join([part async for part in sarvam.speak(one)])
    if not sound:
        raise RuntimeError(f"nothing was said for {one.name}")
    one.path.parent.mkdir(parents=True, exist_ok=True)
    partial = one.path.with_suffix(".tmp")
    partial.write_bytes(sound)
    partial.replace(one.path)
    done = _read(made()) | {one.name: one.digest}  # at once, so that a stop loses nothing
    made().write_text(json.dumps(done, indent=2, sort_keys=True) + "\n", encoding="utf-8")


async def main(languages: list[Language], sarvam: Sarvam | None) -> None:
    """Without `sarvam` it only counts."""
    letters = 0
    for language in languages:
        todo = missing(language)
        count = sum(len(one.text) for one in todo)
        letters += count
        print(f"{language}: {len(todo)} missing, {count} letters")
        for one in todo if sarvam else []:
            await make(one, sarvam)
            print(f"  {one.name} {one.path.stat().st_size // 1000} KB")
            await asyncio.sleep(APART)
    print(f"all: {letters} letters, about Rs {letters * RUPEES / 1000:.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--pretend", action="store_true")
    asked = parser.parse_args()
    chosen = [asked.language] if asked.language else list(Language)
    asyncio.run(main(chosen, None if asked.pretend else Sarvam()))
