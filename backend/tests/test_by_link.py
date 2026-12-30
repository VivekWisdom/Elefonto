"""A call by link, for the user who made it: told that they are free, and found again after a reload."""

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from livekit import api as livekit

from elefonto import notify, rings, store, switches
from elefonto.api import app as module
from elefonto.api import by_link
from elefonto.core.flow import Event, Outcome, State
from elefonto.notify import Kind, Note
from elefonto.rooms import ANSWER_TOPIC, WATCHING, CallStatus, room_name
from elefonto.worker import agent, mammi

from .test_worker import call, finish, recap_writer, saved  # noqa: F401


@pytest.fixture
def notes(monkeypatch):
    """What browsers and what phones were told, each with the tag that a later one replaces."""
    seen = {"browsers": [], "phones": []}

    async def tell(_user, note, **_):
        shown = json.loads(note.payload("en"))
        seen["browsers"].append((note.kind, shown["open"], shown["tag"]))
        return True

    async def show(_user, notice):
        seen["phones"].append((notice.body, notice.opens, notice.replaces))
        return True

    monkeypatch.setattr(notify, "tell", tell)
    monkeypatch.setattr(rings, "_show", show)
    monkeypatch.setenv("FREE_NOTICE", "1")
    monkeypatch.setattr(agent, "WATCHED_FOR", 0.05)

    async def no_change():
        pass

    monkeypatch.setattr(switches, "fresh", no_change)
    return seen


def said(kind):
    return rings.BROUGHT[kind]["en"]  # the user's screens


def they_are_free(call, *, watched=(), then=None):  # noqa: F811
    """Until the AI has said that it is fetching the user. `watched`: when the page said it is in front."""
    call.perform = lambda move: agent.Call.perform(call, move)
    call.session = SimpleNamespace(interrupt=lambda **_: asyncio.sleep(0))
    call.touch, call.interpreter = lambda: None, None
    call.ctx = SimpleNamespace(room=SimpleNamespace(remote_participants={}))

    async def nothing(*_args, **_named):
        pass

    call.publish = call.play = call.keep_holding = nothing

    async def scenario():
        call.session.input = SimpleNamespace(set_audio_enabled=lambda _on: None)
        call.flow.state = State.CHECKING_THEM
        if watched:
            call.on_data(watching())
        assert call.dispatch(Event.THEY_ARE_FREE)
        began = time.monotonic()
        for after in watched[1:]:
            await asyncio.sleep(max(0, began + after - time.monotonic()))
            call.on_data(watching())
        await asyncio.sleep(0.02)
        if then:
            then()
        await asyncio.sleep(0.12)
        for timer in call.timers:
            timer.cancel()
        if call.saves:
            await asyncio.wait(call.saves)

    asyncio.run(scenario())


def watching(participant=None, data=WATCHING):
    return SimpleNamespace(participant=participant, topic=ANSWER_TOPIC, data=data)


# --- they are free


def test_the_user_is_told_at_the_moment_they_say_yes(call, notes):  # noqa: F811
    they_are_free(call)
    page, tag = f"/live#{call.record.id}", str(call.record.id)
    assert notes["browsers"] == [(Kind.FREE_NOW, page, tag)]
    assert notes["phones"] == [(said("free_now"), page, tag)]


def test_no_notice_while_the_page_of_this_call_is_in_front(call, notes):  # noqa: F811
    leave = lambda: call.dispatch(Event.I_DECLINED)
    they_are_free(call, watched=(0, 0.02, 0.04), then=leave)
    assert notes == {"browsers": [], "phones": []}


def test_whoever_puts_the_page_away_meanwhile_is_told_after_all(call, notes):  # noqa: F811
    they_are_free(call, watched=(0, 0.03))
    assert [kind for kind, *_ in notes["browsers"]] == [Kind.FREE_NOW]


def test_a_browser_cant_say_that_the_page_is_in_front(call, notes):  # noqa: F811
    call.on_data(watching(participant=object()))
    call.on_data(watching(data=b"something else"))
    they_are_free(call)
    assert len(notes["browsers"]) == 1


def test_off_without_its_setting_or_its_switch(call, notes, monkeypatch):  # noqa: F811
    monkeypatch.setattr(switches, "allows", lambda feature: feature != "free_notice")
    they_are_free(call)
    monkeypatch.setattr(switches, "allows", lambda _feature: True)
    monkeypatch.delenv("FREE_NOTICE")
    call.flow = agent.Flow()
    they_are_free(call)
    assert notes == {"browsers": [], "phones": []}


def test_a_made_up_mammi_who_answers_live_is_never_free(call, notes):  # noqa: F811
    """The visitor made that call a moment ago and looks at it, and no AI may seem to wait for them."""
    assert mammi.ActedCall.tells_free is False
    call.tells_free = False
    they_are_free(call)
    assert notes == {"browsers": [], "phones": []}


# --- how it ends


