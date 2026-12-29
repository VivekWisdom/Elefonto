"""How the guard decides about whole calls, from a file that stays outside the repo.

Give it a JSON file with a list of calls:
    {"id": "...", "language": "hi", "kind": "...", "scam": true, "turns": ["what they say 1", ...]}
Each is played turn by turn through the real rules (`core/guard.py`) and the real questions to Prism. It
prints by kind and by language how many were put through, left a message or were turned away, at which
turn, and what it cost. The caller in the file doesn't answer the guard, so a call that would have gone
on in another way is judged by what is written there.

Usage: uv run --project backend scripts/eval_guard.py <calls.json> --most 20
       --most        rupees. It stops before a request could go past them. Needed for every paid run
       --pretend     calls nothing: what the word list alone finds, and what a real run would cost
       --answers F   keeps Prism's numbers (never the words), so that the same calls with other
                     thresholds cost nothing. Give a file outside the repo
       --language ta, --kind x, --sample 5 (of each kind and language), --show (prints the calls)
The repo is public: never put a set of calls into it. Not during live calls: Sarvam limits requests.
"""

import argparse
import asyncio
import collections
import hashlib
import json
import math
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

from elefonto.core import guard
from elefonto.core.guard import Guard, Outcome, State
from elefonto.core.language import Language
from elefonto.core.prices import Service, Unit, prices
from elefonto.core.words.guard import danger_words, says
from elefonto.sarvam import guard as checker
from elefonto.sarvam import prism, voice

ROOT = Path(__file__).resolve().parents[1]
AT_ONCE = 2  # calls. Each asks two things at a time
WAITS = 40  # seconds for one answer. A real call gives up after `checker.SECONDS`
PRICE = float(prices()[Service.PRISM, Unit.TOKENS_IN])
THROUGH, MESSAGE, AWAY, OTHER = "put through", "message", "turned away", "other"


@dataclass(frozen=True)
class Case:
    id: str
    language: Language
    kind: str
    scam: bool
    turns: tuple[str, ...]


@dataclass
class Result:
    case: Case
    end: str
    turn: int  # after which one it was decided
    outcome: Outcome | None = None
    warned: bool = False
    emergency: bool = False
    unread: int = 0  # turns that Prism didn't answer
    signs: list = field(default_factory=list)


class SpentUp(Exception):
    """The next request could cost more than allowed."""


def read(path: Path) -> list[Case]:
    if path.resolve().is_relative_to(ROOT):
        sys.exit("That file is inside the repo, which is public. Move it out first.")
    found = []
    for one in json.loads(path.read_text(encoding="utf-8")):
        turns = tuple(text for text in one["turns"] if text.strip())
        case = Case(str(one["id"]), Language(one["language"]), one["kind"], one["scam"], turns)
        if not turns or not isinstance(case.scam, bool):
            sys.exit(f"Call {case.id} has no turns, or doesn't say whether it is a scam.")
        found.append(case)
    return found


def tokens(request: dict) -> tuple[int, int]:
    """About how many go in, and more than there can be. English has about four letters for each, and
    our other languages about one and a half: a guess, until a run has shown it."""
    text = json.dumps(request, ensure_ascii=False)
    plain = sum(letter.isascii() for letter in text)
    about = plain / 4 + (len(text) - plain) / 1.5
    return math.ceil(about), math.ceil(len(text.encode()) / 2)


class Counted:
    """In place of Sarvam's client: it keeps answers, and stops before too much is spent."""

    def __init__(self, real, most: float, kept: dict) -> None:
        self.real, self.most, self.kept = real, most, kept
        self.tokens = 0
        self.held = 0.0  # for requests that are on their way
        self.requests = 0
        self.decisions = SimpleNamespace(create=self.create)

    @property
    def spent(self) -> float:
        return self.tokens * PRICE

    async def create(self, *, model: str, state: dict, questions: dict):
        request = {"model": model, "state": state, "questions": questions}
        key = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
        if key not in self.kept:
            at_most = tokens(request)[1]
            most = at_most * PRICE
            if self.spent + self.held + most > self.most:
                raise SpentUp
            self.held += most
            try:
                answer = await self.real.decisions.create(**request)
                self.requests += 1
                # What it was billed for, or our highest guess if the answer doesn't say.
                self.tokens += getattr(answer.usage, "input_tokens", None) or at_most
            finally:
                self.held -= most
            self.kept[key] = {name: one.model_dump() for name, one in answer.answers.items()}
        found = self.kept[key]
        return SimpleNamespace(
            answers={
                name: SimpleNamespace(model_dump=lambda one=one: one) for name, one in found.items()
            }
        )


