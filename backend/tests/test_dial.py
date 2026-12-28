"""A call through the app to an ordinary phone: who may be rung, when, and never a real one."""

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from livekit import api as livekit
from livekit import rtc

from elefonto import store
from elefonto.config import ROOT
from elefonto.core import dial, incoming
from elefonto.core.dial import NoDial, Unreached
from elefonto.core.rules import Refusal
from elefonto.rooms import READY, RELATIVE, RINGING, CallStatus
from elefonto.worker import agent, by_phone
from elefonto.worker.by_phone import PhoneCall

from .test_budget import zone_at_noon

PHONE = "+999000000042"
REAL = "+919876543210"
SECRET = "p" * 32
SETTINGS = {
    "DIAL": "1",
    "DIAL_TRUNK": "ST_made_up",
    "LINE_USER_ID": "1",
    "LINE_HOOK_SECRET": "a" * 32,
    "LINE_WEBHOOK_SECRET": "b" * 32,
    "PHONE_KEY_SECRET": SECRET,
}
OF = {phone: incoming.phone_key(phone, SECRET) for phone in (PHONE, REAL)}


@pytest.fixture
def home(world, monkeypatch):
    """Tara may ring phones. Aai said yes, and it is noon where she lives."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    world.rung = []

    async def create_sip_participant(wanted):
        world.rung.append(wanted)

    sip = SimpleNamespace(create_sip_participant=create_sip_participant)
    monkeypatch.setattr(livekit.LiveKitAPI, "sip", sip, raising=False)
    world.tara = world.account("Tara", phone_access=True)
    now = datetime.now(UTC).isoformat()
    values = {"timezone": zone_at_noon(), "consent_at": now, "relation": "mother"}
    values |= {"age_group": "60_74", "phone_key": OF[PHONE], "phone_ending": PHONE[-4:]}
    world.aai = world.person(world.tara, "Aai", **values)
    return world


def press(home, **sent):
    return home.tara.post(f"/api/people/{home.aai['id']}/phone-call", json=sent)


def ready(home) -> str:
    """The AI is in the room and says that the phone may ring."""
    answer = press(home)
    assert answer.status_code == 200, answer.text
    call_id = answer.json()["id"]
    home.livekit.rooms[f"call-{call_id}"].metadata = CallStatus(READY).dump()
    return call_id


def ring(home, call_id, phone=PHONE, who=None):
    return (who or home.tara).post(f"/api/calls/{call_id}/dial", json={"phone": phone})


def said(answer) -> tuple[int, str]:
    return answer.status_code, answer.json()["detail"]


def test_one_press_rings_the_phone_in_the_place_of_a_link(home):
    call_id = ready(home)
    assert home.rung == [], "nothing rings before the AI is ready to speak"
    assert ring(home, call_id).status_code == 204
    [wanted] = home.rung
    assert (wanted.sip_trunk_id, wanted.sip_call_to) == ("ST_made_up", PHONE)
    assert (wanted.room_name, wanted.participant_identity) == (f"call-{call_id}", RELATIVE)
    assert wanted.hide_phone_number and wanted.max_call_duration.seconds == 3600
    [sent] = home.livekit.sent_for
    assert PHONE not in sent.metadata


@pytest.mark.parametrize("missing", list(SETTINGS))
def test_it_is_off_unless_every_setting_is_there(home, monkeypatch, missing):
    monkeypatch.delenv(missing)
    assert press(home).status_code == 404


def test_only_for_accounts_that_the_owner_named(home):
    home.user(home.tara)["phone_access"] = False
    assert press(home).status_code == 404
    visitor = home.browser()
    visitor.post("/api/visit")
    assert visitor.post("/api/people/1/phone-call", json={}).status_code == 404


def test_no_real_phone_can_be_rung(home):
    """India's rules for automated calls aren't cleared. The country 999 doesn't exist."""
    home.aai.update(phone_key=OF[REAL], phone_ending=REAL[-4:])
    call_id = ready(home)
    assert said(ring(home, call_id, REAL)) == (409, NoDial.NOT_CLEARED)
    assert home.rung == []
    assert not any(dial.may_reach(one) for one in (REAL, "+14155550100", "+9198999", "999"))


