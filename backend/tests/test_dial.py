"""A call through the app to an ordinary phone: who may be rung, when, and never a real one."""

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from livekit import api as livekit
from livekit import rtc

from elefonto import phone_money, store, switches
from elefonto.api import dial as dial_api
from elefonto.config import ROOT
from elefonto.core import dial, incoming
from elefonto.core.dial import NoDial, Unreached
from elefonto.core.ring_out import NoRing
from elefonto.core.rules import Refusal
from elefonto.rooms import HOST, READY, RELATIVE, RINGING, CallStatus
from elefonto.stores import numbers
from elefonto.stores.admin import Kept
from elefonto.switches import Feature
from elefonto.worker import agent, by_phone
from elefonto.worker.by_phone import PhoneCall

from .test_budget import zone_at_noon
from .world import LOCK

PHONE = "+999000000042"
INDIAN = "+915550000042"  # nobody has it
SECRET = "p" * 32
SETTINGS = {
    "DIAL": "1",
    "DIAL_TRUNK": "ST_made_up",
    "LINE_USER_ID": "1",
    "LINE_HOOK_SECRET": "a" * 32,
    "LINE_WEBHOOK_SECRET": "b" * 32,
    "PHONE_KEY_SECRET": SECRET,
    "WORDS_KEY": LOCK,
}


def keeps(world, client, person: dict, phone: str) -> None:
    """The number is saved for them, as when the user typed it."""
    key = incoming.phone_key(phone, SECRET)
    person.update(phone_key=key, phone_ending=phone[-4:])
    person.update(asyncio.run(numbers.locked(world.user(client)["id"], phone, key)))


def with_phone(world, client, name="Aai", phone=PHONE, **more) -> dict:
    """They said yes to the message that speaks of such calls, and it is noon where they live."""
    now = datetime.now(UTC).isoformat()
    values = {"timezone": zone_at_noon(), "consent_at": now, "phone_told_at": now}
    values |= {"relation": "mother", "age_group": "60_74"}
    person = world.person(client, name, **values | more)
    keeps(world, client, person, phone)
    return person


def money(monkeypatch) -> list[tuple]:
    """What the part that counts minutes is told. It never says no by itself here."""
    told = []

    def noted(name):
        async def note(*_, **values):
            told.append((name, *(round(one) for one in values.values())))

        return note

    for name in ("hold", "release", "settle"):
        monkeypatch.setattr(phone_money, name, noted(name))
    return told


