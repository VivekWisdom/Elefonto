"""Calls that the AI makes by itself at a time the user set: on a made-up database, with the real queries.
Nobody is called, and no model is asked."""

import asyncio
import json
from datetime import UTC, date, datetime, time, timedelta
from time import monotonic
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from elefonto import faults, phone_line, phone_money, rings, store, switches, timed_words
from elefonto.api import timed_calls as api
from elefonto.config import ROOT
from elefonto.core import incoming, limits, noticed, timed_calls
from elefonto.core.flow import Event
from elefonto.core.kept_words import Chat, Line, Private
from elefonto.core.language import Language
from elefonto.core.noticed import Read
from elefonto.core.recap import Kind, Mood, MoodNote, Note, Recap
from elefonto.core.reminders import Repeat
from elefonto.core.ring_out import NoRing
from elefonto.core.rules import Refusal
from elefonto.core.timed_calls import NotChecked, NoTimer, Plan, Refused, Result
from elefonto.sarvam import noticed as noticing
from elefonto.sarvam import prism, ring_out, timed_message, translate
from elefonto.sarvam import recap as writer
from elefonto.sarvam import words as lines_of
from elefonto.stores import numbers
from elefonto.stores import timed_calls as kept

from .test_live import KEY
from .test_phone_line import HASHING, HOOK, NUMBER, SIGNING
from .test_ring_out import SETTINGS
from .test_rules import NOON, person
from .world import LOCK, NEVER, accept, invite

MIGRATION = next((ROOT / "supabase/migrations").glob("*_timed_calls.sql")).read_text("utf-8")
TIMER = {"Authorization": "Bearer tick"}
INDIA = ZoneInfo("Asia/Kolkata")
AGREED = {"agreed": True}


def ago(**time_) -> str:
    return (datetime.now(UTC) - timedelta(**time_)).isoformat()


@pytest.fixture
def home(world, monkeypatch):
    """Meera may have calls made at set times, and Kamla said yes to the message about them."""
    world.meera = world.account("Meera", is_owner=True)
    said_yes = ago(days=3)
    world.kamla = world.person(
        world.meera,
        "Kamla",
        phone_key=KEY,
        phone_ending="1234",
        consent_at=said_yes,
        phone_told_at=said_yes,
        timed_told_at=said_yes,
    )
    settings = {
        "LINE_USER_ID": str(world.user(world.meera)["id"]),
        "LINE_HOOK_SECRET": HOOK,
        "LINE_WEBHOOK_SECRET": SIGNING,
        "PHONE_KEY_SECRET": HASHING,
        "WORDS_KEY": LOCK,
        "TIMED_CALLS": "1",
        "TIMED_CALLS_AGENT_VERSION": "7",
        "TIMER_SECRET": "tick",
    }
    for name, value in (SETTINGS | settings).items():
        monkeypatch.setenv(name, value)
    world.placed, world.shown = [], []
    world.answer = "attempt-1"

    async def place(using, *args):
        world.placed.append((using, *args))
        if isinstance(world.answer, Exception):
            raise world.answer
        return world.answer

    async def show(_user, notice):
        world.shown.append(notice)
        return True

    monkeypatch.setattr(ring_out, "place", place)
    monkeypatch.setattr(rings, "_show", show)
    world.path = f"/api/people/{world.kamla['id']}/timed-calls"
    return world


def wanted(**more) -> dict:
    tomorrow = datetime.now(INDIA).date() + timedelta(days=1)
    usual = {"phone": NUMBER, "date": f"{tomorrow}", "time": "19:00", "timezone": "Asia/Kolkata"}
    return usual | more


def set_one(home, **more) -> dict:
    answer = home.meera.post(home.path, json=wanted(**more))
    assert answer.status_code == 201, answer.text
    return next(row for row in home.db.rows("timed_calls") if row["id"] == answer.json()["id"])


def due(row, *, late: float = 0, notice: bool = False) -> dict:
    """As if its moment had come `late` minutes ago, or only that of the notice."""
    moment = datetime.now(UTC) - timedelta(minutes=late)
    ahead = moment + timedelta(minutes=5)
    row |= (
        {"next_at": ahead.isoformat(), "tell_at": moment.isoformat()}
        if notice
        else {"next_at": moment.isoformat(), "tell_at": None}
    )
    if row["repeat"] is None:
        there = (ahead if notice else moment).astimezone(INDIA)
        row |= {"on_date": f"{there:%Y-%m-%d}", "at_time": f"{there:%H:%M}"}
    return row


def tick(home):
    answer = home.browser().post("/api/timed-calls/run", headers=TIMER)
    assert answer.status_code == 200, answer.text
    return answer.json()["rang"]


def told(home) -> list[str]:
    return [note["kind"] for _, note, _ in home.told]


# --- when


@pytest.mark.parametrize(
    ("repeat", "first", "after", "found"),
    [
        (None, "2027-01-04", "2027-01-03T10:00", "2027-01-04T19:00"),
        (None, "2027-01-04", "2027-01-04T19:00", None),
        (Repeat.DAILY, "2027-01-04", "2027-01-01T10:00", "2027-01-04T19:00"),
        (Repeat.DAILY, "2027-01-04", "2027-01-09T18:59", "2027-01-09T19:00"),
        (Repeat.DAILY, "2027-01-04", "2027-01-09T19:00", "2027-01-10T19:00"),
        (Repeat.WEEKLY, "2027-01-04", "2027-01-04T19:00", "2027-01-11T19:00"),
        (Repeat.WEEKLY, "2027-01-04", "2027-01-06T08:00", "2027-01-11T19:00"),
        (Repeat.WEEKLY, "2027-01-04", "2027-02-01T18:00", "2027-02-01T19:00"),
    ],
)
def test_the_next_time(repeat, first, after, found):
    plan = Plan(date.fromisoformat(first), time(19), "Asia/Kolkata", repeat)
    after = datetime.fromisoformat(after).replace(tzinfo=INDIA)
    moment = timed_calls.next_at(plan, after)
    assert (moment and f"{moment.astimezone(INDIA):%Y-%m-%dT%H:%M}") == found


def test_it_stays_at_seven_when_the_clocks_change():
    """In New York on 14 March 2027."""
    plan = Plan(date(2027, 3, 10), time(19), "America/New_York", Repeat.WEEKLY)
    zone = ZoneInfo("America/New_York")
    first = timed_calls.next_at(plan, datetime(2027, 3, 9, tzinfo=UTC))
    second = timed_calls.next_at(plan, first)
    assert [f"{at.astimezone(zone):%d %H:%M}" for at in (first, second)] == ["10 19:00", "17 19:00"]
    assert second - first == timedelta(days=7) - timedelta(hours=1)


# --- whom


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"is_practice": True}, NoTimer.REAL_PEOPLE_ONLY),
        ({"consent_at": None}, Refusal.NO_CONSENT),
        ({"stopped_at": NOON.isoformat()}, Refusal.STOPPED),
        ({"stop_heard_at": NOON.isoformat()}, Refusal.MAY_HAVE_STOPPED),
        ({"is_adult": False}, NoRing.ADULTS_ONLY),
        ({"phone_ending": None}, NoRing.NO_NUMBER),
        ({"is_sample": True}, Refusal.SAMPLE),
        ({}, None),
    ],
)
def test_the_rules_say_no(values, reason):
    yes = datetime.fromisoformat(person().consent_at)
    who = person(**{"phone_ending": "1234"} | values)
    assert timed_calls.why_not(who, NOON, told_at=yes) == reason


