"""What calls to phones cost: the plans, the account of minutes, the rules against misuse, and the days
that `scripts/busy_phones.py` plays. The same functions on a real Postgres: test_phone_money_sql.py."""

import asyncio
import importlib.util
import inspect
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from elefonto import phone_money, sign_in, store
from elefonto.core import phone_money as rules
from elefonto.core.phone_money import Facts, No
from elefonto.core.prices import Service, Unit, prices
from elefonto.core.ways import Way
from elefonto.faults import Fault

FREE = rules.FREE_MINUTES * 60


def run(asked):
    return asyncio.run(asked)


class House:
    """One account that may ring phones, with people."""

    def __init__(self, world, **values) -> None:
        self.world, self.db = world, world.db
        self.client = world.account("Meera", phone_access=True, **values)
        self.row = world.user(self.client)
        self.user = run(store.find_user_by_id(self.row["id"]))
        self.people = [self.add(f"P{n}") for n in range(3)]
        self.db.log.clear()

    def add(self, name: str):
        row = self.world.person(self.client, name)
        return run(store.find_person(self.row["id"], row["id"]))

    def hold(self, person=None, call=None, way=Way.AGENT):
        call = call or uuid4()
        return call, run(phone_money.hold(self.user, person or self.people[0], call, way))

    def call(self, agent: float = 0, talk: float = 0, person=None):
        """A whole one, that has to be allowed."""
        call, reason = self.hold(person)
        assert reason is None
        self.settle(call, agent, talk)
        return call

    def settle(self, call, agent: float = 0, talk: float = 0) -> bool:
        return run(phone_money.settle(call, agent_seconds=agent, talk_seconds=talk))

    def why_not(self, person=None, way=Way.AGENT):
        return run(phone_money.why_not(self.user, person or self.people[0], way))

    def left(self) -> int:
        return self.db.phone_seconds_left(self.row["id"])

    def cost(self, call) -> dict:
        return self.db._phone_call(str(call))

    def give(self, minutes: int, days: int = 30, ago: timedelta = timedelta(days=2)) -> dict:
        """As if they had paid some days ago."""
        payment = {
            "user_id": self.row["id"],
            "plan": "small",
            "seconds": minutes * 60,
            "paise": 100,
        }
        paid = self.db._add("phone_payments", payment | {"days": days, "paid_at": "x"}, "", {})
        ends = datetime.now(UTC) + timedelta(days=days)
        self.db._new_minutes(self.row["id"], paid["id"], None, minutes * 60, ends)
        row = self.db.rows("phone_minutes")[-1]
        row["starts_at"] = (datetime.now(UTC) - ago).isoformat()
        return row

    def earlier(self, by: timedelta) -> None:
        """Every call was so much longer ago, and so was the day on which the minutes came."""
        for row in self.db.rows("phone_minutes"):
            row["starts_at"] = (datetime.fromisoformat(row["starts_at"]) - by).isoformat()
        for row in self.db.rows("phone_costs"):
            for column in ("started_at", "held_until"):
                row[column] = (datetime.fromisoformat(row[column]) - by).isoformat()


@pytest.fixture
def house(world, monkeypatch):
    monkeypatch.setenv("PHONE_MONEY", "1")
    return House(world)


# --- off


def test_without_the_setting_nothing_is_read_or_written(world):
    house = House(world)
    call, reason = house.hold()
    assert reason is None and house.why_not() is None
    house.settle(call, 100, 100)
    run(phone_money.release(call))
    assert run(phone_money.may_talk(house.user, call)) is None
    assert run(phone_money.minutes_left(house.user)) is None
    assert house.db.log == []


def test_the_four_functions_look_as_the_other_parts_call_them():
    looks = {
        name: str(inspect.signature(getattr(phone_money, name))) for name in ("why_not", "hold")
    }
    assert looks == {
        "why_not": "(user: elefonto.store.User, person: elefonto.core.rules.Person, "
        "way: elefonto.core.ways.Way) -> str | None",
        "hold": "(user: elefonto.store.User, person: elefonto.core.rules.Person, "
        "call_id: uuid.UUID, way: elefonto.core.ways.Way) -> str | None",
    }
    assert list(inspect.signature(phone_money.release).parameters) == ["call_id"]
    parts = inspect.signature(phone_money.settle).parameters
    assert list(parts) == ["call_id", "agent_seconds", "talk_seconds"]


