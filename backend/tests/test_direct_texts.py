"""Texts between two accounts: who may write, what each may see, and that nobody else ever does."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from elefonto import notify, push, rings, store
from elefonto.api import app as module
from elefonto.config import ROOT
from elefonto.core import chat, kept_words, limits
from elefonto.core.language import Language
from elefonto.sarvam import prism, translate, voice
from elefonto.stores import direct_texts as kept
from elefonto.stores import my_hours

from .test_chat import ago
from .world import ALWAYS, ANDROID, LOCK, NEVER, ZONE, accept, connect, invite

SECRET = "Saffron laddoos are under the bed"
NO = "no_consent"


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)


@pytest.fixture
def two(world):
    """Two accounts whose phones may ring at any hour. Both read of texts before they connected."""
    one = world.account("Meera", ring_hours=ALWAYS)
    other = world.account("Tara", ring_hours=ALWAYS)
    return one, other, *connect(world, one, other, texts=True)


@pytest.fixture
def before(world):
    """The same two, connected before there were texts."""
    one = world.account("Meera", ring_hours=ALWAYS)
    other = world.account("Tara", ring_hours=ALWAYS)
    return one, other, *connect(world, one, other)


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


def chat_of(client, person: dict) -> dict:
    return client.get(page(person), params={"timezone": ZONE}).json()


def waiting(client) -> list[str]:
    """Who stands on Today."""
    return [one["name"] for one in client.get("/api/messages/answers").json()]


def look_at(client, person: dict):
    """What the page does once the chat is on the screen."""
    ids = [one["id"] for one in entries(client, person) if not one["mine"]]
    return client.post(f"{page(person)}/texts/seen", json={"ids": ids})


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
    one, other, mine, theirs = two
    world.phone(other)
    world.user(other)["ring_hours"] = NEVER
    quiet = write(one, mine).json()
    before = one.get(page(mine), params={"timezone": ZONE}).content, new(one, mine).content
    assert look_at(other, theirs).status_code == 204
    assert before == (
        one.get(page(mine), params={"timezone": ZONE}).content,
        new(one, mine).content,
    )
    world.user(other)["ring_hours"] = None
    known = {"kind", "at", "id", "text", "mine", "broken"}
    assert set(quiet) == known == set(write(one, mine).json())
    assert all(set(each) == known for each in entries(one, mine) + new(one, mine).json())


def test_the_answer_is_out_before_their_hours_and_phones_are_looked_up(two, world, monkeypatch):
    """Else how long it takes would tell the sender about them."""
    one, _, mine, _ = two
    happened = []

    async def read(user_id):
        happened.append("their hours")
        return await real(user_id)

    async def watched(scope, receive, send):
        async def out(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                happened.append("the answer")

        await module.app(scope, receive, out)

    real = my_hours.read
    monkeypatch.setattr(my_hours, "read", read)
    watching = TestClient(watched, base_url=str(one.base_url), cookies=one.cookies)
    assert write(watching, mine).status_code == 201
    assert happened == ["the answer", "their hours"] and len(world.told) == 1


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


def test_two_at_the_same_moment_are_one_too(two, world, monkeypatch):
    """Both have looked and found nothing before either is saved, as after an impatient second
    press."""
    one, other, mine, theirs = two
    text_id, real = uuid4(), store._send
    write(one, mine, "The keys are there")

    async def both():
        together = asyncio.Barrier(2)

        async def send(method, table, **request):
            if (method, table) == ("POST", "direct_texts"):
                await asyncio.wait_for(together.wait(), 5)
            return await real(method, table, **request)

        monkeypatch.setattr(store, "_send", send)
        cookies = {"space": one.cookies["space"]}
        through = httpx.ASGITransport(module.app)
        address = str(one.base_url)
        async with httpx.AsyncClient(transport=through, base_url=address, cookies=cookies) as web:
            sent = {"id": str(text_id), "text": SECRET}
            return await asyncio.gather(*(web.post(f"{page(mine)}/texts", json=sent) for _ in "ab"))

    first, second = asyncio.run(both())
    monkeypatch.setattr(store, "_send", real)
    assert (first.status_code, second.status_code) == (201, 201) and first.json() == second.json()
    assert seen(other, theirs)[1:] == [(SECRET, False)] and seen(one, mine)[1:] == [(SECRET, True)]
    assert len(world.told) == 2  # the first text, and this one once


def test_one_that_arrived_is_known_after_the_switch_went_off(two, world):
    """The page didn't hear the first answer, and sends it again."""
    one, _, mine, _ = two
    text_id = uuid4()
    first = write(one, mine, text_id=text_id)
    world.db._add("service_settings", {"key": "feature:chat", "is_on": False}, "", {})
    from elefonto import switches

    switches.forget()
    again = write(one, mine, text_id=text_id)
    assert again.status_code == 201 and again.json() == first.json()
    assert write(one, mine).status_code == 404