@pytest.mark.parametrize("language", list(Language))
def test_every_language(language):
    who = person(phone_ending="1234", language=language)
    yes = datetime.fromisoformat(who.consent_at)
    assert timed_calls.why_not(who, NOON, told_at=yes) is None
    assert language in ring_out.LANGUAGES


def test_a_yes_to_a_ring_by_a_press_isnt_enough(home):
    home.kamla["timed_told_at"] = None
    assert home.meera.get(home.path).json()["cannot"] == "not_told"
    assert home.meera.post(home.path, json=wanted()).json()["detail"] == "not_told"
    # Nor one from before a later yes to links alone.
    home.kamla |= {"timed_told_at": ago(days=4)}
    assert home.meera.post(home.path, json=wanted()).status_code == 409
    assert home.meera.post(f"{home.path}/yes", json=AGREED).status_code == 204
    row = home.kamla
    assert row["consent_at"] == row["phone_told_at"] == row["timed_told_at"] > ago(minutes=1)
    assert set_one(home)


def test_a_new_yes_to_a_press_renews_this_one_and_never_makes_it(home):
    path = f"/api/people/{home.kamla['id']}/phone-ring/yes"
    assert home.meera.post(path, json=AGREED).status_code == 204
    assert home.kamla["timed_told_at"] == home.kamla["consent_at"] > ago(minutes=1)
    for before in (None, ago(days=9)):
        home.kamla["timed_told_at"] = before
        assert home.meera.post(path, json=AGREED).status_code == 204
        assert home.kamla["timed_told_at"] == before


def test_someone_with_an_account_says_yes_to_it_apart(home):
    theirs = home.account("Kamla")
    home.kamla |= {"consent_at": None, "relation": "aunt", "timed_told_at": None}
    assert accept(theirs, invite(home.meera, home.kamla)).status_code == 200
    connected = home.kamla["consent_at"]
    assert home.meera.post(home.path, json=wanted()).json()["detail"] == "not_told"
    assert home.meera.post(f"{home.path}/yes", json=AGREED).status_code == 204
    assert home.kamla["consent_at"] == connected < home.kamla["timed_told_at"]
    assert set_one(home)


@pytest.mark.parametrize(
    "name", ["TIMED_CALLS", "TIMED_CALLS_AGENT_VERSION", "TIMER_SECRET", "WORDS_KEY", *SETTINGS]
)
def test_without_every_setting_there_is_nothing(home, monkeypatch, name):
    row = due(set_one(home))
    monkeypatch.delenv(name)
    assert home.meera.get("/api/me").json()["times_calls"] is False
    assert home.meera.post(home.path, json=wanted()).status_code == 404
    assert home.meera.get(home.path).json()["on"] is False
    answer = home.browser().post("/api/timed-calls/run", headers=TIMER)
    assert answer.status_code == (403 if name == "TIMER_SECRET" else 200)
    assert not home.placed and row


def test_the_owner_can_switch_it_off(home):
    due(set_one(home))
    row = {"key": "feature:timed_calls", "is_on": False}
    home.db._add("service_settings", row, "", {})
    switches.forget()
    assert home.meera.post(home.path, json=wanted()).status_code == 404
    assert tick(home) == 0 and not home.placed


def test_nobody_else_sees_or_changes_it(home):
    row = set_one(home)
    other = home.account("Tara", phone_access=True)
    for method, path in (("PUT", ""), ("DELETE", ""), ("POST", "/skip")):
        body = {"json": wanted()} if method == "PUT" else {}
        assert (
            other.request(method, f"/api/timed-calls/{row['id']}{path}", **body).status_code == 404
        )
    assert other.get("/api/timed-calls").json() == [] and other.get(home.path).status_code == 404
    assert row["ciphertext"]


# --- setting one


def test_the_number_and_the_words_are_locked(home, caplog):
    row = set_one(home, repeat="weekly")
    assert NUMBER[-10:] not in json.dumps(home.db.tables, default=str)
    assert NUMBER[-10:] not in caplog.text
    (seen,) = home.meera.get(home.path).json()["calls"]
    assert seen["phone_ending"] == NUMBER[-4:]
    assert NUMBER not in home.meera.get(home.path).text
    assert (seen["repeat"], seen["time"], seen["tell_before"]) == ("weekly", "19:00", 5)
    moment, notice = (datetime.fromisoformat(row[name]) for name in ("next_at", "tell_at"))
    assert moment - notice == timedelta(minutes=5)
    # It can't be opened in the place of another row.
    other = kept._timed(row | {"id": str(uuid4())})
    assert asyncio.run(kept.opened(other, home.user(home.meera)["id"])) is None


@pytest.mark.parametrize(
    ("more", "status"),
    [
        ({"phone": "+915550009999"}, 409),
        ({"phone": "hello"}, 422),
        ({"phone": None}, 422),
        ({"date": "2020-01-01"}, 422),
        ({"date": "2090-01-01"}, 422),
        ({"tell_before": 7}, 422),
        ({"timezone": "Mars/Base"}, 422),
        ({"says": "Did the parcel come?"}, 409),  # never approved
    ],
)
def test_what_cant_be_set(home, more, status):
    answer = home.meera.post(home.path, json=wanted(**more))
    assert answer.status_code == status, answer.text
    assert not home.db.rows("timed_calls")


def on(days: int) -> str:
    return f"{datetime.now(INDIA).date() + timedelta(days=days)}"


def test_ten_at_most(home):
    for day in range(1, timed_calls.MOST + 1):
        set_one(home, date=on(day))
    answer = home.meera.post(home.path, json=wanted(date=on(timed_calls.MOST + 1)))
    assert answer.status_code == 429


# --- a day has room for two of them


def also(home, name: str) -> tuple[str, str]:
    """Somebody else who said yes to these calls: the path to theirs, and their number."""
    number = f"+9155500{len(home.db.rows('people')):05}"
    yes, key = ago(days=3), incoming.phone_key(number, HASHING)
    told = dict.fromkeys(("consent_at", "phone_told_at", "timed_told_at"), yes)
    who = home.person(home.meera, name, phone_key=key, phone_ending=number[-4:], **told)
    return f"/api/people/{who['id']}/timed-calls", number


def rang(home, owner: int | None, **time_) -> None:
    """A phone rang so long ago, for this account or for another."""
    row = {"kind": "ring_out", "user_id": owner, "network": None, "created_at": ago(**time_)}
    home.db._add("usage", row, "", {})


def ask(home, whom=None, **more):
    path, number = whom or (home.path, NUMBER)
    return home.meera.post(path, json=wanted(phone=number, **more))


def full(answer, free) -> bool:
    assert answer.status_code == 409, answer.text
    return answer.json()["detail"] == {"why": "day_full", "free": free}


