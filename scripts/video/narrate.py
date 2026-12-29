"""Speaks every line of the film: the narrator, the AI, and the made-up people.

Each line is spoken a few times and then heard by Sarvam's own ears. Only one in which every word is
right is used, and of those the liveliest.

uv run --project backend scripts/video/narrate.py <folder>
"""

import asyncio
import io
import os
import re
import subprocess
import sys
import wave
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from sarvamai import AsyncSarvamAI
from script import ANSWERS, ENGLISH, MANNER, MOTHER, NARRATION, OLDER, ROOPA, SAID
from speak import speak

AT_ONCE, TAKES, MOST = 4, 2, 10
# The same word, written in another way.
SPELLED = {
    "mummy": "mammi",
    "mommy": "mammi",
    "mami ": "mammi ",
    "7:00": "seven",
    "9": "nine",
    "11": "eleven",
    "7": "seven",
    "p.m.": "pm",
}
SPELLED |= {"elephanto": "elefonto", "what is": "what's", "do not": "don't", "cannot": "can't"}
SPELLED |= {
    "हेलो": "हैलो",
    " ये ": " यह ",
    "ए आई": "ai",
    "एआई": "ai",
    "एलिफोंटो": "एलेफोंटो",
    "एलिफेंटो": "एलेफोंटो",
    "एलेफेंटो": "एलेफोंटो",
}


def older(clip: bytes) -> bytes:
    """Lower, with a larger throat. It was spoken faster by as much, so nothing is stretched."""
    lower = f"asetrate={int(48000 * OLDER)},aresample=48000"
    command = ["ffmpeg", "-v", "error", "-i", "pipe:", "-af", lower, "-f", "wav", "pipe:"]
    return subprocess.run(command, input=clip, capture_output=True, check=True).stdout


def plain(text: str) -> str:
    text = text.lower().replace("\u093c", "").replace("\u0901", "\u0902").replace("फ़", "फ")
    for heard, meant in SPELLED.items():
        text = text.replace(heard, meant)
    return " ".join(re.findall(r"[\w'\u0900-\u0963]+", text))


def liveliness(clip: bytes) -> float:
    """How far the voice goes up and down, in semitones."""
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        "pipe:",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "-",
    ]
    made = subprocess.run(command, input=clip, capture_output=True, check=True).stdout
    sound, found = np.frombuffer(made, np.float32), []
    for at in range(0, len(sound) - 1024, 512):
        part = sound[at : at + 1024] - sound[at : at + 1024].mean()
        if np.sqrt((part**2).mean()) < 0.03:
            continue
        same = np.correlate(part, part, "full")[1023:]
        beat = 40 + int(same[40:228].argmax())
        if same[beat] > 0.45 * same[0]:
            found.append(16000 / beat)
    return 12 * float(np.log2(np.percentile(found, 85) / np.percentile(found, 15))) if found else 0


async def main(folder: Path) -> None:
    (folder / "voices").mkdir(parents=True, exist_ok=True)
    ears = AsyncSarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
    gate = asyncio.Semaphore(AT_ONCE)
    lines = {name: (ROOPA, text, ENGLISH, *MANNER[name]) for name, text in NARRATION.items()}

    async def one(name: str, line: tuple) -> str:
        voice, text, language, feeling, pace, *pitch = line
        pace = pace / OLDER if voice == MOTHER else pace
        good, best = [], (0.0, "", b"")
        for take in range(MOST):
            async with gate:
                clip = await speak(voice, text, language, feeling, pace, *(pitch or [0]), take=take)
                clip = older(clip) if voice == MOTHER else clip
                file = ("line.wav", clip, "audio/wav")
                heard = await ears.speech_to_text.transcribe(
                    file=file, model="saaras:v3", mode="transcribe"
                )
            same = SequenceMatcher(None, plain(text), plain(heard.transcript)).ratio()
            best = max(best, (same, heard.transcript, clip))
            if same == 1:
                good.append((liveliness(clip), heard.transcript, clip))
            if len(good) == TAKES:
                break
        lively, words, clip = max(good) if good else best
        (folder / "voices" / f"{name}.wav").write_bytes(clip)
        with wave.open(io.BytesIO(clip)) as sound:
            rate = sound.getframerate()
        note = f"{len(good)} good of {take + 1}" if good else f"NONE GOOD, {lively:.2f}"
        return f"{name:10} {rate} {note:14} {words}"

    for made in await asyncio.gather(*(one(*line) for line in (lines | SAID | ANSWERS).items())):
        print(made)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