def test_looking_again_reads_no_key_and_no_text_while_nothing_is_new(two, world):
    one, other, mine, theirs = two
    write(one, mine, "First")
    write(one, mine, "Second")
    [first, second] = entries(other, theirs)
    have = [first["id"], second["id"]]
    world.db.asked.clear()
    assert new(other, theirs, after=second["at"], have=have).json() == []
    assert "word_keys" not in {table for table, _ in world.db.asked}
    # Only what the page names is left out: one that turned up late comes, however close it was.
    [late] = new(other, theirs, after=second["at"], have=[second["id"]]).json()
    assert late["text"] == "First"
    assert new(other, theirs, have=["nonsense"]).status_code == 422


def test_one_that_cant_be_opened_hides_none_of_the_others(two, world):
    one, other, mine, theirs = two
    write(one, mine, "First")
    write(one, mine, "Second")
    broken = next(row for row in world.db.rows("direct_texts") if not row["mine"])
    broken["ciphertext"] = "AAAA"
    row = {"person_id": theirs["id"], "language": "hi", "nonce": "AAAA", "ciphertext": "AAAA"}
    row |= {"answer_nonce": "AAAA", "answer_ciphertext": "AAAA", "answered_at": ago(days=1)}
    world.db._add("messages", row | {"code_key": "k", "created_at": ago(days=2)}, "", {})
    found = chat_of(other, theirs)
    known = [(one["kind"], one["text"], one["broken"]) for one in found["entries"]]
    assert known == [
        ("message", "", True),
        ("answer", "", True),
        ("text", "", True),
        ("text", "Second", False),
    ]
    assert found["has_texts"]
    assert [one["broken"] for one in new(other, theirs).json()] == [True, False]
    assert other.delete(f"{page(theirs)}/texts/{broken['id']}").status_code == 204
    assert [one["text"] for one in new(other, theirs).json()] == ["Second"]


def test_the_chat_says_what_deleting_all_would_take_also_from_before(two, world):
    """The newest part is full of days on which they talked."""
    one, _, mine, _ = two
    asked = lambda: [chat_of(one, mine)[name] for name in ("has_texts", "had_help")]
    for day in range(chat.PAGE + 5):
        world.db._add("talks", {"person_id": mine["id"], "talked_at": ago(days=day)}, "", {})
    assert asked() == [False, False]
    row = {"person_id": mine["id"], "language": "hi", "wrote": "a", "says": "a"}
    old = {"created_at": ago(days=90), "answered_at": ago(days=89), "answer": "b"}
    world.db._add("messages", row | old | {"code_key": "k", "urgent": True}, "", {})
    assert asked() == [True, True]
    assert {one["kind"] for one in chat_of(one, mine)["entries"]} == {"talked"}
    one.delete(page(mine))
    assert asked() == [False, False]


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


def test_a_few_accounts_cant_use_up_everyones_day(two, world, monkeypatch):
    each, everyone = limits.a_day(limits.Kind.DIRECT_TEXT)
    assert each == 200 and everyone >= 100 * each
    # More than the database gives in one answer, so nothing may count the rows it gets.
    one, other, mine, theirs = two
    monkeypatch.setattr(store, "MOST_ROWS", 3)
    monkeypatch.setitem(limits._A_DAY, limits.Kind.DIRECT_TEXT, (3, 5))
    asked = world.db.asked
    assert [write(one, mine).status_code for _ in range(4)] == [201, 201, 201, 429]
    asked.clear()
    assert [write(other, theirs).status_code for _ in range(3)] == [201, 201, 429]
    usage = [params for table, params in asked if table == "usage" and "select" in params]
    assert usage and all("user_id" in one or one["limit"] == 1 for one in usage)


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


def test_today_has_what_wasnt_seen_however_old_and_nothing_that_was(two, world):
    one, other, mine, theirs = two
    world.user(other)["ring_hours"] = NEVER  # so nothing told them
    write(one, mine)
    for row in world.db.rows("direct_texts"):
        row["created_at"] = ago(days=40)
    theirs["last_talked_at"] = datetime.now(UTC).isoformat()  # perhaps not about this
    assert waiting(other) == [theirs["name"]] and waiting(one) == []
    entries(other, theirs)  # the page was opened, but the chat is further down
    assert waiting(other) == [theirs["name"]]
    assert look_at(other, theirs).status_code == 204
    assert waiting(other) == []
    write(one, mine, "Another")
    assert waiting(other) == [theirs["name"]]


