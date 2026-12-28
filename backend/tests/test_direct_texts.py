"""Texts between two accounts: who may write, what each may see, and that nobody else ever does."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import notify, push, rings, store
from elefonto.config import ROOT
from elefonto.core import chat, kept_words, limits
from elefonto.core.language import Language
from elefonto.sarvam import prism, translate, voice
from elefonto.stores import direct_texts as kept

from .test_chat import ago
from .world import ANDROID, LOCK, NEVER, ZONE

SECRET = "Saffron laddoos are under the bed"
NO = "no_consent"


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)


@pytest.fixture
def shown(monkeypatch):
    """The lines on Android phones."""
    lines = []

    async def show(tokens, notice):
        lines.extend((token, notice) for token in tokens)
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    return lines


def page(person: dict) -> str:
    return f"/api/people/{person['id']}/chat"


def write(client, person: dict, text=SECRET, text_id=None):
    sent = {"id": str(text_id or uuid4()), "text": text}
    return client.post(f"{page(person)}/texts", json=sent)


def new(client, person: dict, **query):
    return client.get(f"{page(person)}/texts", params=query)


def entries(client, person: dict) -> list[dict]:
    answer = client.get(page(person), params={"timezone": ZONE})
    assert answer.status_code == 200, answer.text
    return [one for one in answer.json()["entries"] if one["kind"] == "text"]


def seen(client, person: dict) -> list[tuple]:
    return [(one["text"], one["mine"]) for one in entries(client, person)]


def why(answer) -> tuple:
    return answer.status_code, answer.json()["detail"]


# --- there and back


def test_each_has_it_in_their_own_chat_exactly_as_it_was_typed(two):
    one, other, mine, theirs = two
    text = "  कल <b>लड्डू</b> [2]\nwww.example.com  "
    made = write(one, mine, text)
    assert made.status_code == 201
    assert write(other, theirs, "Yes!").status_code == 201
    assert seen(one, mine) == [(text, True), ("Yes!", False)]
    assert seen(other, theirs) == [(text, False), ("Yes!", True)]
    assert [one["text"] for one in new(other, theirs).json()] == [text, "Yes!"]


def test_an_answer_says_nothing_about_the_other_one(two, world):
    """No "read", no "delivered", no hours, and the same answer whatever they chose."""
    one, other, mine, _ = two
    world.phone(other)
    world.user(other)["ring_hours"] = NEVER
    quiet = write(one, mine).json()
    entries(other, two[3])  # they read it
    world.user(other)["ring_hours"] = None
    assert set(quiet) == {"kind", "at", "id", "text", "mine"} == set(write(one, mine).json())
    assert all(set(each) == set(quiet) for each in entries(one, mine) + new(one, mine).json())


def test_an_open_page_gets_what_is_new_and_a_late_one_too(two, world):
    one, other, mine, theirs = two
    write(one, mine, "Old")
    for row in world.db.rows("direct_texts"):
        row["created_at"] = ago(minutes=5)
    last = entries(other, theirs)[-1]["at"]
    write(one, mine, "New")
    assert [each["text"] for each in new(other, theirs, after=last).json()] == ["Old", "New"]
    just = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    assert [each["text"] for each in new(other, theirs, after=just).json()] == ["New"]
    assert new(other, theirs, after="2026-12-28T05:00:00").status_code == 422  # whose clock?


def test_a_text_sent_twice_arrives_once_and_tells_them_once(two, world):
    one, other, mine, theirs = two
    text_id = uuid4()
    first, second = (write(one, mine, text_id=text_id) for _ in range(2))
    assert first.status_code == second.status_code == 201 and first.json() == second.json()
    assert seen(one, mine) == [(SECRET, True)] and seen(other, theirs) == [(SECRET, False)]
    assert len(world.told) == 1
    assert sum(row["kind"] == "direct_text" for row in world.db.rows("usage")) == 1


def test_two_at_the_same_moment_are_one_too(two, world):
    one, other, mine, theirs = two
    me = kept.Side(world.user(one)["id"], mine["id"])
    them = kept.Side(world.user(other)["id"], theirs["id"])
    text_id = uuid4()

    async def both():
        return [await kept.add(me, them, text_id, SECRET) for _ in range(2)]

    assert asyncio.run(both()) == [True, False]  # so they are told once
    assert seen(other, theirs) == [(SECRET, False)]


def test_the_other_one_may_use_the_same_id(two):
    one, other, mine, theirs = two
    text_id = uuid4()
    write(one, mine, "Mine", text_id)
    write(other, theirs, "Theirs", text_id)
    assert seen(one, mine) == [("Mine", True), ("Theirs", False)]


@pytest.mark.parametrize("wrong", ["", " \n ", "a\0b", "x" * (chat.LONGEST + 1)])
def test_an_empty_or_too_long_text_is_refused(two, world, wrong):
    one, _, mine, _ = two
    assert write(one, mine, wrong).status_code == 422
    assert world.db.rows("direct_texts") == []


# --- who may write


def test_ending_the_connection_ends_texts_at_once_for_both(two, world):
    one, other, mine, theirs = two
    write(one, mine)
    assert other.delete(f"/api/people/{theirs['id']}/connection").status_code == 204
    assert why(write(one, mine)) == why(write(other, theirs)) == (409, "stopped")
    assert len(world.db.rows("direct_texts")) == 2 and len(world.told) == 1
    # What was written stays with each until they delete it.
    assert seen(one, mine) == [(SECRET, True)] and seen(other, theirs) == [(SECRET, False)]


@pytest.mark.parametrize(
    ("whose", "changed", "reason"),
    [
        ("mine", {"is_adult": False}, "adults_only"),
        ("mine", {"stopped_at": ago(days=1)}, "stopped"),
        ("mine", {"stop_heard_at": ago(days=1)}, "may_have_stopped"),
        ("mine", {"consent_at": None}, NO),
        ("mine", {"linked_user_id": None}, NO),
        # What the other one decided is never told apart from "not connected".
        ("theirs", {"is_adult": False}, NO),
        ("theirs", {"stopped_at": ago(days=1)}, NO),
        ("theirs", {"stop_heard_at": ago(days=1)}, NO),
        ("theirs", {"consent_at": None}, NO),
        ("theirs", {"linked_user_id": None}, NO),
    ],
)
def test_only_two_adults_who_are_still_connected(two, world, whose, changed, reason):
    one, _, mine, theirs = two
    (mine if whose == "mine" else theirs).update(changed)
    assert why(write(one, mine)) == (409, reason)
    assert world.db.rows("direct_texts") == world.told == []


def test_someone_without_an_account_gets_a_link_as_before(two, world):
    one, *_ = two
    mother = world.person(one, "Mammi", consent_at=ago(days=9))
    assert why(write(one, mother)) == (409, NO)
    assert world.db.rows("direct_texts") == []


def test_a_visitor_without_an_account_can_write_to_nobody(two, world):
    _, _, mine, _ = two
    visitor = world.browser()
    assert write(visitor, mine).status_code == 401
    visitor.post("/api/visit", json={})
    assert write(visitor, mine).status_code in (403, 404)
    assert world.db.rows("direct_texts") == []


def test_a_stranger_reaches_nothing_by_any_id(two, world):
    one, other, mine, theirs = two
    write(one, mine)
    rows = {row["mine"]: row for row in world.db.rows("direct_texts")}
    stranger = world.account("Someone else")
    row = world.person(stranger, "Didi", consent_at=ago(days=1))
    for person in (mine, theirs):
        at = page(person)
        for answer in (
            write(stranger, person),
            new(stranger, person),
            stranger.get(at, params={"timezone": ZONE}),
            stranger.delete(at),
            *(stranger.delete(f"{at}/texts/{one['id']}") for one in rows.values()),
        ):
            assert answer.status_code == 404
    # Nor by one of their own people, or by saying that they are connected.
    for one_row in rows.values():
        stranger.delete(f"{page(row)}/texts/{one_row['id']}")
    row["linked_user_id"] = world.user(one)["id"]
    assert why(write(stranger, row)) == (409, NO)
    # Nor does one of the two reach the other one's copy.
    assert one.delete(f"{page(mine)}/texts/{rows[False]['id']}").status_code == 204
    assert one.delete(f"{page(theirs)}/texts/{rows[False]['id']}").status_code == 404
    assert seen(one, mine) == [(SECRET, True)] and seen(other, theirs) == [(SECRET, False)]


# --- the switches and the limit


def test_switched_off_by_the_owner_nothing_new_is_written_and_the_rest_stays(two, world):
    one, other, mine, theirs = two
    write(one, mine)
    world.db._add("service_settings", {"key": "feature:chat", "is_on": False}, "", {})
    from elefonto import switches

    switches.forget()
    assert write(one, mine).status_code == write(other, theirs).status_code == 404
    assert seen(other, theirs) == [(SECRET, False)] and len(new(other, theirs).json()) == 1
    assert other.delete(page(theirs)).status_code == 204
    assert seen(other, theirs) == []


@pytest.mark.parametrize("off", ["CHAT", "WORDS_KEY"])
def test_without_the_setting_or_the_key_there_is_none(two, world, monkeypatch, off):
    one, _, mine, _ = two
    monkeypatch.delenv(off)
    world.db.asked.clear()
    assert write(one, mine).status_code == new(one, mine).status_code == 404
    assert one.get("/api/messages/answers").json() == []
    assert "direct_texts" not in {table for table, _ in world.db.asked}


def test_the_daily_limit_holds_for_accounts(two, world, monkeypatch):
    one, other, mine, theirs = two
    monkeypatch.setitem(limits._A_DAY, limits.Kind.DIRECT_TEXT, (2, 100))
    assert [write(one, mine).status_code for _ in range(3)] == [201, 201, 429]
    assert write(other, theirs).status_code == 201  # each has their own
    assert len(seen(other, theirs)) == 3


# --- what the other one is told


def test_they_are_told_who_and_never_what(two, world, shown):
    one, other, mine, theirs = two
    world.phone(other)
    world.user(other)["language"] = "ta"
    write(one, mine)
    [(name, note, _)] = world.told
    assert (name, note["kind"], note["name"]) == ("Tara", "wrote", theirs["name"])
    assert note["open"] == f"/people/{theirs['id']}"
    [(token, notice)] = shown
    assert (token, notice.title) == (ANDROID, theirs["name"])
    assert notice.body == rings.WROTE[Language.TAMIL] and notice.opens == note["open"]
    assert notice.replaces and not notice.urgent
    assert world.pushed == []  # never a ring
    assert "Saffron" not in repr(world.told) + repr(shown)


@pytest.mark.parametrize("hours", [NEVER, {"mon": "nonsense"}])
def test_outside_their_hours_nothing_disturbs_them_and_it_is_on_today(two, world, shown, hours):
    one, other, mine, theirs = two
    world.phone(other)
    world.user(other)["ring_hours"] = hours
    assert write(one, mine).status_code == 201
    assert world.told == shown == []
    [found] = other.get("/api/messages/answers").json()
    assert found == {"person_id": theirs["id"], "name": theirs["name"], "urgent": False} | {
        "wrote": True
    }


def test_someone_who_chose_no_hours_is_told_at_any(two, world):
    one, other, mine, _ = two
    world.user(other)["ring_hours"] = None
    write(one, mine)
    assert len(world.told) == 1


def test_today_shows_it_until_they_write_back_or_talk_or_two_days_are_over(two, world):
    one, other, mine, theirs = two
    waits = lambda: len(other.get("/api/messages/answers").json())
    write(one, mine)
    assert waits() == 1 and one.get("/api/messages/answers").json() == []
    theirs["last_talked_at"] = datetime.now(UTC).isoformat()
    assert waits() == 0
    write(one, mine)
    assert waits() == 1
    write(other, theirs, "Yes")
    assert waits() == 0
    write(one, mine)
    for row in world.db.rows("direct_texts"):
        row["created_at"] = ago(days=3)
    assert waits() == 0


# --- deleting


def test_deleting_one_takes_away_only_ones_own_copy(two):
    one, other, mine, theirs = two
    write(one, mine, "First")
    write(one, mine, "Second")
    gone = entries(one, mine)[0]["id"]
    assert one.delete(f"{page(mine)}/texts/{gone}").status_code == 204
    assert seen(one, mine) == [("Second", True)]
    assert seen(other, theirs) == [("First", False), ("Second", False)]


def test_deleting_the_whole_chat_takes_links_and_answers_too_but_nothing_of_the_other(two, world):
    one, other, mine, theirs = two
    write(one, mine)
    mother = world.person(one, "Mammi", consent_at=ago(days=9))
    for person in (mine, mother):
        row = {"person_id": person["id"], "language": "hi", "wrote": "a", "says": "a"}
        world.db._add("messages", row | {"code_key": str(person["id"])}, "", {})
    world.db._add("talks", {"person_id": mine["id"], "talked_at": ago(days=1)}, "", {})
    assert one.delete(page(mine)).status_code == 204
    shown = one.get(page(mine), params={"timezone": ZONE}).json()["entries"]
    assert [each["kind"] for each in shown] == ["talked"]  # that is no text
    assert [row["person_id"] for row in world.db.rows("messages")] == [mother["id"]]
    assert seen(other, theirs) == [(SECRET, False)]


@pytest.mark.parametrize("what", ["the person", "the account"])
def test_they_go_with_the_person_and_with_the_account(two, world, what):
    one, other, mine, theirs = two
    write(one, mine)
    if what == "the person":
        assert one.delete(f"/api/people/{mine['id']}").status_code == 204
    else:
        asyncio.run(store.forget_user(world.user(one)["id"]))
    assert [row["person_id"] for row in world.db.rows("direct_texts")] == [theirs["id"]]
    assert seen(other, theirs) == [(SECRET, False)]
    assert write(other, theirs).status_code == 409


def test_nothing_ends_by_itself(two, world, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "timer")
    one, _, mine, _ = two
    write(one, mine)
    for row in world.db.rows("direct_texts"):
        row["created_at"] = ago(days=900)
    timer = {"Authorization": "Bearer timer"}
    assert world.browser().get("/api/clean-up", headers=timer).status_code == 200
    assert seen(one, mine) == [(SECRET, True)]


# --- nobody else reads it


def test_no_model_no_log_and_no_address_ever_gets_one(two, world, monkeypatch, caplog):
    async def never(*_given, **_more):
        raise AssertionError("no AI may be asked for this")

    for where, name in (
        (prism, "ask_safely"),
        (translate, "message"),
        (translate, "into"),
        (voice, "companion_clip"),
    ):
        monkeypatch.setattr(where, name, never)
    monkeypatch.setattr(voice, "client", never)
    caplog.set_level(logging.DEBUG)
    one, other, mine, theirs = two
    write(one, mine)
    entries(other, theirs)
    new(other, theirs)
    write(one, mine, SECRET + "\0")  # refused
    theirs["stopped_at"] = ago(days=1)
    write(one, mine)
    assert "Saffron" not in caplog.text
    assert "Saffron" not in repr(world.db.asked)
    for client, person in ((one, mine), (other, theirs)):
        for path in ("/api/me", "/api/today", "/api/month", f"/api/people/{person['id']}"):
            assert "Saffron" not in client.get(path).text


def test_each_copy_is_locked_with_the_key_of_whose_it_is(two, world):
    one, other, mine, _ = two
    write(one, mine)
    assert "Saffron" not in json.dumps(world.db.tables, default=str)
    rows = {row["mine"]: row for row in world.db.rows("direct_texts")}
    me, them = (world.user(client)["id"] for client in (one, other))

    async def keys():
        return await kept.key_of(me), await kept.key_of(them)

    my_key, their_key = asyncio.run(keys())
    assert kept.opened(rows[True], me, my_key)["text"] == SECRET
    assert kept.opened(rows[False], them, their_key)["text"] == SECRET
    swapped = rows[True] | {"id": rows[False]["id"]}
    for row, user, key in (
        (rows[False], me, my_key),
        (swapped, me, my_key),
        (rows[True], me, None),
    ):
        with pytest.raises(store.StoreError):
            kept.opened(row, user, key)


def test_the_key_of_kept_words_is_the_same_one_and_stays(two, world):
    one, _, mine, _ = two
    me = world.user(one)["id"]
    key, locked = kept_words.new_key(me)
    row = {"user_id": me, "nonce": locked.nonce, "wrapped": locked.text}
    world.db._add("word_keys", row, "", {})
    write(one, mine)
    [there] = [one for one in world.db.rows("word_keys") if one["user_id"] == me]
    assert there["wrapped"] == locked.text and asyncio.run(kept.key_of(me)) == key


def test_the_kind_of_notification_is_known_everywhere():
    note = notify.Note(notify.Kind.WROTE)
    assert json.loads(note.payload("en"))["kind"] == "wrote"
    assert set(rings.WROTE) == set(Language)


def test_no_browser_can_reach_the_table():
    made = (ROOT / "supabase/migrations/20261228150000_direct_texts.sql").read_text("utf-8")
    assert "alter table public.direct_texts enable row level security" in made
    assert "revoke all on public.direct_texts from public, anon, authenticated" in made
    assert "create policy" not in made
    assert "unique (person_id, text_id, mine)" in made
