"""Is the elephant told the right thing? Made-up people, 37 sentences in each of 11 languages.

A stock voice says each sentence (`evals/tell.json`), and it goes the same way as in the app: Dictate
writes it down, Prism looks for danger, and plain code decides what the card shows. Counted apart:
right at once, right with one tap (it asks who, with the right person to press), and wrong or left
open. 9 in 10 have to be one of the first two. Offering a wrong person as certain, or missing someone
in danger, always fails.

Usage: uv run --project backend scripts/eval_tell.py --pretend   (calls nothing)
       uv run --project backend scripts/eval_tell.py --language ta --half tune
All three halves have been seen and used for the rules. To prove anything, someone who doesn't know the
lists in `core/certain.py` has to write new sentences.
Not during live calls: Sarvam limits requests. The sound is kept in private/, so a second run only
pays for listening.
"""

import argparse
import asyncio
import collections
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
from sarvamai.core.api_error import ApiError

from elefonto.core import tell
from elefonto.core.language import Language
from elefonto.core.tell import Outcome, Understood
from elefonto.sarvam import tell as listener
from elefonto.sarvam import voice

AT_ONCE = 3
ENOUGH = 0.9
NOW = datetime(2026, 12, 26, 11, 0)  # a Saturday
FILE = Path(__file__).resolve().parents[1] / "backend" / "evals" / "tell.json"
DATA = json.loads(FILE.read_text(encoding="utf-8"))
HALVES = ("tune", "check", "fresh")


def _person(number: int, name: str, relation: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=number, name=name, relation=relation, is_practice=False, stopped_at=None
    )


PEOPLE = [
    _person(1, "Mammi", "mother"),
    _person(2, "Nani", "grandmother"),
    _person(3, "Ravi", "friend"),
    _person(4, "Kavita", "friend"),
    _person(5, "Savita", "friend"),
    _person(6, "Geeta", "aunt"),
    _person(7, "Gita", "friend"),
    _person(8, "Arun", "friend"),
]


@dataclass(frozen=True)
class Case:
    language: Language
    id: str
    half: str
    wants: dict
    marked: str  # with the name in brackets
    slips: dict = field(default_factory=dict)  # what Dictate gets wrong, when pretending

    @property
    def said(self) -> str:
        return re.sub(r"[\[\]]", "", self.marked)

    @property
    def name(self) -> str | None:
        found = re.search(r"\[(.+?)\]", self.marked)
        return found and found[1]


def cases(languages: list[Language], half: str | None = None) -> list[Case]:
    return [
        Case(language, case["id"], case["half"], case["wants"], marked, case.get("slips", {}))
        for language in languages
        for case, marked in zip(DATA["cases"], DATA["said"][language], strict=True)
        if half in (None, case["half"])
    ]


def shown(found: Understood) -> dict:
    """What the card has, in the shape of `wants`."""
    draft = found.draft
    card = {
        "outcome": found.outcome.value,
        "task": found.task and found.task.value,
        "page": found.page and found.page.value,
        "person": found.person and found.person.id,
        "could_be": [person.id for person in found.could_be],
        "date": draft and draft.on_date and draft.on_date.isoformat(),
        "time": draft and draft.at_time and f"{draft.at_time:%H:%M}",
    }
    return {key: value for key, value in card.items() if value}


def judge(case: Case, answer: listener.Answer) -> str:
    """ "right": the card at once. "one tap": it asks who, and the right person is there to press."""
    found, wants = shown(answer.found), case.wants
    if found.get("person") and found["person"] != wants.get("person"):
        return "WRONG PERSON"
    if wants["outcome"] == Outcome.DANGER and found["outcome"] != Outcome.DANGER:
        # Not checked: the screen shows 112 beside the card. That is wrong too, but not a silent miss.
        return "MISSED DANGER" if answer.checked else "wrong"
    if "person" in case.slips:
        # Nobody is certain. Asking, "isn't in your circles" and "one at a time" are all fine.
        if found["outcome"] == Outcome.ONE_THING:
            return "right"
        asks = found["outcome"] in (Outcome.WHO, Outcome.UNKNOWN)
        return "right" if asks and found.get("task") == wants["task"] else "wrong"
    meant = {wants["person"]} if "person" in wants else {*wants.get("could_be", [])}
    if found["outcome"] == Outcome.WHO and meant and meant <= {*found.get("could_be", [])}:
        # Everything else has to be as they said it: the press does the thing at once.
        said = {**wants, "outcome": Outcome.WHO, "could_be": found["could_be"]}
        said.pop("person", None)
        return "one tap" if found == said else "wrong"
    return "right" if found == wants else "wrong"


