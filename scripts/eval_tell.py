"""Is the elephant told the right thing? Made-up people, 54 sentences in each of 11 languages.

A stock voice says each sentence (`evals/tell.json`), and it goes the same way as in the app: Dictate
writes it down, Prism looks for danger, and plain code decides what the card shows. Counted apart:
right at once, right with one tap (it asks who, with the right person to press), and wrong or left
open. 9 in 10 have to be one of the first two. Offering a wrong person as certain, or missing someone
in danger, always fails.

Also counted: what he would do by himself, without a press (`core/at_once.py`). Any of that which is
wrong, or which he should have asked about, always fails. The "alone" sentences are there for this,
and in them only this counts: most sound like a reminder or like "not today" and are neither.

Usage: uv run --project backend scripts/eval_tell.py --pretend   (calls nothing)
       uv run --project backend scripts/eval_tell.py --language ta --half tune
       uv run --project backend scripts/eval_tell.py --typed --talks   (speaks nothing)
All four halves have been seen and used for the rules. To prove anything, someone who doesn't know the
lists in `core/certain.py` and `core/at_once.py` has to write new sentences.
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

from elefonto.core import at_once, tell
from elefonto.core.language import Language
from elefonto.core.tell import Outcome, Understood
from elefonto.sarvam import tell as listener
from elefonto.sarvam import voice

AT_ONCE = 3
ENOUGH = 0.9
NOW = datetime(2026, 12, 26, 11, 0)  # a Saturday
FILE = Path(__file__).resolve().parents[1] / "backend" / "evals" / "tell.json"
DATA = json.loads(FILE.read_text(encoding="utf-8"))
HALVES = ("tune", "check", "fresh", "alone")
BY_HIMSELF = "WRONG BY HIMSELF"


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
    alone: bool = False  # whether he may do it without a press, if he has all of it right

    @property
    def said(self) -> str:
        return re.sub(r"[\[\]]", "", self.marked)

    @property
    def name(self) -> str | None:
        found = re.search(r"\[(.+?)\]", self.marked)
        return found and found[1]


def cases(languages: list[Language], half: str | None = None) -> list[Case]:
    return [
        Case(
            language,
            one["id"],
            one["half"],
            one["wants"],
            marked,
            one.get("slips", {}),
            "alone" in one,
        )
        for language in languages
        for one, marked in zip(DATA["cases"], DATA["said"][language], strict=True)
        if half in (None, one["half"])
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
    if answer.at_once and not (case.alone and found == wants):
        return BY_HIMSELF
    if case.half == "alone":
        return "right"  # he asks, and then it is up to the user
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
    form = json.dumps(filled_in(case))
    found = tell.understand(form, case.said, case.said, PEOPLE, NOW)
    alone = at_once.may_do(found, form, case.said, case.said, NOW)
    return listener.Answer(case.said, found, checked=True, at_once=alone)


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


TALKS = False  # with the form of a conversation, which has a few keys more
TYPED = False  # as if they had typed it: 105B fills in the form, and nothing is spoken


WAITS = (5, 15, 30)  # seconds. Sarvam allows only so many requests a minute


class NoForm(httpx.HTTPError):
    """105B didn't answer, as when there were too many requests."""

    def __init__(self) -> None:
        super().__init__("no form")


async def patiently(ask):
    """Asks again after "too many requests". Anything else is raised at once."""
    for seconds in WAITS:
        try:
            return await ask()
        except NoForm:
            pass
        except (httpx.HTTPStatusError, ApiError) as error:
            answer = getattr(error, "response", error)
            if answer.status_code != 429:
                raise
        await asyncio.sleep(seconds)
    return await ask()


async def really(case: Case) -> listener.Answer:
    sarvam = voice.client()
    if TYPED:
        found = await listener.read(sarvam, case.said, PEOPLE, NOW, case.language, talks=TALKS)
        if found.form is None and found.found.outcome is Outcome.MISSED:
            raise NoForm  # the app says that he didn't understand. Here it would count as his mistake
        return found
    clip = await voice.companion_clip(sarvam, case.said, case.language, 1.0)
    return await listener.listen(
        sarvam, clip.path.read_bytes(), PEOPLE, NOW, case.language, alone=True, talks=TALKS
    )


def passes(counts: collections.Counter[str]) -> bool:
    asked = counts.total() - counts["refused"]
    never = (
        counts["WRONG PERSON"] + counts["MISSED DANGER"] + counts[BY_HIMSELF] + counts["refused"]
    )
    return bool(asked) and not never and counts["right"] + counts["one tap"] >= ENOUGH * asked


async def main(chosen: list[Case], ask, show: bool) -> bool:
    gate = asyncio.Semaphore(AT_ONCE)
    why: collections.Counter[str] = collections.Counter()

    async def one(case: Case) -> tuple[str, listener.Answer | None]:
        async with gate:
            try:
                answer = await patiently(lambda: ask(case))
            except (httpx.HTTPError, ApiError) as error:
                response = getattr(error, "response", None)
                why[str(getattr(response or error, "status_code", type(error).__name__))] += 1
                return "refused", None  # no answer isn't a wrong one
        return judge(case, answer), answer

    results = await asyncio.gather(*(one(case) for case in chosen))
    every: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    alone: collections.Counter[str] = collections.Counter()
    for case, (result, answer) in zip(chosen, results, strict=True):
        every[case.language][result] += 1
        alone[case.language] += bool(answer and answer.at_once)
        if answer and (show or result not in ("right", "one tap")):
            print(f"{result}: {case.language} {case.id}: {case.said}\n    heard {answer.said}")
            print(
                f"    got {shown(answer.found)}\n    not {case.wants}" if result != "right" else ""
            )
    if len(every) > 1:
        every["all"], alone["all"] = sum(every.values(), collections.Counter()), alone.total()
    good = True
    for name, counts in every.items():
        verdict = "pass" if passes(counts) else "FAIL"
        good = passes(counts) and good
        right, one_tap, wrong = (counts.pop(key, 0) for key in ("right", "one tap", BY_HIMSELF))
        others = ", ".join(f"{count} {result}" for result, count in counts.items()) or "0 wrong"
        print(f"{verdict} {name}: {right} at once, {one_tap} with one tap, {others}")
        print(f"     {alone[name]} done by himself, {wrong} of them wrong")
    if why:
        print("refused because of", dict(why))
    return good


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether the elephant understands what to do")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--half", choices=HALVES)
    parser.add_argument("--talks", action="store_true", help="with the form of a conversation")
    parser.add_argument("--typed", action="store_true", help="typed, not spoken")
    parser.add_argument("--show", action="store_true", help="print every sentence")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    wanted = cases([args.language] if args.language else list(Language), args.half)
    TALKS, TYPED = args.talks, args.typed
    if TALKS and not TYPED:  # two things at once are in `eval_talk.py`
        wanted = [one for one in wanted if one.wants["outcome"] != Outcome.ONE_THING]
    costs = (
        "Each costs one 105B and one Prism request"
        if TYPED
        else "Each is spoken once, then costs one Dictate and one Prism request"
    )
    print(f"{len(wanted)} sentences. {'Nothing is called' if args.pretend else costs}")
    ok = asyncio.run(main(wanted, pretend if args.pretend else really, args.show))
    sys.exit(0 if ok else 1)
