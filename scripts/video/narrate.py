"""Speaks every line of the film: the narrator, and the made-up people.

uv run --project backend scripts/video/narrate.py <folder>
"""

import asyncio
import sys
from pathlib import Path

from script import ENGLISH, FEELINGS, NARRATION, NARRATOR, NARRATOR_PACE, SAID
from speak import speak


async def main(folder: Path) -> None:
    (folder / "voices").mkdir(parents=True, exist_ok=True)
    lines = {
        name: (NARRATOR, text, ENGLISH, FEELINGS.get(name, "happy"), NARRATOR_PACE)
        for name, text in NARRATION.items()
    }
    for name, line in (lines | SAID).items():  # one at a time: Sarvam limits requests
        (folder / "voices" / f"{name}.wav").write_bytes(await speak(*line))


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
