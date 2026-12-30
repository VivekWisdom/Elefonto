"""Someone is on the phone with the AI right now: the alert, Join, and who may use the phone line.

All people and numbers are made up."""

import asyncio
import json
import logging
import tomllib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import faults, notify, phone_line, push, rings, store
from elefonto.api import app as module
from elefonto.api import live as api
from elefonto.config import ROOT
from elefonto.core import incoming
from elefonto.core.language import Language
from elefonto.notify import Kind, Note
from elefonto.stores import line as lines
from elefonto.stores import live

from .test_help import need_help
from .test_phone_line import HASHING, HOOK, NUMBER, SIGNING, ask, deliver, finished
from .test_ring_out import SETTINGS
from .test_rules import person

TAKE = phone_line.take  # `house` puts another in its place
KEY = incoming.phone_key(NUMBER, HASHING)
OTHER = "+915550009999"


@pytest.fixture
def house(world, monkeypatch):
    """Meera owns the line, and NUMBER is Kamla's on her list. Tara has an account like any other."""
    world.owner = world.account("Meera", is_owner=True)
    world.other = world.account("Tara")
    world.kamla = world.person(world.owner, "Kamla", phone_key=KEY, phone_ending="1234")
    monkeypatch.setenv("LINE_USER_ID", str(world.user(world.owner)["id"]))
    monkeypatch.setenv("LINE_HOOK_SECRET", HOOK)
    monkeypatch.setenv("LINE_WEBHOOK_SECRET", SIGNING)
    monkeypatch.setenv("PHONE_KEY_SECRET", HASHING)
    monkeypatch.setenv("LINE_ALERTS", "1")
    monkeypatch.setenv("LINE_JOINS", "1")
    world.sarvam = world.browser()
    world.taken = []

    async def take(_call, user, who, alert=None):
        world.taken.append((user.name, who and who.name))

    monkeypatch.setattr(phone_line, "take", take)
    return world


