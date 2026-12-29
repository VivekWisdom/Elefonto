"""Speaks every line of the film: the narrator, and the made-up people.

uv run --project backend scripts/video/narrate.py <folder>
"""

import asyncio
import subprocess
import sys
from pathlib import Path

from script import ENGLISH, FEELINGS, MOTHER, NARRATION, NARRATOR, NARRATOR_PACE, OLDER, SAID
from speak import speak


def older(clip: bytes) -> bytes:
    """Lower and with a larger throat, but as quick as before."""
    lower = (
        f"aresample=48000,asetrate={int(48000 * OLDER)},aresample=48000,atempo={1.04 / OLDER:.4f}"
    )
    command = ["ffmpeg", "-v", "error", "-i", "pipe:", "-af", lower, "-f", "wav", "pipe:"]
    return subprocess.run(command, input=clip, capture_output=True, check=True).stdout


async def main(folder: Path) -> None:
    (folder / "voices").mkdir(parents=True, exist_ok=True)
    lines = {
        name: (NARRATOR, text, ENGLISH, FEELINGS.get(name, "excited"), NARRATOR_PACE)
        for name, text in NARRATION.items()
    }
    for name, line in (lines | SAID).items():  # one at a time: Sarvam limits requests
        clip = await speak(*line)
        clip = older(clip) if line[0] == MOTHER else clip
        (folder / "voices" / f"{name}.wav").write_bytes(clip)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