def test_the_last_one_to_write_stands_first_on_today_and_each_once(two, world):
    one, other, mine, theirs = two
    third = world.account("Rohan", ring_hours=ALWAYS)
    to_other, from_third = connect(world, third, other, texts=True)
    from_third["name"] = "Rohan"
    write(third, to_other)
    write(one, mine)
    write(one, mine)
    assert waiting(other) == [theirs["name"], "Rohan"]
    write(third, to_other)
    assert waiting(other) == ["Rohan", theirs["name"]]


def test_that_it_was_seen_stands_only_in_the_row_of_who_saw_it(two, world):
    one, other, mine, theirs = two
    write(one, mine)
    rows = {row["mine"]: row for row in world.db.rows("direct_texts")}
    # The sender can't set it: not in their own copy, and not in the other one's.
    ids = {"ids": [rows[True]["id"], rows[False]["id"]]}
    assert one.post(f"{page(mine)}/texts/seen", json=ids).status_code == 204
    assert one.post(f"{page(theirs)}/texts/seen", json=ids).status_code == 404
    assert rows[True]["seen_at"] is rows[False]["seen_at"] is None
    look_at(other, theirs)
    assert rows[False]["seen_at"] and rows[True]["seen_at"] is None
    first = rows[False]["seen_at"]
    look_at(other, theirs)
    assert rows[False]["seen_at"] == first


# --- a yes of each one's own


def state(client, person: dict) -> str:
    asked = client.get(f"{page(person)}/texts/agreed").json()["writing"]
    assert chat_of(client, person)["writing"] == asked
    return asked


def agree(client, person: dict):
    return client.post(f"{page(person)}/texts/agreed")


def test_an_old_connection_needs_a_yes_from_each_once(before, world):
    one, other, mine, theirs = before
    assert (state(one, mine), state(other, theirs)) == ("ask", "ask")
    assert why(write(one, mine)) == why(write(other, theirs)) == (409, "texts_ask")
    assert agree(one, mine).json() == {"writing": "wait"}
    assert (state(one, mine), state(other, theirs)) == ("wait", "ask")
    assert why(write(one, mine)) == (409, "texts_wait")
    assert why(write(other, theirs)) == (409, "texts_ask")
    assert world.db.rows("direct_texts") == world.told == []
    assert agree(other, theirs).json() == {"writing": "on"} == agree(other, theirs).json()
    assert state(one, mine) == "on"
    assert write(one, mine).status_code == write(other, theirs).status_code == 201


def test_each_yes_stands_in_ones_own_row(before):
    one, _other, mine, theirs = before
    agree(one, mine)
    assert mine["texts_agreed_at"] and theirs["texts_agreed_at"] is None
    assert agree(one, theirs).status_code == 404


@pytest.mark.parametrize(
    ("sender", "accepts", "states"),
    [
        (True, True, ("on", "on")),
        (True, False, ("wait", "ask")),
        (False, True, ("ask", "wait")),
        (False, False, ("ask", "ask")),
    ],
)
def test_a_new_connection_is_a_yes_only_of_who_read_of_texts(world, sender, accepts, states):
    one, other = world.account("Meera"), world.account("Tara")
    mine = world.person(one, "Didi", timezone=ZONE)
    theirs = {
        "id": accept(other, invite(one, mine, texts=sender), texts=accepts).json()["person_id"]
    }
    assert (state(one, mine), state(other, theirs)) == states
    [ready] = world.told
    assert ready[1].get("texts", False) is (sender and accepts)


def test_ready_speaks_of_writing_only_if_they_can(world, shown):
    one = world.account("Meera")
    world.phone(one)
    for texts, words in ((True, rings.READY_TO_WRITE), (False, rings.READY)):
        connect(world, one, world.account("Tara"), texts=texts)
        assert shown.pop()[1].body == words[Language.ENGLISH]
    assert set(rings.READY_TO_WRITE) == set(Language)


def test_the_page_of_an_invite_speaks_of_texts_only_while_they_can_be_written(world, monkeypatch):
    one, other = world.account("Meera"), world.account("Tara")
    code = invite(one, world.person(one, "Didi", timezone=ZONE), texts=True)
    look = lambda who: who.post("/api/connect/look", json={"code": code}).json()["texts"]
    assert look(other) is look(world.browser()) is True
    monkeypatch.delenv("CHAT")
    assert look(other) is look(world.browser()) is False


def test_an_invite_made_again_without_the_chat_says_nothing_of_texts(world, monkeypatch):
    one, other = world.account("Meera"), world.account("Tara")
    mine = world.person(one, "Didi", timezone=ZONE)
    invite(one, mine, texts=True)
    monkeypatch.delenv("CHAT")
    code = invite(one, mine)
    monkeypatch.setenv("CHAT", "1")
    accept(other, code, texts=True)
    assert state(one, mine) == "ask"


