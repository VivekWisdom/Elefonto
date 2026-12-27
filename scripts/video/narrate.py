"""Speaks the narration in one of Sarvam's stock voices.

uv run --project backend scripts/video/narrate.py <folder>
"""

import asyncio
import sys
from pathlib import Path

from script import FEELINGS, NARRATION
from speak import speak

from elefonto.core.language import Language

NARRATOR, PACE = "ritu_en_reels", 1.05


async def main(folder: Path) -> None:
    for name, text in NARRATION.items():  # one at a time: Sarvam limits requests
        feeling = FEELINGS.get(name, "happy")
        clip = await speak(NARRATOR, text, Language.ENGLISH, feeling, PACE)
        (folder / f"say-{name}.wav").write_bytes(clip)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
