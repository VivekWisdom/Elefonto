"""Spaces with an account that nobody opens any more: told first, reminded twice, then deleted."""

import asyncio
import re
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import faults, notify, push, rings, store, switches, unused, usage
from elefonto.api import app as module
from elefonto.core import unused as rules
from elefonto.core.unused import FIRST, LASTS, SECOND, Step, next_step
from elefonto.usage import INDIA

SECRET = {"Authorization": "Bearer secret"}
TODAY = date(2027, 6, 1)
BENGALI = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def ago(days: int, today: date = TODAY) -> date:
    return today - timedelta(days=days)


# --- when


def test_it_is_never_sooner_than_three_months():
    assert LASTS >= 31 + 31 + 30 and (FIRST, SECOND) == (15, 7)


def test_a_space_is_reminded_twice_and_then_goes():
    """Day by day, as the timer does it."""
    begun, reminded, reminded_on, seen = date(2027, 1, 1), 0, None, {}
    for n in range(LASTS + 1):
        step = next_step(begun + timedelta(days=n), begun, begun, reminded, reminded_on)
        if step in (Step.FIRST, Step.SECOND):
            reminded, reminded_on = reminded + 1, begun + timedelta(days=n)
        if step is not Step.NOTHING:
            seen[step] = n
    assert seen == {Step.FIRST: LASTS - 15, Step.SECOND: LASTS - 7, Step.DELETE: LASTS}


@pytest.mark.parametrize(
    ("reminded", "days_since", "step"),
    [
        (0, None, Step.FIRST),  # however late the timer comes, nobody goes without both reminders
        (1, 7, Step.NOTHING),
        (1, 8, Step.SECOND),
        (2, 6, Step.NOTHING),
        (2, 7, Step.DELETE),
    ],
)
def test_after_a_break_everything_is_later_and_nothing_is_left_out(reminded, days_since, step):
    last = ago(400)
    on = None if days_since is None else ago(days_since)
    assert next_step(TODAY, last, last, reminded, on) is step


def test_without_having_been_told_or_a_known_day_nothing_happens():
    assert next_step(TODAY, ago(400), None, 2, ago(30)) is Step.NOTHING
    assert next_step(TODAY, None, ago(400), 2, ago(30)) is Step.NOTHING
    # The time begins when they were told, not before.
    assert next_step(TODAY, ago(400), ago(LASTS - FIRST - 1), 0, None) is Step.NOTHING


def test_a_reminder_from_before_they_came_back_counts_no_more():
    assert next_step(TODAY, ago(80), ago(300), 2, ago(90)) is Step.FIRST
    assert next_step(TODAY, ago(80), ago(300), 2, ago(80)) is Step.FIRST  # later that very day


# --- the daily run


@pytest.fixture
def house(world, monkeypatch):
    monkeypatch.setenv("UNUSED_SPACES", "1")
    monkeypatch.setenv("CRON_SECRET", "secret")
    monkeypatch.setenv("SARVAM_API_KEY", "x")
    switches.forget_everything()
    world.told, world.shown, world.gone = [], [], []

    async def tell(user, note, *, only=None):
        world.told.append((user.id, note.kind, note.payload(user.language)))
        return True

    async def show(user, notice):
        world.shown.append((user.id, notice))
        return True

    async def forget(_sarvam, voice_id):
        world.gone.append(voice_id)

    async def forget_account(auth_user_id):
        world.gone.append(auth_user_id)

    monkeypatch.setattr(notify, "tell", tell)
    monkeypatch.setattr(rings, "_show", show)
    monkeypatch.setattr(module.voice, "forget", forget)
    monkeypatch.setattr(module.sign_in, "forget_account", forget_account)
    # Somebody uses the app. Else nothing would be believed.
    world.user(world.account("Tara"))["last_used_on"] = india().isoformat()
    return world


def india() -> date:
    return datetime.now(INDIA).date()


def run(world) -> dict:
    answer = world.browser().get("/api/unused-spaces", headers=SECRET)
    assert answer.status_code == 200, answer.text
    return answer.json()


def quiet(world, days: int, reminded: int = 0, since: int | None = None, **values) -> dict:
    """An account that nobody opened for so many days."""
    row = world.user(world.account("Meera", **values))
    row["last_used_on"] = row["unused_told_on"] = ago(days, india()).isoformat()
    row["unused_reminded"] = reminded
    row["unused_reminded_on"] = None if since is None else ago(since, india()).isoformat()
    return row


def there(world, row) -> bool:
    return any(one["id"] == row["id"] for one in world.db.rows("users"))


def person_of(world, row) -> dict:
    return world.db._add("people", {"user_id": row["id"], "name": "Kamla"}, "", {})