@pytest.mark.parametrize("chat_is_on", [True, False])
def test_ending_the_connection_takes_both_yeses_back(two, monkeypatch, chat_is_on):
    one, other, mine, theirs = two
    if not chat_is_on:
        monkeypatch.delenv("CHAT")
    assert other.delete(f"/api/people/{theirs['id']}/connection").status_code == 204
    if chat_is_on:
        assert mine["texts_agreed_at"] is theirs["texts_agreed_at"] is None
    assert accept(other, invite(one, mine)).status_code == 200  # neither read of texts
    monkeypatch.setenv("CHAT", "1")
    assert (state(one, mine), state(other, theirs)) == ("ask", "ask")
    assert why(write(one, mine)) == (409, "texts_ask")


def heard_a_stop(person: dict, **since) -> datetime:
    said_at = datetime.now(UTC) - timedelta(**since)
    asyncio.run(store.may_have_stopped(person["id"], said_at))
    return said_at


def test_asking_after_a_stop_we_heard_leaves_the_yes_to_texts(two):
    one, other, mine, theirs = two
    # They were connected before that call.
    mine["consent_at"] = mine["texts_agreed_at"] = ago(days=9)
    said_at = heard_a_stop(mine, hours=1)
    assert mine["stop_heard_at"]
    assert one.post(f"/api/people/{mine['id']}/consent", json={"agreed": True}).status_code == 204
    assert mine["stop_heard_at"] is None
    assert (state(one, mine), state(other, theirs)) == ("on", "on")
    assert write(one, mine).status_code == write(other, theirs).status_code == 201
    # The same call can reach us again. The user has asked about it, so it must not count twice.
    asyncio.run(store.may_have_stopped(mine["id"], said_at))
    assert mine["stop_heard_at"] is None


def test_asking_after_a_stop_is_no_yes_to_texts(before):
    one, other, mine, theirs = before
    agree(other, theirs)
    mine["consent_at"], mine["texts_agreed_at"] = ago(days=2), ago(days=9)  # of an earlier one
    heard_a_stop(mine, hours=1)
    assert one.post(f"/api/people/{mine['id']}/consent", json={"agreed": True}).status_code == 204
    assert (state(one, mine), state(other, theirs)) == ("ask", "wait")


def test_an_account_that_goes_leaves_no_yes(two, world):
    one, other, _mine, theirs = two
    asyncio.run(store.forget_user(world.user(one)["id"]))
    assert theirs["texts_agreed_at"] is None and chat_of(other, theirs)["writing"] is None


def test_without_the_chat_no_new_column_is_touched(world, monkeypatch):
    """This code can be online before the migration."""
    monkeypatch.delenv("CHAT")
    one, other = world.account("Meera"), world.account("Tara")
    for table, column in (("people", "texts_agreed_at"), ("account_invites", "tells_of_texts")):
        given = world.db.rows(table)
        assert all(column not in row or not row[column] for row in given)
    sent, real = [], store._send

    async def send(method, table, **request):
        sent.append(repr(request))
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", send)
    mine, _ = connect(world, one, other, texts=True)
    one.get("/api/people")
    heard_a_stop(mine, seconds=-1)
    assert one.post(f"/api/people/{mine['id']}/consent", json={"agreed": True}).status_code == 204
    one.delete(f"/api/people/{mine['id']}/connection")
    asyncio.run(store.forget_user(world.user(other)["id"]))
    assert "texts" not in "".join(sent)


def test_nobody_can_say_yes_where_nothing_can_be_written(before, world, monkeypatch):
    one, other, mine, theirs = before
    mother = world.person(one, "Mammi", consent_at=ago(days=9))
    assert why(agree(one, mother)) == (409, NO)
    monkeypatch.delenv("CHAT")
    assert agree(one, mine).status_code == 404
    monkeypatch.setenv("CHAT", "1")
    other.delete(f"/api/people/{theirs['id']}/connection")
    assert why(agree(one, mine)) == (409, "stopped")
    assert mine["texts_agreed_at"] is None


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


@pytest.mark.parametrize(
    "name", ["150000_direct_texts", "160000_daily_limit", "170000_elephant_counts"]
)
def test_a_migration_gives_up_rather_than_hold_up_every_call(name):
    """While it waits for a busy table, everyone who comes after it waits too."""
    made = (ROOT / f"supabase/migrations/20261228{name}.sql").read_text("utf-8")
    assert made.startswith("set lock_timeout = '5s';\n")


def test_no_browser_can_reach_the_table():
    made = (ROOT / "supabase/migrations/20261228150000_direct_texts.sql").read_text("utf-8")
    assert "alter table public.direct_texts enable row level security" in made
    assert "revoke all on public.direct_texts from public, anon, authenticated" in made
    assert "create policy" not in made
    assert "unique (person_id, text_id, mine)" in made
    assert "check (seen_at is null or not mine)" in made  # so no sender's copy can ever say it
