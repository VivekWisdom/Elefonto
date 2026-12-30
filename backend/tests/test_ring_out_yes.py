"""Before the AI rings an ordinary phone: they knew of it when they said yes, and nobody has to fear
that a stop was missed on the last call. On a made-up database, with the real queries."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from elefonto import phone_line, store
from elefonto.api import app as module
from elefonto.api import ring_out as api
from elefonto.config import ROOT
from elefonto.core import limits, rules
from elefonto.core.flow import Event
from elefonto.core.language import Language
from elefonto.core.recap import Kind, Note, Recap
from elefonto.core.ring_out import (
    HEARD_WITHIN,
    OPENING,
    NoRing,
    is_offered,
    is_unclear,
    why_not_ring,
)
from elefonto.sarvam import recap as writer
from elefonto.sarvam import ring_out
from elefonto.stores import accounts

from .test_live import KEY
from .test_phone_line import HASHING, HOOK, NUMBER, SIGNING
from .test_ring_out import SAID_YES, SETTINGS
from .test_rules import NOON, person
from .world import NEVER, accept, invite

MIGRATION = ROOT / "supabase/migrations/20261228180000_ring_out_yes.sql"
DAY = timedelta(days=1)
IN_HOURS = rules.in_calling_hours


def ago(**time) -> str:
    return (datetime.now(UTC) - timedelta(**time)).isoformat()


@pytest.fixture
def home(world, monkeypatch):
    """Meera may have phones rung. Kamla said yes three days ago, to a message about links only."""
    world.meera = world.account("Meera", is_owner=True)
    world.kamla = world.person(
        world.meera, "Kamla", phone_key=KEY, phone_ending="1234", consent_at=ago(days=3)
    )
    monkeypatch.setenv("LINE_USER_ID", str(world.user(world.meera)["id"]))
    monkeypatch.setenv("LINE_HOOK_SECRET", HOOK)
    monkeypatch.setenv("LINE_WEBHOOK_SECRET", SIGNING)
    monkeypatch.setenv("PHONE_KEY_SECRET", HASHING)
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(rules, "in_calling_hours", lambda *_: True)
    world.sarvam, world.placed, world.heard = world.browser(), [], set()

    async def place(_using, *args):
        world.placed.append(args)
        return "attempt-1"

    async def said(_sarvam, _talk):
        if isinstance(world.heard, Exception):
            raise world.heard
        return world.heard

    async def write(_sarvam, _talk):
        return Recap(notes=(Note(Kind.MESSAGE, "Wants a call."),))

    monkeypatch.setattr(ring_out, "place", place)
    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(writer, "write", write)
    return world


def path(home, rest="") -> str:
    return f"/api/people/{home.kamla['id']}{rest}"


def look(home) -> dict:
    return home.meera.get(path(home, "/phone-ring")).json()


def press(home):
    return home.meera.post(path(home, "/phone-ring"), json={"phone": NUMBER, "confirmed": True})


def say_yes(home, rest="/phone-ring/yes"):
    return home.meera.post(path(home, rest), **SAID_YES).status_code


def outcome(home, turns, status="connected") -> None:
    (row,) = home.db.rows("phone_rings")
    ticket = api.ticket_for(UUID(row["id"]), phone_line.settings())
    body = {
        "attempt_id": "attempt-1",
        "status": status,
        "interaction_id": "call-9",
        "webhook_config": {"metadata": {"ring": ticket}},
        "interaction_transcript": turns,
    }
    answer = home.sarvam.post("/api/line/rang", content=json.dumps(body))
    assert answer.status_code == 204, answer.text


def a_day_later(home) -> None:
    """Everything so far moves back, so that the next try would be free again."""
    for row, *columns in (
        (home.kamla, "consent_at", "phone_told_at"),
        *((ring, "created_at") for ring in home.db.rows("phone_rings")),
    ):
        for column in columns:
            row[column] = (datetime.fromisoformat(row[column]) - DAY).isoformat()
    for ring in home.db.rows("phone_rings"):
        ring["on_day"] = "2026-01-01"


HELLO = {"role": "agent", "en_text": "Hello"}
THEIRS = {"role": "user", "en_text": "Tomorrow"}


# --- the yes


def test_a_yes_to_links_is_no_yes_to_their_ordinary_phone(home):
    assert look(home) == {
        "on": True,
        "asks": True,
        "cannot": NoRing.NOT_TOLD,
        "state": None,
        "number": False,
    }
    assert press(home).json()["detail"] == NoRing.NOT_TOLD
    assert not home.placed and not home.db.rows("phone_rings")
    # A call by link needs nothing new.
    assert home.meera.get(path(home)).json()["cannot_ring"] is None


def test_the_yes_to_the_second_message_counts_from_then_on(home):
    assert say_yes(home) == 204
    assert home.kamla["phone_told_at"] >= home.kamla["consent_at"]
    assert look(home)["cannot"] is None
    assert press(home).status_code == 204 and len(home.placed) == 1


def test_that_yes_is_one_write_so_no_half_of_it_can_be_saved(home, monkeypatch):
    writes, send = [], store._send

    async def watched(method, table, **rest):
        if (method, table) == ("PATCH", "people"):
            writes.append(rest["json"])
        return await send(method, table, **rest)

    monkeypatch.setattr(store, "_send", watched)
    assert say_yes(home) == 204
    (only,) = writes
    assert only["consent_at"] == only["phone_told_at"] == home.kamla["phone_told_at"]


@pytest.mark.parametrize("taken_back", [True, False])
def test_a_later_yes_to_links_only_ends_it(home, taken_back):
    say_yes(home)
    if taken_back:
        assert home.meera.delete(path(home, "/consent")).status_code == 204
        assert press(home).json()["detail"] == "no_consent"
    assert say_yes(home, "/consent") == 204
    assert press(home).json()["detail"] == NoRing.NOT_TOLD and not home.placed


def test_this_yes_goes_by_the_rules_of_every_yes(home):
    home.kamla["stopped_at"] = ago(hours=1)
    assert say_yes(home) == 409
    assert home.kamla["phone_told_at"] is None and home.kamla["stopped_at"]
    refused = home.meera.post(path(home, "/phone-ring/yes"), json={"agreed": False})
    assert refused.status_code == 422


@pytest.mark.parametrize(("change", "value"), [("is_adult", False), ("language", "ta")])
def test_nobody_is_asked_for_what_cannot_happen(home, change, value):
    home.kamla[change] = value
    assert look(home)["asks"] is False
    assert say_yes(home) == 404 and home.kamla["phone_told_at"] is None


def test_only_where_the_user_can_ring_phones_does_the_message_speak_of_it(home, monkeypatch):
    nothing = {"on": False, "asks": False, "cannot": None, "state": None, "number": False}
    other = home.account("Tara")
    theirs = home.person(other, "Asha", consent_at=ago(days=3))
    assert other.get(f"/api/people/{theirs['id']}/phone-ring").json() == nothing
    assert other.post(f"/api/people/{theirs['id']}/phone-ring/yes", **SAID_YES).status_code == 404
    monkeypatch.delenv("RING_OUT")
    assert look(home) == nothing and say_yes(home) == 404


def test_before_the_migration_no_phone_rings_and_calls_by_link_go_on(home):
    del home.kamla["phone_told_at"]
    assert look(home) == {
        "on": False,
        "asks": False,
        "cannot": None,
        "state": None,
        "number": False,
    }
    assert press(home).status_code == say_yes(home) == 404
    assert not home.placed
    assert say_yes(home, "/consent") == 204


def test_only_who_can_have_phones_rung_makes_the_page_ask(home, monkeypatch):
    """`rings_phones` comes with what every page knows of the user, so nobody else asks for more."""
    assert home.meera.get("/api/me").json()["rings_phones"] is True
    assert home.account("Tara").get("/api/me").json()["rings_phones"] is False
    monkeypatch.delenv("RING_OUT")
    assert home.meera.get("/api/me").json()["rings_phones"] is False


def test_the_migration_makes_no_old_yes_count():
    made = " ".join(
        line for line in MIGRATION.read_text("utf-8").splitlines() if not line.startswith("--")
    )
    assert made.startswith("set lock_timeout = '5s';")
    assert "people add column phone_told_at timestamptz;" in made
    assert "phone_rings add column checked_at timestamptz;" in made
    assert "default" not in made and "update" not in made


# --- when nobody knows what was said


def rang(home) -> None:
    say_yes(home)
    assert press(home).status_code == 204


def calls(home) -> list[dict]:
    return [each for each in home.db.rows("calls") if each["person_id"] == home.kamla["id"]]


def missing_outcome(_home):
    pass


def missing_words(home):
    outcome(home, [])


def missing_part(home):
    outcome(home, [HELLO, THEIRS, {"role": "user", "en_text": None}])


def missing_role(home):
    outcome(home, [HELLO, THEIRS, {"role": "caller", "en_text": "Do not call me again"}])


def missing_role_alone(home):
    outcome(home, [HELLO, {"role": "caller", "en_text": "Do not call me again"}])


def missing_check(home):
    home.heard = phone_line.Unchecked()
    outcome(home, [HELLO, THEIRS])


UNCLEAR = [
    missing_outcome,
    missing_words,
    missing_part,
    missing_role,
    missing_role_alone,
    missing_check,
]


@pytest.mark.parametrize("how", UNCLEAR)
def test_their_phone_waits_until_the_user_has_asked_them(home, how):
    rang(home)
    how(home)
    a_day_later(home)
    assert look(home)["cannot"] == NoRing.NOT_CHECKED
    assert press(home).json()["detail"] == NoRing.NOT_CHECKED and len(home.placed) == 1
    # Nobody claims that they asked us to stop, so calls by link go on.
    assert home.kamla["stop_heard_at"] is None and home.kamla["stopped_at"] is None
    assert home.meera.get(path(home)).json()["cannot_ring"] is None
    assert say_yes(home) == 204
    assert look(home)["cannot"] is None
    assert press(home).status_code == 204 and len(home.placed) == 2


@pytest.mark.parametrize(
    ("status", "turns"),
    [
        ("connected", [HELLO, THEIRS]),
        ("connected", [HELLO]),  # they said nothing
        ("no_answer", None),
        ("busy", None),
        ("failed", None),
    ],
)
def test_a_call_that_we_know_about_pauses_nothing(home, status, turns):
    rang(home)
    outcome(home, turns, status)
    a_day_later(home)
    assert look(home)["cannot"] is None
    assert press(home).status_code == 204 and len(home.placed) == 2


def test_a_stop_is_a_stop_and_no_question(home):
    rang(home)
    home.heard = {Event.STOP}
    outcome(home, [HELLO, THEIRS])
    assert home.kamla["stopped_at"]
    a_day_later(home)
    assert look(home)["cannot"] == "stopped" and say_yes(home) == 409


def test_a_stop_that_comes_after_the_new_yes_still_counts(home):
    """The outcome can reach us late, when the user has asked them already."""
    rang(home)
    a_day_later(home)
    assert say_yes(home) == 204
    home.heard = {Event.STOP}
    outcome(home, [HELLO, THEIRS])
    assert home.kamla["stopped_at"] and press(home).json()["detail"] == "stopped"


def test_an_emergency_is_alerted_first_also_when_words_are_missing(home):
    rang(home)
    home.heard = {Event.EMERGENCY}
    outcome(home, [HELLO, THEIRS, {"role": "user", "en_text": ""}])
    ((name, note, _),) = home.told
    assert (name, note["kind"], note["name"]) == ("Meera", "emergency", "Kamla")
    a_day_later(home)
    assert look(home)["cannot"] == NoRing.NOT_CHECKED


def test_a_database_that_fails_at_the_end_leaves_the_call_unchecked(home, monkeypatch):
    rang(home)

    async def down(_call_id):
        raise store.StoreError("GET calls: HTTP 500")

    monkeypatch.setattr(api.rings, "was_checked", down)
    outcome(home, [HELLO, THEIRS])
    a_day_later(home)
    assert look(home)["cannot"] == NoRing.NOT_CHECKED


GAP = {"role": "user", "en_text": None}
STOP = {"role": "user", "en_text": "Do not call me again"}


@pytest.fixture
def read(home, monkeypatch) -> list[list[str]]:
    """What was looked at for a stop, one list for each time. A stop is found only in its words."""
    every = []

    async def said(_sarvam, talk):
        every.append([turn.text for turn in talk.turns if turn.by_person])
        if isinstance(home.heard, Exception):
            raise home.heard
        return home.heard | ({Event.STOP} if STOP["en_text"] in every[-1] else set())

    monkeypatch.setattr(phone_line, "_said", said)
    return every


def test_a_stop_that_only_the_second_delivery_brings_counts(home, read):
    rang(home)
    outcome(home, [HELLO, THEIRS, GAP])
    assert not home.kamla["stopped_at"]
    outcome(home, [HELLO, THEIRS, STOP])
    assert read == [["Tomorrow"], ["Tomorrow", STOP["en_text"]]]
    assert home.kamla["stopped_at"]
    assert len(calls(home)) == 1


def test_an_emergency_that_only_the_second_delivery_brings_is_alerted(home, read):
    rang(home)
    outcome(home, [HELLO, THEIRS, GAP])
    already, before = len(home.told), calls(home)[0]["recap"]
    home.heard = {Event.EMERGENCY}
    outcome(home, [HELLO, THEIRS, {"role": "user", "en_text": "I have chest pain"}])
    ((name, note, _),) = home.told[already:]
    assert (name, note["kind"], note["name"]) == ("Meera", "emergency", "Kamla")
    assert calls(home)[0]["outcome"] == "emergency"
    assert calls(home)[0]["recap"] == before  # the user was told of it already


def test_the_call_counts_as_checked_only_once_all_their_words_were_read(home, read):
    rang(home)
    outcome(home, [HELLO, THEIRS, GAP])
    (row,) = home.db.rows("phone_rings")
    assert row["checked_at"] is None
    home.heard = phone_line.Unchecked()
    outcome(home, [HELLO, THEIRS, THEIRS])
    assert row["checked_at"] is None
    home.heard = set()
    outcome(home, [HELLO, THEIRS, THEIRS])
    assert row["checked_at"] and len(read) == 3
    outcome(home, [HELLO, THEIRS, THEIRS])  # and once more, which costs nothing
    assert len(read) == 3


@pytest.mark.parametrize("sure", [True, False])
def test_what_a_look_that_failed_did_find_still_counts(home, read, sure):
    rang(home)
    outcome(home, [HELLO, THEIRS, GAP])
    already = len(home.told)
    home.heard = phone_line.Unchecked({Event.STOP, Event.EMERGENCY}, sure)
    outcome(home, [HELLO, THEIRS, THEIRS])
    assert [note["kind"] for _, note, _ in home.told[already:]] == ["emergency"]
    assert bool(home.kamla["stopped_at"]) is sure
    assert bool(home.kamla["stop_heard_at"]) is not sure  # nobody is sure, so it only pauses
    assert home.db.rows("phone_rings")[0]["checked_at"] is None


def test_a_later_delivery_without_their_words_does_not_make_it_checked(home, read):
    rang(home)
    home.heard = phone_line.Unchecked()
    outcome(home, [HELLO, STOP])
    outcome(home, [HELLO])
    (row,) = home.db.rows("phone_rings")
    assert row["checked_at"] is None
    a_day_later(home)
    assert look(home)["cannot"] == NoRing.NOT_CHECKED


def test_a_second_webhook_that_was_left_on_does_not_mark_it_as_checked(home, read):
    """`/api/line/done` can't say whether words are missing, so the outcome has to come too."""
    rang(home)
    (row,) = home.db.rows("phone_rings")
    ring = module.asyncio.run(api.rings.find(UUID(row["id"])))
    tasks = module.BackgroundTasks()
    module.asyncio.run(api.they_spoke(ring, "call-9", [(True, "Tomorrow")], tasks))
    module.asyncio.run(tasks())
    assert row["checked_at"] is None and len(read) == 1
    outcome(home, [HELLO, THEIRS])
    assert row["checked_at"] and len(read) == 2