@pytest.mark.parametrize("way", [Way.APP, Way.LINK])
def test_the_app_and_a_link_cost_no_minutes(house, way):
    assert house.why_not(way=way) is None and house.hold(way=way)[1] is None
    assert house.db.log == []


# --- how a call is counted


@pytest.mark.parametrize(
    ("agent", "talk", "seconds", "paise"),
    [
        (0, 0, 0, 0),
        (0.2, 0, 60, 350 + 20),
        (60, 0, 60, 350 + 2 * 20),
        (60.1, 0, 120, 2 * 350 + 3 * 20),
        (0, 30, 30, 35 + 20),
        (0, 30.5, 60, 2 * (35 + 20)),
        (45, 600, 60 + 600, 350 + 2 * 20 + 20 * (35 + 20)),
    ],
)
def test_a_call_counts_as_it_is_billed(house, agent, talk, seconds, paise):
    house.give(60)
    before = house.left() + FREE  # the free ones come with the first call
    row = house.cost(house.call(agent, talk))
    assert row["used"] == seconds and row["over"] == 0
    assert row["agent_paise"] + row["talk_paise"] == paise
    assert house.left() == before - seconds


def test_what_a_minute_costs_us_comes_from_the_price_list(monkeypatch):
    known = prices()
    assert rules.with_agent(60).paise == 100 * (
        known[Service.PHONE_AGENT, Unit.MINUTES] + 2 * known[Service.TELEPHONY, Unit.PULSES]
    )
    assert all(isinstance(part.paise, int) for part in (rules.with_agent(7), rules.the_two(7)))
    odd = dict(known) | {
        (Service.TELEPHONY, Unit.PULSES): known[Service.TELEPHONY, Unit.PULSES] / 7
    }
    monkeypatch.setattr(rules, "prices", lambda: odd)
    with pytest.raises(ValueError):  # never rounded in silence
        rules.the_two(30)


@pytest.mark.parametrize("plan", rules.PLANS, ids=lambda plan: plan.key)
def test_no_plan_is_sold_below_what_it_costs_at_full_use(plan):
    """Every minute with the AI, GST on what we buy, and none of it back. The sum is in the doc."""
    assert rules.kept_of(plan.paise) >= rules.costs_at_most(plan.minutes)
    assert plan.seconds % rules.AGENT_STEP == 0
    assert plan.minutes * 60 >= rules.LEAST


def test_the_doc_has_the_prices_and_the_sum_of_today():
    text = (Path(__file__).parents[2] / "docs/phone-money.md").read_text()

    def rupees(paise: int) -> str:
        return f"₹{paise // 100:,}" + (f".{paise % 100:02}" if paise % 100 else "")

    for plan in rules.PLANS:
        kept, costs = rules.kept_of(plan.paise), rules.costs_at_most(plan.minutes)
        row = f"| {plan.minutes} | {plan.days} | {rupees(plan.paise)} | {rupees(kept)} | {rupees(costs)} |"
        assert row in text, row
    assert f"**{rules.FREE_MINUTES} free minutes**" in text


# --- once, in whatever order


def test_a_call_sets_aside_what_it_may_cost_and_uses_only_what_it_took(house):
    house.give(90)
    call, reason = house.hold()
    assert reason is None
    assert house.left() == 90 * 60 + FREE - rules.MOST
    house.settle(call, 30, 31)
    assert house.left() == 90 * 60 + FREE - 120


def test_a_release_gives_all_of_it_back(house):
    call, _ = house.hold()
    assert house.left() == 0
    run(phone_money.release(call))
    assert house.left() == FREE


def test_holding_twice_is_holding_once_and_a_call_that_is_over_never_rings_again(house):
    house.give(90)
    call, _ = house.hold()
    left = house.left()
    assert house.hold(call=call)[1] is None and house.left() == left
    run(phone_money.release(call))
    assert house.hold(call=call)[1] == No.TOO_MANY