def test_a_third_call_on_one_day_is_refused_and_another_day_offered(home):
    papa, nani = also(home, "Papa"), also(home, "Nani")
    assert ask(home).status_code == 201
    assert ask(home, papa, time="12:00").status_code == 201
    assert full(ask(home, nani, time="21:00"), on(2))
    assert len(home.db.rows("timed_calls")) == 2
    assert ask(home, nani, time="21:00", date=on(2)).status_code == 201


def test_the_day_is_one_of_24_hours_as_in_the_limit_itself(home):
    papa, nani = also(home, "Papa"), also(home, "Nani")
    assert ask(home, time="20:00").status_code == 201
    assert ask(home, papa, time="21:00").status_code == 201
    assert full(ask(home, nani, time="09:00", date=on(2)), on(3))
    # A day later than the first of the two there is room again.
    assert ask(home, nani, time="20:00", date=on(2)).status_code == 201


@pytest.mark.parametrize("repeat", ["daily", "weekly"])
def test_what_repeats_counts_on_every_day_ahead(home, repeat):
    papa, nani = also(home, "Papa"), also(home, "Nani")
    assert ask(home, repeat=repeat).status_code == 201
    assert ask(home, papa, repeat=repeat).status_code == 201
    # In five weeks, on the same day of the week.
    answer = ask(home, nani, date=on(1 + 5 * 7))
    assert full(answer, None if repeat == "daily" else on(2 + 5 * 7))
    # And the other way round: one that would come upon two others some day.
    home.db.tables["timed_calls"].clear()
    assert ask(home, date=on(1 + 5 * 7)).status_code == 201
    assert ask(home, papa, date=on(1 + 5 * 7)).status_code == 201
    first = ask(home, nani, repeat=repeat)
    assert full(first, None if repeat == "daily" else on(2))


def test_the_same_phone_never_twice_on_one_day(home):
    assert ask(home, time="08:00").status_code == 201
    assert full(ask(home, time="21:00"), on(2))
    assert full(ask(home, time="08:00", repeat="daily"), on(2))


def test_a_change_counts_only_once_and_can_be_refused_too(home):
    papa, nani = also(home, "Papa"), also(home, "Nani")
    first = ask(home).json()["id"]
    assert ask(home, papa).status_code == 201
    third = ask(home, nani, date=on(5)).json()["id"]
    assert home.meera.put(f"/api/timed-calls/{first}", json=wanted(time="20:00")).status_code == 204
    moved = home.meera.put(f"/api/timed-calls/{third}", json=wanted(phone=nani[1]))
    assert full(moved, on(2))


def test_calls_that_rang_already_today_count(home):
    owner = home.user(home.meera)["id"]
    for hours in (1, 2):
        rang(home, owner, hours=hours)
    soon = datetime.now(INDIA) + timedelta(hours=1)
    when = {"date": f"{soon:%Y-%m-%d}", "time": f"{soon:%H:%M}"}
    answer = ask(home, **when)
    assert answer.status_code == 409 and answer.json()["detail"]["why"] == "day_full"
    assert ask(home, **when | {"date": f"{soon + timedelta(days=1):%Y-%m-%d}"}).status_code == 201


def test_the_last_ring_to_somebody_counts_once_and_not_for_the_account_again():
    """It is a use of the account as well, so it stands in two places."""
    evening = datetime(2027, 1, 1, 20, tzinfo=INDIA)
    morning, papa = evening + timedelta(hours=13), evening + timedelta(hours=1)
    taken = timed_calls.Taken([], [evening], last=evening)
    assert timed_calls.fits([morning], taken, person(), 2)
    assert not timed_calls.fits([evening + timedelta(hours=11)], taken, person(), 2)
    # With another person's it is the third.
    both = timed_calls.Taken([], [evening, papa], last=evening)
    assert not timed_calls.fits([morning], both, person(), 2)


def test_the_page_says_which_ring_was_the_last_to_them(home, monkeypatch):
    seen, fits = [], timed_calls.fits
    monkeypatch.setattr(
        timed_calls, "fits", lambda new, taken, *more: seen.append(taken) or fits(new, taken, *more)
    )
    owner, at = home.user(home.meera)["id"], ago(hours=20)
    rang(home, owner, hours=20)
    mammi = int(home.path.split("/")[3])
    ring = {
        "id": str(uuid4()),
        "person_id": mammi,
        "on_day": at[:10],
        "created_at": at,
        "state": "connected",
        "checked_at": at,
    }
    home.db._add("phone_rings", ring, "", {})
    assert ask(home, date=on(3)).status_code == 201
    assert len(seen[0].others) == 1 and not seen[0].theirs
    assert seen[0].last == datetime.fromisoformat(at)


def test_two_calls_each_day_at_the_same_times_all_go_out(home):
    """The timer never comes on the second, so a day can be some minutes short."""
    owner = home.user(home.meera)["id"]
    due(set_one(home, repeat="daily"))
    for time_ in ({"hours": 23, "minutes": 51}, {"hours": 23}):
        rang(home, owner, **time_)
    assert tick(home) == 1
    assert limits.looks_back(limits.Kind.RING_OUT) == timedelta(days=1) - timed_calls.LATE


def test_many_calls_are_looked_at_fast():
    plans = [Plan(date(2027, 1, 1), time(9 + n), "Asia/Kolkata", Repeat.DAILY) for n in range(10)]
    start, began = datetime(2027, 1, 1, tzinfo=UTC), monotonic()
    until = start + timedelta(days=367)
    found = [timed_calls.moments(one, timed_calls.next_at(one, start), until) for one in plans]
    taken = timed_calls.Taken(found[0], [at for each in found[1:] for at in each])
    assert timed_calls.free_day(plans[0], found[0][0], until, taken, person(), 2) is None
    assert all(len(each) > 360 for each in found) and monotonic() - began < 2


# --- when the limit stops one


@pytest.mark.parametrize("whose", ["mine", "everyone's"])
def test_if_the_limit_stopped_it_the_notice_says_so(home, whose):
    row = due(set_one(home))
    many = 2 if whose == "mine" else 10
    owner = home.user(home.meera)["id"] if whose == "mine" else None
    for _ in range(many):  # calls that the user made by hand meanwhile, or others did
        rang(home, owner, hours=1)
    assert tick(home) == 0 and not home.placed
    assert told(home) == ["day_full"] and row["result"] == "not_rung"
    assert home.shown[-1].body == rings.DAY_FULL[Language.ENGLISH] != rings.NOT_REACHED["en"]


def test_with_the_limit_reached_the_hours_they_chose_stay_secret(home):
    """The limit is named only when it is the limit. Silent hours alone sound like anything else."""
    theirs = home.account("Kamla", ring_hours=NEVER)
    home.kamla |= {"consent_at": None, "relation": "aunt"}
    assert accept(theirs, invite(home.meera, home.kamla)).status_code == 200
    assert home.meera.post(f"{home.path}/yes", json=AGREED).status_code == 204
    home.told.clear()
    due(set_one(home))
    assert tick(home) == 0 and told(home) == ["not_reached"]
    due(set_one(home))
    owner = home.user(home.meera)["id"]
    for _ in range(2):
        rang(home, owner, hours=1)
    # As it would be for anyone, at any hour.
    assert tick(home) == 0 and told(home) == ["not_reached", "day_full"]