# --- the rules alone


def test_the_pause_starts_only_when_nothing_can_come_any_more():
    at = NOON
    for state in ("ringing", "connected"):
        assert not is_unclear(state, None, at, at + HEARD_WITHIN)
        assert is_unclear(state, None, at, at + HEARD_WITHIN + timedelta(seconds=1))
    assert not is_unclear("connected", at, at, at + DAY)
    for state in ("no_answer", "busy", "failed"):
        assert not is_unclear(state, None, at, at + DAY)


def test_what_the_user_can_put_right_is_said_at_any_hour():
    who, night = person(phone_ending="1234"), NOON.replace(hour=23)
    assert why_not_ring(who, night, told_at=None) == NoRing.NOT_TOLD
    assert why_not_ring(who, night, told_at=NOON) is None
    assert why_not_ring(who, NOON, told_at=NOON) is None


def test_it_is_offered_only_in_a_language_that_the_ai_rings_in():
    assert [each for each in Language if is_offered(person(language=each))] == [
        each for each in Language if each in OPENING
    ]


# --- someone who has an account


@pytest.fixture
def linked(home):
    """Kamla has an account now, and accepted Meera's invite a moment ago."""
    home.theirs = home.account("Kamla")
    home.kamla |= {"consent_at": None, "relation": "aunt"}
    answer = accept(home.theirs, invite(home.meera, home.kamla))
    assert answer.status_code == 200, answer.text
    home.told.clear()
    return home