def test_both_reminders_go_to_browsers_and_phones(house):
    row = quiet(house, LASTS - FIRST)
    assert run(house) == {"reminded": 1, "deleted": 0}
    assert [(who, kind) for who, kind, _ in house.told] == [(row["id"], "unused_15")]
    assert row["unused_reminded"] == 1 and row["unused_reminded_on"] == india().isoformat()
    assert run(house) == {"reminded": 0, "deleted": 0}  # once a day is enough
    row["unused_reminded_on"] = ago(8, india()).isoformat()
    assert run(house) == {"reminded": 1, "deleted": 0}
    assert [kind for _, kind, _ in house.told] == ["unused_15", "unused_7"]
    assert [notice.replaces for _, notice in house.shown] == ["unused", "unused"]
    assert all(b'"open": "/"' in body and b"Kamla" not in body for *_, body in house.told)


def test_then_everything_goes_as_with_delete_everything(house):
    row = quiet(house, LASTS, 2, SECOND)
    person = person_of(house, row)
    house.db._add("voices", {"user_id": row["id"], "style": "warm", "voice_id": "v1"}, "", {})
    account = row["auth_user_id"]
    assert run(house) == {"reminded": 0, "deleted": 1}
    assert not there(house, row) and house.gone == ["v1", account]
    assert not [one for one in house.db.rows("people") if one["id"] == person["id"]]


def test_opening_the_app_once_keeps_all_of_it(house):
    row = quiet(house, LASTS, 2, SECOND)
    client = house.browser()
    house.sign_in(client, row["auth_user_id"])
    assert client.get("/api/me").status_code == 200
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)
    assert (row["unused_reminded"], row["unused_reminded_on"]) == (0, None)


def test_answering_on_the_phone_app_counts_as_use(house):
    client = house.account("Meera")
    shown = house.phone(client)
    row = house.user(client)
    row["last_used_on"] = ago(80, india()).isoformat()
    usage._Seen.accounts.clear()
    house.browser().get(f"/api/direct/{uuid4()}", headers=shown)  # the page of a call that rang
    assert row["last_used_on"] == india().isoformat()


def test_whoever_was_never_told_stays(house):
    row = quiet(house, 400, 2, 30)
    row["unused_told_on"] = None
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)


@pytest.mark.parametrize("values", [{"is_owner": True}, {"phone_access": True}])
def test_the_owner_and_whoever_may_use_the_line_stay(house, values):
    row = quiet(house, 400, 2, 30, **values)
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)


def set_time_call(world, row):
    call = {"id": str(uuid4()), "person_id": person_of(world, row)["id"], "on_date": "2026-12-01"}
    soon = (datetime.now(INDIA) + timedelta(days=2)).isoformat()
    world.db._add("timed_calls", call | {"next_at": soon}, "", {})


def reminder(world, row, **values):
    day = (india() + timedelta(days=40)).isoformat()
    found = {"person_id": person_of(world, row)["id"], "on_date": day, "repeat": None} | values
    world.db._add("reminders", found, "", {})


def minutes(world, row, **values):
    ends = (datetime.now(INDIA) + timedelta(days=9)).isoformat()
    found = {"user_id": row["id"], "payment": "p", "seconds": 600, "used": 60, "taken": 0}
    world.db._add("phone_minutes", found | {"ends_at": ends} | values, "", {})


def watch(world, row):
    world.db._add("long_call_watches", {"user_id": row["id"], "key_hash": "k"}, "", {})


@pytest.mark.parametrize("holds", [set_time_call, reminder, minutes, watch])
@pytest.mark.parametrize("reminded", [0, 2])
def test_what_is_still_to_come_or_paid_for_holds_it_back(house, holds, reminded):
    row = quiet(house, 400, reminded, 30 if reminded else None)
    holds(house, row)
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)


def test_what_is_over_or_free_holds_nothing_back(house):
    row = quiet(house, 400, 2, 30)
    reminder(house, row, on_date="2026-12-01", repeat="weekly")  # it calls nobody by itself
    minutes(house, row, payment=None)
    minutes(house, row, used=600)
    assert run(house)["deleted"] == 1


def test_if_nobody_at_all_was_here_for_a_week_nothing_is_believed(house, monkeypatch):
    """Then more likely the day of use isn't being written down any more."""
    counted = []

    async def note(kind, times=1):
        counted.append(kind)

    monkeypatch.setattr(faults, "note", note)
    row = quiet(house, 400, 2, 30)
    for user in house.db.rows("users"):
        if user["id"] != row["id"]:
            user["last_used_on"] = ago(8, india()).isoformat()
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)
    assert counted == [faults.Fault.SAVE]


