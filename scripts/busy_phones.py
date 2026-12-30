"""A day on which many families ring ordinary phones, and the bill at the end of it.

    uv run --project backend scripts/busy_phones.py [--families 100000] [--seed 1]

It reaches no service, rings nobody and costs nothing. Real are the rules, the account of the minutes
(`phone_money.py`, with the made-up database of the tests), who may be called (`core/rules.py`) and the
messages from Razorpay (`razorpay.py`). Made up are the people, the provider and Razorpay.

The provider here writes its bill by its own rules, with its own numbers, in this file alone. It reports
finished calls late, twice, in pieces in any order, or never, and is down for three quarters of an hour.
Our database is down for two minutes. How people behave is a guess: 70 of 100 calls come in the evening.

At the end every check has to hold, or it stops with an error: see `check`.
"""

import argparse
import asyncio
import hashlib
import heapq
import hmac
import json
import logging
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from itertools import count
from pathlib import Path
from uuid import UUID

import pytest
from fastapi import BackgroundTasks, HTTPException, Request

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from elefonto import phone_money, store
from elefonto.api import phone_money as api
from elefonto.core import phone_money as rules
from elefonto.core.language import Language
from elefonto.core.openings import Style
from elefonto.core.rules import Person, why_not_call
from elefonto.core.ways import Way
from elefonto.faults import Fault
from tests import conftest
from tests.fake_db import FakeDb
from tests.fake_money import CALLS, INDIA, MINUTES, PAYMENTS, REFUNDS

MIDNIGHT = datetime(2027, 1, 15, tzinfo=INDIA)
MINUTE, HOUR = 60, 3600
EVENING, AROUND = 19.5 * HOUR, 2.5 * HOUR
CALLS_EACH = 1.0  # calls that a family starts in the day, about
PROVIDER_DOWN = (20 * HOUR, 20.75 * HOUR)
DATABASE_DOWN = (18 * HOUR, 18 * HOUR + 2 * MINUTE)
SECRET = "made-up-webhook-secret"


class Quick(FakeDb):
    """The made-up database, which finds the rows of one account without reading everyone's. Each
    request lets others go first, as a real one does, so calls at the same second get in each other's
    way. The functions themselves are those of the tests, untouched."""

    def __init__(self, clock: list[float]) -> None:
        super().__init__()
        self.clock = clock
        self.users: dict[int, dict] = {}
        self.minutes, self.calls = defaultdict(list), defaultdict(list)
        self.by_id: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.refunds = defaultdict(list)
        self.everyone = 0  # paise of calls that are over
        self.still_open = 0
        self.down = 0

    def money_now(self) -> datetime:
        return MIDNIGHT + timedelta(seconds=self.clock[0])

    def _user_of(self, who):
        return self.users.get(who)

    def _person_of(self, who, person):
        return {"id": person, "name": ""}

    def _minutes_of(self, who):
        return self.minutes[who]

    def _calls_of(self, who):
        return self.calls[who]

    def _phone_call(self, call):
        return self.by_id.get(call)

    def _payment(self, **wanted):
        """Razorpay's number for a payment is ours with something before it, in this file."""
        [(column, value)] = wanted.items()
        row = self.payments.get(value.removeprefix("pay_"))
        return row if row and row[column] == value else None

    def _refunds_of(self, pay):
        return self.refunds[pay]

    def _add_money(self, table, row):
        super()._add_money(table, row)
        if table == MINUTES:
            self.minutes[row["user_id"]].append(row)
        elif table == CALLS:
            self.calls[row["user_id"]].append(row)
            self.by_id[row["id"]] = row
            self.still_open += 1
            has = sum(r["seconds"] - r["used"] - r["taken"] for r in self.minutes[row["user_id"]])
            held = sum(r["held"] for r in self.calls[row["user_id"]] if self._is_held(r))
            owner = self.users[row["user_id"]]["is_owner"]
            assert held <= has or owner, "more was set aside than there is"
        elif table == REFUNDS:
            self.refunds[row["payment_id"]].append(row)
        return row

    def _changed(self, call, new):
        before = call["agent_paise"] + call["talk_paise"]
        self.still_open -= call["is_open"] and not new["is_open"]
        super()._changed(call, new)
        self.everyone += call["agent_paise"] + call["talk_paise"] - before

    def _everyone_today(self, open_paise):
        return self.everyone + self.still_open * open_paise

    async def ask(self, method, table, *, params=None, **request):
        await asyncio.sleep(0)
        if DATABASE_DOWN[0] <= self.clock[0] < DATABASE_DOWN[1]:
            self.down += 1
            raise store.StoreError("down")
        self.log.clear()
        self.asked.clear()
        if table != CALLS:
            return await self.send(method, table, params=params, **request)
        # One call, by its ID: the filters look at this row alone.
        call = self.by_id.get(params["id"].removeprefix("eq."))
        every, self.tables[CALLS] = self.tables.get(CALLS, []), [call] if call else []
        was_open = bool(call and call["is_open"])
        try:
            return await self.send(method, table, params=params, **request)
        finally:
            self.tables[CALLS] = every
            self.still_open -= was_open and not call["is_open"]