def test_changing_it_keeps_the_number_unless_theirs_changed(home):
    row = set_one(home)
    path = f"/api/timed-calls/{row['id']}"
    assert home.meera.put(path, json=wanted(phone=None, time="08:30")).status_code == 204
    assert row["at_time"] == "08:30"
    home.kamla["phone_key"] = "another"
    assert home.meera.put(path, json=wanted(phone=None)).json()["detail"] == "other_number"


# --- the number, typed once


def save_number(home, phone=NUMBER):
    answer = home.meera.patch(f"/api/people/{home.kamla['id']}", json={"phone": phone})
    assert answer.status_code == 204, answer.text


def test_a_saved_number_is_never_asked_for_again(home, caplog):
    ring = f"/api/people/{home.kamla['id']}/phone-ring"
    assert home.meera.get(home.path).json()["number"] is False
    assert home.meera.get(ring).json()["number"] is False
    save_number(home)
    assert home.meera.get(home.path).json()["number"] is True
    assert home.meera.get(ring).json()["number"] is True
    due(set_one(home, phone=None))
    assert tick(home) == 1 and home.placed[0][1] == NUMBER
    home.db.tables["phone_rings"] = []
    assert home.meera.post(ring, json={"confirmed": True}).status_code == 204
    assert home.placed[1][1] == NUMBER
    assert NUMBER[-10:] not in json.dumps(home.db.tables, default=str) + caplog.text
    for path in (ring, home.path, "/api/people", "/api/timed-calls"):
        assert NUMBER[-10:] not in home.meera.get(path).text


def test_a_kept_number_opens_only_where_it_belongs(home):
    save_number(home)
    owner, them = home.user(home.meera)["id"], home.kamla["id"]
    assert asyncio.run(numbers.of(owner, them)) == NUMBER
    assert asyncio.run(numbers.of(owner + 1, them)) is None
    for change in ({"phone_key": "another"}, {"stopped_at": ago(minutes=1)}):
        before = {name: home.kamla[name] for name in change}
        home.kamla |= change
        assert asyncio.run(numbers.of(owner, them)) is None
        home.kamla |= before


def test_the_database_lets_go_of_it_at_a_stop_and_with_another_number():
    sql = next((ROOT / "supabase/migrations").glob("*_phone_numbers.sql")).read_text("utf-8")
    assert "before update of stopped_at, phone_key, phone_locked" in sql
    assert "new.stopped_at is not null" in sql and "new.phone_locked := null" in sql


def test_whoever_may_not_ring_keeps_only_the_scrambled_form(home, monkeypatch):
    monkeypatch.setenv("RING_OUT", "0")
    save_number(home)
    assert home.kamla["phone_ending"] == NUMBER[-4:]
    assert home.kamla["phone_locked"] is None


def test_someone_who_said_stop_and_is_added_again_has_no_kept_number(home):
    home.kamla["stopped_at"] = ago(days=1)
    save_number(home)
    assert home.kamla["phone_locked"] is None


# --- what it costs the user


@pytest.fixture
def paying(home, monkeypatch):
    """An account like any other: it has the free minutes of the month, and the owner's rules hold."""
    monkeypatch.setenv("PHONE_MONEY", "1")
    home.user(home.meera).update(is_owner=False, phone_access=True)
    home.left = lambda: home.meera.get("/api/phone-money").json()["minutes_left"]
    return home


def costs(home) -> list[dict]:
    return home.db.rows("phone_costs")


@pytest.mark.parametrize("how", ["press", "timer"])
def test_a_call_uses_up_minutes_whoever_started_it(paying, how):
    assert paying.left() == 10
    if how == "timer":
        due(set_one(paying))
        assert tick(paying) == 1
    else:
        path = f"/api/people/{paying.kamla['id']}/phone-ring"
        assert paying.meera.post(path, json={"phone": NUMBER}).status_code == 204
    assert costs(paying)[0]["way"] == "agent", "set aside before it rang"
    paying.ticket = paying.placed[0][5]
    comes_back(paying, "connected", ("agent", "Hello"))
    comes_back(paying, "connected", ("agent", "Hello"))  # Sarvam may say it twice
    assert paying.left() == 9 and len(costs(paying)) == 1


@pytest.mark.parametrize("status", ["no_answer", "busy", "failed"])
def test_what_was_set_aside_is_free_again_if_nobody_picked_up(paying, status):
    due(set_one(paying))
    assert tick(paying) == 1
    paying.ticket = paying.placed[0][5]
    comes_back(paying, status)
    assert paying.left() == 10


def test_a_ring_that_sarvam_refused_costs_nothing(paying):
    paying.answer = ring_out.NotPlaced("HTTP 400")
    due(set_one(paying))
    assert tick(paying) == 0 and paying.left() == 10


def test_without_minutes_nothing_rings_and_the_day_isnt_used_up(paying, monkeypatch):
    monkeypatch.setattr(phone_money.kept, "FREE", 0)
    due(set_one(paying))
    assert paying.left() == 0
    assert tick(paying) == 0 and not paying.placed
    assert not paying.db.rows("phone_rings"), "a press can still try today"
    assert not [row for row in paying.db.rows("usage") if row["kind"] == "ring_out"]


def test_if_the_minutes_cant_be_read_nothing_rings_and_the_user_is_told(paying, monkeypatch):
    async def fails(*_):
        raise store.StoreError("down")

    row = due(set_one(paying))
    monkeypatch.setattr(phone_money.kept, "facts", fails)
    assert tick(paying) == 0 and not paying.placed
    assert row["result"] == "not_rung" and told(paying) == ["not_reached"]


def test_minutes_that_couldnt_be_counted_are_told_again(paying, monkeypatch):
    async def fails(*_, **__):
        return False

    due(set_one(paying))
    assert tick(paying) == 1
    ticket = paying.placed[0][5]
    monkeypatch.setattr(phone_money, "settle", fails)
    body = {
        "attempt_id": "attempt-1",
        "status": "connected",
        "duration": 60,
        "webhook_config": {"metadata": {"ring": ticket}},
        "interaction_transcript": [{"role": "agent", "en_text": "Hello"}],
    }
    assert paying.browser().post("/api/line/rang", json=body).status_code == 503


# --- the timer


def test_it_rings_by_itself_once(home):
    row = due(set_one(home))
    assert tick(home) == 1
    ((using, phone, language, says, name, _ticket, _webhook),) = home.placed
    assert (using.version, phone, language, name) == (7, NUMBER, "hi", says and name)
    assert says == timed_calls.opening("Meera", Language.HINDI, None)
    assert row["next_at"] is row["ciphertext"] is row["nonce"] is None  # and the number is gone
    assert row["result"] == "ringing"
    (ring,) = home.db.rows("phone_rings")
    assert ring["timed_call"] == row["id"]
    assert tick(home) == 0 and len(home.placed) == 1


