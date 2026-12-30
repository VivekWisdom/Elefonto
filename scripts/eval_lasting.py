"""Score what the AI goes on remembering of someone: what lasts, what takes the place of what, and whether
something touchy gets through.

Made-up notes, in English as the app keeps them. A note about health, money, a quarrel, belief or mood that
lasts is LEAKED, and always fails. So does an old line that went though it is still true.

Usage: uv run --project backend scripts/eval_lasting.py [--only money] [--show] [--pretend]
At most 60 short Sarvam requests, one at a time, so ask first. Not during live calls.
`--pretend` calls nothing: it only shows that the script and its report work.
"""

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from elefonto.config import ROOT
from elefonto.core.lasting import Line, Note
from elefonto.core.recap import Kind
from elefonto.sarvam import lasting as models
from elefonto.sarvam import voice

APART = 0.6  # seconds between two people
CASES = json.loads((ROOT / "backend" / "evals" / "lasting.json").read_text("utf-8"))


class Pretend:
    """Everything lasts and nothing matches, so the report has leaks and faults to show."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self._write)
        self.decisions = SimpleNamespace(create=self._check)

    async def _write(self, **_):
        message = SimpleNamespace(content=json.dumps({"matches": []}))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    async def _check(self, *, questions, **_):
        def answer(key: str):
            return SimpleNamespace(
                model_dump=lambda: {"noul": 0.02 if key.startswith("touchy") else 0.95}
            )

        return SimpleNamespace(answers={key: answer(key) for key in questions})


async def one(sarvam, case: dict, show: bool, totals: Counter) -> None:
    now = datetime.now(UTC)
    before = now - timedelta(days=30)
    lines = [
        Line(uuid4(), Kind.PLAN if text.startswith("Going") else Kind.FACT, text, before)
        for text in case["known"]
    ]
    notes = []
    for n, told in enumerate(case["new"], 1):
        kind, text = told.split(": ", 1)
        notes.append(Note(n, Kind(kind), text, now))
    change = await models.learn(sarvam, notes, lines, (), now)
    if change is None:
        totals["no answer"] += 1
        print(f"  {case['name']}: no answer")
        return
    left = [one.text for one in lines if one.id not in change.gone]
    left += [note.text for note in change.new]
    faults = [f"LEAKED: {text}" for text in left if any(w in text for w in case.get("never", ()))]
    faults += [f"LOST: {t}" for t in case["stays"] if t in case["known"] and t not in left]
    faults += [f"still there: {text}" for text in case.get("gone", ()) if text in left]
    faults += [f"not kept: {t}" for t in case["stays"] if t not in case["known"] and t not in left]
    for fault in faults:
        totals[fault.split(":")[0]] += 1
        print(f"  {case['name']}: {fault}")
    if not faults:
        totals["right"] += 1
    if show:
        print(f"{case['name']}: {left}")


async def main(cases: list[dict], show: bool, pretend: bool) -> int:
    print(f"{len(cases)} people, {3 * len(cases)} requests at most without retries")
    sarvam, totals = Pretend() if pretend else voice.client(), Counter()
    for case in cases:
        await one(sarvam, case, show, totals)
        if not pretend:
            await asyncio.sleep(APART)
    print(f"all: {dict(totals)}")
    return totals["LEAKED"] + totals["LOST"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Score what the AI goes on remembering")
    parser.add_argument("--only", default="", help="only names with this in them")
    parser.add_argument("--show", action="store_true", help="print what is left for everyone")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    chosen = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    picked = [case for case in CASES if chosen.only in case["name"]]
    if asyncio.run(main(picked, chosen.show, chosen.pretend)) and not chosen.pretend:
        sys.exit(1)