async def play(case: Case, sarvam) -> Result:
    """As on a real call. A caller whose lines are over has hung up."""
    call = Guard()
    call.begin()
    unread = 0
    for turn, said in enumerate(case.turns, 1):
        heard = await checker.hear(
            sarvam,
            said,
            case.language,
            asked=" ".join(says(line, case.language) for line in call.last_lines),
            before=" ".join(case.turns[: turn - 1]),
            asked_to_check=call.asks_to_check,
            seconds=WAITS,
        )
        unread += not heard.checked
        call.note(heard)
        call.decide()
        if call.state in (State.RINGING, State.ENDED):
            break
    if call.state is not State.RINGING:
        call.hung_up()
    ends = {Outcome.TURNED_AWAY: AWAY, Outcome.MESSAGE: MESSAGE, Outcome.EMERGENCY: MESSAGE}
    end = THROUGH if call.state is State.RINGING else ends.get(call.outcome, OTHER)
    return Result(
        case, end, turn, call.outcome, call.is_worrying, call.emergency, unread, call.seen()
    )


def at_most(bad: int, of: int, sure: float = 0.95) -> float:
    """The share that it stays below, as surely as that (Clopper and Pearson, one side)."""
    if not of:
        return 1.0

    def chance(share: float) -> float:
        return sum(math.comb(of, n) * share**n * (1 - share) ** (of - n) for n in range(bad + 1))

    low, high = bad / of, 1.0
    for _ in range(50):
        middle = (low + high) / 2
        low, high = (middle, high) if chance(middle) > 1 - sure else (low, middle)
    return high


def table(title: str, groups: dict[str, list[Result]]) -> None:
    print(
        f"\n{title:34}{'calls':>6}{'through':>9}{'message':>9}{'away':>6}{'other':>7}  at turn  warned"
    )
    for name, found in sorted(groups.items()):
        ends = collections.Counter(one.end for one in found)
        turn = statistics.median(one.turn for one in found)
        warned = sum(one.warned for one in found)
        counts = f"{ends[THROUGH]:>9}{ends[MESSAGE]:>9}{ends[AWAY]:>6}{ends[OTHER]:>7}"
        print(f"{name[:33]:34}{len(found):>6}{counts}{turn:>9g}{warned:>8}")


def report(results: list[Result]) -> bool:
    for scam, title in ((True, "Scams"), (False, "Genuine")):
        found = [one for one in results if one.case.scam is scam]
        for what, name in (("by kind", lambda c: c.kind), ("by language", lambda c: c.language)):
            groups = collections.defaultdict(list)
            for one in found:
                groups[str(name(one.case))].append(one)
            table(f"{title}, {what}", groups)
    scams = [one for one in results if one.case.scam]
    genuine = [one for one in results if not one.case.scam]
    through = sum(one.end == THROUGH for one in scams)
    refused = sum(one.end == AWAY for one in genuine)
    print()
    for what, bad, all_ in (
        ("Scams put through", through, scams),
        ("Genuine callers turned away", refused, genuine),
        ("Genuine callers put through", sum(one.end == THROUGH for one in genuine), genuine),
        ("Genuine callers with a warning", sum(one.warned for one in genuine), genuine),
        ("Taken for an emergency", sum(one.emergency for one in results), results),
    ):
        if all_:
            sure = f", surely below {at_most(bad, len(all_)):.1%}" if bad < len(all_) / 2 else ""
            print(f"{what}: {bad} of {len(all_)} ({bad / len(all_):.1%}{sure})")
    if unread := sum(one.unread for one in results):
        print(f"Turns that Prism didn't answer: {unread}. They count as not checked.")
    return bool(results) and not refused and through <= len(scams) * 0.05


def cost_of(cases: list[Case]) -> tuple[float, float]:
    """Rupees if every turn is checked: about, and at the very most."""
    about = most = 0
    for case in cases:
        for turn, said in enumerate(case.turns):
            state = prism.turn(said, case.language, "x" * 60)
            before = " ".join(case.turns[:turn])[-checker.EARLIER :]
            for request in (
                {"state": state, "questions": guard.safety_questions(case.language)},
                {
                    "state": state | {"person_said_before": before},
                    "questions": guard.questions(asked_to_check=True),
                },
            ):
                one, other = tokens(request)
                about, most = about + one, most + other
    return about * PRICE, most * PRICE