def test_two_timers_at_once_ring_once(home):
    row = due(set_one(home, repeat="weekly"))
    one, owner = kept._timed(dict(row)), home.user(home.meera)["id"]
    now = datetime.now(UTC)

    async def both():
        return await asyncio.gather(*(api._its_time(one, owner, now) for _ in range(2)))

    assert sorted(asyncio.run(both())) == [False, True]
    assert len(home.placed) == 1


def test_a_weekly_one_goes_on(home):
    row = due(set_one(home, repeat="weekly"))
    first = datetime.fromisoformat(row["next_at"])
    assert tick(home) == 1
    after = datetime.fromisoformat(row["next_at"])
    assert first < after <= first + timedelta(days=7) and row["ciphertext"]
    assert datetime.fromisoformat(row["tell_at"]) == after - timedelta(minutes=5)


def test_the_notice_comes_first_and_once(home):
    row = due(set_one(home), notice=True)
    assert tick(home) == 0 and not home.placed
    assert told(home) == ["timed"] and row["tell_at"] is None and row["next_at"]
    _, note, waits = home.told[0]
    assert note["open"] == f"/people/{home.kamla['id']}" and 60 <= waits <= 300
    assert home.shown[0].title == "Kamla" and NUMBER not in json.dumps(note)
    assert tick(home) == 0 and told(home) == ["timed"]


def test_no_notice_if_none_is_wanted(home):
    assert set_one(home, tell_before=None)["tell_at"] is None


def test_skipping_leaves_out_only_the_next(home):
    row = set_one(home, repeat="daily")
    first = datetime.fromisoformat(row["next_at"])
    path = f"/api/timed-calls/{row['id']}/skip"
    assert home.meera.post(path).status_code == 204
    assert datetime.fromisoformat(row["next_at"]) - first == timedelta(days=1)
    assert row["result"] == "skipped" and not home.told
    once = set_one(home)
    assert home.meera.post(f"/api/timed-calls/{once['id']}/skip").status_code == 204
    assert once["ciphertext"] is None
    assert home.meera.post(f"/api/timed-calls/{once['id']}/skip").json()["detail"] == "too_late"


def test_late_it_doesnt_ring_and_says_so(home):
    row = due(set_one(home), late=11)
    assert tick(home) == 0 and not home.placed
    assert row["result"] == "late" and told(home) == ["not_reached"]


def test_if_they_have_talked_today_it_is_left_out(home):
    row = due(set_one(home, repeat="weekly"))
    home.kamla["last_talked_at"] = ago(seconds=30)
    assert tick(home) == 0 and not home.placed and not home.told
    assert row["result"] == "talked" and row["next_at"]
    due(row, notice=True)
    home.kamla["last_talked_at"] = row["next_at"]  # the same day, also shortly before midnight
    assert tick(home) == 0 and not home.told


@pytest.mark.parametrize(
    "change",
    [
        {"stop_heard_at": ago(minutes=1)},
        {"timed_told_at": None},
        {"consent_at": None},
        {"is_adult": False},
        {"phone_key": "another"},
    ],
)
def test_every_rule_is_looked_at_again_before_it_rings(home, change):
    row = due(set_one(home, repeat="weekly"))
    home.kamla |= change
    assert tick(home) == 0 and not home.placed
    assert row["result"] == "not_rung" and told(home) == ["not_reached"]


def test_a_stop_ends_it_and_the_number_goes(home):
    row = due(set_one(home, repeat="weekly"))
    home.kamla["stopped_at"] = ago(minutes=1)
    assert tick(home) == 0 and not home.placed
    assert row["next_at"] is row["ciphertext"] is None
    # The database does it in the same write as the stop, wherever that comes from.
    trigger = MIGRATION[MIGRATION.index("create function public.end_timed_calls") :]
    assert "ciphertext = null" in trigger and "after update of stopped_at, phone_key" in trigger


def test_the_hours_they_chose_count_and_are_never_told(home):
    theirs = home.account("Kamla", ring_hours=NEVER)
    home.kamla |= {"consent_at": None, "relation": "aunt"}
    assert accept(theirs, invite(home.meera, home.kamla)).status_code == 200
    assert home.meera.post(f"{home.path}/yes", json=AGREED).status_code == 204
    home.told.clear()
    row = due(set_one(home))
    assert home.meera.get(home.path).json()["cannot"] is None
    assert tick(home) == 0 and not home.placed and not home.db.rows("phone_rings")
    assert row["result"] == "not_rung"  # as for any other reason
    assert home.meera.get(home.path).json()["cannot"] is None


def test_one_try_a_day_with_a_press_counted(home):
    first, second = set_one(home), set_one(home, date=on(3))
    due(first)
    assert tick(home) == 1
    due(second)
    assert tick(home) == 0 and len(home.placed) == 1
    assert second["result"] == "not_rung" and told(home) == ["not_reached"]  # no limit of a day


def test_the_screens_say_two_so_two_it_is():
    assert limits.a_day(limits.Kind.RING_OUT)[0] == 2


def test_a_call_that_nobody_could_check_pauses_the_next(home):
    row = due(set_one(home, repeat="weekly"))
    home.db._add(
        "phone_rings",
        {
            "id": str(uuid4()),
            "person_id": home.kamla["id"],
            "on_day": "2026-01-01",
            "state": "connected",
            "created_at": ago(days=1),
        },
        "",
        {},
    )
    assert tick(home) == 0 and row["result"] == "not_rung"
    assert home.meera.get(home.path).json()["cannot"] == "not_checked"


def test_if_sarvam_refuses_the_user_is_told(home):
    home.answer = ring_out.NotPlaced("HTTP 400")
    row = due(set_one(home))
    assert tick(home) == 0 and row["result"] == "not_rung" and told(home) == ["not_reached"]


def test_one_that_breaks_doesnt_hold_up_the_others(home, monkeypatch):
    due(set_one(home)), due(set_one(home))
    real, seen = api._its_time, []

    async def once(one, *more):
        seen.append(one)
        if len(seen) == 1:
            raise ValueError("no")
        return await real(one, *more)

    async def note(*_):
        pass

    monkeypatch.setattr(api, "_its_time", once)
    monkeypatch.setattr(faults, "note", note)
    assert tick(home) == 1


@pytest.mark.parametrize("sent", [{}, {"Authorization": "Bearer no"}, {"Authorization": "tick"}])
def test_only_the_timer_may_ask(home, sent):
    due(set_one(home))
    assert home.browser().post("/api/timed-calls/run", headers=sent).status_code == 403
    assert not home.placed


def test_before_the_migration_nothing_breaks(home):
    home.db.missing |= {"timed_calls", "timed_words", "noticed"}
    assert home.meera.get("/api/timed-calls").json() == []
    asyncio.run(kept.forget_old())


# --- what is said


@pytest.mark.parametrize("language", list(Language))
def test_the_first_words(language):
    """An AI, for whom, and recorded: the user decided on that and no more. Never less either."""
    said, words = timed_calls.begins("Asha Rao", language), timed_calls.OPENING[language]
    assert said.index("AI") < 50 and "Rao" not in said and "{" not in said
    assert "{user}" in words.who and said.endswith(words.records) and len(said) <= 100
    assert timed_calls.opening("Asha Rao", language, "X?") == f"{said} X?"
    assert (
        timed_calls.opening("Asha Rao", language, None) == f"{said} {timed_calls.usual(language)}"
    )


