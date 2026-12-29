"""Speaks every line of the film: the narrator, and the made-up people.

Each line is heard by Sarvam's own ears, and spoken again until every word in it is right.

uv run --project backend scripts/video/narrate.py <folder>
"""

import asyncio
import os
import re
import sys
from pathlib import Path

from sarvamai import AsyncSarvamAI
from script import ENGLISH, FEELINGS, NARRATION, NARRATOR, NARRATOR_PACE, SAID
from speak import speak

AT_ONCE, MOST = 4, 6
# The same word, written in another way.
SPELLED = {"mummy": "mammi", "mommy": "mammi", "mami ": "mammi ", "elephanto": "elefonto"}
SPELLED |= {"7:00": "seven", "11": "eleven", "p.m.": "pm", "do not": "don't", "हेलो": "हैलो"}


def plain(text: str) -> str:
    text = text.lower().replace("\u093c", "").replace("\u0901", "\u0902")
    for heard, meant in SPELLED.items():
        text = text.replace(heard, meant)
    return " ".join(re.findall(r"[\w'\u0900-\u0963]+", text))


async def main(folder: Path) -> None:
    (folder / "voices").mkdir(parents=True, exist_ok=True)
    ears = AsyncSarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
    gate = asyncio.Semaphore(AT_ONCE)
    lines = {
        name: (NARRATOR, text, ENGLISH, FEELINGS.get(name, "happy"), NARRATOR_PACE)
        for name, text in NARRATION.items()
    }

    async def one(name: str, line: tuple) -> str:
        first = None
        for take in range(MOST):
            async with gate:
                clip = await speak(*line, take=take)
                heard = await ears.speech_to_text.transcribe(
                    file=("line.wav", clip, "audio/wav"), model="saaras:v3", mode="transcribe"
                )
            first = first or (clip, heard.transcript)
            if plain(line[1]) == plain(heard.transcript):
                break
        else:
            clip, take = first[0], f"LOOK AT IT: {first[1]}"
        (folder / "voices" / f"{name}.wav").write_bytes(clip)
        return f"{name:10} take {take}"

    for made in await asyncio.gather(*(one(*line) for line in (lines | SAID).items())):
        print(made)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