def test_every_order_of_the_same_news_ends_the_same(world, monkeypatch):
    monkeypatch.setenv("PHONE_MONEY", "1")
    guess = random.Random(5)
    whole = [
        ("both", 70, 95),
        ("agent", 70, 0),
        ("talk", 0, 95),
        ("release", 0, 0),
        ("early", 20, 0),
    ]
    found = set()
    for _ in range(40):
        house = House(world)
        call, _ = house.hold()
        news = [*whole, *guess.choices(whole, k=4)]
        guess.shuffle(news)
        for kind, agent, talk in news:
            if kind == "release":
                run(phone_money.release(call))
            else:
                house.settle(call, agent, talk)
        row = house.cost(call)
        found.add((house.left(), row["used"], row["agent_paise"] + row["talk_paise"]))
    assert found == {(FREE - 240, 240, 2 * 350 + 3 * 20 + 4 * 55)}


def test_what_nobody_ever_settles_frees_itself_and_late_news_still_counts(house):
    call, _ = house.hold()
    assert house.why_not() == No.TOO_MANY  # it may still go on
    house.earlier(timedelta(seconds=FREE + rules.SPARE + 1))
    assert house.left() == FREE and house.why_not() is None
    other, reason = house.hold()
    assert reason is None
    house.settle(call, 60, 0)
    house.settle(other, 0, 30)
    assert house.left() == FREE - 90


def test_nobody_uses_more_than_they_have_and_the_rest_is_ours(house):
    row = house.cost(call := house.call(300, 900))
    assert (row["used"], row["over"]) == (FREE, 600)
    assert row["agent_paise"] + row["talk_paise"] == 5 * 390 + 30 * 55  # and it stays in our sum
    house.give(90, ago=timedelta(0))
    house.settle(call, 300, 930)
    assert house.left() == 90 * 60  # never from what they bought afterwards


def test_what_ends_first_is_used_first(house):
    late, soon = house.give(30, days=90), house.give(30, days=1)
    soon["ends_at"] = (datetime.now(UTC) + timedelta(minutes=1)).isoformat()
    house.call(60)
    assert (soon["used"], late["used"]) == (60, 0)


def test_minutes_that_ended_are_gone(house):
    row = house.give(30)
    row["ends_at"] = datetime.now(UTC).isoformat()
    house.hold()
    assert house.left() == 0 and house.db.rows("phone_costs")[-1]["held"] == FREE


def test_free_minutes_come_once_a_month_and_end_with_it(house):
    for _ in range(3):
        house.why_not()
    [row] = house.db.rows("phone_minutes")
    assert row["seconds"] == FREE and row["month"].endswith("-01")
    ends = datetime.fromisoformat(row["ends_at"]).astimezone(ZoneInfo("Asia/Kolkata"))
    assert (ends.day, ends.hour) == (1, 0)


def test_with_too_little_left_nothing_rings(house):
    house.call(rules.with_agent(FREE - rules.LEAST + 1).seconds)
    assert house.left() < rules.LEAST
    assert house.why_not() == No.NO_MINUTES and house.hold()[1] == No.NO_MINUTES


@pytest.mark.parametrize("length", [float("nan"), float("inf"), -1, None, "60", True, 10**9])
def test_a_length_that_is_none_counts_for_nothing_and_the_owner_hears_of_it(house, length):
    call, _ = house.hold()
    house.settle(call, length, 30)
    assert house.cost(call)["used"] == 30
    assert [row["kind"] for row in house.db.rows("faults")] == ["costs"]


# --- how long they may talk


def test_the_two_may_talk_with_what_the_ai_left(house):
    call, _ = house.hold()
    assert run(phone_money.may_talk(house.user, call, agent_seconds=61)) == FREE - 120
    house.settle(call, 61)
    assert run(phone_money.may_talk(house.user, call)) is None  # it is over
    assert rules.may_talk(rules.MOST, 0) == rules.TALK_MOST
    assert rules.may_talk(rules.LEAST, 9999) == 0


# --- the owner