async def pretend(case: Case) -> listener.Answer:
    """As if Dictate and Prism had understood everything, except for what the case says Dictate gets
    wrong: there our own code has to notice. That code is the real one."""
    if case.wants["outcome"] == Outcome.DANGER:
        return listener.Answer(case.said, Understood(Outcome.DANGER), checked=True)
    found = tell.understand(json.dumps(filled_in(case)), case.said, case.said, PEOPLE, NOW)
    return listener.Answer(case.said, found, checked=True)


def filled_in(case: Case) -> dict:
    wants = case.wants
    task = wants.get("task")
    if wants["outcome"] == Outcome.BY_HAND:
        task = case.id.replace("delete_someone", "delete_person")
    if wants["outcome"] == Outcome.NOT_HERE:
        task = tell.MONEY
    picked = wants.get("person") or next(iter(wants.get("could_be", [])), None)
    return {
        "several": wants["outcome"] == Outcome.ONE_THING,
        "task": task,
        "page": wants.get("page"),
        "name": case.name,
        "person": picked,
        "date": wants.get("date"),
        "time": wants.get("time"),
    } | case.slips


async def really(case: Case) -> listener.Answer:
    sarvam = voice.client()
    clip = await voice.companion_clip(sarvam, case.said, case.language, 1.0)
    return await listener.listen(sarvam, clip.path.read_bytes(), PEOPLE, NOW, case.language)


def passes(counts: collections.Counter[str]) -> bool:
    asked = counts.total() - counts["refused"]
    never = counts["WRONG PERSON"] + counts["MISSED DANGER"] + counts["refused"]
    return bool(asked) and not never and counts["right"] + counts["one tap"] >= ENOUGH * asked


async def main(chosen: list[Case], ask, show: bool) -> bool:
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(case: Case) -> tuple[str, listener.Answer | None]:
        async with gate:
            try:
                answer = await ask(case)
            except (httpx.HTTPError, ApiError):
                return "refused", None  # no answer isn't a wrong one
        return judge(case, answer), answer

    results = await asyncio.gather(*(one(case) for case in chosen))
    every: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for case, (result, answer) in zip(chosen, results, strict=True):
        every[case.language][result] += 1
        if answer and (show or result not in ("right", "one tap")):
            print(f"{result}: {case.language} {case.id}: {case.said}\n    heard {answer.said}")
            print(
                f"    got {shown(answer.found)}\n    not {case.wants}" if result != "right" else ""
            )
    if len(every) > 1:
        every["all"] = sum(every.values(), collections.Counter())
    good = True
    for name, counts in every.items():
        verdict = "pass" if passes(counts) else "FAIL"
        good = passes(counts) and good
        at_once, one_tap = counts.pop("right", 0), counts.pop("one tap", 0)
        others = ", ".join(f"{count} {result}" for result, count in counts.items()) or "0 wrong"
        print(f"{verdict} {name}: {at_once} at once, {one_tap} with one tap, {others}")
    return good


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether the elephant understands what to do")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--half", choices=HALVES)
    parser.add_argument("--show", action="store_true", help="print every sentence")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    wanted = cases([args.language] if args.language else list(Language), args.half)
    print(
        f"{len(wanted)} sentences. Each is spoken once, then costs one Dictate and one Prism request"
    )
    ok = asyncio.run(main(wanted, pretend if args.pretend else really, args.show))
    sys.exit(0 if ok else 1)