def test_only_one_place_in_the_code_can_ring_a_phone_here():
    found = [
        path.name
        for path in (ROOT / "backend/src").rglob("*.py")
        for _ in re.findall(r"create_sip_participant\(", path.read_text(encoding="utf-8"))
    ]
    assert found == ["dial.py"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"consent_at": None}, Refusal.NO_CONSENT),
        ({"stopped_at": "2026-12-01T00:00:00+00:00"}, Refusal.STOPPED),
        ({"stop_heard_at": "2026-12-01T00:00:00+00:00"}, Refusal.MAY_HAVE_STOPPED),
        ({"consent_at": None, "is_practice": True}, Refusal.NO_CONSENT),
        ({"phone_ending": None}, NoDial.NO_NUMBER),
    ],
)
def test_who_is_never_rung(home, change, why):
    home.aai.update(change)
    assert said(press(home)) == (409, why)
    assert home.livekit.rooms == {}
    assert not [row for row in home.db.rows("calls") if row["person_id"] == home.aai["id"]]


@pytest.mark.parametrize("hour", [2, 8, 12, 23])
def test_there_are_no_fixed_hours(home, hour):
    ahead = (hour - datetime.now(UTC).hour) % 24
    home.aai["timezone"] = f"Etc/GMT-{ahead}" if ahead <= 14 else f"Etc/GMT+{24 - ahead}"
    assert press(home).status_code < 300


def test_a_stop_of_the_last_moment_still_counts(home):
    call_id = ready(home)
    take = store.take_answer

    async def and_she_says_stop(call):
        home.aai["stopped_at"] = datetime.now(UTC).isoformat()
        return await take(call)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(store, "take_answer", and_she_says_stop)
        assert said(ring(home, call_id)) == (409, Refusal.STOPPED)
    assert home.rung == [] and home.livekit.rooms == {}


def test_one_press_is_one_ring(home):
    call_id = ready(home)
    assert [ring(home, call_id).status_code for _ in range(3)] == [204, 409, 409]
    assert len(home.rung) == 1


def test_her_phone_rings_three_times_a_day_at_most(home):
    for _ in range(dial.A_DAY):
        assert ring(home, ready(home)).status_code == 204
    assert said(press(home)) == (409, NoDial.ENOUGH_TODAY)
    for row in home.db.rows("calls"):
        row["created_at"] = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
    assert press(home).status_code == 200


def test_nothing_rings_before_the_ai_can_speak(home):
    call_id = press(home).json()["id"]
    assert said(ring(home, call_id)) == (409, "not_ready")
    assert home.rung == []


def test_only_her_own_number_and_only_by_her_user(home):
    call_id = ready(home)
    assert said(ring(home, call_id, "+999000000043")) == (409, "other_number")
    assert ring(home, call_id, "hello").status_code == 422
    asha = home.account("Asha", phone_access=True)
    assert ring(home, call_id, who=asha).status_code == 404
    assert asha.delete(f"/api/calls/{call_id}/dial").status_code == 404
    assert home.rung == []


def test_the_link_page_cant_answer_such_a_call(home):
    call_id = ready(home)
    assert home.browser().post(f"/api/calls/{call_id}/answer").status_code == 404


def test_the_number_is_in_no_table_and_no_log(home, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)

    async def fails(_wanted):
        raise livekit.ServerError("unavailable", f"no route to {PHONE}", status=503)

    monkeypatch.setattr(livekit.LiveKitAPI.sip, "create_sip_participant", fails)
    assert said(ring(home, ready(home))) == (502, Unreached.NOT_PLACED)
    assert PHONE[1:] not in caplog.text and PHONE[1:] not in str(home.db.tables)


def test_the_user_can_change_their_mind_until_somebody_picks_up(home):
    call_id = ready(home)
    stop = f"/api/calls/{call_id}/dial"
    room = home.livekit.rooms[f"call-{call_id}"]
    room.metadata = CallStatus("opening").dump()
    assert said(home.tara.delete(stop)) == (409, "picked_up")
    room.metadata = CallStatus(RINGING).dump()
    assert home.tara.delete(stop).status_code == 204 and home.livekit.rooms == {}