def their_row(home) -> dict:
    """What Kamla's own space holds about Meera."""
    mine = home.user(home.meera)["id"]
    return next(row for row in home.db.rows("people") if row.get("linked_user_id") == mine)


def test_their_account_is_no_yes_to_their_ordinary_phone(linked):
    seen = {"on": True, "asks": False, "cannot": NoRing.NOT_TOLD, "state": None, "number": False}
    assert look(linked) == seen
    assert press(linked).json()["detail"] == NoRing.NOT_TOLD and not linked.placed


def test_with_that_yes_it_rings_and_the_connection_stays_as_it_was(linked):
    before = dict(linked.kamla)
    other_side = [dict(row) for row in linked.db.rows("people") if row is not linked.kamla]
    assert say_yes(linked) == 204
    changed = {key for key, value in linked.kamla.items() if value != before.get(key)}
    assert changed == {"phone_told_at"}
    assert other_side == [row for row in linked.db.rows("people") if row is not linked.kamla]
    assert look(linked)["cannot"] is None
    assert press(linked).status_code == 204 and len(linked.placed) == 1


def test_their_hours_count_and_show_only_after_a_press(linked, monkeypatch):
    say_yes(linked)
    monkeypatch.setattr(rules, "in_calling_hours", IN_HOURS)
    linked.user(linked.theirs)["ring_hours"] = NEVER
    seen = look(linked)
    assert seen["cannot"] is None and "hours" not in json.dumps(seen)
    refused = press(linked)
    assert (refused.status_code, refused.json()["detail"]) == (409, "silent")
    assert not linked.placed and not linked.db.rows("phone_rings")  # the day's try is still there