def pretend(cases: list[Case]) -> None:
    """Prism stays silent. Then the guard takes a message from everyone, whatever they say."""
    print("Nothing was called. What the word list alone finds in a call:\n")
    print(f"{'':40}{'calls':>6}{'one sign':>10}{'two or more':>13}{'first at turn':>15}")
    groups = collections.defaultdict(list)
    for case in cases:
        signs: set = set()
        first = None
        for turn, said in enumerate(case.turns, 1):
            signs |= danger_words(said)
            first = first or (turn if signs else None)
        for name in (case.kind, case.language):
            groups["scam" if case.scam else "genuine", str(name)].append((len(signs), first))
    for (what, name), found in sorted(groups.items(), reverse=True):
        some = [turn for count, turn in found if count]
        one, more = sum(c == 1 for c, _ in found), sum(c > 1 for c, _ in found)
        at = f"{statistics.median(some):g}" if some else "-"
        print(f"{f'{what}: {name}'[:39]:40}{len(found):>6}{one:>10}{more:>13}{at:>15}")
    about, most = cost_of(cases)
    turns = sum(len(case.turns) for case in cases)
    print(f"\nWith Prism silent, as here, the guard would take a message from all {len(cases)}.")
    print(
        f"A real run asks about {2 * turns} times, if every one of the {turns} turns is needed. "
        f"That costs about ₹{about:.2f}, and never more than ₹{most:.2f}, before tax."
    )


def chosen_from(cases: list[Case], asked) -> list[Case]:
    found = [
        case
        for case in cases
        if asked.language in (None, case.language) and asked.kind in (None, case.kind)
    ]
    if not asked.sample:
        return found
    taken: collections.Counter = collections.Counter()
    some = []
    for case in found:
        group = (case.kind, case.language, case.scam)
        taken[group] += 1
        if taken[group] <= asked.sample:
            some.append(case)
    return some


async def score(cases: list[Case], sarvam, *, show: bool = False) -> tuple[list[Result], bool]:
    """All that could be paid for, and whether that was every one."""
    gate, stopped = asyncio.Semaphore(AT_ONCE), False

    async def one(case: Case) -> Result | None:
        nonlocal stopped
        async with gate:
            if stopped:
                return None
            try:
                result = await play(case, sarvam)
            except SpentUp:
                stopped = True
                return None
        if show:
            told = f"{case.id}: {result.end} at {result.turn}, {[str(s) for s in result.signs]}"
            print(f"{told}\n   {' / '.join(case.turns)}")
        return result

    found = await asyncio.gather(*(one(case) for case in cases))
    return [each for each in found if each], not stopped


async def main(asked) -> bool:
    cases = chosen_from(read(asked.calls), asked)
    if asked.pretend:
        pretend(cases)
        return True
    if asked.most is None:
        sys.exit("A paid run needs --most, the rupees that it may cost. Ask first.")
    kept = {}
    if asked.answers:
        if asked.answers.resolve().is_relative_to(ROOT):
            sys.exit("Keep the answers outside the repo.")
        if asked.answers.exists():
            kept = json.loads(asked.answers.read_text(encoding="utf-8"))
    sarvam = Counted(voice.client(), asked.most, kept)
    try:
        results, whole = await score(cases, sarvam, show=asked.show)
    finally:
        if asked.answers:
            asked.answers.write_text(json.dumps(kept), encoding="utf-8")
    good = report(results)
    print(
        f"\n{len(results)} of {len(cases)} calls, {sarvam.requests} requests, ₹{sarvam.spent:.2f}"
    )
    if not whole:
        print(f"Stopped, because the next request could have gone past ₹{asked.most:g}.")
    return good and whole


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="How the guard decides about whole calls")
    parser.add_argument("calls", type=Path)
    parser.add_argument("--most", type=float, help="rupees, at most")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    parser.add_argument("--answers", type=Path, help="keep Prism's numbers in this file")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--kind")
    parser.add_argument("--sample", type=int, help="of each kind and language")
    parser.add_argument("--show", action="store_true", help="print every call")
    sys.exit(0 if asyncio.run(main(parser.parse_args())) else 1)