@pytest.fixture
def home(world, monkeypatch):
    """Tara may ring phones."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    world.rung = []
    world.trunk = livekit.SIPOutboundTrunkInfo(sip_trunk_id="ST_made_up", destination_country="in")
    world.money = money(monkeypatch)

    async def create_sip_participant(wanted):
        world.rung.append(wanted)

    async def list_outbound_trunk(_wanted):
        return SimpleNamespace(items=[world.trunk])

    sip = SimpleNamespace(
        create_sip_participant=create_sip_participant, list_outbound_trunk=list_outbound_trunk
    )
    monkeypatch.setattr(livekit.LiveKitAPI, "sip", sip, raising=False)
    world.tara = world.account("Tara", phone_access=True)
    world.aai = with_phone(world, world.tara)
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


def ring(home, call_id, phone=None, who=None):
    sent = {"phone": phone} if phone else {}
    return (who or home.tara).post(f"/api/calls/{call_id}/dial", json=sent)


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
    call_id = ready(home)
    keeps(home, home.tara, home.aai, INDIAN)
    assert said(ring(home, call_id)) == (409, NoDial.NOT_CLEARED)
    assert said(press(home)) == (409, NoDial.NOT_CLEARED), "nor does the AI get ready for one"
    assert home.rung == []
    for one in (INDIAN, "+14155550100", "+9198999", "999", "+91112", "+911800555000"):
        assert dial.why_not_reach(one, cleared=False)


@pytest.mark.parametrize("value", ["", "0", "true", "yes", " 1"])
def test_only_a_1_clears_it(home, monkeypatch, value):
    monkeypatch.setenv("DIAL_CLEARED", value)
    keeps(home, home.tara, home.aai, INDIAN)
    assert said(press(home)) == (409, NoDial.NOT_CLEARED)


def test_the_last_step_asks_once_more(home):
    """Whoever calls it, and whatever was checked before."""
    from fastapi import HTTPException

    from elefonto.api.dial import place, settings

    with pytest.raises(HTTPException, match=NoDial.NOT_CLEARED):
        asyncio.run(place(settings(), INDIAN, "made-up"))
    assert home.rung == []


def test_once_cleared_numbers_in_india_ring_and_no_others(home, monkeypatch):
    monkeypatch.setenv("DIAL_CLEARED", "1")
    keeps(home, home.tara, home.aai, INDIAN)
    assert ring(home, ready(home)).status_code == 204
    [wanted] = home.rung
    assert wanted.sip_call_to == INDIAN and wanted.hide_phone_number
    for one in ("+14155550100", "+9198999", "+91112", "+911800555000", "+9715550000042"):
        assert dial.why_not_reach(one, cleared=True) is NoDial.OTHER_COUNTRY
    keeps(home, home.tara, home.aai, "+14155550100")
    assert said(press(home)) == (409, NoDial.OTHER_COUNTRY)


@pytest.mark.parametrize("country", ["", "us"])
def test_a_call_to_india_has_to_begin_there(home, monkeypatch, country):
    monkeypatch.setenv("DIAL_CLEARED", "1")
    home.trunk.destination_country = country
    keeps(home, home.tara, home.aai, INDIAN)
    assert said(ring(home, ready(home))) == (502, Unreached.NOT_PLACED)
    assert home.rung == [] and home.money == [("hold",), ("release",)]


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
        ({"phone_told_at": None}, NoRing.NOT_TOLD),
        ({"phone_told_at": "2026-01-01T00:00:00+00:00"}, NoRing.NOT_TOLD),
        ({"is_adult": False}, NoRing.ADULTS_ONLY),
        ({"phone_ending": None}, NoRing.NO_NUMBER),
        ({"phone_locked": None, "phone_nonce": None}, NoRing.NO_NUMBER),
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


@pytest.mark.parametrize("language", list(dial.OFFERED))
def test_in_every_language_that_calls_are_offered_in(home, language):
    home.aai["language"] = str(language)
    assert press(home).status_code == 200


def test_the_number_that_is_kept_is_enough_and_another_one_is_refused(home):
    """A page may still send it, and then it has to be the same."""
    assert ring(home, ready(home), "+999 0000 00042").status_code == 204
    assert [one.sip_call_to for one in home.rung] == [PHONE]


def test_the_hours_of_someone_with_an_account_stay_theirs(home):
    """Outside them their phone is silent, only after a press, and nothing says why."""
    ama = home.account("Ama")
    home.aai["linked_user_id"] = home.user(ama)["id"]
    person = home.person(ama, "Tara", linked_user_id=home.user(home.tara)["id"])
    person["consent_at"] = home.aai["consent_at"]
    hours = dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"))
    home.user(ama).update(ring_hours=hours, timezone="Asia/Kolkata")
    assert said(press(home)) == (409, "silent")
    assert ways(home) == (None, "not_here")
    home.user(ama)["ring_hours"] = None
    assert press(home).status_code == 200


def ways(home) -> tuple:
    """What the page is told before a press."""
    from elefonto.api import dial as phones

    async def ask():
        user = await store.find_user_by_id(home.user(home.tara)["id"])
        person = await store.find_person(user.id, home.aai["id"])
        both = phones.why_not_line, phones.why_not_whatsapp
        return tuple([await one(user, person) for one in both])

    return asyncio.run(ask())


def test_which_way_works_now(home, monkeypatch):
    assert ways(home) == (None, "not_here")
    for _ in range(dial.A_DAY):
        assert ring(home, ready(home)).status_code == 204
    assert ways(home)[0] == NoDial.ENOUGH_TODAY
    home.aai["phone_told_at"] = None
    assert ways(home)[0] == NoRing.NOT_TOLD
    monkeypatch.delenv("DIAL")
    home.db.asked.clear()
    assert ways(home)[0] == "not_here"
    assert {table for table, _ in home.db.asked} <= {"users", "people", "sessions"}


def test_no_minutes_no_ring(home, monkeypatch):
    async def none_left(*_):
        return "no_minutes"

    monkeypatch.setattr(phone_money, "hold", none_left)
    assert said(ring(home, ready(home))) == (409, "no_minutes")
    monkeypatch.setattr(phone_money, "why_not", none_left)
    assert said(press(home)) == (409, "no_minutes")
    assert home.rung == [] and home.livekit.rooms == {}


def test_before_its_migration_a_call_by_phone_goes_on(home):
    home.db.missing.add("dialled_calls")
    assert ring(home, ready(home)).status_code == 204 and len(home.rung) == 1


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
    assert home.money == [("hold",), ("release",)]


def test_the_user_can_change_their_mind_until_somebody_picks_up(home):
    call_id = ready(home)
    stop = f"/api/calls/{call_id}/dial"
    room = home.livekit.rooms[f"call-{call_id}"]
    room.metadata = CallStatus("opening").dump()
    assert said(home.tara.delete(stop)) == (409, "picked_up")
    room.metadata = CallStatus(RINGING).dump()
    assert home.tara.delete(stop).status_code == 204 and home.livekit.rooms == {}


# --- when it is over


def left(home, call_id, who=RELATIVE, *, event="participant_left", state="connected", key="key"):
    """What LiveKit sends, signed as it does."""
    import base64
    import hashlib

    from google.protobuf.json_format import MessageToJson

    kind = livekit.ParticipantInfo.Kind.SIP if who == RELATIVE else 0
    told = livekit.WebhookEvent(
        event=event,
        room=livekit.Room(name=f"call-{call_id}", metadata=CallStatus(state, "connected").dump()),
        participant=livekit.ParticipantInfo(
            identity=who, kind=kind, disconnect_reason=livekit.DisconnectReason.CLIENT_INITIATED
        ),
    )
    body = MessageToJson(told)
    digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
    token = livekit.AccessToken(key, "s" * 32).with_sha256(digest).to_jwt()
    headers = {"Authorization": token}
    return home.browser().post("/api/livekit", content=body, headers=headers).status_code


NOON = datetime(2026, 12, 30, 12, tzinfo=UTC)


def the_ai_leaves(call_id, *, over=False):
    """It talked with them for 40 seconds."""
    from uuid import UUID

    from elefonto import phone_times

    now = datetime.now(UTC)
    asyncio.run(phone_times.ai_left(UUID(call_id), now - timedelta(seconds=40), now, over=over))


def test_the_length_is_counted_once_they_have_hung_up(home):
    call_id = ready(home)
    ring(home, call_id)
    the_ai_leaves(call_id)
    assert home.money == [("hold",)], "the two are still talking"
    [row] = home.db.rows("dialled_calls")
    before = datetime.fromisoformat(row["ai_left_at"]) - timedelta(minutes=5)
    row["ai_left_at"] = before.isoformat()
    row["picked_up_at"] = (before - timedelta(seconds=40)).isoformat()
    assert left(home, call_id) == 204
    assert home.money == [("hold",), ("settle", 40, 300)]
    assert left(home, call_id, event="room_finished") == 204
    assert len(home.money) == 2


def test_the_order_doesnt_matter(home):
    """LiveKit's message can come before the worker has said when the AI left."""
    call_id = ready(home)
    ring(home, call_id)
    assert left(home, call_id) == 204 and home.money == [("hold",)]
    the_ai_leaves(call_id)
    assert home.money == [("hold",), ("settle", 40, 0)]