def test_only_a_few_go_in_one_day(house, monkeypatch):
    monkeypatch.setattr(unused, "AT_MOST", 2)
    for _ in range(3):
        quiet(house, 400, 2, 30)
    assert run(house)["deleted"] == 2 and run(house)["deleted"] == 1


def test_one_that_fails_holds_up_nobody_and_goes_the_next_day(house, monkeypatch):
    first, second = quiet(house, 400, 2, 30), quiet(house, 400, 2, 30)
    forget = module.sign_in.forget_account

    async def fails(auth_user_id):
        if auth_user_id == first["auth_user_id"]:
            raise module.sign_in.SignInFailed("x")

    monkeypatch.setattr(module.sign_in, "forget_account", fails)
    assert run(house)["deleted"] == 1 and there(house, first) and not there(house, second)
    monkeypatch.setattr(module.sign_in, "forget_account", forget)
    assert run(house)["deleted"] == 1


def test_whoever_comes_back_at_that_very_moment_keeps_it(house, monkeypatch):
    row = quiet(house, 400, 2, 30)
    held = unused.kept.held

    async def meanwhile(user_id, today):
        row.update(last_used_on=india().isoformat(), unused_reminded=0, unused_reminded_on=None)
        return await held(user_id, today)

    monkeypatch.setattr(unused.kept, "held", meanwhile)
    assert run(house)["deleted"] == 0 and there(house, row)
    late = quiet(house, LASTS - FIRST)

    async def again(user_id, today):
        late["last_used_on"] = india().isoformat()
        return False

    monkeypatch.setattr(unused.kept, "held", again)
    assert run(house)["reminded"] == 0 and late["unused_reminded"] == 0


def test_only_the_timer_may_ask_and_the_switch_stops_it(house, monkeypatch):
    row = quiet(house, 400, 2, 30)
    assert house.browser().get("/api/unused-spaces").status_code == 403
    switches._heard(store_kept(off={"unused_spaces"}))
    monkeypatch.setattr(switches, "fresh", nothing)
    assert run(house) == {"reminded": 0, "deleted": 0}
    switches._heard(store_kept(off=set()))
    monkeypatch.delenv("UNUSED_SPACES")
    assert run(house) == {"reminded": 0, "deleted": 0} and there(house, row)


def store_kept(off: set):
    from elefonto.stores.admin import Kept

    return Kept(off=frozenset(off))


async def nothing():
    return None


# --- what they are told


def test_it_is_said_once_and_from_then_on_it_counts(house):
    client = house.account("Meera")
    assert client.get("/api/me").json()["ends_unused"] is True
    assert client.get("/api/unused").json() == {"told": False}
    assert client.post("/api/unused").status_code == 204
    first = house.user(client)["unused_told_on"]
    assert first == india().isoformat() and client.get("/api/unused").json() == {"told": True}
    house.user(client)["unused_told_on"] = "2027-01-05"
    client.post("/api/unused")
    assert house.user(client)["unused_told_on"] == "2027-01-05"  # never begun anew


def test_nobody_is_told_who_isnt_meant(house, monkeypatch):
    meera = house.account("Meera")
    for change in ({"is_owner": True}, {"phone_access": True}):
        client = house.account("Nobody", **change)
        assert client.get("/api/me").json()["ends_unused"] is False
        assert client.get("/api/unused").status_code == 404
    visitor = house.browser()
    visitor.post("/api/visit", json={})
    assert visitor.get("/api/unused").status_code in (401, 404)
    monkeypatch.delenv("UNUSED_SPACES")
    assert meera.get("/api/me").json()["ends_unused"] is False
    assert meera.post("/api/unused").status_code == 404


def test_a_phone_that_was_off_still_gets_the_reminder_days_later():
    note = notify.Note(notify.Kind.UNUSED_7, replaces="unused")
    assert notify.WAITS_SECONDS < note.waits <= 7 * 24 * 3600


def test_the_line_on_the_phone_opens_the_app(house):
    user = asyncio.run(store.find_user_by_id(house.user(house.account("Meera"))["id"]))
    asyncio.run(unused.remind(user, Step.FIRST))
    [(_, notice)] = house.shown
    assert isinstance(notice, push.Notice) and notice.opens == "" and not notice.urgent
    assert notice.body == rings.UNUSED["unused_15"]["en"]


def test_the_steps_say_the_days_that_the_texts_say():
    for kind, days in (("unused_15", FIRST), ("unused_7", SECOND)):
        said = rings.UNUSED[kind]
        assert all(re.search(rf"\b{days}\b", text) for text in said.values() if text != said["bn"])
        assert str(days).translate(BENGALI) in said["bn"]
    assert rules.LASTS > FIRST > SECOND