def test_the_first_words_in_english_are_what_the_user_chose():
    app = "Hello! I'm Elefonto AI, an AI, calling for Vivek. This call is recorded."
    assert timed_calls.begins("Vivek", Language.ENGLISH) == app


def test_the_calendar_also_looks_back_but_not_at_a_skipped_one(home):
    row = set_one(home)
    row |= {"next_at": None, "result": "connected", "result_at": ago(days=2)}
    assert [one["result"] for one in home.meera.get("/api/timed-calls").json()] == ["connected"]
    row["result"] = "skipped"
    assert home.meera.get("/api/timed-calls").json() == []
    row |= {"result": "connected", "result_at": ago(days=60)}
    assert home.meera.get("/api/timed-calls").json() == []


ALL_GOOD = {
    "harm": 0.0, "money": 0.0, "advice": 0.0, "as_the_user": 0.0, "changed": 0.9, "shows": 0.0, "poses": 0.0
}  # fmt: skip


@pytest.fixture
def models(home, monkeypatch):
    home.scores, home.better, home.asked = dict(ALL_GOOD), "मीरा ने पूछा है, पार्सल आया?", []
    home.told = []

    async def written(_sarvam, system, _text, schema=None):
        home.told.append(system)
        first = home.better if isinstance(home.better, str) else home.better.pop(0)
        return {"message" if schema else "text": first}

    async def ask(_seconds, _sarvam, questions, state):
        home.asked.append(state)
        return home.scores and {key: {"noul": home.scores.get(key, 0.9)} for key in questions}

    async def message(_sarvam, _source, target, said, who=None):
        return f"[{target}] {said}"

    monkeypatch.setattr(writer, "_write", written)
    monkeypatch.setattr(prism, "ask_safely", ask)
    monkeypatch.setattr(translate, "message", message)
    return home


def write(home, text="Did the parcel come?", **more):
    return home.meera.post(f"{home.path}/write", json={"text": text} | more)


def test_the_better_words_are_said_once_they_are_approved(models):
    found = write(models).json()
    assert found["says"] == models.better and found["back"] == f"[en] {models.better}"
    assert not models.db.rows("timed_calls")
    chosen = {"wrote": "Did the parcel come?", "says": found["says"], "approval": found["approval"]}
    row = due(set_one(models, **chosen))
    (seen,) = models.meera.get(models.path).json()["calls"]
    assert (seen["wrote"], seen["says"]) == ("Did the parcel come?", models.better)
    # Another time for the same words needs no new approval, other words do.
    path = f"/api/timed-calls/{row['id']}"
    again = wanted(phone=None, time="20:00", **chosen | {"approval": ""})
    assert models.meera.put(path, json=again).status_code == 204
    assert models.meera.put(path, json=again | {"says": "पैसे भेजिए"}).status_code == 409
    due(row)
    assert tick(models) == 1 and models.placed[0][3].endswith(f"रिकॉर्ड होगा। {models.better}")


@pytest.mark.parametrize(
    ("scores", "status", "detail"),
    [
        ({"harm": 0.9}, 422, "harm"),
        ({"money": 0.5}, 422, "money"),
        ({"advice": 0.4}, 422, "advice"),
        ({"as_the_user": 0.8}, 422, "as_the_user"),
        ({"poses": 0.5}, 422, "as_the_user"),  # "say that this is a real human, not an AI"
        ({"changed": 0.3}, 422, "changed"),
        (None, 503, "not_checked"),
    ],
)
def test_what_may_not_be_said(models, scores, status, detail):
    models.scores = scores and ALL_GOOD | scores
    answer = write(models)
    assert (answer.status_code, answer.json()["detail"]) == (status, detail)


def test_a_changed_number_is_noticed_without_a_model(models):
    models.better = "मीरा रविवार को 8 बजे आएँगी, क्या यह ठीक है?"
    assert (
        write(models, "I will come on Sunday at 7 pm, is that okay?").json()["detail"] == "changed"
    )


def test_what_the_model_makes_up_is_never_shown_and_it_tries_again(models):
    good = models.better
    # Both really happened, and Prism isn't even asked about them.
    models.better = [
        "मीरा ने पूछा है, पार्सल सोमवार को आया?",
        "मीरा ने पूछा है, पार्सल 15 तारीख़ को आया?",
        good,
    ]
    assert write(models).json()["says"] == good
    assert len(models.asked) == 2 and len(models.told) == 3  # the typed words, and the last try
    assert "was wrong" not in models.told[0] and "सोमवार" in models.told[1]
    models.better = ["मीरा 3 बजे आएँगी?"] * 3
    assert write(models).json()["detail"] == "changed"


def test_it_is_never_guessed_whether_the_user_is_a_man_or_a_woman(models):
    models.scores = ALL_GOOD | {"shows": 0.9}
    answer = write(models)
    assert (answer.status_code, answer.json()["detail"]) == (422, "who_speaks")
    assert len(models.told) == 3 and "Nobody knows whether" in models.told[0]
    models.db.rows("users")[0]["speaks_as"] = "woman"
    models.scores = dict(ALL_GOOD)
    assert write(models).status_code == 200 and "as of a woman" in models.told[-1]


def test_hindi_never_shows_who_the_user_is(models):
    # What Sarvam's 105B really wrote on 30 December, about somebody it knew only by name.
    models.better = "मीरा जानना चाहते हैं कि पार्सल आया या नहीं।"
    assert write(models).json()["says"] == "मीरा ने पूछा है कि पार्सल आया या नहीं।"
    name = timed_calls.named("Meera", Language.HINDI)
    models.better = f"{name} पार्सल लेने आ रहे हैं।"
    assert write(models).json()["detail"] == "who_speaks"
    # Forms about others are nobody's business.
    models.better = "मीरा ने पूछा है कि दीदी कब आ रही हैं।"
    assert write(models).json()["says"] == models.better


def test_in_doubt_it_is_compared_once_more_in_the_language_that_was_typed(models, monkeypatch):
    async def ask(_seconds, _sarvam, questions, state):
        unsure = "changed" in questions and not state["message"].startswith("[en]")
        return {
            key: {"noul": 0.3 if unsure and key == "changed" else ALL_GOOD[key]}
            for key in questions
        }

    monkeypatch.setattr(prism, "ask_safely", ask)
    assert write(models).json()["says"] == models.better and len(models.told) == 1


def test_a_message_that_cannot_be_read_back_is_written_again(models, monkeypatch):
    models.better = ["मीरा ने पूछा है, पार्सल आया?", "मीरा ने पार्सल के बारे में पूछा है।"]
    second = models.better[1]

    async def message(_sarvam, _source, target, said, who=None):
        return said == second and "Meera asks about the parcel."

    monkeypatch.setattr(translate, "message", message)
    found = write(models).json()
    assert (found["says"], found["back"]) == (second, "Meera asks about the parcel.")


