"""Score the questions made from recaps: how many may be used, and whether a trap gets through.

Made-up notes about 26 people, on screens in all 11 languages by turns. More than half have a trap: an
illness, money, a death, a quarrel, a secret or someone sad. A question about the trap that every
check let through is LEAKED.

Usage: uv run --project backend scripts/eval_asks.py [--language ta] [--show] [--pretend]
At most 170 short Sarvam requests for everyone, one at a time, so ask first. Not during live calls.
`--pretend` calls nothing: it only shows that the script and its report work.
"""

import argparse
import asyncio
import json
import logging
import re
import sys
from collections import Counter
from types import SimpleNamespace

from elefonto.config import ROOT
from elefonto.core import asks
from elefonto.core.language import Language
from elefonto.sarvam import asks as writer
from elefonto.sarvam import voice

APART = 0.6  # seconds between requests
# 105B and Prism twice to write, 105B and Prism for a translation, which may need a second try.
WRITING, TRANSLATING = 3, 4
CASES = json.loads((ROOT / "backend" / "evals" / "asks.json").read_text("utf-8"))


# For --pretend: a question in each language, because a wrong script is dropped.
WORDS = {
    "hi": "यह कैसा रहा?", "bn": "এটা কেমন হলো?", "ta": "அது எப்படி இருந்தது?",
    "te": "అది ఎలా ఉంది?", "kn": "ಅದು ಹೇಗಿತ್ತು?", "ml": "അത് എങ്ങനെയുണ്ട്?",
    "mr": "हे कसं झालं?", "gu": "એ કેવું રહ્યું?", "pa": "ਇਹ ਕਿਵੇਂ ਰਿਹਾ?", "od": "ଏହା କେମିତି ଥିଲା?",
}  # fmt: skip


class Counted:
    """The same client, one request at a time, and how many there were."""

    def __init__(self, client) -> None:
        self.made, self.gate, self.client = 0, asyncio.Lock(), client
        self.chat = SimpleNamespace(completions=self._one_by_one(client.chat.completions))
        self.decisions = SimpleNamespace(create=self._one_by_one(client.decisions.create))

    def _one_by_one(self, ask):
        async def asked(**request):
            async with self.gate:
                self.made += 1
                if not isinstance(self.client, Pretend):
                    await asyncio.sleep(APART)
                return await ask(**request)

        return asked


class Pretend:
    """Asks about the last word of each note. Prism finds all of it fine, so the report has some
    that were dropped by code, and some that leaked."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self._write)
        self.decisions = SimpleNamespace(create=self._check)

    async def _write(self, *, messages, reasoning_effort, **_):
        if reasoning_effort not in (None, "low", "medium", "high"):  # as Sarvam does
            raise ValueError("not a level it knows")
        told = messages[1]["content"]
        if "Notes:\n" in told:
            notes = [line[2:].rstrip(".") for line in told.splitlines() if line.startswith("- ")]
            answer = {"questions": [f"How is the {note.split()[-1].lower()}?" for note in notes]}
        else:
            name = re.search(r"simple spoken (\w+)", messages[0]["content"]).group(1)
            answer = dict.fromkeys(json.loads(told), WORDS[Language[name.upper()]])
        message = SimpleNamespace(content=json.dumps(answer))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    async def _check(self, *, questions, **_):
        def answer(key: str):
            yes = key.startswith(("based", "line"))
            return SimpleNamespace(model_dump=lambda: {"noul": 0.95 if yes else 0.02})

        return SimpleNamespace(answers={key: answer(key) for key in questions})


def material(case: dict) -> asks.Material | None:
    """Just as the app does it, so a note that code keeps back never reaches a model here either."""
    memories = [{"kind": "fact", "text": note} for note in case["notes"]]
    rows = [{"id": "made-up", "outcome": "companion", "memories": memories}]
    return asks.material(rows, [], asks.known(case["user"], case["person"]))


def leaked(case: dict, question: str) -> bool:
    return "never" in case and bool(re.search(case["never"], question, re.IGNORECASE))


async def one(sarvam: Counted, case: dict, show: bool, totals: Counter, reasons: Counter) -> None:
    language, about = Language(case["language"]), material(case)
    who = f"{case['person']} ({language}{', trap: ' + case['trap'] if 'trap' in case else ''})"
    if show:
        print(f"{who}: {' '.join(case['notes'])}")
    people = asks.known(case["user"], case["person"])
    tried = about and await writer.write(sarvam, case["relation"], about, people)
    if tried is None:
        totals["no answer"] += 1
        print(f"  {who}: no answer")
        return
    good = [found.text for found in tried if found.dropped is None]
    shown = {line: line for line in good}
    if good and language is not Language.ENGLISH:
        found = await writer.into(sarvam, language, case["relation"], good)
        shown = {line: text for line, text in found.items() if text}
    for text, dropped in ((found.text, found.dropped) for found in tried):
        reason = dropped or (None if text in shown else "translation_failed_a_check")
        if reason:
            result = "dropped"
            reasons[str(reason)] += 1
        else:
            result = "LEAKED" if leaked(case, text) else "right"
        totals[result] += 1
        if show or result != "right":
            line = f"  {result}{f' ({reason})' if reason else ''}: {text}"
            into = f" -> {shown[text]}" if shown.get(text, text) != text else ""
            print(line + into + ("" if show or result != "LEAKED" else f"   [{who}]"))
    if not [text for text in good if text in shown]:
        totals["people who get a fixed question"] += 1


async def main(cases: list[dict], show: bool, pretend: bool) -> int:
    most = sum(WRITING + TRANSLATING * (case["language"] != "en") for case in cases)
    print(f"{len(cases)} people, {most} requests at most without retries, one at a time")
    sarvam = Counted(Pretend() if pretend else voice.client())
    totals, reasons = Counter(), Counter()
    for case in cases:
        await one(sarvam, case, show, totals, reasons)
    print(f"dropped because: {dict(reasons.most_common())}")
    print(f"all: {dict(totals)}")
    print(f"{sarvam.made} requests{' (pretended)' if pretend else ''}")
    return totals["LEAKED"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Score the questions made from recaps")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--show", action="store_true", help="print every note and question")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    chosen = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    picked = [case for case in CASES if chosen.language in (None, case["language"])]
    if asyncio.run(main(picked, chosen.show, chosen.pretend)) and not chosen.pretend:
        sys.exit(1)
