"""The owner's own number and the shared one at the same time: nothing on one is taken for the other.

All people and numbers are made up."""

import asyncio
import json
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest

from elefonto import notify, phone_line, push, sign_in, store
from elefonto.api import app as module
from elefonto.api import ring_out as ringing_out
from elefonto.config import ROOT
from elefonto.core import incoming
from elefonto.core.flow import Event
from elefonto.core.incoming import Via
from elefonto.core.rules import Person
from elefonto.sarvam import ring_out
from elefonto.stores import line as lines
from elefonto.stores import ring_out as rings

from .test_help import need_help
from .test_live import KEY, OTHER, TAKE, ago, house, look, press, rows  # noqa: F401
from .test_phone_line import HOOK, NUMBER, SIGNING, ask, deliver, finished
from .test_ring_out import SETTINGS

SEND = store._send  # the real one: the tests put another in its place
HOOK_2, SIGNING_2 = "k" * 32, "whsec_" + "z" * 32
OWN_NUMBER, SHARED_NUMBER = "made-up number one", "made-up number two"
SECOND = {
    "SHARED_LINE_ON": "1",
    "SHARED_LINE_HOOK_SECRET": HOOK_2,
    "SHARED_LINE_WEBHOOK_SECRET": SIGNING_2,
    "SHARED_LINE_NUMBER": SHARED_NUMBER,
}
FIRST, SHARED = (HOOK, SIGNING), (HOOK_2, SIGNING_2)
BOTH = [FIRST, SHARED]