@pytest.mark.parametrize("hours", [None, NEVER])
def test_once_nothing_can_ring_the_answer_does_not_tell_their_hours(linked, monkeypatch, hours):
    say_yes(linked)
    monkeypatch.setattr(rules, "in_calling_hours", IN_HOURS)
    linked.user(linked.theirs)["ring_hours"] = hours

    async def full(_kind, _user, **_):
        return limits.TooMany.YOURS

    monkeypatch.setattr(store, "use", full)
    monkeypatch.setattr(store, "used_up", full)
    refused = press(linked)
    assert (refused.status_code, refused.json()["detail"]) == (429, limits.TooMany.YOURS)
    assert not linked.placed and not linked.db.rows("phone_rings")


def test_who_they_are_is_filled_in_before_any_yes(linked):
    """Picked from the contacts: the time zone is still only a guess."""
    linked.kamla["relation"] = ""
    assert say_yes(linked) == 409 and linked.kamla["phone_told_at"] is None


def test_an_emergency_on_that_call_is_alerted(linked):
    say_yes(linked)
    press(linked)
    linked.heard = {Event.EMERGENCY}
    outcome(linked, [HELLO, THEIRS])
    ((name, note, _),) = linked.told
    assert (name, note["kind"], note["name"]) == ("Meera", "emergency", "Kamla")
    assert linked.kamla["stopped_at"] is None