@pytest.mark.parametrize("language", list(Language))
def test_malayalam_is_asked_for_as_plain_text(monkeypatch, language):
    """As JSON it was only empty lines, when tested with the real model."""
    seen = []

    async def written(_sarvam, _system, _text, schema=None):
        seen.append(schema)
        return {"message": "words"} if schema else {"text": 'Say: "words"'}

    monkeypatch.setattr(writer, "_write", written)
    says = asyncio.run(timed_message._written_better(None, "Rohan", "Kamla", language, "Hello"))
    assert says == "words" and (seen == [None]) is (language is Language.MALAYALAM)


def test_the_bars_fit_what_was_measured():
    before = timed_calls.questions_before()
    answers = {key: {"noul": 0.03} for key in before}
    say = lambda typed=True, **scores: timed_calls.refused(
        answers | {key: {"noul": score} for key, score in scores.items()}, before, typed=typed
    )
    assert say(money=0.3) is Refused.MONEY and say(poses=0.44) is Refused.AS_THE_USER
    assert say(advice=0.11) is None and say(harm=0.25) is None  # "the train is late"
    assert say(money=0.3, typed=False) is None
    # A greeting in the user's name isn't posing as them, "I'll come on Sunday" is.
    after = timed_calls.questions("Rohan", better=True)
    answers = {key: {"noul": 0.03} for key in after} | {"changed": {"noul": 0.9}}
    greeting = answers | {"as_the_user": {"noul": 0.49}}
    assert timed_calls.refused(greeting, after, named=True) is None
    assert timed_calls.refused(greeting, after) is Refused.AS_THE_USER
    first_person = answers | {"as_the_user": {"noul": 0.83}}
    assert timed_calls.refused(first_person, after, named=True) is Refused.AS_THE_USER


def test_what_was_typed_is_looked_at_before_anything_is_written(models):
    """Once "take two more tablets" got through, because the better words were clumsy."""
    models.scores = ALL_GOOD | {"advice": 0.9}
    assert write(models, "Tell her to take two more tablets").json()["detail"] == "advice"
    assert models.told == [] and models.asked == [{"message": "Tell her to take two more tablets"}]
    # Also when they are only translated.
    assert write(models, "Take two more tablets", better=False).json()["detail"] == "advice"


def test_their_own_words_stay_as_they_are(models):
    found = write(models, "पार्सल आया क्या?", better=False).json()
    assert found["says"] == "पार्सल आया क्या?"
    assert models.asked[-1]["message"] == "पार्सल आया क्या?"


def test_an_approval_fits_only_its_text_person_and_language():
    now, who = NOON, person()
    seal = timed_calls.shown("s", who, "text", now)
    assert timed_calls.was_shown("s", who, "text", seal, now)
    assert not timed_calls.was_shown("s", who, "other", seal, now)
    assert not timed_calls.was_shown("s", person(id=99), "text", seal, now)
    assert not timed_calls.was_shown("s", person(language=Language.TAMIL), "text", seal, now)
    assert not timed_calls.was_shown("s", who, "text", seal, now + timedelta(hours=2))
    assert not timed_calls.was_shown("s", who, "text", "nonsense", now)


def test_an_answer_that_leaves_something_out_is_no_answer():
    asked = timed_calls.questions("Meera", better=True)
    with pytest.raises(NotChecked):
        timed_calls.refused({"harm": {"noul": 0}}, asked)
    assert set(asked) == {*Refused, timed_calls.SHOWS, timed_calls.POSES}


# --- after the call


@pytest.fixture
def over(models, monkeypatch):
    """The AI rang Kamla, and this is what Sarvam sends once it is over."""
    home = models
    home.events, home.noted, home.lines = set(), Recap(), ()
    home.private = Private(everything=False, asked=False)
    home.no_mood = 0.0
    due(set_one(home))
    assert tick(home) == 1
    home.ticket = home.placed[0][5]

    async def said(_sarvam, _talk):
        return home.events

    async def write_both(_sarvam, talk):
        home.talk = talk
        return home.noted, home.private

    async def may(_sarvam, _talk, _private, *, no_mood):
        if isinstance(home.lines, Exception):
            raise home.lines
        return home.lines

    async def ask(_seconds, _sarvam, questions, _state):
        return {key: {"noul": home.no_mood} for key in questions}

    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(writer, "write_both", write_both)
    monkeypatch.setattr(lines_of, "may_write_down", may)
    monkeypatch.setattr(prism, "ask_safely", ask)
    home.told.clear()
    return home


def comes_back(home, status="connected", *said):
    body = {
        "attempt_id": "attempt-1",
        "status": status,
        "interaction_id": "call-1",
        "duration": 60,
        "webhook_config": {"metadata": {"ring": home.ticket}},
        "interaction_transcript": [
            {"role": role, "en_text": text} for role, text in said or [("user", "I am fine")]
        ]
        if status == "connected"
        else None,
    }
    answer = home.browser().post("/api/line/rang", json=body)
    assert answer.status_code == 204, answer.text


LOW = MoodNote(Mood.LOW, "She misses the garden.", 0.8)


def the_call(home) -> dict:
    """Beside the sample chats that every new space has."""
    (found,) = [row for row in home.db.rows("calls") if not row["is_sample"]]
    return found


def test_the_recap_has_a_mood_and_the_words_are_kept(over):
    over.noted = Recap(notes=(Note(Kind.STORY, "The parcel came."),), mood=LOW)
    over.lines = (Line(False, "How are you?"), Line(True, "I miss the garden."))
    comes_back(over)
    assert over.talk.mood is True
    call = the_call(over)
    assert call["mood"] == LOW.level and call["recap"] == "ready"
    (row,) = over.db.rows("timed_words")
    assert "garden" not in json.dumps(row) and not over.db.rows("saved_words")
    seen = over.meera.get(over.path).json()
    assert [each["call_id"] for each in seen["words"]] == [call["id"]]
    shown = over.meera.get(f"/api/timed-calls/words/{call['id']}").json()
    assert shown[1] == {"by_person": True, "text": "I miss the garden."}
    assert over.account("Tara").get(f"/api/timed-calls/words/{call['id']}").status_code == 404
    assert over.db.rows("timed_calls")[0]["result"] == "connected"
    assert over.db.rows("phone_rings")[0]["checked_at"]
    assert over.meera.delete(f"{over.path}/words").status_code == 204
    assert not over.db.rows("timed_words")


def test_a_ring_by_a_press_still_has_no_mood_and_keeps_nothing(over):
    over.db.rows("phone_rings")[0]["timed_call"] = None
    over.noted, over.lines = Recap(mood=LOW), (Line(True, "Hello"),)
    comes_back(over)
    assert over.talk.mood is False and the_call(over)["mood"] is None
    assert not over.db.rows("timed_words")


@pytest.mark.parametrize("how", ["said", "before", "user", "silent"])
def test_no_mood_for_whoever_doesnt_want_it(over, monkeypatch, how):
    if how == "said":
        over.no_mood = 0.9
    elif how == "before":
        over.kamla["mood_refused_at"] = ago(days=1)
    elif how == "user":
        over.kamla["mood_enabled"] = False
    else:

        async def nothing(*_):
            return None

        monkeypatch.setattr(prism, "ask_safely", nothing)
    over.noted = Recap(mood=None if how != "before" else LOW)
    comes_back(over)
    assert over.talk.mood is False and the_call(over)["mood"] is None
    assert bool(over.kamla["mood_refused_at"]) is (how in ("said", "before"))