@pytest.mark.usefixtures("no_database")
@pytest.mark.parametrize(
    ("outcome", "browsers", "phones"),
    [
        (Outcome.COMPANION, ["chatted"], "was_free"),  # the recap says more, with the same tag
        (Outcome.MISSED, ["was_free"], "was_free"),
        (Outcome.HUNG_UP, ["was_free"], "was_free"),
        (Outcome.BUSY, ["call_over"], "call_over"),
        (Outcome.STOPPED, ["call_over"], "call_over"),  # nobody is told to call them
        (Outcome.FAILED, ["call_over"], "call_over"),
        (Outcome.EMERGENCY, [], "call_over"),  # in browsers the alert has taken its place
        (Outcome.CONNECTED, [], None),  # they talk right now, so nothing is over
    ],
)
def test_the_notice_changes_with_the_end_of_the_call(
    call,  # noqa: F811
    saved,  # noqa: F811
    recap_writer,  # noqa: F811
    notes,
    outcome,
    browsers,
    phones,
):
    call.said_free = True
    call.alerted = outcome is Outcome.EMERGENCY
    call.said_stop = outcome is Outcome.STOPPED
    finish(call, outcome)
    assert [kind for kind, *_ in notes["browsers"]] == browsers
    assert {tag for *_, tag in notes["browsers"]} <= {str(call.record.id)}
    page, tag = f"/people/{call.person.id}", str(call.record.id)
    assert notes["phones"] == ([(said(phones), page, tag)] if phones else [])


@pytest.mark.usefixtures("no_database")
def test_a_stop_found_only_in_the_chat_never_ends_in_call_them(
    call,  # noqa: F811
    saved,  # noqa: F811
    recap_writer,  # noqa: F811
    notes,
):
    call.said_free = call.said_stop = True
    finish(call, Outcome.COMPANION)
    assert [kind for kind, *_ in notes["browsers"]] == [Kind.CALL_OVER]
    assert notes["phones"][0][0] == said("call_over")


@pytest.mark.usefixtures("no_database")
def test_without_that_notice_nothing_more_is_said_than_before(
    call,  # noqa: F811
    saved,  # noqa: F811
    recap_writer,  # noqa: F811
    notes,
):
    finish(call, Outcome.MISSED)
    assert notes == {"browsers": [], "phones": []}


# --- after the two have talked, when the AI is long gone


def room_is_over(home, outcome, *, notice, event="room_finished"):
    status = CallStatus("connected", outcome, notice=notice).dump()
    room = livekit.Room(name=room_name(home.made["id"]), metadata=status)
    asyncio.run(by_link.livekit_said(livekit.WebhookEvent(event=event, room=room)))


def test_once_the_two_have_hung_up_free_now_is_over_too(home, notes):
    room_is_over(home, "connected", notice=True, event="participant_left")
    room_is_over(home, "connected", notice=False)
    room_is_over(home, "stopped", notice=True)  # the worker has said so
    assert notes == {"browsers": [], "phones": []}
    room_is_over(home, "connected", notice=True)
    assert [(kind, tag) for kind, _, tag in notes["browsers"]] == [
        (Kind.CALL_OVER, home.made["id"])
    ]
    assert notes["phones"][0][0] == said("call_over")


@pytest.mark.parametrize("name", ["elephant-1", "family-1", "with_1", "call-x"])
@pytest.mark.parametrize("metadata", ["", "{}", "not json"])
def test_other_rooms_are_left_alone(notes, name, metadata):
    room = livekit.Room(name=name, metadata=metadata)
    asyncio.run(by_link.livekit_said(livekit.WebhookEvent(event="room_finished", room=room)))
    assert notes == {"browsers": [], "phones": []}


def test_the_room_says_that_there_was_a_notice_only_if_there_was(call, notes):  # noqa: F811
    assert "notice" not in CallStatus("connected", "connected").dump()
    shown = []

    async def update(wanted):
        shown.append(CallStatus.load(wanted.metadata).notice)

    room = SimpleNamespace(update_room_metadata=update)
    call.ctx = SimpleNamespace(
        job=SimpleNamespace(room=SimpleNamespace(name="call-1")), api=SimpleNamespace(room=room)
    )
    asyncio.run(agent.Call.publish(call, CallStatus("connected")))
    call.said_free = True
    asyncio.run(agent.Call.publish(call, CallStatus("connected")))
    assert shown == [False, True]


def test_the_page_is_told_whether_it_has_to_say_that_it_is_in_front(home, monkeypatch):
    says = lambda: home.client.get("/api/me").json()["tells_free"]
    monkeypatch.delenv("FREE_NOTICE", raising=False)
    assert says() is False
    monkeypatch.setenv("FREE_NOTICE", "1")
    assert says() is True
    monkeypatch.setattr(switches, "allows", lambda feature: feature != "free_notice")
    assert says() is False


# --- found again by the user who made it