def test_a_stop_that_is_read_late_still_ends_it_for_both(linked):
    say_yes(linked)
    press(linked)
    linked.heard = phone_line.Unchecked("no answer")
    outcome(linked, [HELLO, THEIRS])
    assert linked.kamla["stopped_at"] is None
    linked.heard = {Event.STOP}
    outcome(linked, [HELLO, THEIRS])
    assert linked.kamla["stopped_at"] and their_row(linked)["stopped_at"]


def test_once_their_account_is_gone_that_yes_is_over(linked):
    say_yes(linked)
    asyncio.run(accounts.leave_all(linked.user(linked.theirs)["id"]))
    assert linked.kamla["linked_user_id"] is None
    assert press(linked).json()["detail"] == rules.Refusal.NO_CONSENT and not linked.placed


def test_when_either_ends_the_connection_that_yes_is_over(linked):
    say_yes(linked)
    ended = linked.theirs.delete(f"/api/people/{their_row(linked)['id']}/connection")
    assert ended.status_code == 204
    assert press(linked).status_code == 409 and not linked.placed
    assert say_yes(linked) == 409
    # Connected again: a new yes to the app, and none to their ordinary phone.
    again = accept(linked.theirs, invite(linked.meera, linked.kamla))
    assert again.status_code == 200, again.text
    assert look(linked)["cannot"] == NoRing.NOT_TOLD


def test_a_stop_on_that_call_ends_it_for_both(linked):
    say_yes(linked)
    press(linked)
    linked.heard = {Event.STOP}
    outcome(linked, [HELLO, THEIRS])
    assert linked.kamla["stopped_at"] and their_row(linked)["stopped_at"]
    assert press(linked).status_code == 409 and say_yes(linked) == 409
    assert len(linked.placed) == 1


def test_after_a_call_nobody_could_check_a_new_yes_ends_the_pause(linked):
    say_yes(linked)
    press(linked)
    outcome(linked, [])
    a_day_later(linked)
    assert look(linked)["cannot"] == NoRing.NOT_CHECKED
    connected_at = linked.kamla["consent_at"]
    assert say_yes(linked) == 204
    assert look(linked)["cannot"] is None and linked.kamla["consent_at"] == connected_at


def test_a_stop_we_heard_is_settled_before_anything_about_their_phone(linked):
    linked.kamla["stop_heard_at"] = ago(minutes=1)
    assert say_yes(linked) == 409 and linked.kamla["phone_told_at"] is None