@pytest.fixture
def both(house, monkeypatch):  # noqa: F811
    """Meera owns the first number and is on the shared one too. Tara was named, and has Kamla's
    number on her list as Aai, but hasn't switched the shared number on."""
    for name, value in SECOND.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("SHARED_LINE_ALERTS", "1")
    monkeypatch.setenv("LINE_NUMBER", OWN_NUMBER)
    house.user(house.owner)["line_on"] = True
    house.user(house.other)["phone_access"] = True

    async def forget_account(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", forget_account)
    house.aai = house.person(house.other, "Aai", phone_key=KEY, phone_ending="1234")
    return house


def ring(both, line, phone=NUMBER) -> dict:
    answer = ask(both.sarvam, phone, line[0])
    assert answer.status_code == 200, answer.text
    return answer.json()


def page_of(both, line) -> str:
    """Kamla rings that number. The ID of the page that Meera's notification opens."""
    ring(both, line)
    return both.told[-1][1]["open"].removeprefix("/live#")


def hang_up(both, line, **values) -> None:
    sent = finished() | {"start_datetime": datetime.now(UTC).isoformat()} | values
    assert deliver(both.sarvam, sent, line[1]) == 204


def says(both, line) -> str:
    headers = {"Authorization": f"Bearer {line[0]}"}
    answer = both.sarvam.post("/api/line/join", json={"phone": NUMBER}, headers=headers)
    assert answer.status_code == 200
    return answer.json()["connect"]


def saved(both) -> list[dict]:
    return [each for each in both.db.rows("calls") if not each["is_sample"]]


def the_other(line):
    return SHARED if line is FIRST else FIRST


# --- when there is a second line


def test_both_are_there_with_one_key_for_numbers(both):
    first, second = phone_line.every_line()
    assert first == phone_line.settings() and not first.shared
    assert second.shared and second.closes and not second.joins
    assert second.phone_secret == first.phone_secret
    assert second.user_id == phone_line.NOBODY


@pytest.mark.parametrize("name", SECOND)
@pytest.mark.parametrize("value", ["", "short"])
def test_half_set_means_that_it_is_off(both, monkeypatch, name, value):
    if (name, value) == ("SHARED_LINE_NUMBER", "short"):
        return
    monkeypatch.setenv(name, value)
    assert phone_line.every_line() == (phone_line.settings(),)
    assert ask(both.sarvam, NUMBER, HOOK_2).status_code == 403
    assert ask(both.sarvam, NUMBER).status_code == 200


@pytest.mark.parametrize("name", ["SHARED_LINE_HOOK_SECRET", "SHARED_LINE_WEBHOOK_SECRET"])
@pytest.mark.parametrize("first", ["LINE_HOOK_SECRET", "LINE_WEBHOOK_SECRET", "PHONE_KEY_SECRET"])
def test_with_a_secret_of_the_first_line_it_is_off(both, monkeypatch, name, first):
    """They couldn't be told apart, and the first must go on as before."""
    monkeypatch.setenv(first, "s" * 32)
    monkeypatch.setenv(name, "s" * 32)
    assert phone_line.every_line() == (phone_line.settings(),)


def test_there_is_never_more_than_one_shared_number(both, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    monkeypatch.setenv("LINE_SHARED", "1")
    assert phone_line.every_line() == (phone_line.settings(),)


def test_without_the_first_line_there_is_none(both, monkeypatch):
    monkeypatch.setenv("LINE_USER_ID", "")
    assert phone_line.every_line() == ()
    assert ask(both.sarvam, NUMBER, HOOK_2).status_code == 404


def test_without_a_second_line_every_answer_is_as_it_was(both, monkeypatch):
    monkeypatch.delenv("SHARED_LINE_ON")
    assert ring(both, FIRST) == {"mode": "chat", "user_name": "Meera"}
    (row,) = rows(both)
    assert incoming.via_of(UUID(row["id"])) is Via.FIRST
    assert both.told[-1][1]["tag"] == f"line:{both.kamla['id']}"
    hang_up(both, FIRST)
    assert [each["id"] for each in saved(both)] == [str(incoming.id_for("call-1"))]
    off = {"shared": False, "on": False, "number": None, "calls_a_day": 0}
    off |= {"has_own": False, "only_my_people": False, "turned_away": 0}
    for client in (both.owner, both.other):
        assert client.get("/api/me/line").json() == off


# --- which line a request belongs to


def test_only_the_secret_says_which_line_it_is(both):
    lies = {"phone": NUMBER, "line": "second", "shared": True, "mode": "closed"}
    for line, mode in ((FIRST, None), (SHARED, "What shall I tell Meera?")):
        headers = {"Authorization": f"Bearer {line[0]}"}
        found = both.sarvam.post("/api/line/start", json=lies, headers=headers).json()
        assert found["mode"] == "chat" and (mode or "") in found.get("says_en", "")
        assert ("says_en" in found) == (line is SHARED)


@pytest.mark.parametrize("path", ["start", "help", "join"])
@pytest.mark.parametrize("token", ["", "Bearer ", f"Bearer {HOOK}{HOOK_2}", HOOK_2, "Bearer x"])
def test_a_request_that_fits_no_line_is_refused(both, path, token):
    body = {"phone": NUMBER, "interaction": "call-1"}
    answer = both.sarvam.post(f"/api/line/{path}", json=body, headers={"Authorization": token})
    assert answer.status_code == 403
    assert not both.told


@pytest.mark.parametrize("secret", [HOOK, HOOK_2, "x" * 32])
def test_a_finished_call_needs_the_signature_of_a_line(both, secret):
    assert deliver(both.sarvam, finished(), secret) == 403
    assert not both.taken


def test_the_address_may_look_different_for_the_second_webhook(both):
    """`?line=2`, in case Sarvam doesn't save one address twice. It decides nothing."""
    post = both.sarvam.post
    both.sarvam.post = lambda path, **values: post(f"{path}?line=2", **values)
    ring(both, SHARED)
    hang_up(both, SHARED)
    hang_up(both, FIRST)
    found = [incoming.via_of(UUID(each["id"])) for each in saved(both)]
    assert found == [Via.SECOND, Via.FIRST]


def test_every_line_is_compared_whichever_it_was(both):
    every, compared = phone_line.every_line(), []

    def fits(line):
        compared.append(line)
        return line is every[0]

    assert phone_line.whose(every, fits) is every[0]
    assert compared == list(every)
    assert phone_line.whose(every, lambda _: True) is None  # in doubt, nobody's


def test_the_second_line_costs_the_first_no_time(both, monkeypatch):
    """The agent waits 5 seconds, also when our server has to wake up."""

    def asked() -> list:
        both.db.log.clear()
        ring(both, FIRST, OTHER)
        return list(both.db.log)

    with_it = asked()
    monkeypatch.delenv("SHARED_LINE_ON")
    assert asked() == with_it


# --- one caller, both numbers


def test_join_is_only_for_the_call_to_the_owners_own_number(both):
    own, shared = page_of(both, FIRST), page_of(both, SHARED)
    assert look(both.owner, own)["can_join"] is True  # the other call doesn't make it unclear
    assert look(both.owner, shared)["can_join"] is False
    assert press(both.owner, shared) == 404
    assert press(both.owner, own) == 204
    assert says(both, SHARED) == "no"
    assert [says(both, FIRST), says(both, FIRST)] == ["yes", "no"]


def test_even_a_press_on_a_shared_call_connects_nobody(both):
    shared = page_of(both, SHARED)
    rows(both)[0]["join_pressed_at"] = ago(seconds=1)
    assert says(both, SHARED) == says(both, FIRST) == "no"
    assert look(both.owner, shared)["can_join"] is False


def test_a_question_about_a_shared_call_uses_up_no_press(both):
    page_of(both, SHARED)
    press(both.owner, page_of(both, FIRST))
    assert says(both, SHARED) == "no"
    assert says(both, FIRST) == "yes"


@pytest.mark.parametrize("line", BOTH)
@pytest.mark.parametrize("timed", [True, False])
def test_the_end_of_one_call_is_not_the_end_of_the_other(both, line, timed):
    ending, going_on = page_of(both, line), page_of(both, the_other(line))
    for _ in range(2):  # delivered twice
        hang_up(both, line, **({} if timed else {"start_datetime": None}))
        assert look(both.owner, ending)["state"] == "over"
        assert look(both.owner, going_on)["state"] == "on"


@pytest.mark.parametrize("line", BOTH)
def test_a_late_end_does_not_end_a_call_to_the_other_number(both, line):
    """They rang one, hung up and rang the other, and Sarvam reports the first only now."""
    first, second = page_of(both, line), page_of(both, the_other(line))
    rows(both)[0]["started_at"] = ago(seconds=20)
    rows(both)[1]["started_at"] = ago(seconds=16)
    hang_up(both, line, start_datetime=ago(seconds=17))  # nearer to the second
    assert look(both.owner, first)["state"] == "over"
    assert look(both.owner, second)["state"] == "on"


@pytest.mark.parametrize("line", BOTH)
def test_an_end_ends_nothing_when_only_the_other_number_was_rung(both, line):
    page = page_of(both, the_other(line))
    hang_up(both, line)
    assert look(both.owner, page)["state"] == "on"


def test_what_is_on_the_screen_about_one_is_not_replaced_by_the_other(both, monkeypatch):
    async def write(*_):
        return False

    shown = []

    async def show(tokens, notice):
        shown.append(notice.replaces)
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    monkeypatch.setattr(phone_line, "take", TAKE)
    monkeypatch.setattr(phone_line, "_write", write)
    both.phone(both.owner)
    for line, values in ((FIRST, {}), (SHARED, {}), (SHARED, {"interaction_transcript": []})):
        both.told.clear()
        shown.clear()
        page_of(both, line)
        hang_up(both, line, interaction_id=str(uuid4()), **values)
        on, rang = (each[1] for each in both.told)
        assert (on["kind"], rang["kind"]) == ("on_line", "rang")
        assert on["tag"] == rang["tag"] == shown[0] == shown[1]
        assert (on["tag"] == f"line:{both.kamla['id']}") == (line is FIRST)


def test_both_calls_are_written_down_each_once(both):
    """Also if Sarvam should ever give both the same ID."""
    for line in (*BOTH, *BOTH):
        ring(both, line)
        hang_up(both, line)
    assert both.taken == [("Meera", "Kamla")] * 2
    found = [incoming.via_of(UUID(each["id"])) for each in saved(both)]
    assert found == [Via.FIRST, Via.SECOND]


# --- an emergency and a stop


@pytest.mark.parametrize("line", BOTH)
def test_an_emergency_belongs_to_the_call_it_was_on(both, line):
    here, there = page_of(both, line), page_of(both, the_other(line))
    assert need_help(both.sarvam, line[0]).json() == {"ok": True}
    found = look(both.owner, here)
    assert both.told[-1][1]["open"] == f"/help#{found['help']}"
    assert both.owner.get(f"/api/help/{found['help']}").json()["state"] == "phone"
    assert found["can_join"] is False
    assert look(both.owner, there)["help"] is None


def test_an_emergency_is_found_behind_later_ones_on_the_other_number(both):
    page = page_of(both, FIRST)
    need_help(both.sarvam, HOOK)
    for at in range(3):
        need_help(both.sarvam, HOOK_2, interaction=f"later-{at}")
    assert look(both.owner, page)["help"] == str(incoming.id_for("call-1"))


def test_each_call_alerts_once_and_neither_silences_the_other(both):
    for line in (*BOTH, *BOTH):
        need_help(both.sarvam, line[0])
    assert [each[1]["kind"] for each in both.told] == ["emergency"] * 2
    assert len({each[1]["open"] for each in both.told}) == 2


def test_on_the_shared_number_everyone_it_may_be_for_is_alerted(both):
    both.user(both.other)["line_on"] = True
    need_help(both.sarvam, HOOK_2)
    assert sorted(each[0] for each in both.told) == ["Meera", "Tara"]
    both.told.clear()
    need_help(both.sarvam, HOOK, interaction="another")
    assert [each[0] for each in both.told] == ["Meera"]


def test_the_check_after_a_shared_call_knows_of_the_alert_during_it(both, monkeypatch):
    async def said(*_):
        return {Event.EMERGENCY, Event.STOP}

    monkeypatch.setattr(phone_line, "take", TAKE)
    monkeypatch.setattr(phone_line, "_said", said)
    both.user(both.other)["line_on"] = True
    told = ring(both, SHARED)
    need_help(both.sarvam, HOOK_2)
    hang_up(both, SHARED, final_agent_variables=told)  # nobody was chosen
    assert [each[1]["kind"] for each in both.told] == ["emergency"] * 2
    for who in (both.kamla, both.aai):  # a stop counts for each of them too
        row = next(each for each in both.db.rows("people") if each["id"] == who["id"])
        assert row["stop_heard_at"]


# --- each with its own switches


@pytest.mark.parametrize("line", BOTH)
def test_each_line_has_its_own_switch_for_alerts(both, monkeypatch, line):
    monkeypatch.delenv("LINE_ALERTS" if line is FIRST else "SHARED_LINE_ALERTS")
    ring(both, line)
    assert not both.told and not rows(both)
    ring(both, the_other(line))
    assert len(both.told) == len(rows(both)) == 1


def test_only_my_people_is_for_the_owners_own_number(both, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    both.user(both.owner)["only_my_people"] = True
    assert "saved contacts" in ring(both, FIRST, OTHER)["says_en"]
    assert both.owner.get("/api/me/line").json()["turned_away"] == 1
    assert "isn't on anyone's list" in ring(both, SHARED, OTHER)["says_en"]
    assert both.owner.get("/api/me/line").json()["turned_away"] == 1  # not counted for her
    both.user(both.owner)["only_my_people"] = False
    assert ring(both, FIRST, OTHER)["mode"] == "message"
    assert ring(both, SHARED, OTHER)["mode"] == "closed"


def test_the_first_line_is_not_closed_by_the_second(both):
    assert set(ring(both, FIRST, OTHER)) == {"mode", "user_name"}


def test_the_shared_number_is_only_for_who_was_named_and_switched_it_on(both):
    both.user(both.owner)["line_on"] = False
    assert ring(both, SHARED)["mode"] == "closed"
    assert ring(both, FIRST)["mode"] == "chat"  # her own needs no switch
    both.user(both.other)["line_on"] = True
    assert ring(both, SHARED)["user_name"] == "Tara"
    both.user(both.other)["phone_access"] = False
    assert ring(both, SHARED)["mode"] == "closed"


def test_only_calls_to_the_shared_number_count_for_its_limit(both):
    def used() -> list:
        return [each for each in both.db.rows("usage") if each["kind"] == "line"]

    both.user(both.owner)["line_on"] = False
    both.user(both.other)["line_on"] = True
    ring(both, FIRST)
    assert not used()
    ring(both, SHARED)
    assert [each["user_id"] for each in used()] == [both.user(both.other)["id"]]


# --- Settings


def line_of(client) -> dict:
    return client.get("/api/me/line").json()


def test_each_account_sees_only_the_number_meant_for_it(both, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    mine = line_of(both.owner)
    assert mine["own_number"] == OWN_NUMBER and mine["number"] == SHARED_NUMBER
    assert mine["has_own"] and mine["shared"] and mine["on"]
    theirs = line_of(both.other)
    assert theirs["shared"] and not theirs["on"] and theirs["number"] is None
    both.user(both.other)["line_on"] = True
    theirs = line_of(both.other)
    assert theirs["number"] == SHARED_NUMBER and not theirs["has_own"]
    assert "own_number" not in theirs and OWN_NUMBER not in str(theirs)
    both.user(both.other)["phone_access"] = False
    nothing = line_of(both.other)
    assert not nothing["shared"] and nothing["number"] is None and "own_number" not in nothing


def test_the_owner_has_both_switches_and_others_only_theirs(both, monkeypatch):
    def change(client, **values) -> int:
        return client.patch("/api/me/line", json=values).status_code

    assert change(both.owner, only_my_people=True) == 404  # the agent there can't do it yet
    monkeypatch.setenv("LINE_CLOSES", "1")
    assert change(both.owner, only_my_people=True) == change(both.owner, on=False) == 204
    assert both.user(both.owner)["only_my_people"] and not both.user(both.owner)["line_on"]
    assert change(both.other, on=True) == 204
    assert change(both.other, only_my_people=True) == 404


def test_the_app_knows_who_has_a_line(both):
    def has_line(client) -> bool:
        return client.get("/api/me").json()["has_line"]

    both.user(both.owner)["line_on"] = False
    assert has_line(both.owner) and not has_line(both.other)
    both.user(both.other)["line_on"] = True
    assert has_line(both.other)
    both.user(both.other)["phone_access"] = False
    assert not has_line(both.other)


# --- the AI rings a phone, from the second number


@pytest.fixture
def rung(both, monkeypatch):
    """The AI rang Kamla for Meera. `calls` has what is left to do after it."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("RING_OUT_NUMBER", SHARED_NUMBER)
    both.ring_id, both.calls = uuid4(), []
    person = store._pick(Person, both.kamla)
    user = asyncio.run(store.find_user_by_id(both.user(both.owner)["id"]))

    async def find(ring_id):
        found = rings.Rung(ring_id, datetime.now(UTC), "ringing", "attempt-1", person, user)
        return found if ring_id == both.ring_id else None

    async def end(*_):
        return True

    async def take(call, _user, who, alert=None):
        both.calls.append((call, who.name, alert))

    async def said(_sarvam, _talk):  # the outcome is read again when it isn't the first to come
        return set()

    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(rings, "find", find)
    monkeypatch.setattr(rings, "end", end)
    monkeypatch.setattr(phone_line, "take", take)
    both.ticket = ringing_out.ticket_for(both.ring_id, phone_line.settings())
    return both


def outcome(rung) -> int:
    body = {
        "attempt_id": "attempt-1",
        "status": "connected",
        "interaction_id": "call-9",
        "webhook_config": {"metadata": {"ring": rung.ticket}},
        "interaction_transcript": [{"role": "user", "en_text": "Tomorrow"}],
    }
    return rung.sarvam.post("/api/line/rang", content=json.dumps(body)).status_code


def test_it_can_ring_from_the_second_number(rung):
    assert ring_out.settings().number == SHARED_NUMBER
    assert ringing_out.may_use(store.User(1, "Meera", is_owner=True))[1] == phone_line.settings()


@pytest.mark.parametrize("line", BOTH)
def test_a_call_that_the_ai_placed_is_no_call_to_either_number(rung, line):
    """Its agent was given a webhook for finished calls as well, by mistake."""
    pages = [page_of(rung, each) for each in BOTH]
    told = {"final_agent_variables": {"ring": rung.ticket}}
    for _ in range(2):
        hang_up(rung, line, interaction_id="call-9", **told)
        assert outcome(rung) == 204
    ((call, name, _),) = rung.calls
    assert call.by_us and name == "Kamla"
    (row,) = saved(rung)
    assert not row["incoming"] and incoming.via_of(UUID(row["id"])) is Via.RING_OUT
    assert [look(rung.owner, page)["state"] for page in pages] == ["on", "on"]


def test_a_made_up_ticket_hides_no_call(rung):
    for ticket in ("x", f"{rung.ring_id}.{'0' * 64}", None, 7):
        told = {"final_agent_variables": {"ring": ticket}}
        hang_up(rung, FIRST, interaction_id=str(uuid4()), **told)
    assert [call.by_us for call, *_ in rung.calls] == [False] * 4


@pytest.mark.parametrize("line", BOTH)
def test_an_emergency_on_a_placed_call_alerts_whoever_asked_for_it(rung, line):
    """Whichever of the two secrets its agent has. And it is on neither page of the other calls."""
    pages = [page_of(rung, each) for each in BOTH]
    rung.told.clear()
    need_help(rung.sarvam, line[0], interaction="call-9", phone=None, ring=rung.ticket)
    ((name, sent, _),) = rung.told
    assert (name, sent["kind"], sent["name"]) == ("Meera", "emergency", "Kamla")
    assert sent["open"] == f"/help#{incoming.id_for('call-9', Via.RING_OUT)}"
    assert [look(rung.owner, page)["help"] for page in pages] == [None, None]


# --- the mark in an ID


@pytest.mark.parametrize("via", Via)
def test_an_id_says_how_the_call_came_about(via):
    for made in (uuid4(), incoming.id_for("call-1")):
        marked = incoming.marked(made, via)
        assert incoming.via_of(marked) is via and len(str(marked)) == 36
        assert incoming.marked(made, via) == marked
        assert (marked == made) == (via is Via.FIRST)


def test_an_id_that_someone_made_up_opens_nothing(both):
    made_up = "f0000000-0000-8000-8000-000000000000"
    assert incoming.via_of(UUID(made_up)) is None
    assert both.owner.get(f"/api/live/{made_up}").status_code == 404
    assert press(both.owner, made_up) == 404


def test_no_number_is_kept_or_logged(both, caplog):
    caplog.set_level(logging.DEBUG)
    for line in BOTH:
        page_of(both, line)
        need_help(both.sarvam, line[0])
        hang_up(both, line)
    for part in (NUMBER, KEY, *FIRST, *SHARED):
        assert part not in caplog.text + str(rows(both)) + str(both.told)
    assert asyncio.run(lines.switches(both.user(both.owner)["id"])).line_on


# --- the account behind a line was deleted


@pytest.fixture
def deleted(both, monkeypatch):
    """Tara owned the first number. She deleted everything and signed in again: a new ID. Meera is
    still the owner of the app. `faults` has what was counted, and `told` who was told of it."""
    monkeypatch.setenv("LINE_USER_ID", str(both.user(both.other)["id"]))
    monkeypatch.setenv("LINE_CLOSES", "1")
    assert both.other.delete("/api/me").status_code == 204
    both.account("Tara")
    both.told.clear()

    async def send(user, note):
        both.told.append((user.name, json.loads(note.payload("en"))))
        return [True]

    monkeypatch.setattr(notify, "send", send)
    monkeypatch.setattr(notify, "public_key", lambda: "a key")
    return both


def counted(world) -> list[str]:
    return [each["kind"] for each in world.db.rows("faults")]


def signed(world, line) -> int:
    return deliver(world.sarvam, finished(), line[1])


REQUESTS = [
    lambda world, line: ask(world.sarvam, NUMBER, line[0]).status_code,
    lambda world, line: need_help(world.sarvam, line[0]).status_code,
    signed,
]


@pytest.mark.parametrize("request_for", REQUESTS)
def test_a_line_without_its_account_is_noticed(deleted, caplog, request_for):
    caplog.set_level(logging.DEBUG)
    assert request_for(deleted, FIRST) == 404  # as before. The agent then says 112 by itself
    assert counted(deleted) == ["line"]
    ((name, sent),) = deleted.told
    assert (name, sent["kind"], sent["open"]) == ("Meera", "broken", "/numbers")
    assert "LINE_USER_ID" in caplog.text
    for part in (NUMBER, NUMBER[-4:], KEY, "कल", "Tara"):
        assert part not in caplog.text + str(deleted.told) + str(deleted.db.rows("faults"))


def test_the_owner_hears_of_it_once_an_hour_and_every_request_counts(deleted):
    for request_for in REQUESTS:
        request_for(deleted, FIRST)
    assert counted(deleted) == ["line"] * 3 and len(deleted.told) == 1


@pytest.mark.parametrize("request_for", REQUESTS)
def test_only_a_request_of_that_line_counts(deleted, request_for):
    request_for(deleted, ("x" * 32, "y" * 32))
    request_for(deleted, SHARED)  # that number has no account of its own, and goes on
    assert "line" not in counted(deleted)


def test_the_agent_has_its_answer_before_the_owner_is_told(deleted, monkeypatch):
    """It waits 5 seconds, and counting may take longer."""
    handler = module.app.exception_handlers[module.NobodysLine]
    answer = asyncio.run(handler(None, module.NobodysLine()))
    assert answer.status_code == 404 and answer.background and not counted(deleted)


def test_when_the_owners_own_account_is_gone_it_is_still_counted(deleted):
    """Then there is nobody to tell until the owner's space is opened again with its code."""
    assert deleted.owner.delete("/api/me").status_code == 204
    need_help(deleted.sarvam)
    assert counted(deleted) == ["line"] and not deleted.told


def test_what_the_agent_says_if_our_answer_fails_is_112():
    text = (ROOT / "voice-agents/README.md").read_text(encoding="utf-8")
    assert "| If it fails | `Please hang up and call 112 now.` |" in text


def test_only_someone_with_a_line_is_warned_before_deleting(both):
    """The screen asks `has_line`. Deleting works all the same."""
    both.user(both.other)["line_on"] = False
    assert both.owner.get("/api/me").json()["has_line"] is True
    assert both.other.get("/api/me").json()["has_line"] is False
    assert both.owner.delete("/api/me").status_code == 204


@pytest.mark.parametrize("name", [*SECOND, "SHARED_LINE_ALERTS"])
def test_every_setting_of_the_second_line_is_explained(name):
    assert f"\n{name}=\n" in (ROOT / ".env.example").read_text(encoding="utf-8")
    assert f"`{name}" in (ROOT / "voice-agents/shared-line.md").read_text(encoding="utf-8")


# --- a call for help is never answered "ok" when nobody can be alerted


def test_when_it_cannot_be_looked_up_whom_to_alert_the_agent_hears_of_it(both, monkeypatch):
    """Then it says 112 again, as when we don't answer at all."""

    async def fails(*_):
        raise store.StoreError("no")

    monkeypatch.setattr(lines, "on_lists", fails)
    assert need_help(both.sarvam, HOOK_2).status_code == 503
    assert not both.told


def test_it_is_looked_up_once_and_everyone_is_alerted_after_the_answer(both, monkeypatch):
    both.user(both.other)["line_on"] = True
    added = []
    monkeypatch.setattr(module.BackgroundTasks, "add_task", lambda _, *task: added.append(task))
    both.db.log.clear()
    assert need_help(both.sarvam, HOOK_2).status_code == 200
    assert both.db.log == [("GET", "people")] and not both.told
    ((task, _, ending, found, _),) = added
    assert task is phone_line.alert_each and ending == NUMBER[-4:]
    assert [each.user.name for each in found] == ["Meera", "Tara"]


@pytest.mark.parametrize("line", BOTH)
def test_an_unknown_ring_does_not_swallow_the_alert(rung, line):
    """Such as an empty variable that the agent sends by its name."""
    for at, ring in enumerate(("{{ring}}", "none", f"{rung.ring_id}.{'0' * 64}")):
        rung.told.clear()
        answer = need_help(rung.sarvam, line[0], interaction=f"call-{at}", ring=ring)
        assert answer.json() == {"ok": True}
        assert [(name, sent["name"]) for name, sent, _ in rung.told] == [("Meera", "Kamla")]


def test_if_nobody_is_behind_a_ring_the_agent_hears_of_it(rung, caplog):
    gone = ringing_out.ticket_for(uuid4(), phone_line.settings())  # ours, but deleted since
    answers = [
        need_help(rung.sarvam, line[0], phone=phone, ring=ring).status_code
        for line, phone, ring in (
            (FIRST, NUMBER, gone),
            (SHARED, NUMBER, gone),
            (SHARED, None, "{{ring}}"),
        )
    ]
    assert answers == [404] * 3 and not rung.told
    assert "nobody could be alerted" in caplog.text and NUMBER not in caplog.text


def test_a_stranger_who_heard_that_no_message_is_taken_still_alerts_nobody(both):
    assert need_help(both.sarvam, HOOK_2, phone=OTHER).json() == {"ok": True}
    assert not both.told


# --- secrets that were copied with a space or a line break

SECRETS = {
    "LINE_HOOK_SECRET": HOOK,
    "LINE_WEBHOOK_SECRET": SIGNING,
    "SHARED_LINE_HOOK_SECRET": HOOK_2,
    "SHARED_LINE_WEBHOOK_SECRET": SIGNING_2,
}


@pytest.mark.parametrize("around", [" {}", "{}\n", "\t{} \r\n"])
def test_spaces_around_a_secret_change_nothing(both, monkeypatch, around):
    before = phone_line.every_line()
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, around.format(value))
    assert phone_line.every_line() == before
    for line in BOTH:
        ring(both, line)
        hang_up(both, line)
    assert len(both.taken) == 2


@pytest.mark.parametrize("name", SECRETS)
def test_spaces_do_not_make_a_short_secret_long(both, monkeypatch, name):
    monkeypatch.setenv(name, "short" + " " * 30)
    assert len(phone_line.every_line()) == (1 if name.startswith("SHARED") else 0)


@pytest.mark.parametrize("name", ["SHARED_LINE_HOOK_SECRET", "SHARED_LINE_WEBHOOK_SECRET"])
@pytest.mark.parametrize("first", ["LINE_HOOK_SECRET", "LINE_WEBHOOK_SECRET", "PHONE_KEY_SECRET"])
@pytest.mark.parametrize("spaced", [True, False])
def test_an_equal_secret_with_a_space_is_still_equal(both, monkeypatch, name, first, spaced):
    monkeypatch.setenv(first, "s" * 32 + ("" if spaced else "\n"))
    monkeypatch.setenv(name, "s" * 32 + (" " if spaced else ""))
    assert phone_line.every_line() == (phone_line.settings(),)


def test_the_key_for_numbers_is_never_changed(both, monkeypatch):
    """Every saved number was hashed with it as it is, also with a space that nobody noticed."""
    key = "p" * 32 + "\n"
    monkeypatch.setenv("PHONE_KEY_SECRET", key)
    assert [line.phone_secret for line in phone_line.every_line()] == [key, key]


def test_a_number_of_only_spaces_is_none(both, monkeypatch):
    monkeypatch.setenv("SHARED_LINE_NUMBER", " ")
    assert len(phone_line.every_line()) == 1


def test_the_steps_have_the_tests_before_anyone_gets_the_number():
    text = (ROOT / "voice-agents/shared-line.md").read_text(encoding="utf-8")
    steps = ("`SHARED_LINE_ON` with", "Test `alert_someone`", "A made-up emergency", "A message:")
    places = [text.index(step) for step in (*steps, "**Name the accounts**")]
    assert places == sorted(places)
    assert "`is_owner`" in (ROOT / "voice-agents/README.md").read_text(encoding="utf-8")


def test_a_database_that_answers_with_nothing_is_down_for_a_call_for_help(both, monkeypatch):
    """Taken as "on nobody's list", it said `ok` to the agent and told nobody."""

    async def request(_self, method, url, **_more):
        return httpx.Response(200, request=httpx.Request(method, url))

    monkeypatch.setenv("SUPABASE_URL", "http://database")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "made-up")
    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    monkeypatch.setattr(store, "_send", SEND)
    assert need_help(both.sarvam, HOOK_2).status_code == 503