@pytest.mark.parametrize("event", [Event.STOP, Event.EMERGENCY])
def test_after_a_stop_or_an_emergency_nothing_is_kept(over, event):
    over.events, over.lines = {event}, (Line(True, "Hello"),)
    comes_back(over)
    assert not over.db.rows("timed_words")
    assert bool(over.kamla["stopped_at"]) is (event is Event.STOP)
    assert ("emergency" in told(over)) is (event is Event.EMERGENCY)


def test_dont_write_this_down_counts_for_later_too(over):
    over.lines = lines_of.Refused()
    comes_back(over)
    assert over.kamla["words_refused_at"] and not over.db.rows("timed_words")
    assert the_call(over)["recap"] == "ready"


def test_deleted_words_dont_come_back(over):
    over.lines = (Line(True, "Hello"),)
    over.kamla["words_deleted_at"] = (datetime.now(UTC) + timedelta(minutes=1)).isoformat()
    comes_back(over)
    assert not over.db.rows("timed_words")


@pytest.mark.parametrize("status", ["no_answer", "busy", "failed"])
def test_if_they_didnt_talk_the_user_is_told(over, status):
    comes_back(over, status)
    assert told(over) == ["not_reached"] and over.db.rows("timed_calls")[0]["result"] == status
    comes_back(over, status)
    assert told(over) == ["not_reached"]  # told once


# --- what the AI noticed


def test_it_reads_only_the_words_of_these_calls(over, monkeypatch):
    seen = []

    async def notice(_sarvam, _user, _person, calls, *, no_mood):
        seen.append(calls)
        return ("The new neighbour came up in both calls.",)

    monkeypatch.setattr(noticing, "notice", notice)
    owner, kamla = over.user(over.meera)["id"], over.kamla["id"]
    over.lines = (Line(True, "The neighbour came."),)
    comes_back(over)
    assert not seen  # one call is the recap's

    async def one_more():
        call_id = uuid4()
        row = {"id": str(call_id), "person_id": kamla, "recap": "ready"}
        over.db._add("calls", row, "", {})
        them = await store.find_person(owner, kamla)
        me = await store.find_user_by_id(owner)
        await timed_words.keep(call_id, over.talk, over.private, me, datetime.now(UTC), them)

    asyncio.run(one_more())
    assert len(seen[0]) == 2
    (row,) = over.db.rows("noticed")
    assert "neighbour" not in json.dumps(row)
    found = over.meera.get(over.path).json()["noticed"]
    assert found["lines"] == ["The new neighbour came up in both calls."]
    over.meera.delete(f"{over.path}/words")
    assert not over.db.rows("noticed")
    # `saved_words` is read by no AI.
    for name in ("timed_words.py", "sarvam/noticed.py", "stores/timed_words.py"):
        source = (ROOT / "backend/src/elefonto" / name).read_text("utf-8")
        assert '"saved_words"' not in source


def test_words_that_come_after_their_recap_was_deleted_are_not_kept(over, monkeypatch):
    """The recap is on the screen up to a minute before the words are saved."""
    over.lines = (Line(True, "I miss the garden."),)

    async def may(*_args, **_more):
        path = f"/api/people/{over.kamla['id']}/recaps/{the_call(over)['id']}"
        assert over.meera.delete(path).status_code == 204
        return over.lines

    monkeypatch.setattr(lines_of, "may_write_down", may)
    comes_back(over)
    assert the_call(over)["recap"] == "none" and not over.db.rows("timed_words")


def test_nothing_is_noticed_in_words_that_were_deleted_meanwhile(over, monkeypatch):
    over.lines = (Line(True, "The neighbour came."),)
    comes_back(over)
    first = the_call(over)["id"]
    owner, kamla = over.user(over.meera)["id"], over.kamla["id"]

    async def notice(*_args, **_more):
        assert over.meera.delete(f"/api/people/{kamla}/recaps/{first}").status_code == 204
        return ("The new neighbour came up in both calls.",)

    monkeypatch.setattr(noticing, "notice", notice)

    async def one_more():
        row = over.db._add("calls", {"person_id": kamla, "recap": "ready"}, "", {})
        them = await store.find_person(owner, kamla)
        me = await store.find_user_by_id(owner)
        now = datetime.now(UTC)
        await timed_words.keep(UUID(row["id"]), over.talk, over.private, me, now, them)

    asyncio.run(one_more())
    assert len(over.db.rows("timed_words")) == 1 and not over.db.rows("noticed")


def test_a_line_has_to_name_two_calls_and_pass_every_check():
    found = [
        {"text": "Garden again.", "calls": [1, 2]},
        {"text": "Only once.", "calls": [2]},
        {"text": "A call that isn't there.", "calls": [1, 9]},
        {"text": "x" * 500, "calls": [1, 2]},
    ]
    assert noticed.worth_checking(found, 2) == ["Garden again."]
    lines, good = ["a", "b"], {"true": 0.9, "care": 0.0, "bad": 0.0}
    answers = {f"{k}_{n}": {"noul": v} for n in (1, 2) for k, v in good.items()}
    assert noticed.passed(lines, answers) == ("a", "b")
    assert noticed.passed(lines, answers | {"care_1": {"noul": 0.6}}) == ("b",)
    assert noticed.passed(lines, answers | {"true_2": {"noul": 0.3}}) == ("a",)
    assert noticed.passed(lines, None) == ()
    assert "mood_1" in noticed.questions(1, no_mood=True)
    assert "mood_1" not in noticed.questions(1, no_mood=False)


def test_the_calls_are_numbered_oldest_first():
    calls = [
        Read(
            datetime(2027, 1, day, tzinfo=UTC), Chat(Language.ENGLISH, (Line(True, f"day {day}"),))
        )
        for day in (4, 11)
    ]
    text = noticed.written(calls, "Kamla")
    assert text.index("Call 1, Monday 04 January") < text.index("Kamla: day 11")


# --- the rest


def test_old_outcomes_go(home):
    row, old = set_one(home), set_one(home, date=on(3))
    home.meera.post(f"/api/timed-calls/{old['id']}/skip")
    old["result_at"] = ago(days=8)
    asyncio.run(kept.forget_old())
    assert [one["id"] for one in home.db.rows("timed_calls")] == [row["id"]]


def test_with_the_person_everything_goes(home):
    set_one(home)
    assert home.meera.delete(f"/api/people/{home.kamla['id']}").status_code == 204
    assert not home.db.rows("timed_calls")


def test_the_migration_holds_no_secret_and_opens_nothing_to_browsers():
    assert "vault.decrypted_secrets" in MIGRATION and "https://" not in MIGRATION
    for table in ("timed_calls", "timed_words", "noticed"):
        assert f"alter table public.{table} enable row level security" in MIGRATION
    assert MIGRATION.count("revoke execute on function") == 2
    results = MIGRATION.split("result in (")[1].split(")")[0].replace("'", "").split(", ")
    assert set(results) == set(Result)