# --- the AI's side


class Room:
    def __init__(self):
        self.remote_participants, self.open = {}, True

    def isconnected(self):
        return self.open


@pytest.fixture
def call(monkeypatch):
    """Only the part until somebody is on the line."""
    made = PhoneCall.__new__(PhoneCall)
    made.companion, made.left, made.told, made.over = None, False, [], []
    made.ctx = SimpleNamespace(room=Room(), shutdown=lambda reason: made.over.append(reason))

    async def publish(status):
        made.told.append((status.state, status.outcome))

    async def hang_up():
        made.over.append("hung up")

    made.publish, made.hang_up = publish, hang_up
    monkeypatch.setattr(by_phone, "LOOK_EVERY", 0.001)
    monkeypatch.setattr(by_phone, "SAYS_NOTHING_FOR", 0.02)
    monkeypatch.setattr(by_phone, "RUNG_WITHIN", 0.1)
    return made


def their_phone(status):
    return SimpleNamespace(identity=RELATIVE, attributes={"sip.callStatus": status})


def goes(call, *steps):
    """Each step is a status of their phone, or how it left."""

    async def go():
        waiting = asyncio.create_task(call.they_come())
        for step in steps:
            await asyncio.sleep(0.01)
            if isinstance(step, str):
                call.ctx.room.remote_participants[RELATIVE] = their_phone(step)
            else:
                left = call.ctx.room.remote_participants.pop(RELATIVE)
                left.disconnect_reason = step
                call.on_participant_left(left)
        return await waiting

    return asyncio.run(go())


Why = rtc.DisconnectReason


def test_the_ai_waits_until_they_have_picked_up(call):
    assert goes(call, "dialing", "ringing", "active") is not None
    assert call.told == [(READY, None), (RINGING, None)] and not call.over


@pytest.mark.parametrize(
    ("reason", "outcome"),
    [
        (Why.USER_REJECTED, Unreached.BUSY),
        (Why.USER_UNAVAILABLE, Unreached.NOT_REACHABLE),
        (Why.SIP_TRUNK_FAILURE, Unreached.NOT_PLACED),
        (Why.CLIENT_INITIATED, Unreached.NOT_PICKED_UP),
    ],
)
def test_when_nobody_picks_up_nothing_is_saved(call, reason, outcome):
    assert goes(call, "ringing", reason) is None
    assert call.told[-1] == ("ended", outcome)
    assert call.never_began and call.left and call.over  # `after_call` then saves nothing


def test_somebody_who_hangs_up_at_once_was_no_call(call):
    assert goes(call, "ringing", "active", Why.CLIENT_INITIATED) is None
    assert call.told[-1] == ("ended", Unreached.HUNG_UP) and call.never_began


def test_a_phone_that_nobody_rings_ends_the_wait(call):
    assert goes(call) is None
    assert call.told[-1] == ("ended", Unreached.NOT_PLACED)


def test_a_phone_that_rings_for_ever_is_stopped(call, monkeypatch):
    monkeypatch.setattr(by_phone, "RINGS_FOR", timedelta(seconds=-4.95))
    assert goes(call, "ringing") is None
    assert call.told[-1] == ("ended", Unreached.NOT_PICKED_UP) and "hung up" in call.over


def test_a_room_that_closed_ends_it_too(call):
    call.ctx.room.open = False
    assert goes(call) is None
    assert call.never_began and call.told == [(READY, None)]


def test_a_call_by_phone_differs_only_in_this(monkeypatch):
    """What no page can tell them doesn't happen: no copied voice, and nothing translated."""
    assert PhoneCall.opening_voices == ()
    made = SimpleNamespace(person=someone(), translates=True, flow=None)
    monkeypatch.setattr(agent.Call, "__init__", lambda self, *_: self.__dict__.update(vars(made)))
    call = PhoneCall()
    assert not call.translates and not call.flow._translate
    own = {name for name in vars(PhoneCall) if not name.startswith("__")}
    assert own == {
        "opening_voices",
        "picked_up",
        "gone",
        "they_come",
        "nobody",
        "on_participant_left",
    }


def someone():
    from .test_rules import person

    return person(translate_calls=True)
