"""Someone is on the phone with the AI right now: the alert, Join, and who may use the phone line.

All people and numbers are made up."""

import asyncio
import logging
import tomllib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import faults, notify, phone_line, store
from elefonto.api import app as module
from elefonto.api import live as api
from elefonto.config import ROOT
from elefonto.core import incoming
from elefonto.notify import Kind, Note
from elefonto.stores import line as lines
from elefonto.stores import live

from .test_help import need_help
from .test_phone_line import HASHING, HOOK, NUMBER, SIGNING, ask, deliver, finished
from .test_ring_out import SETTINGS
from .test_rules import person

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


# --- Join


def test_the_agent_hears_yes_once_and_only_after_the_press(house):
    live_id = on_the_phone(house)
    assert says(house) == "no"
    assert press(house.owner, live_id) == press(house.owner, live_id) == 204
    assert says(house, OTHER) == "no" and says(house, "") == "no"
    assert [says(house), says(house)] == ["yes", "no"]


def test_two_questions_at_once_get_one_yes(house):
    press(house.owner, on_the_phone(house))
    line = phone_line.settings()

    async def both():
        return await asyncio.gather(*(api.wants_them(NUMBER, line) for _ in range(2)))

    assert sorted(asyncio.run(both())) == [False, True]


def test_a_press_counts_for_one_call_only(house):
    """Also when a declined transfer comes back to the AI as a new call."""
    first = on_the_phone(house)
    press(house.owner, first)
    second = on_the_phone(house)
    assert says(house) == "no"
    assert look(house.owner, first)["state"] == "over"
    assert look(house.owner, second)["state"] == "on"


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


@pytest.mark.parametrize("name", ["pressed_since", "needs_help", "tell_agent"])
def test_when_the_database_fails_nobody_is_put_through(house, monkeypatch, name):
    press(house.owner, on_the_phone(house))

    async def fails(*_):
        raise store.StoreError("no")

    monkeypatch.setattr(live, name, fails)
    assert says(house) == "no"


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
    assert look(house.owner, live_id) | {"name": "", "person_id": 0} == {
        "state": "on",
        "name": "",
        "person_id": 0,
        "can_join": False,
    }
    assert press(house.owner, live_id) == 409


def test_an_earlier_emergency_does_not_stop_a_later_join(house):
    on_the_phone(house)
    need_help(house.sarvam)
    house.db.rows("help_alerts")[0]["created_at"] = ago(minutes=1)
    press(house.owner, on_the_phone(house))
    assert says(house) == "yes"


# --- what the agent will be told, in voice-agents/


@pytest.mark.parametrize(
    "rule",
    [
        '`{"phone": <User Identifier>}`',
        "At most once in a reply",
        "never say that {{user_name}} will pick up",
        "After an emergency, never call either of them again in this call",
        "Never transfer this call, even if connect is yes.",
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
    (module.own_messages, "forget_old"),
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