@pytest.fixture
def shared(house, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    monkeypatch.setenv("LINE_SHARED", "1")
    monkeypatch.setenv("LINE_NUMBER", "a made-up number")
    house.user(house.owner)["line_on"] = True
    house.user(house.other)["line_on"] = True
    return house


def rows(house) -> list[dict]:
    return house.db.rows("line_calls")


def ring(house, phone=NUMBER) -> dict:
    answer = ask(house.sarvam, phone)
    assert answer.status_code == 200, answer.text
    return answer.json()


def on_the_phone(house) -> str:
    """Kamla rings. Returns the page's ID, as the notification has it."""
    ring(house)
    return house.told[-1][1]["open"].removeprefix("/live#")


def look(client, live_id) -> dict:
    answer = client.get(f"/api/live/{live_id}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def press(client, live_id) -> int:
    return client.post(f"/api/live/{live_id}/join").status_code


def connect(house, phone=NUMBER, secret=HOOK, **more):
    headers = {"Authorization": f"Bearer {secret}"}
    return house.sarvam.post("/api/line/join", json={"phone": phone} | more, headers=headers)


def says(house, phone=NUMBER) -> str:
    answer = connect(house, phone)
    assert answer.status_code == 200 and set(answer.json()) == {"connect"}
    return answer.json()["connect"]


def ago(**values) -> str:
    return (datetime.now(UTC) - timedelta(**values)).isoformat()


def hang_up(house, **values) -> None:
    sent = finished() | {"start_datetime": datetime.now(UTC).isoformat()} | values
    assert deliver(house.sarvam, sent) == 204


# --- the alert at the start


def test_the_user_is_told_who_is_on_the_phone(house):
    assert ring(house) == {"mode": "chat", "user_name": "Meera"}
    (row,) = rows(house)
    ((name, sent, waits),) = house.told
    assert (name, sent["kind"], sent["name"]) == ("Meera", "on_line", "Kamla")
    assert sent["open"] == f"/live#{row['id']}"
    assert waits < notify.WAITS_SECONDS  # no news once the call is over


@pytest.fixture
def lines_shown(house, monkeypatch):
    """What the owner's Android phone shows. Tara has a phone too."""
    shown = []

    async def show(tokens, notice):
        shown.append((tokens, notice))
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    house.phone(house.owner)
    house.phone(house.other, "made-up:another-token")
    return shown


@pytest.mark.parametrize("silent", [False, True])
def test_the_app_shows_it_too_and_then_that_they_rang(house, lines_shown, silent):
    ring(house)
    hang_up(house, **({"interaction_transcript": []} if silent else {}))
    (first, on), (second, rang) = lines_shown
    assert first == second == ["made-up:android-token"]
    said = rings.ON_LINE[Language.ENGLISH], rings.RANG[Language.ENGLISH]
    assert (on.title, on.body, rang.title, rang.body) == ("Kamla", said[0], "Kamla", said[1])
    assert on.replaces == rang.replaces != ""  # the second takes the place of the first
    assert on.waits == notify.CALL_SECONDS and on.urgent and not rang.urgent
    (row,) = rows(house)
    assert (on.opens, rang.opens) == (f"/live#{row['id']}", f"/people/{house.kamla['id']}")
    assert house.pushed == []  # it never rings


def test_the_app_shows_nothing_of_a_stranger_or_without_the_switch(house, lines_shown, monkeypatch):
    ring(house, OTHER)
    monkeypatch.delenv("LINE_ALERTS")
    ring(house)
    hang_up(house)
    assert lines_shown == []


def test_a_line_in_the_app_that_fails_changes_nothing(house, lines_shown, monkeypatch):
    async def fails(*_args):
        raise RuntimeError("no")

    monkeypatch.setattr(push, "show", fails)
    assert ring(house) == {"mode": "chat", "user_name": "Meera"}
    hang_up(house)
    assert len(house.told) == 1 and len(house.taken) == 1


@pytest.mark.parametrize("phone", [OTHER, "", "anonymous"])
def test_a_stranger_or_a_hidden_number_alerts_nobody(house, phone):
    ring(house, phone)
    assert not rows(house) and not house.told


def test_without_its_switch_nothing_happens(house, monkeypatch):
    monkeypatch.delenv("LINE_ALERTS")
    ring(house)
    hang_up(house)
    assert not rows(house) and not house.told and len(house.taken) == 1
    assert ("PATCH", "line_calls") not in house.db.log


def test_no_number_is_kept_or_logged(house, caplog):
    caplog.set_level(logging.DEBUG)
    live_id = on_the_phone(house)
    press(house.owner, live_id)
    says(house)
    hang_up(house)
    (row,) = rows(house)
    for part in (NUMBER, NUMBER[-4:], KEY):
        assert part not in str(row) + str(house.told)
    assert NUMBER not in caplog.text and KEY not in caplog.text


@pytest.mark.parametrize("broken", ["begin", "tell"])
def test_a_failure_never_changes_the_answer_to_the_agent(house, monkeypatch, broken):
    async def fails(*_args, **_values):
        raise RuntimeError("no")

    monkeypatch.setattr(*((live, "begin") if broken == "begin" else (notify, "tell")), fails)
    assert ring(house) == {"mode": "chat", "user_name": "Meera"}


def test_the_agent_has_its_answer_before_anyone_is_told(house, monkeypatch):
    """What is told later runs as a background task, which starts after the answer is sent."""
    added = []
    monkeypatch.setattr(module.BackgroundTasks, "add_task", lambda _, task, *a: added.append(task))
    ring(house)
    assert added == [phone_line.on_the_phone]
    assert not rows(house) and not house.told


def test_on_the_shared_number_only_when_it_can_be_for_one_user(shared):
    assert ring(shared)["mode"] == "chat"
    assert [each[0] for each in shared.told] == ["Meera"]
    shared.user(shared.other)["phone_access"] = True
    shared.person(shared.other, "Aai", phone_key=KEY)
    assert ring(shared)["mode"] == "choose"
    assert len(rows(shared)) == len(shared.told) == 1


def test_the_notification_says_only_who_and_what():
    sent = Note(Kind.ON_LINE, person(name="Kamla"), "an-id").payload("en")
    assert b"an-id" in sent and b"1234" not in sent


# --- the page


def test_only_the_user_whose_call_it_is_may_look_or_press(house):
    live_id = on_the_phone(house)
    found = {"state": "on", "name": "Kamla", "person_id": house.kamla["id"], "can_join": True}
    found |= {"help": None, "brings": None, "by_link": False, "was_free": False}
    assert look(house.owner, live_id) == found
    house.user(house.other)["phone_access"] = True
    for client in (house.other, house.browser()):
        assert client.get(f"/api/live/{live_id}").status_code in (401, 404)
        assert press(client, live_id) in (401, 404)
    assert house.other.get(f"/api/live/{live_id}").status_code == 404
    assert rows(house)[0]["join_pressed_at"] is None
    assert house.owner.get(f"/api/live/{uuid4()}").status_code == 404


def test_another_account_cannot_press_even_on_a_line_of_its_own(house, monkeypatch):
    live_id = on_the_phone(house)
    monkeypatch.setenv("LINE_USER_ID", str(house.user(house.other)["id"]))
    assert press(house.other, live_id) == 404
    assert rows(house)[0]["join_pressed_at"] is None


def test_the_page_follows_the_call(house):
    live_id = on_the_phone(house)
    (row,) = rows(house)
    assert press(house.owner, live_id) == 204
    assert look(house.owner, live_id)["state"] == "joining"
    row["told_agent_at"] = ago(seconds=20)
    assert look(house.owner, live_id)["state"] == "joining"
    row["ended_at"] = ago(seconds=1)  # Sarvam's part is over, and the user's phone rings
    assert look(house.owner, live_id)["state"] == "joining"
    row["told_agent_at"] = ago(seconds=46)
    assert look(house.owner, live_id)["state"] == "over"
    row["ended_at"] = None
    assert look(house.owner, live_id)["state"] == "missed"


def test_a_call_counts_as_over_after_ten_minutes(house):
    live_id = on_the_phone(house)
    rows(house)[0]["started_at"] = ago(minutes=10)
    assert look(house.owner, live_id)["state"] == "over"
    assert press(house.owner, live_id) == 409
    assert says(house) == "no"


def on_today(client) -> list[dict]:
    answer = client.get("/api/live")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_today_says_who_is_on_the_phone_and_only_to_their_user(house):
    assert on_today(house.owner) == []
    live_id = on_the_phone(house)
    assert on_today(house.owner) == [{"id": live_id, "name": "Kamla", "help": None, "free": False}]
    assert on_today(house.other) == []
    assert house.browser().get("/api/live").status_code == 401


@pytest.mark.parametrize(
    "over",
    [{"ended_at": ago(seconds=1)}, {"started_at": ago(minutes=10)}, {"told_agent_at": ago()}],
)
def test_today_says_it_only_while_the_ai_has_them(house, over):
    on_the_phone(house)
    rows(house)[0] |= over
    assert on_today(house.owner) == []


@pytest.mark.parametrize("then", [{}, {"ended_at": ago(seconds=1)}, {"told_agent_at": ago()}])
def test_today_says_at_once_that_they_may_need_help_also_after_the_call(house, then):
    live_id = on_the_phone(house)
    need_help(house.sarvam)
    rows(house)[0] |= then
    help_id = look(house.owner, live_id)["help"]
    line = {"id": live_id, "name": "Kamla", "help": help_id, "free": False}
    assert help_id and on_today(house.owner) == [line]
    assert on_today(house.other) == []


def test_a_new_call_does_not_hide_that_they_needed_help_in_the_last_one(house):
    first = on_the_phone(house)
    need_help(house.sarvam)
    rows(house)[0] |= {"started_at": ago(minutes=2), "ended_at": ago(minutes=1)}
    house.db.rows("help_alerts")[0]["created_at"] = ago(seconds=90)
    on_the_phone(house)
    (one,) = on_today(house.owner)
    assert one["id"] == first and one["help"]


def test_today_has_one_line_for_each_person_with_their_newest_call(house):
    on_the_phone(house)
    rows(house)[0]["started_at"] = ago(minutes=2)
    newest = on_the_phone(house)
    assert [each["id"] for each in on_today(house.owner)] == [newest]


def test_today_says_it_for_the_shared_number_too(shared):
    live_id = on_the_phone(shared)
    assert [each["id"] for each in on_today(shared.owner)] == [live_id]


# --- Join


def test_the_agent_hears_yes_once_and_only_after_the_press(house):
    live_id = on_the_phone(house)
    assert says(house) == "no"
    assert press(house.owner, live_id) == press(house.owner, live_id) == 204
    assert says(house, OTHER) == "no" and says(house, "") == "no"
    assert [says(house), says(house)] == ["yes", "no"]


def test_two_questions_at_once_get_one_yes(house, monkeypatch):
    """Both have seen the press before either is counted, so the database has to decide."""
    press(house.owner, on_the_phone(house))
    line, seen = phone_line.settings(), []
    needs_help = live.needs_help

    async def waits_for_the_other(*args):
        seen.append(args)
        while len(seen) < 2:
            await asyncio.sleep(0)
        return await needs_help(*args)

    monkeypatch.setattr(live, "needs_help", waits_for_the_other)

    async def both():
        return await asyncio.gather(*(api.wants_them(NUMBER, line) for _ in range(2)))

    assert sorted(asyncio.run(both())) == [False, True]


def test_a_press_counts_for_one_call_only(house):
    """Also when a declined transfer comes back to the AI as a new call."""
    first = on_the_phone(house)
    press(house.owner, first)
    rows(house)[0]["started_at"] = ago(minutes=2)
    hang_up(house, start_datetime=ago(minutes=2))
    second = on_the_phone(house)
    assert says(house) == "no"
    assert look(house.owner, first)["state"] == "over"
    assert look(house.owner, second)["can_join"] is True


@pytest.mark.parametrize("pressed", [0, 1])
def test_two_calls_from_one_number_get_a_no_for_both(house, pressed):
    """One of them may have faked it, and we can't tell which agent asks."""
    calls = [on_the_phone(house), None]
    if pressed == 0:
        assert press(house.owner, calls[0]) == 204
    calls[1] = on_the_phone(house)
    for each, row in zip(calls, rows(house), strict=True):
        found = look(house.owner, each)
        assert (found["state"], found["can_join"]) == ("on", False)
        assert press(house.owner, each) == 409
        assert row["ended_at"] is None
    assert [says(house), says(house)] == ["no", "no"]


def test_calls_that_began_together_stay_a_no_when_one_ends(house):
    """The end of one can't be told from the end of the other."""
    first = on_the_phone(house)
    press(house.owner, first)
    on_the_phone(house)
    rows(house)[1]["ended_at"] = ago(seconds=0)
    assert says(house) == "no"
    assert look(house.owner, first)["can_join"] is False


def test_only_the_agent_can_ask(house):
    press(house.owner, on_the_phone(house))
    assert connect(house, secret="x" * 32).status_code == 403
    assert house.sarvam.post("/api/line/join", json={"phone": NUMBER}).status_code == 403
    assert says(house) == "yes"  # nothing was used up


def test_join_is_off_without_its_switch(house, monkeypatch):
    live_id = on_the_phone(house)
    press(house.owner, live_id)
    monkeypatch.delenv("LINE_JOINS")
    assert says(house) == "no"
    assert press(house.owner, live_id) == 404
    assert look(house.owner, live_id)["can_join"] is False


def test_nobody_is_put_through_from_the_shared_number(shared):
    """The agent knows one number only, and there it could be the wrong user's."""
    live_id = on_the_phone(shared)
    assert look(shared.owner, live_id)["can_join"] is False
    assert press(shared.owner, live_id) == 404
    rows(shared)[0]["join_pressed_at"] = ago(seconds=1)
    assert says(shared) == "no"


@pytest.mark.parametrize("body", [b"", b"no json", b'{"phone": ["a secret"]}', b'{"phone": null}'])
def test_a_question_we_cannot_read_gets_a_no(house, caplog, body):
    press(house.owner, on_the_phone(house))
    headers = {"Authorization": f"Bearer {HOOK}"}
    answer = house.sarvam.post("/api/line/join", content=body, headers=headers)
    assert (answer.status_code, answer.json()) == (200, {"connect": "no"})
    assert "secret" not in caplog.text


@pytest.mark.parametrize("name", ["recent", "needs_help", "tell_agent"])
def test_when_the_database_fails_nobody_is_put_through(house, monkeypatch, name):
    press(house.owner, on_the_phone(house))

    async def fails(*_):
        raise store.StoreError("no")

    monkeypatch.setattr(live, name, fails)
    assert says(house) == "no"


def test_we_answer_before_the_agent_gives_up():
    """It waits 2 seconds (voice-agents/join.md), because someone could be asking for help."""
    assert api.ANSWERS_WITHIN < 2


def test_an_answer_that_takes_too_long_is_a_no(house, monkeypatch):
    press(house.owner, on_the_phone(house))
    monkeypatch.setattr(api, "ANSWERS_WITHIN", 0.01)

    async def slow(*_):
        await asyncio.sleep(1)

    monkeypatch.setattr(live, "needs_help", slow)
    assert says(house) == "no"


# --- an emergency


@pytest.mark.parametrize("pressed", [True, False])
def test_an_emergency_alerts_as_before_and_then_nobody_is_put_through(house, pressed):
    live_id = on_the_phone(house)
    if pressed:
        press(house.owner, live_id)
    assert need_help(house.sarvam).json() == {"ok": True}
    assert house.told[-1][1]["kind"] == "emergency"
    assert says(house) == "no"
    found = look(house.owner, live_id)
    assert found["help"] == str(incoming.id_for("call-1")) and found["can_join"] is False
    assert press(house.owner, live_id) == 409


@pytest.mark.parametrize("state", ["on", "joining", "told", "over"])
@pytest.mark.parametrize("joins", ["1", ""])
def test_in_every_state_the_page_goes_to_the_emergency(house, monkeypatch, state, joins):
    monkeypatch.setenv("LINE_JOINS", joins)
    live_id = on_the_phone(house)
    (row,) = rows(house)
    row["join_pressed_at"] = None if state == "on" else ago(seconds=3)
    row["told_agent_at"] = ago(seconds=2) if state == "told" else None
    row["ended_at"] = ago(seconds=1) if state == "over" else None
    assert look(house.owner, live_id)["help"] is None
    need_help(house.sarvam)
    help_id = look(house.owner, live_id)["help"]
    assert house.told[-1][1]["open"] == f"/help#{help_id}"
    assert house.owner.get(f"/api/help/{help_id}").json()["state"] == "phone"


def test_also_on_the_shared_number(shared):
    live_id = on_the_phone(shared)
    need_help(shared.sarvam)
    assert shared.told[-1][1]["open"] == f"/help#{look(shared.owner, live_id)['help']}"


def test_an_earlier_emergency_does_not_stop_a_later_join(house):
    on_the_phone(house)
    need_help(house.sarvam)
    house.db.rows("help_alerts")[0]["created_at"] = ago(minutes=1)
    rows(house)[0] |= {"started_at": ago(minutes=2), "ended_at": ago(minutes=1)}
    press(house.owner, on_the_phone(house))
    assert says(house) == "yes"


# --- what the agent will be told, in voice-agents/


@pytest.mark.parametrize(
    "rule",
    [
        '`{"phone": <User Identifier>}`',
        "Call tool:can_connect once.",
        "Asking for this is not a goodbye.",
        "Never call can_connect or call_transfer in mode closed, or in a reply that says goodbye",
        "never say that {{user_name}} will pick up",
        "After an emergency, never call either of them again in this call",
        "Never transfer this call, even if connect is yes.",
        "answer that first, and do not call can_connect in that reply or later",
        "| Max wait | 2 seconds",
    ],
)
def test_the_instructions_for_join_have_the_safety_rules(rule):
    assert rule in (ROOT / "voice-agents/join.md").read_text(encoding="utf-8")


def test_the_live_agents_instructions_know_nothing_of_join_yet():
    text = (ROOT / "voice-agents/instructions.md").read_text(encoding="utf-8")
    assert "can_connect" not in text and "transfer" not in text


# --- the end


def test_the_end_of_the_call_ends_the_row(house):
    live_id = on_the_phone(house)
    hang_up(house)
    assert look(house.owner, live_id)["state"] == "over"
    assert house.taken == [("Meera", "Kamla")]


def test_also_when_they_hung_up_without_a_word(house):
    live_id = on_the_phone(house)
    hang_up(house, interaction_transcript=[])
    assert look(house.owner, live_id)["state"] == "over"
    assert not house.taken


def test_the_end_of_an_earlier_call_does_not_end_the_next(house):
    live_id = on_the_phone(house)
    hang_up(house, start_datetime=ago(minutes=2))
    assert look(house.owner, live_id)["state"] == "on"


def test_a_late_end_does_not_close_the_call_after_a_redial(house):
    """They hung up after 10 seconds and rang again, and Sarvam reports the first call only now."""
    first, second = on_the_phone(house), on_the_phone(house)
    rows(house)[0]["started_at"] = ago(seconds=24)
    rows(house)[1]["started_at"] = ago(seconds=3)
    for _ in range(2):  # it can be delivered twice
        hang_up(house, start_datetime=ago(seconds=25))
        assert look(house.owner, first)["state"] == "over"
        assert look(house.owner, second) | {"name": ""} == {
            "state": "on",
            "name": "",
            "person_id": house.kamla["id"],
            "can_join": True,
            "help": None,
            "brings": None,
            "by_link": False,
            "was_free": False,
        }


def test_an_end_without_a_time_closes_only_a_call_that_is_alone(house):
    live_id = on_the_phone(house)
    on_the_phone(house)
    hang_up(house, start_datetime=None)
    assert look(house.owner, live_id)["state"] == "on"
    rows(house).pop()
    hang_up(house, start_datetime=None)
    assert look(house.owner, live_id)["state"] == "over"


def test_the_check_for_an_emergency_never_waits_for_our_own_note(house, monkeypatch):
    order = []

    async def slow(*_):
        for _ in range(200):
            if order:
                break
            await asyncio.sleep(0.005)
        order.append("noted")
        raise RuntimeError("no")

    async def take(*_args):
        order.append("checked")

    monkeypatch.setattr(live, "end", slow)
    monkeypatch.setattr(phone_line, "take", take)
    on_the_phone(house)
    hang_up(house)
    assert order == ["checked", "noted"]


# --- what stays on a locked screen


def test_once_the_call_is_over_the_next_notification_takes_its_place(house, monkeypatch):
    async def write(*_):
        return False

    monkeypatch.setattr(phone_line, "take", TAKE)
    monkeypatch.setattr(phone_line, "_write", write)
    on_the_phone(house)
    hang_up(house)
    now, later = (each[1] for each in house.told)
    assert (now["kind"], later["kind"]) == ("on_line", "rang")
    assert now["tag"] == later["tag"]


def test_also_when_they_said_nothing(house):
    on_the_phone(house)
    for _ in range(2):
        hang_up(house, interaction_transcript=[])
    now, later = (each[1] for each in house.told)  # and only once
    assert later["kind"] == "rang" and now["tag"] == later["tag"]


def test_neither_takes_the_place_of_an_emergency(house):
    on_the_phone(house)
    need_help(house.sarvam)
    hang_up(house, interaction_transcript=[])
    tags = {each[1]["kind"]: each[1]["tag"] for each in house.told}
    assert set(tags) == {"on_line", "emergency", "rang"}
    assert tags["emergency"] not in (tags["on_line"], tags["rang"])


def test_the_end_on_the_shared_number(shared):
    live_id = on_the_phone(shared)
    hang_up(shared)
    assert look(shared.owner, live_id)["state"] == "over"


def test_a_call_is_taken_even_if_its_end_cannot_be_noted(house, monkeypatch):
    async def fails(*_):
        raise RuntimeError("no")

    monkeypatch.setattr(live, "end", fails)
    on_the_phone(house)
    hang_up(house)
    assert house.taken == [("Meera", "Kamla")]


# --- the daily clean-up


@pytest.fixture
def timer(house, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "secret")
    house.faults = []

    async def note(kind, times=1):
        house.faults.append(kind)

    monkeypatch.setattr(faults, "note", note)
    return lambda: house.sarvam.get("/api/clean-up", headers={"Authorization": "Bearer secret"})


def test_a_day_later_nothing_is_left_of_it(house, timer):
    on_the_phone(house)
    timer()
    assert len(rows(house)) == 1
    rows(house)[0]["started_at"] = ago(hours=25)
    timer()
    assert not rows(house)


STEPS = [
    (store, "forget_old_sessions"),
    (store, "forget_old_invites"),
    (store, "forget_old_others"),
    (store, "forget_old_networks"),
    (module.alerts, "forget_old"),
    (live, "forget_old"),
    (module.own_phones, "forget_old_codes"),
    (module.linked, "forget_old_invites"),
    (module.circles, "tidy_up"),
    (module.stops, "forget_old_faults"),
    (module.stops, "give_up_on_lost_recaps"),
]


def test_expired_spaces_go_first_and_each_step_fails_alone(house, timer, monkeypatch):
    done = []

    def breaks(name):
        async def step():
            done.append(name)
            raise RuntimeError("no")

        return step

    for where, name in STEPS:
        monkeypatch.setattr(where, name, breaks(name))

    async def forget_expired(_at_most):
        done.append("expired")
        return 2

    monkeypatch.setattr(module, "forget_expired", forget_expired)
    answer = timer()
    assert (answer.status_code, answer.json()) == (200, {"deleted": 2})
    assert done == ["expired", *(name for _, name in STEPS)]
    assert len(house.faults) == len(STEPS)


def test_the_other_steps_run_when_the_expired_spaces_cannot_be_read(house, timer, monkeypatch):
    async def fails(_at_most):
        raise store.StoreError("no")

    monkeypatch.setattr(store, "expired_users", fails)
    on_the_phone(house)
    rows(house)[0]["started_at"] = ago(hours=25)
    assert timer().json() == {"deleted": 0}
    assert not rows(house) and house.faults


def expired_spaces(monkeypatch, *names):
    async def expired_users(_at_most):
        return [store.User(at, name) for at, name in enumerate(names)]

    monkeypatch.setattr(store, "expired_users", expired_users)


def test_a_space_that_takes_too_long_does_not_hold_up_the_others(house, timer, monkeypatch):
    expired_spaces(monkeypatch, "slow", "quick")
    monkeypatch.setattr(module, "ONE_SPACE_TAKES", 0.01)

    async def forget(user):
        if user.name == "slow":
            await asyncio.sleep(5)

    monkeypatch.setattr(module, "forget_everything", forget)
    assert timer().json() == {"deleted": 1}


def test_deleting_spaces_leaves_time_for_the_rest(house, timer, monkeypatch):
    """The next night goes on where this one stopped."""
    expired_spaces(monkeypatch, "a", "b", "c")
    monkeypatch.setattr(module, "SPACES_TAKE", 0.01)

    async def forget(_user):
        await asyncio.sleep(0.02)

    monkeypatch.setattr(module, "forget_everything", forget)
    on_the_phone(house)
    rows(house)[0]["started_at"] = ago(hours=25)
    assert timer().json() == {"deleted": 1}
    assert not rows(house)


def test_the_clean_up_fits_into_the_time_the_server_has():
    vercel = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    most = vercel["services"]["api"]["functions"]["index.py"]["maxDuration"]
    assert module.SPACES_TAKE + module.ONE_SPACE_TAKES <= most * 2 / 3


# --- only accounts that the owner named


def reached(phone_key=KEY) -> list[str]:
    return [each.user.name for each in asyncio.run(lines.on_lists(phone_key))]


def test_a_caller_is_never_matched_to_someone_who_was_not_named(shared):
    shared.person(shared.other, "Aai", phone_key=KEY)
    assert reached() == ["Meera"]
    assert ring(shared)["user_name"] == "Meera"
    shared.user(shared.other)["phone_access"] = True
    assert reached() == ["Meera", "Tara"]
    shared.user(shared.other)["phone_access"] = False  # taken back, though they left it on
    assert reached() == ["Meera"]


def test_accounts_that_were_not_named_take_no_place_in_the_limit(shared):
    """Enough of them with the same number would otherwise hide the one it is for."""
    shared.db.rows("people").clear()
    for at in range(lines.MOST_FOUND + 1):
        shared.person(shared.account(f"Someone{at}", line_on=True), "Aai", phone_key=KEY)
    shared.person(shared.account("Zoya", line_on=True, phone_access=True), "Aai", phone_key=KEY)
    assert reached() == ["Zoya"]


def test_someone_who_was_not_named_sees_nothing_of_the_line(shared):
    nothing = {"shared": False, "on": False, "number": None, "has_own": False}
    found = shared.other.get("/api/me/line").json()
    assert found | nothing == found
    assert shared.other.get("/api/me").json()["has_line"] is False
    assert shared.other.patch("/api/me/line", json={"on": True}).status_code == 404
    for client in (shared.owner, shared.other):
        shared.user(client)["phone_access"] = client is shared.other
        found = client.get("/api/me/line").json()
        assert found["shared"] and found["on"] and found["number"] == "a made-up number"
        assert client.get("/api/me").json()["has_line"] is True
        assert client.patch("/api/me/line", json={"on": True}).status_code == 204


def test_only_named_accounts_can_let_the_ai_ring_a_phone(house, monkeypatch):
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    theirs = house.person(house.other, "Aai", phone_key=KEY)
    path = f"/api/people/{theirs['id']}/phone-ring"
    assert house.other.get(path).json()["on"] is False
    assert house.other.post(path, json={"phone": NUMBER}).status_code == 404
    assert module.ring_out.may_use(store.User(9, "Zoya")) is None
    assert module.ring_out.may_use(store.User(9, "Zoya", phone_access=True))
    assert module.ring_out.may_use(store.User(9, "Zoya", is_owner=True))
    assert module.ring_out.may_use(store.User(9, "Z", phone_access=True, expires_at=ago())) is None


# --- how fast the server wakes up for a call


def test_the_api_never_gets_the_workers_packages_by_default():
    """They are 160 MB. With them our answer came after the agent had given up waiting."""
    project = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))

    def name(wanted: str) -> str:
        return wanted.replace("[", " ").replace(">", " ").replace("=", " ").split()[0]

    groups = project["dependency-groups"]
    heavy = {name(each) for each in groups["worker"]}
    assert "livekit-agents" in heavy
    assert not heavy & {name(each) for each in project["project"]["dependencies"]}
    # uv installs "dev" unless told otherwise, and Vercel leaves out only that one.
    assert project.get("tool", {}).get("uv", {}).get("default-groups", ["dev"]) == ["dev"]
    for group, wanted in groups.items():
        if group not in ("dev", "worker"):
            assert {"include-group": "worker"} not in wanted
            assert not heavy & {name(each) for each in wanted if isinstance(each, str)}
