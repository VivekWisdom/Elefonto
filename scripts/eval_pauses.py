"""How soon the AI would answer people who pause, and how often it would talk over them.

    uv run --project backend scripts/eval_pauses.py [--language ta] [--show]

Asks Prism at every pause in `evals/pauses.json`, which is all made up, and works out from its answers
when a reply would be heard: with the old waits, and with QUICK_REPLIES=1. It places no calls. The
times of the models are the ones that fit the reply of 1.41 s measured on a call on 25 December 2026.
"""

import argparse
import asyncio
import json
import re
import statistics
import sys

from eval_prism import DAY, EVALS

from elefonto.core import patience
from elefonto.core.flow import State
from elefonto.core.language import Language
from elefonto.sarvam import prism, voice

BEFORE, BEFORE_BROKEN_OFF = 1.41, 2.7  # seconds from their last word to the reply
READY = 0.9  # when a quick reply is prepared
ON_THE_WAY = 0.25  # from their voice to us, and back: as measured on whole calls on one computer
PAUSES = (0.3, 0.5, 0.7, 0.9, 1.1, 1.3, 1.5, 2.0, 2.5)


def places(line: str) -> list[tuple[bool, str]]:
    """What was said by each pause, and at the end. True where they have finished."""
    parts = re.split(r"\s*\|\|?\s*", line)
    return [(n == len(parts), " ".join(parts[:n])) for n in range(1, len(parts) + 1)]


def before(_said: str, found: prism.Reading) -> float:
    return BEFORE_BROKEN_OFF if found.unfinished else BEFORE


def quick(said: str, found: prism.Reading) -> float:
    waits = patience.quiet_for(State.COMPANION, said, found.event, found.breaks_off, found.more)
    return max(waits, READY) + ON_THE_WAY


async def main(languages: list[Language], show: bool) -> None:
    client, gate = voice.client(), asyncio.Semaphore(3)
    lines = json.loads((EVALS / "pauses.json").read_text(encoding="utf-8"))

    async def ask(language: Language, over: bool, said: str):
        async with gate:
            found = await prism.understand(
                client, State.COMPANION, said, DAY[language], language, quick=True, seconds=30
            )
            await asyncio.sleep(0.5)  # Prism answers about 120 requests a minute
        return over, said, found

    asked = [
        ask(language, over, said)
        for language in languages
        for line in lines[language]
        for over, said in places(line)
    ]
    results = await asyncio.gather(*asked)
    if silent := sum(found.failed for *_, found in results):
        sys.exit(f"Not a valid run: Prism didn't answer {silent} times.")
    cuts = []
    for name, heard_after in (("before", before), ("quick", quick)):
        ends = sorted(heard_after(said, found) for over, said, found in results if over)
        going_on = [heard_after(said, found) for over, said, found in results if not over]
        cut = [sum(pause > after for after in going_on) / len(going_on) for pause in PAUSES]
        cuts.append(sum(cut[: PAUSES.index(1.5) + 1]))
        print(
            f"{name:6} reply: median {statistics.median(ends):.2f} s, "
            f"mean {statistics.mean(ends):.2f}, slowest {ends[-1]:.2f}. Talks over a pause of "
            + ", ".join(
                f"{pause:g} s: {share:.0%}" for pause, share in zip(PAUSES, cut, strict=True)
            )
        )
    if show:
        for over, said, found in results:
            print(f"{'end  ' if over else 'pause'} {quick(said, found):.2f} s | {said}")
    if cuts[1] > cuts[0]:
        sys.exit("People would be cut off more often than before.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pauses and replies")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--show", action="store_true", help="print every place")
    args = parser.parse_args()
    asyncio.run(main([args.language] if args.language else list(Language), args.show))