def test_where_the_ai_hung_up_nobody_has_to_tell_us(home):
    call_id = ready(home)
    ring(home, call_id)
    the_ai_leaves(call_id, over=True)
    assert home.money == [("hold",), ("settle", 40, 0)]


def test_nobody_else_can_say_that_a_call_is_over(home):
    call_id = ready(home)
    assert left(home, call_id, key="other") == 403
    no_word = home.browser().post("/api/livekit", content="{}")
    assert no_word.status_code == 403
    assert home.db.rows("dialled_calls")[0]["over_at"] is None


def test_livekits_messages_do_nothing_without_phones(home, monkeypatch):
    monkeypatch.delenv("DIAL")
    home.db.asked.clear()
    assert left(home, "0" * 32) == 204
    assert home.db.asked == []


def test_when_the_user_hangs_up_their_phone_does_too(home):
    call_id = ready(home)
    ring(home, call_id)
    assert left(home, call_id, HOST, state="help") == 204
    assert home.livekit.removed == [], "never where somebody may need help"
    assert left(home, call_id, HOST) == 204
    assert home.livekit.removed == [RELATIVE]
    from uuid import uuid4

    assert left(home, uuid4(), HOST) == 204, "a call by link goes on as before"
    assert home.livekit.removed == [RELATIVE]