@dataclass
class Provider:
    """Rings phones, and knows better than we do how long everybody talked."""

    clock: list[float]
    bill: dict[UUID, tuple[int, int, int]] = field(default_factory=dict)  # seconds, seconds, paise
    rang: dict[int, list[float]] = field(default_factory=lambda: defaultdict(list))  # by person

    def is_down(self) -> bool:
        return PROVIDER_DOWN[0] <= self.clock[0] < PROVIDER_DOWN[1]

    def finished(self, call: UUID, agent: float, talk: float) -> None:
        """₹3.50 for each minute of the agent that began and 20 paise for each half minute on the
        phone. Once the two talk, 35 paise for each half minute, and again 20 for the phone."""
        assert call not in self.bill
        paise = 0
        while paise // 350 * 60 < agent:
            paise += 350
        for of, price in ((agent, 20), (talk, 35 + 20)):
            begun = int(of // 30) + (of % 30 > 0)
            paise += begun * price
        self.bill[call] = (agent, talk, paise)


@dataclass
class Family:
    user: store.User
    people: list[Person]
    rogue: str = ""


class Day:
    def __init__(self, families: int, seed: int, ceiling: int | None = None) -> None:
        self.guess, self.clock, self.order = random.Random(seed), [0.0], count()
        self.db, self.provider = Quick(self.clock), Provider(self.clock)
        self.todo: list = []
        self.got: Counter[str] = Counter()
        self.talking: set[UUID] = set()
        self.most_at_once = 0
        self.stopped: dict[int, float] = {}  # person → when they said it
        self.of_rogues: Counter[str] = Counter()
        self.sold: dict[str, tuple[int, int]] = {}  # payment → paise, seconds
        self.sent_back: Counter[str] = Counter()
        self.ids = count(1)
        self.families = [self._family(n) for n in range(families)]
        self.ceiling = ceiling

    # --- who is there

    def _family(self, n: int, *, people: int = 0, rogue: str = "") -> Family:
        who = n + 1
        self.db.users[who] = {"id": who, "is_owner": n == 0}
        user = store.User(who, "U", is_owner=n == 0, auth_user_id=str(who), phone_access=True)
        people = people or self.guess.choice((1, 1, 2, 3))
        return Family(user, [self._person(who * 1000 + k) for k in range(people)], rogue)

    def _person(self, number: int) -> Person:
        at = "2026-12-01T10:00:00+00:00"
        return Person(
            number, "P", "mother", "Asia/Kolkata", Language.HINDI, True, None, False, False, False,
            at, None, True, None, Style.WARM, 7, {}, None, None, at,
        )  # fmt: skip

    # --- the clock

    def at(self, seconds: float, step, *args) -> None:
        heapq.heappush(self.todo, (int(seconds), next(self.order), step, args))

    def later(self, seconds: float, step, *args) -> None:
        self.at(self.clock[0] + max(1, seconds), step, *args)

    async def run(self) -> None:
        """All that happens in the same second happens at once."""
        while self.todo:
            self.clock[0] = now = self.todo[0][0]
            steps = []
            while self.todo and self.todo[0][0] == now:
                _, _, step, args = heapq.heappop(self.todo)
                steps.append(step(*args))
            if len(steps) == 1:
                await steps[0]
            else:
                await asyncio.gather(*steps)

    def some_time(self) -> float:
        guess = self.guess
        when = guess.gauss(EVENING, AROUND) if guess.random() < 0.7 else guess.uniform(7, 23) * HOUR
        return min(23.2 * HOUR, max(6 * HOUR, when))

    # --- a call

    async def presses(
        self, family: Family, place: int, plan: tuple[float, float] | None = None
    ) -> None:
        """As the API does it: may they be called, does money allow it, then the ring. `plan`: how long
        it will take, if it isn't an ordinary one."""
        got, person = self.got, family.people[place]
        call = UUID(int=next(self.ids), version=4)
        got["pressed"] += 1
        try:
            reason = why_not_call(person, self.db.money_now()) or await phone_money.why_not(
                family.user, person, Way.AGENT
            )
            if reason:
                return self._refused(family, reason)
            if self.guess.random() < 0.3:
                await asyncio.sleep(0)
            reason = await phone_money.hold(family.user, person, call, Way.AGENT)
            if reason:
                return self._refused(family, reason)
        except store.StoreError:
            got["not rung: our database was down"] += 1
            return None
        # Last of all, and read again: somebody may have said "stop" a moment ago.
        person = family.people[place]
        if why_not_call(person, self.db.money_now()) or self.provider.is_down():
            got["not rung: stopped, or the provider was down"] += 1
            return await phone_money.release(call)
        await self._rings(family, place, call, plan)

    def _refused(self, family: Family, reason: str) -> None:
        self.got[f"refused: {reason}" + (", misuse" if family.rogue else "")] += 1

    async def _rings(self, family: Family, place: int, call: UUID, plan) -> None:
        guess, person = self.guess, family.people[place]
        self.provider.rang[person.id].append(self.clock[0])
        self.got["rang"] += 1
        if family.rogue:
            self.of_rogues[family.rogue] += 1
        if plan is None and guess.random() < 0.22:
            self.got["nobody picked up"] += 1
            if guess.random() < 0.98:  # else that news is lost
                self.later(30, phone_money.release, call)
            return
        if guess.random() < 0.01:  # we gave up on it, but they had just picked up
            self.later(25, phone_money.release, call)
        agent = plan[0] if plan else min(rules.AGENT_MOST, guess.expovariate(1 / 45) + 12)
        talk = plan[1] if plan else 0
        if not plan and guess.random() < 0.85:
            talk = guess.expovariate(1 / (13 * MINUTE)) + 3
            allowed = await self._may_talk(family, call, agent)
            if allowed is not None and talk > allowed:
                self.got["cut off, because the minutes were used up"] += 1
                # Now and then nobody ends it, and it goes on for a while. That is ours to pay.
                talk = allowed + (guess.uniform(1, 600) if guess.random() < 0.02 else 0)
            talk = min(talk, rules.TALK_MOST)
        agent, talk = (round(part, 1) for part in (agent, talk))  # Sarvam sends fractions
        self.talking.add(call)
        self.most_at_once = max(self.most_at_once, len(self.talking))
        self.later(agent + talk, self._hangs_up, family, place, call, agent, talk)

    async def _may_talk(self, family: Family, call: UUID, agent: float) -> int | None:
        try:
            return await phone_money.may_talk(family.user, call, agent_seconds=agent)
        except store.StoreError:
            return 0

    async def _hangs_up(self, family, place: int, call: UUID, agent: float, talk: float) -> None:
        guess = self.guess
        self.talking.discard(call)
        self.provider.finished(call, agent, talk)
        self.got["talked"] += talk > 0
        if not family.rogue and guess.random() < 0.02:
            person = family.people[place]
            family.people[place] = replace(person, stopped_at=self.db.money_now().isoformat())
            self.stopped[person.id] = self.clock[0]
        if guess.random() < 0.005:
            return  # nobody ever tells us
        late = guess.uniform(1, 20)
        if guess.random() < 0.05:
            late = guess.uniform(0, 3 * HOUR)
        if self.provider.is_down():
            late += PROVIDER_DOWN[1] - self.clock[0]
        # One report, or two halves of which either may come first. Any of them may come again.
        reports = [(agent, talk)] if guess.random() < 0.9 else [(agent, 0), (0, talk)]
        guess.shuffle(reports)
        for report in reports + [each for each in reports if guess.random() < 0.06]:
            self.later(late, self._report, call, *report)
            late += guess.uniform(0, 90)

    async def _report(self, call: UUID, agent: float, talk: float) -> None:
        self.got["reports"] += 1
        if not await phone_money.settle(call, agent_seconds=agent, talk_seconds=talk):
            self.got["reports that came again, because our database was down"] += 1
            self.later(5 * MINUTE, self._report, call, agent, talk)

    # --- money that comes in

    async def buys(self, family: Family, plan: rules.Plan) -> None:
        guess = self.guess
        ours = str(UUID(int=next(self.ids), version=4))
        pay = f"pay_{ours}"
        row = {
            "id": ours, "user_id": family.user.id, "plan": plan.key, "seconds": plan.seconds,
            "days": plan.days, "paise": plan.paise, "link_id": f"plink_{ours}",
        }  # fmt: skip
        self.db.payments[ours] = self.db._add(PAYMENTS, row, "", {})
        link = {"id": row["link_id"], "reference_id": ours}
        paid = {"id": pay, "amount": plan.paise, "currency": "INR", "status": "captured"}
        if wrong := guess.random() < 0.005:
            paid["amount"] = 100
        news = {
            "event": "payment_link.paid",
            "payload": {"payment_link": {"entity": link}, "payment": {"entity": paid}},
        }
        if not wrong:
            self.sold[ours] = plan.paise, plan.seconds
        back = guess.random() < 0.01 and not wrong
        for _ in range(1 + (guess.random() < 0.1)):
            self.later(guess.uniform(2, 60), self._razorpay_says, news)
        if back:
            refund = {"id": f"rfnd_{ours}", "payment_id": pay, "amount": plan.paise}
            self.sent_back[ours] += plan.paise
            self.later(
                # Sometimes before the news of the payment itself.
                guess.choice((3, HOUR)),
                self._razorpay_says,
                {"event": "refund.processed", "payload": {"refund": {"entity": refund}}},
            )

    async def _razorpay_says(self, news: dict) -> None:
        """Through the route that Razorpay calls. After a failure it comes again."""
        body = json.dumps(news).encode()
        signature = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

        async def receive() -> dict:
            return {"type": "http.request", "body": body, "more_body": False}

        tasks = BackgroundTasks()
        try:
            await api.razorpay_says(
                Request({"type": "http", "headers": []}, receive), tasks, signature
            )
            await tasks()
        except store.StoreError:
            self.later(5 * MINUTE, self._razorpay_says, news)
        except HTTPException as error:
            raise AssertionError(f"a signed message was refused: {error.detail}") from None

    # --- everyone's day

    def plan_it(self) -> None:
        guess = self.guess
        for family in self.families:
            if guess.random() < 0.6:
                likes = guess.choices(rules.PLANS, (3, 5, 2))[0]
                self.at(guess.uniform(0, 17 * HOUR), self.buys, family, likes)
            for _ in range(sum(guess.random() < CALLS_EACH / 4 for _ in range(4))):
                when, place = self.some_time(), guess.randrange(len(family.people))
                self.at(when, self.presses, family, place)
                if guess.random() < 0.01:  # two presses, or two phones, in the same second
                    self.at(when, self.presses, family, guess.randrange(len(family.people)))
        self._misuse()

    def _misuse(self) -> None:
        """Twenty of each. Every one has the largest plan, so minutes don't stop them."""
        many, patterns = len(self.families), {}
        for kind in ("many people", "short calls", "at once", "all on the first day"):
            for _ in range(20):
                family = self._family(many := many + 1, people=120, rogue=kind)
                patterns.setdefault(kind, []).append(family)
                self.at(HOUR, self.buys, family, rules.PLANS[-1])
        for n in range(120):
            for family in patterns["many people"]:
                self.at(10 * HOUR + n * 60, self.presses, family, n, (20, 0))
            for family in patterns["short calls"]:
                self.at(11 * HOUR + n * 25, self.presses, family, 0, (4, 0))
            for family in patterns["at once"]:
                self.at(12 * HOUR, self.presses, family, n, (30, 600))
            for family in patterns["all on the first day"]:
                self.at(8 * HOUR + n * 6 * MINUTE, self.presses, family, 0, (30, 300))

    async def the_bill(self) -> tuple[int, int, int]:
        """What our account says against the provider's, before and after we ask it for the calls that it
        never reported. Our account knows which: nothing was settled for them. Most are ones that nobody
        took, but we may have given up on one that somebody did take."""
        db, bill = self.db, self.provider.bill

        def difference() -> int:
            ours = sum(row["agent_paise"] + row["talk_paise"] for row in db.rows(CALLS))
            return sum(paise for _, _, paise in bill.values()) - ours

        before = difference()
        untold = [UUID(row["id"]) for row in db.rows(CALLS) if not row["settled_at"]]
        missing = [one for one in untold if one in bill]
        assert before == sum(bill[one][2] for one in missing), (
            "a difference that our account doesn't know of"
        )
        self.clock[0] += 24 * HOUR
        for one in untold:
            agent, talk, _ = bill.get(one, (0, 0, 0))
            await phone_money.settle(one, agent_seconds=agent, talk_seconds=talk)
        return before, len(missing), difference()

    # --- what has to be true

    def check(self) -> None:
        db, bill = self.db, self.provider.bill
        used, over = Counter(), 0
        rows = {UUID(row["id"]): row for row in db.rows(CALLS)}
        assert set(bill) <= set(rows), "a call that our account doesn't know"
        for call, row in rows.items():
            agent, talk, paise = bill.get(call, (0, 0, 0))
            assert row["agent_paise"] + row["talk_paise"] == paise, "another price"
            took = -int(-agent // 60) * 60 + -int(-talk // 30) * 30
            assert row["used"] + row["over"] == took, "counted twice, or not at all"
            used[row["user_id"]] += row["used"]
            over += row["over"]
        self.got["seconds that went over, ours to pay"] = over
        has = defaultdict(int)
        for row in db.rows(MINUTES):
            assert 0 <= row["used"] + row["taken"] <= row["seconds"], "more than they had"
            has[row["user_id"]] += row["used"]
        assert all(has[who] == seconds for who, seconds in used.items()), "minutes got lost"
        # Money.
        added = {row["payment"]: row for row in db.rows(MINUTES) if row["payment"]}
        assert added.keys() == self.sold.keys(), "a payment that wasn't added, or a wrong one was"
        for ours, (_, seconds) in self.sold.items():
            assert added[ours]["seconds"] == seconds
            back = added[ours]["taken"]
            assert back == (seconds - added[ours]["used"] if self.sent_back[ours] else 0)
        # Nobody after a stop, and nobody without an answer from our database.
        for person, when in self.stopped.items():
            assert max(self.provider.rang[person]) <= when, "rung after a stop"
        for times in self.provider.rang.values():
            for down in (DATABASE_DOWN, PROVIDER_DOWN):
                assert not any(down[0] <= at < down[1] for at in times), "rung while it was down"


def check_misuse(day: Day) -> None:
    """How often each pattern got a phone to ring, for twenty accounts that tried 120 times each."""
    most = {
        # 120 people in two hours, so at most twice as many as in one. The third hour has just begun.
        "many people": 3 * rules.PEOPLE_AN_HOUR,
        "short calls": 2 * rules.SHORT_AN_HOUR,
        "at once": 1,
        "all on the first day": rules.FIRST_DAY // (60 + 300) + 1,
    }
    for kind, each in most.items():
        assert 0 < day.of_rogues[kind] <= each * 20, (kind, day.of_rogues[kind])


def play(families: int, seed: int = 1, *, ceiling: int | None = None) -> Day:
    """`ceiling`: the day's paise for all together, in place of the usual one. None: as high as it takes,
    because so many families would reach it by noon."""
    patch = pytest.MonkeyPatch()
    conftest.nothing_real.__wrapped__(patch)
    patch.setenv("PHONE_MONEY", "1")
    patch.setenv("RAZORPAY_WEBHOOK_SECRET", SECRET)
    patch.setattr(rules, "EVERYONE_A_DAY", ceiling or 10**12)
    day = Day(families, seed, ceiling)
    patch.setattr(store, "_send", day.db.ask)

    async def all_of_it() -> tuple[int, int, int]:
        day.plan_it()
        await day.run()
        return await day.the_bill()

    try:
        before, missing, after = asyncio.run(all_of_it())
        day.got |= {
            "calls at once, at most": day.most_at_once,
            "calls that were billed but never reported": missing,
            "bill, in paise": sum(paise for _, _, paise in day.provider.bill.values()),
            "difference before asking for those, in paise": before,
        }
        day.check()
        assert after == 0, "the two bills differ"
        day.got["difference to the provider's bill, in paise"] = after
        day.got["asked to stop"] = len(day.stopped)
        told = [row["kind"] for row in day.db.rows("faults")]
        day.got["the owner was told that the day was full"] = told.count(Fault.PHONE_DAY_FULL)
    finally:
        patch.undo()
    return day


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__)
    asked.add_argument("--families", type=int, default=100_000)
    asked.add_argument("--seed", type=int, default=1)
    given = asked.parse_args()
    logging.disable(logging.CRITICAL)
    began = time.monotonic()
    day = play(given.families, given.seed)
    check_misuse(day)
    for name in sorted(day.got):
        print(f"{name:58} {day.got[name]:>12,}")
    for kind, times in day.of_rogues.items():
        print(f"{'misuse, 20 accounts, 120 tries each: ' + kind:58} {times:>12,}")
    print(f"\nEverything holds. It took {time.monotonic() - began:.0f} seconds.")


if __name__ == "__main__":
    main()