@pytest.fixture
def home(world):
    client = world.account("Meera")
    now = datetime.now(UTC).isoformat()
    who = {"relation": "mother", "language": "en", "timezone": "Asia/Kolkata", "is_adult": True}
    who |= {"consent_at": now}
    person = world.person(client, "Asha", **who)
    made = client.post("/api/calls", json={"person_id": person["id"], "confirmed": True})
    assert made.status_code == 200, made.text
    row = next(one for one in world.db.rows("calls") if str(one["id"]) == made.json()["id"])

    def room(state, outcome=None, **more):
        """None: LiveKit has no such room."""
        name = room_name(made.json()["id"])
        world.livekit.rooms.pop(name, None)
        if state:
            status = CallStatus(state, outcome, **more).dump()
            world.livekit.rooms[name] = livekit.Room(name=name, metadata=status, num_participants=1)

    return SimpleNamespace(
        world=world, client=client, person=person, made=made.json(), row=row, room=room
    )


@pytest.fixture(autouse=True)
def looks_anew(monkeypatch):
    from elefonto.api import places

    monkeypatch.setattr(places, "GLANCE_LASTS", 0, raising=False)
    monkeypatch.setattr(places, "_glance", None, raising=False)


def mine(home, client=None):
    return (client or home.client).get(f"/api/calls/{home.made['id']}/mine")


def test_after_a_reload_the_page_gets_its_call_back_and_can_join(home):
    home.row["answers"] = 1
    home.room("companion")
    found = mine(home).json()
    kept = ("id", "host_key", "person", "language")
    assert {key: found[key] for key in kept} == {key: home.made[key] for key in kept}
    assert found["person_id"] == home.person["id"] and found["status"]["state"] == "companion"
    headers = {"X-Host-Key": found["host_key"]}
    joined = home.client.post(f"/api/calls/{found['id']}/join", headers=headers)
    assert joined.status_code == 200 and joined.json()["token"]


def test_nobody_else_gets_it(home):
    home.room("companion")
    assert mine(home, home.world.account("Tara")).status_code == 404
    assert mine(home, home.world.browser()).status_code in (401, 404)
    # The link's own page has no account, and learns no key.
    assert "host_key" not in mine(home, home.world.browser()).text


def test_a_link_that_nobody_opened_yet_still_waits(home):
    assert mine(home).json()["status"]["state"] == "waiting"
    home.row["created_at"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    assert mine(home).json()["status"]["state"] == "ended"


def test_a_call_that_is_over_says_how_it_went(home):
    home.row.update(answers=1, outcome="companion")
    status = mine(home).json()["status"]
    assert (status["state"], status["outcome"]) == ("ended", "companion")


def test_a_direct_call_isnt_found_that_way(home):
    home.row["kind"] = "direct"
    assert mine(home).status_code == 404


def test_the_page_in_front_is_passed_on_to_the_ai(home, monkeypatch):
    passed = []

    async def tell_the_ai(call_id, message):
        passed.append((str(call_id), message))

    monkeypatch.setattr(module, "tell_the_ai", tell_the_ai)
    path = f"/api/calls/{home.made['id']}/watching"
    headers = {"X-Host-Key": home.made["host_key"]}
    assert home.client.post(path, headers=headers).status_code == 204
    assert passed == [(home.made["id"], WATCHING)]
    assert home.client.post(path, headers={"X-Host-Key": "x"}).status_code == 403

    async def no_room(*_):
        raise livekit.ServerError("not_found", "no room", status=404)

    monkeypatch.setattr(module, "tell_the_ai", no_room)
    assert home.client.post(path, headers=headers).status_code == 204


# --- the page behind the notice


def live(home, client=None):
    return (client or home.client).get(f"/api/live/{home.made['id']}")


def test_the_notice_leads_to_the_page_of_the_call(home):
    home.row["answers"] = 1
    home.room("checking_me", join_by=time.time() + 20)
    found = live(home).json()
    assert (found["state"], found["name"], found["by_link"]) == ("on", "Asha", True)
    assert found["person_id"] == home.person["id"] and found["help"] is None
    assert not found["can_join"], "that one is for the phone line"
    assert live(home, home.world.account("Tara")).status_code == 404


@pytest.mark.parametrize(
    ("outcome", "free"),
    [
        ("companion", True),
        ("missed", True),
        ("connected", False),
        ("stopped", False),
        (None, False),
    ],
)
def test_too_late_it_says_whether_they_were_free(home, outcome, free):
    home.row.update(answers=1, outcome=outcome)
    found = live(home).json()
    assert (found["state"], found["was_free"]) == ("over", free)


def test_whoever_asked_us_to_stop_isnt_to_be_called(home):
    home.row.update(answers=1, outcome="companion")
    home.person["stopped_at"] = datetime.now(UTC).isoformat()
    assert live(home).json()["was_free"] is False


def test_someone_who_may_need_help_comes_first(home):
    home.row["answers"] = 1
    home.room("help", "emergency")
    assert live(home).json()["help"] == home.made["id"]


def test_the_notice_and_the_answers_hold_no_key(home):
    person = asyncio.run(store.find_call(home.row["id"])).person
    shown = Note(Kind.FREE_NOW, person, home.made["id"]).payload("en").decode()
    home.room("checking_me")
    for text in (shown, live(home).text):
        assert home.made["host_key"] not in text and "token" not in text