def test_the_owner_is_never_held_up_but_counted(world, monkeypatch):
    monkeypatch.setenv("PHONE_MONEY", "1")
    monkeypatch.setattr(rules, "EVERYONE_A_DAY", 0)
    house = House(world, is_owner=True)
    calls = [house.hold(house.people[n % 3]) for n in range(20)]
    assert all(reason is None for _, reason in calls) and house.why_not() is None
    for call, _ in calls:
        house.settle(call, 60, 30)
        assert run(phone_money.may_talk(house.user, call)) is None
    rows = house.db.rows("phone_costs")
    assert sum(row["used"] + row["over"] for row in rows) == 20 * 90
    lines = house.client.get("/api/phone-money").json()["lines"]
    assert sum(line["minutes"] for line in lines if line["kind"] == "used") == 30


# --- when the database fails


@pytest.fixture
def broken(house, monkeypatch):
    def breaks(*names: str, after: bool = False, error=store.StoreError):
        send = house.db.send

        async def fails(method, table, **request):
            if table in names:
                if after:
                    await send(method, table, **request)
                raise error("down")
            return await send(method, table, **request)

        monkeypatch.setattr(store, "_send", fails)

    return breaks


FACTS, HOLD, SETTLE = (
    f"rpc/{name}" for name in ("phone_money_facts", "hold_phone_money", "settle_phone_money")
)


@pytest.mark.parametrize("error", [store.StoreError, store.Missing])
@pytest.mark.parametrize("name", [FACTS, HOLD])
def test_a_call_never_starts_for_free_because_something_failed(house, broken, name, error):
    broken(name, error=error)
    if name == FACTS:
        with pytest.raises(store.StoreError):
            house.why_not()
    with pytest.raises(store.StoreError):
        house.hold()


def test_a_hold_whose_answer_was_lost_is_given_back(house, broken):
    broken(HOLD, after=True)
    with pytest.raises(store.StoreError):
        house.hold()
    assert len(house.db.rows("phone_costs")) == 1 and house.left() == FREE


def test_the_end_of_a_call_never_raises(house, broken):
    call, _ = house.hold()
    broken(SETTLE, "phone_costs", "faults")
    run(phone_money.release(call))
    assert house.settle(call, 60) is False  # so that whoever told us can be asked to tell it again


def test_a_failed_settle_is_tried_twice_and_counted_as_a_fault(house, broken):
    call, _ = house.hold()
    broken(SETTLE)
    house.db.log.clear()
    assert house.settle(call, 60) is False
    assert [row["kind"] for row in house.db.rows("faults")] == ["costs"]


# --- misuse


def test_one_call_at_a_time(house):
    house.give(200)
    call, _ = house.hold()
    assert house.why_not(house.people[1]) == No.TOO_MANY
    assert house.hold(house.people[1])[1] == No.TOO_MANY
    house.settle(call, 20)
    assert house.why_not(house.people[1]) is None


def test_many_different_people_in_an_hour(house):
    house.give(200)
    everyone = [house.add(f"Q{n}") for n in range(rules.PEOPLE_AN_HOUR + 1)]
    for person in everyone[:-1]:
        house.call(20, person=person)
    assert house.why_not(everyone[-1]) == house.hold(everyone[-1])[1] == No.TOO_MANY
    # Deleting somebody makes no room for the next one.
    house.db._remove("people", [r for r in house.db.rows("people") if r["id"] == everyone[0].id])
    assert house.why_not(everyone[-1]) == No.TOO_MANY
    house.earlier(timedelta(hours=1))
    assert house.why_not(everyone[-1]) is None


def test_ringing_the_same_person_again_is_no_new_person(house):
    house.give(200)
    everyone = [house.add(f"Q{n}") for n in range(rules.PEOPLE_AN_HOUR)]
    for person in everyone:
        house.call(20, person=person)
    assert house.why_not(everyone[0]) is None


def test_a_burst_of_very_short_calls(house):
    house.give(200)
    for _ in range(rules.SHORT_AN_HOUR):
        assert house.why_not() is None
        house.call(rules.SHORT)
    assert house.why_not() == house.hold()[1] == No.TOO_MANY
    house.earlier(timedelta(hours=1))
    assert house.why_not() is None


def test_calls_that_nobody_took_are_not_short_ones(house):
    for _ in range(rules.SHORT_AN_HOUR + 1):
        call, reason = house.hold()
        assert reason is None
        run(phone_money.release(call))