def test_calls_that_nobody_told_us_about(home):
    """The day's clean-up, and the next press. What we can't know costs nobody anything."""
    never, broke_off = ready(home), ready(home)
    long_ago = datetime.now(UTC) - timedelta(hours=2)
    rows = {row["call_id"]: row for row in home.db.rows("dialled_calls")}
    for row in rows.values():
        row["created_at"] = long_ago.isoformat()
    times = {"picked_up_at": long_ago.isoformat()}
    times["ai_left_at"] = (long_ago + timedelta(seconds=30)).isoformat()
    rows[broke_off].update(times)
    newest = ready(home)
    assert home.money == [("release",), ("settle", 30, 0)]
    assert [row["call_id"] for row in home.db.rows("dialled_calls")] == [newest]
    assert f"call-{broke_off}" not in home.livekit.rooms and f"call-{never}" in home.livekit.rooms


@pytest.mark.parametrize(
    ("ai_left", "over", "found"),
    [(40, 340, (40, 300)), (40, 40, (40, 0)), (40, 10, (10, 0)), (None, 25, (25, 0))],
)
def test_how_long_it_took(ai_left, over, found):
    at = [seconds and NOON + timedelta(seconds=seconds) for seconds in (ai_left, over)]
    assert dial.lengths(NOON, *at) == found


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
    made.record, made.saves = SimpleNamespace(id="a-call"), set()
    made.money = money(monkeypatch)
    made.save = lambda _write: None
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
    assert call.picked_up_at and call.money == []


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
    assert call.money == [("release",)]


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
    assert call.never_began and call.told == [(READY, None)] and call.money == [("release",)]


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
        "picked_up_at",
        "gone",
        "look",
        "they_come",
        "they_are_there",
        "nobody",
        "drop_the_line",
        "on_participant_left",
        "leave",
        "give_up",
        "count_the_time",
    }


@pytest.mark.parametrize(
    ("hang_up", "there", "over"), [(True, True, True), (False, True, False), (False, False, True)]
)
def test_the_worker_says_when_the_ai_left(call, monkeypatch, hang_up, there, over):
    """The two go on alone, or nobody is left on the line."""
    said = []

    async def leaves(self, *, hang_up):
        self.left = True

    monkeypatch.setattr(agent.Call, "leave", leaves)
    monkeypatch.setattr(PhoneCall, "count_the_time", lambda _, _at, *, over: said.append(over))
    call.ctx.room.remote_participants = {RELATIVE: their_phone("active")} if there else {}
    asyncio.run(call.leave(hang_up=hang_up))
    asyncio.run(call.leave(hang_up=hang_up))
    assert said == [over]


def someone():
    from .test_rules import person

    return person(translate_calls=True)


def test_a_number_and_a_yes_can_be_saved_where_only_our_own_line_rings(home):
    """Without the settings of Sarvam's agent, and in a language in which that agent takes no messages."""
    mami = home.person(home.tara, "Mami", language="ta", relation="aunt", age_group="60_74")
    path = f"/api/people/{mami['id']}"
    changed = home.tara.patch(path, json={"phone": INDIAN})
    assert changed.status_code == 204
    assert home.db.rows("people")[-1]["phone_locked"]
    assert home.tara.get(f"{path}/phone-ring").json()["asks"] is True
    assert home.tara.post(f"{path}/phone-ring/yes", json={"agreed": True}).status_code == 204
    assert home.db.rows("people")[-1]["phone_told_at"]
    nobody = home.account("Nobody")
    theirs = home.person(nobody, "Mami", language="ta", relation="aunt", age_group="60_74")
    path = f"/api/people/{theirs['id']}/phone-ring"
    assert nobody.get(path).json()["asks"] is False
    assert nobody.post(f"{path}/yes", json={"agreed": True}).status_code == 404


def test_switched_off_on_the_admin_page_no_new_call_rings_through_our_own_line(home):
    owner = asyncio.run(store.find_user_by_id(home.user(home.tara)["id"]))
    assert dial_api.may_use(owner) is not None
    for feature in (Feature.OWN_LINE, Feature.RING_OUT):
        switches._heard(Kept(off=frozenset({feature})))
        assert dial_api.may_use(owner) is None
        assert press(home).status_code == 404
    assert not home.rung