def test_a_new_account_cant_use_up_a_large_plan_on_its_first_day(house):
    house.give(300, ago=timedelta(minutes=30))
    house.call(0, rules.FIRST_DAY // 2)
    assert house.why_not() is None
    house.call(0, rules.FIRST_DAY // 2)
    assert house.why_not() == house.hold()[1] == No.TOO_MANY
    for row in house.db.rows("phone_minutes"):
        row["starts_at"] = (datetime.now(UTC) - timedelta(days=1, minutes=1)).isoformat()
    assert house.why_not() is None


def test_all_accounts_together_have_a_day_and_the_owner_is_told_once(world, monkeypatch):
    monkeypatch.setenv("PHONE_MONEY", "1")
    monkeypatch.setattr(rules, "EVERYONE_A_DAY", 2 * rules.OPEN_CALL)
    one, other, third = House(world), House(world), House(world)
    call, _ = one.hold()
    assert third.why_not() is None
    other.hold()
    assert third.why_not() == third.hold()[1] == No.TOO_MANY
    assert [row["kind"] for row in world.db.rows("faults")] == [Fault.PHONE_DAY_FULL]
    one.settle(call, 10)  # it took far less than it might have
    assert third.why_not() is None


def test_every_rule_against_misuse_gives_the_same_answer():
    fine = Facts(left=3600, open=0, people=0, short=0, first_day=0, everyone=0)
    assert rules.why_not(fine) is None
    for name in ("open", "people", "short", "first_day", "everyone"):
        for left in (0, 3600):  # nor does it change with the minutes
            facts = Facts(**(fine.__dict__ | {name: 10**9, "left": left}))
            assert rules.why_not(facts) == No.TOO_MANY


# --- what is kept


def test_a_deleted_account_leaves_no_name_and_its_payments_stay(house, monkeypatch):
    async def gone(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", gone)
    house.give(30)
    call = house.call(20)
    assert house.client.delete("/api/me").status_code == 204
    [paid] = house.db.rows("phone_payments")
    assert paid["user_id"] is None and house.db.rows("phone_minutes") == []
    row = house.cost(call)
    assert row["user_id"] is None and row["person_id"] is None
    house.settle(call, 20, 60)  # late news still belongs to our sum
    assert house.cost(call)["talk_paise"] == 110 and house.cost(call)["over"] == 60


def test_the_clean_up_only_asks_while_it_is_on(world, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "secret")
    clean = lambda: world.browser().get("/api/clean-up", headers={"Authorization": "Bearer secret"})
    asked = lambda: ("POST", "rpc/forget_old_phone_money") in world.db.log
    assert clean().status_code == 200 and not asked()
    monkeypatch.setenv("PHONE_MONEY", "1")
    house = House(world)
    house.call(20)
    house.earlier(timedelta(days=41))
    clean()
    assert asked() and len(world.db.rows("phone_costs")) == 1
    house.db.rows("phone_costs")[0]["user_id"] = None  # the account was deleted
    clean()
    assert world.db.rows("phone_costs") == []


# --- whole days


@pytest.fixture(scope="module")
def busy():
    path = Path(__file__).parents[2] / "scripts/busy_phones.py"
    spec = importlib.util.spec_from_file_location("busy_phones", path)
    made = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = made  # its dataclasses look there
    spec.loader.exec_module(made)
    return made


def test_a_small_busy_day_adds_up_to_the_paisa(busy):
    """It checks itself: the bill, the minutes, the payments, the stops. Here only that all of it
    took place."""
    day = busy.play(1200, seed=4)
    busy.check_misuse(day)
    assert day.got["difference to the provider's bill, in paise"] == 0
    assert day.got["difference before asking for those, in paise"] > 0
    assert day.got["bill, in paise"] > 1_000_000 and day.stopped and day.sent_back


def test_on_a_day_that_gets_full_the_calls_stop_and_the_owner_is_told_once(busy):
    ceiling = 2_000_00
    day = busy.play(1200, seed=5, ceiling=ceiling)
    assert day.got["the owner was told that the day was full"] == 1
    # Calls that go on aren't cut off, so it is passed by what they still take.
    talk = rules.the_two(rules.TALK_MOST).paise
    assert day.got["bill, in paise"] <= ceiling + day.most_at_once * talk
    assert day.got["refused: too_many_calls"] > 100
