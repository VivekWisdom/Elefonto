"""Their WhatsApp rings: who is asked there, what Meta tells us, and when the AI begins. LiveKit's
connector and Meta are stand-ins here: neither can run on this computer."""

import asyncio
import hashlib
import hmac
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from livekit import api as livekit

from elefonto import store
from elefonto import whatsapp as meta
from elefonto.config import ROOT
from elefonto.core import whatsapp as rules
from elefonto.core.dial import NoDial, Step, Unreached
from elefonto.core.language import Language
from elefonto.core.ring_out import NoRing
from elefonto.core.rules import Refusal
from elefonto.core.ways import Way
from elefonto.core.whatsapp import NoWhatsApp, Permission, State
from elefonto.rooms import READY, RELATIVE, RINGING, CallStatus
from elefonto.stores import dialled
from elefonto.worker import by_phone
from elefonto.worker.by_phone import PhoneCall, WhatsAppCall

from .test_dial import INDIAN, PHONE, SETTINGS, Room, keeps, money, said, ways, with_phone

THEIR_CALL = "wacid.made-up-and-their-number-inside"
SDP = "v=0 made up"
MINE = {
    "WHATSAPP": "1",
    "WHATSAPP_NUMBER_ID": "1000",
    "WHATSAPP_TOKEN": "a-token",
    "WHATSAPP_APP_SECRET": "an-app-secret",
    "WHATSAPP_VERIFY": "our-word",
    "WHATSAPP_TEMPLATE": "may_we_ring",
}


@pytest.fixture
def home(world, monkeypatch):
    """Tara may ring phones, and only by WhatsApp. Meta and the connector do as they are told."""
    for name, value in (SETTINGS | MINE).items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("DIAL")
    world.money = money(monkeypatch)
    world.connector, world.dials = [], None
    world.asked, world.meta_says = [], [httpx.Response(200, json=message_id("wamid.1"))]

    async def dial_whatsapp_call(wanted):
        world.connector.append(("dial", wanted))
        if world.dials:
            await world.dials()
        return livekit.DialWhatsAppCallResponse(whatsapp_call_id=THEIR_CALL)

    async def connect_whatsapp_call(wanted):
        world.connector.append(("connect", wanted))

    async def disconnect_whatsapp_call(wanted):
        world.connector.append(("disconnect", wanted))

    connector = SimpleNamespace(
        dial_whatsapp_call=dial_whatsapp_call,
        connect_whatsapp_call=connect_whatsapp_call,
        disconnect_whatsapp_call=disconnect_whatsapp_call,
    )
    monkeypatch.setattr(livekit.LiveKitAPI, "connector", connector, raising=False)

    def graph(request):
        world.asked.append(request)
        answer = world.meta_says.pop(0) if len(world.meta_says) > 1 else world.meta_says[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    real = httpx.AsyncClient
    client = lambda **more: real(transport=httpx.MockTransport(graph), **more)
    monkeypatch.setattr(meta, "httpx", SimpleNamespace(**vars(httpx) | {"AsyncClient": client}))
    world.tara = world.account("Tara Made Up", phone_access=True)
    world.aai = with_phone(world, world.tara)
    return world


def message_id(name):
    return {"messages": [{"id": name}]}


def ask(home, who=None, person=None):
    person = person or home.aai
    return (who or home.tara).post(f"/api/people/{person['id']}/whatsapp/ask")


def view(home, who=None, person=None) -> dict:
    person = person or home.aai
    return (who or home.tara).get(f"/api/people/{person['id']}/whatsapp").json()


def tells(home, field, *, secret="an-app-secret", number_id="1000", **value) -> int:
    """What Meta sends, signed as it does."""
    inside = {"metadata": {"phone_number_id": number_id}} | value
    sent = {"entry": [{"id": "0", "changes": [{"field": field, "value": inside}]}]}
    body = json.dumps(sent).encode()
    proof = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {"X-Hub-Signature-256": f"sha256={proof}"}
    return home.browser().post("/api/whatsapp/webhook", content=body, headers=headers).status_code


def answers(home, response="accept", *, to="wamid.1", sender=PHONE[1:], **more) -> int:
    reply = {"response": response, "response_source": "user_action"} | more
    message = {
        "id": "wamid.9",
        "type": "interactive",
        "context": {"id": to},
        "interactive": {"type": "call_permission_reply", "call_permission_reply": reply},
    } | ({"from": sender} if sender else {})
    return tells(home, "messages", messages=[message])


def goes(home, status, call_id=None) -> int:
    row = {"id": THEIR_CALL, "type": "call", "status": status}
    if call_id:
        row["biz_opaque_callback_data"] = call_id
    return tells(home, "calls", statuses=[row])


def ends(home, status="COMPLETED") -> int:
    call = {"id": THEIR_CALL, "event": "terminate", "direction": "BUSINESS_INITIATED"}
    return tells(home, "calls", calls=[call | {"status": status}])


def connects(home, direction="BUSINESS_INITIATED", kind="answer") -> int:
    call = {"id": THEIR_CALL, "event": "connect", "direction": direction}
    return tells(home, "calls", calls=[call | {"session": {"sdp_type": kind, "sdp": SDP}}])


def permission(home) -> dict:
    [row] = home.db.rows("whatsapp_permissions")
    return row


def later(home, hours: float) -> None:
    """All of it was that long ago."""
    for row in home.db.rows("whatsapp_permissions"):
        for name in ("asked_at", "asked_before_at"):
            if row[name]:
                at = datetime.fromisoformat(row[name]) - timedelta(hours=hours)
                row[name] = at.isoformat()


def allow(home) -> None:
    ask(home)
    assert answers(home, is_permanent=True) == 200


def press(home, way="whatsapp"):
    return home.tara.post(f"/api/people/{home.aai['id']}/phone-call", json={"way": way})


def ready(home) -> str:
    answer = press(home)
    assert answer.status_code == 200, answer.text
    call_id = answer.json()["id"]
    home.livekit.rooms[f"call-{call_id}"].metadata = CallStatus(READY).dump()
    return call_id


def ring(home, call_id):
    return home.tara.post(f"/api/calls/{call_id}/dial", json={})


def row(home) -> dict:
    return home.db.rows("dialled_calls")[-1]


def did(home) -> list[str]:
    return [name for name, _ in home.connector]


# --- asking them


def test_whatsapp_asks_them_with_our_approved_message(home):
    before = {"on": True, "state": "not_asked", "asked_at": None, "until": None}
    assert view(home) == before | {"may_ask": True}
    assert ask(home).status_code == 204
    [sent] = home.asked
    assert str(sent.url) == f"https://graph.facebook.com/v{meta.VERSION}/1000/messages"
    assert sent.headers["authorization"] == "Bearer a-token"
    body = json.loads(sent.content)
    assert (body["to"], body["type"]) == (PHONE, "template")
    assert body["template"]["name"] == "may_we_ring"
    assert body["template"]["language"] == {"code": "hi"}
    [part] = body["template"]["components"]
    assert part["parameters"] == [{"type": "text", "text": "Tara"}], "the first name and no more"
    seen = view(home)
    assert (seen["state"], seen["may_ask"]) == ("asked", False)


@pytest.mark.parametrize("missing", list(MINE))
def test_it_is_off_unless_every_setting_is_there(home, monkeypatch, missing):
    monkeypatch.delenv(missing)
    home.db.asked.clear()
    assert view(home)["on"] is False
    assert ask(home).status_code == press(home).status_code == 404
    assert home.browser().get("/api/whatsapp/webhook").status_code == 404
    assert home.browser().post("/api/whatsapp/webhook", content="{}").status_code == 404
    assert "whatsapp_permissions" not in {table for table, _ in home.db.asked}
    assert home.asked == home.connector == []


def test_only_for_accounts_that_the_owner_named(home):
    home.user(home.tara)["phone_access"] = False
    assert view(home)["on"] is False
    assert ask(home).status_code == press(home).status_code == 404


def test_before_the_migration_there_is_none(home):
    home.db.missing |= {"whatsapp_permissions", "dialled_calls"}
    assert view(home)["on"] is False and ask(home).status_code == 404
    assert press(home).status_code == 404 and ways(home)[1] == "not_here"
    assert home.asked == []


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"consent_at": None}, Refusal.NO_CONSENT),
        # And with a stop their number is gone.
        ({"stopped_at": "2026-12-01T00:00:00+00:00"}, NoRing.NO_NUMBER),
        ({"stop_heard_at": "2026-12-01T00:00:00+00:00"}, Refusal.MAY_HAVE_STOPPED),
        ({"consent_at": None, "is_practice": True}, Refusal.NO_CONSENT),
        ({"phone_told_at": None}, NoRing.NOT_TOLD),
        ({"is_adult": False}, NoRing.ADULTS_ONLY),
        ({"phone_locked": None, "phone_nonce": None}, NoRing.NO_NUMBER),
    ],
)
def test_who_is_never_asked(home, change, why):
    home.aai.update(change)
    assert view(home)["may_ask"] is False
    assert said(ask(home)) == (409, why)
    assert home.asked == []


def test_a_stop_while_we_ask_still_counts(home, monkeypatch):
    from elefonto.stores import whatsapp as kept

    claim = kept.claim

    async def and_they_say_stop(*about):
        home.aai["stopped_at"] = datetime.now(UTC).isoformat()
        return await claim(*about)

    monkeypatch.setattr(kept, "claim", and_they_say_stop)
    assert said(ask(home)) == (409, Refusal.STOPPED)
    assert home.asked == home.db.rows("whatsapp_permissions") == []


def test_once_a_day_and_twice_a_week(home):
    assert ask(home).status_code == 204
    assert said(ask(home)) == (409, NoWhatsApp.ASKED_LATELY)
    later(home, 25)
    assert ask(home).status_code == 204
    later(home, 25)
    assert said(ask(home)) == (409, NoWhatsApp.ASKED_LATELY), "that would be the third in a week"
    later(home, 7 * 24 - 49)
    assert ask(home).status_code == 204
    assert len(home.asked) == 3


def test_pressed_twice_at_once_they_get_one_message(home):
    from elefonto.stores import whatsapp as kept

    now = datetime.now(UTC)
    before = Permission(State.ASKED, now - timedelta(days=9))
    about = home.user(home.tara)["id"], home.aai["phone_key"]

    async def both():
        first = [await kept.claim(*about, None, before.asked_at) for _ in range(2)]
        return first, [await kept.claim(*about, before, now) for _ in range(2)]

    assert asyncio.run(both()) == ([True, False], [True, False])


def test_the_same_number_in_two_spaces_is_asked_as_one(home):
    """Meta sees only our number, and they see only one sender."""
    asha = home.account("Asha", phone_access=True)
    aai = with_phone(home, asha)
    assert ask(home).status_code == 204
    assert said(ask(home, asha, aai)) == (409, NoWhatsApp.ASKED_LATELY)
    assert view(home, asha, aai)["state"] == "not_asked", "nobody reads that someone else asked"
    later(home, 25)
    assert answers(home, "reject") == 200
    assert said(ask(home, asha, aai)) == (409, NoWhatsApp.REFUSED)


def test_a_language_without_an_approved_message_gets_the_english_one(home):
    none = httpx.Response(404, json={"error": {"code": meta.NO_SUCH_TEMPLATE}})
    home.meta_says = [none, httpx.Response(200, json=message_id("wamid.1"))]
    home.aai["language"] = "ta"
    assert ask(home).status_code == 204
    wanted = [json.loads(one.content)["template"]["language"]["code"] for one in home.asked]
    assert wanted == ["ta", "en"]
    assert rules.template_language(Language.ODIA) == "en"


@pytest.mark.parametrize(
    ("answer", "counts"),
    [
        (httpx.Response(400, json={"error": {"code": 131026, "message": PHONE}}), False),
        (httpx.ConnectError("no"), False),
        (httpx.Response(500), True),
        (httpx.ReadTimeout("late"), True),
        (httpx.Response(200, content=b"?"), True),
    ],
)
def test_when_whatsapp_doesnt_ask_them(home, caplog, answer, counts):
    """In doubt they were asked, so that nobody gets a second message because of a slow answer."""
    caplog.set_level(logging.DEBUG)
    home.meta_says = [answer]
    assert ask(home).status_code == 502
    assert bool(home.db.rows("whatsapp_permissions")) is counts
    assert view(home)["may_ask"] is not counts
    assert PHONE[1:] not in caplog.text


# --- what they answer


def test_a_yes_for_ever_and_a_yes_for_a_time(home):
    ask(home)
    ends_at = int((datetime.now(UTC) + timedelta(days=7)).timestamp())
    assert answers(home, is_permanent=False, expiration_timestamp=str(ends_at)) == 200
    seen = view(home)
    assert seen["state"] == "allowed" and not seen["may_ask"]
    assert datetime.fromisoformat(seen["until"]).timestamp() == ends_at
    permission(home)["until"] = datetime.now(UTC).isoformat()
    assert view(home)["state"] == "over"
    assert said(press(home)) == (409, NoWhatsApp.NOT_ALLOWED)
    assert answers(home, is_permanent=True) == 200
    seen = view(home)
    assert (seen["state"], seen["until"]) == ("allowed", None)


def test_whoever_has_allowed_it_isnt_asked_again(home):
    allow(home)
    later(home, 30 * 24)
    assert view(home)["may_ask"] is False
    assert ask(home).status_code == 204 and len(home.asked) == 1


def test_a_yes_without_an_end_lasts_no_longer_than_metas_own(home):
    ask(home)
    answers(home)
    until = datetime.fromisoformat(permission(home)["until"])
    assert abs(until - datetime.now(UTC) - rules.LASTS) < timedelta(minutes=1)


def test_a_no_is_final_until_they_change_it_themselves(home):
    ask(home)
    assert answers(home, "reject") == 200
    later(home, 30 * 24)
    assert view(home)["state"] == "refused" and not view(home)["may_ask"]
    assert said(ask(home)) == (409, NoWhatsApp.REFUSED)
    assert said(press(home)) == (409, NoWhatsApp.REFUSED)
    answers(home, is_permanent=True, response_source="automatic")
    assert view(home)["state"] == "refused", "that wasn't them"
    answers(home, is_permanent=True, to=None)
    assert view(home)["state"] == "allowed"


def test_a_yes_that_whatsapp_took_back_is_no_refusal(home):
    allow(home)
    later(home, 25)
    answers(home, "reject", response_source="automatic")
    seen = view(home)
    assert (seen["state"], seen["may_ask"]) == ("over", True)


def test_the_answer_is_found_without_their_number(home):
    """WhatsApp may leave it out."""
    ask(home)
    assert answers(home, sender=None, is_permanent=True) == 200
    assert view(home)["state"] == "allowed"


def test_with_another_number_all_of_that_is_over(home):
    allow(home)
    keeps(home, home.tara, home.aai, INDIAN)
    assert view(home)["state"] == "not_asked"
    assert said(press(home)) == (409, NoWhatsApp.NOT_ALLOWED)


def test_a_stop_and_a_call_for_help_written_to_our_number_count(home, caplog):
    caplog.set_level(logging.DEBUG)
    ask(home)

    def writes(text):
        message = {"from": PHONE[1:], "type": "text", "text": {"body": text}}
        assert tells(home, "messages", messages=[message]) == 200

    writes("ठीक है, शुक्रिया")
    assert home.aai["stop_heard_at"] is None and home.told == []
    # A yes from after a message counts for more, and this one was a moment ago.
    home.aai["consent_at"] = home.aai["phone_told_at"] = "2026-12-01T00:00:00+00:00"
    writes("मुझे दोबारा फ़ोन मत करना")
    assert home.aai["stop_heard_at"] and home.aai["stopped_at"] is None, "the user has to ask"
    writes("मुझे साँस नहीं आ रही, सीने में बहुत दर्द है")
    assert [note["kind"] for _, note, _ in home.told] == ["emergency"]
    assert "साँस" not in caplog.text and "साँस" not in str(home.db.tables)


# --- Meta's messages


def test_only_meta_can_tell_us_anything(home):
    ask(home)
    assert tells(home, "messages", secret="other") == 403
    assert home.browser().post("/api/whatsapp/webhook", content="{}").status_code == 403
    assert view(home)["state"] == "asked"


def test_the_address_is_proven_with_our_word(home):
    def prove(word, mode="subscribe"):
        params = {"hub.mode": mode, "hub.verify_token": word, "hub.challenge": "<b>123"}
        return home.browser().get("/api/whatsapp/webhook", params=params)

    assert (prove("our-word").status_code, prove("our-word").text) == (200, "<b>123")
    assert prove("our-word").headers["content-type"].startswith("text/plain")
    assert prove("other").status_code == prove("our-word", "other").status_code == 403


OURS = (
    '{"entry": [{"changes": [{"field": "calls", "value": {"metadata": {"phone_number_id": "1000"}'
)


@pytest.mark.parametrize(
    "body",
    [
        *("", "[]", "{", '{"entry": 1}', '{"entry": [{"changes": [1]}]}'),
        '{"entry": [{"changes": [{"field": "calls", "value": {}}]}]}',
        OURS + ', "calls": [{"direction": "BUSINESS_INITIATED", "event": "connect"}]}}]}]}',
        OURS + ', "calls": 1, "statuses": [{"status": "ACCEPTED"}]}}]}]}',
        OURS + ', "statuses": [{"id": "1", "status": "SOMETHING_NEW"}]}}]}]}',
    ],
)
def test_strange_messages_are_left_out(home, body):
    assert meta.read(body.encode()) == []


def test_another_number_of_the_same_business_isnt_ours(home):
    allow(home)
    ring(home, ready(home))
    row_ = {"id": THEIR_CALL, "type": "call", "status": "ACCEPTED"}
    assert tells(home, "calls", number_id="2000", statuses=[row_]) == 200
    assert row(home)["state"] == "calling"


def test_the_connection_goes_first(home):
    """WhatsApp waits for it, and gives up."""
    call = {"id": "1", "direction": "BUSINESS_INITIATED", "event": "connect"}
    call["session"] = {"sdp_type": "answer", "sdp": SDP}
    value = {"metadata": {"phone_number_id": "1000"}}
    changes = [
        {"field": "calls", "value": value | {"statuses": [{"id": "1", "status": "RINGING"}]}},
        {"field": "calls", "value": value | {"calls": [call]}},
    ]
    found = meta.read(json.dumps({"entry": [{"changes": changes}]}).encode())
    assert found == [meta.Connects("1", SDP), meta.Goes("1", None, Step.RINGING)]


# --- a call


def test_one_press_rings_their_whatsapp_in_the_place_of_a_link(home):
    allow(home)
    call_id = ready(home)
    assert home.connector == [], "nothing rings before the AI is ready to speak"
    assert ring(home, call_id).status_code == 204
    [(name, wanted)] = home.connector
    assert name == "dial" and wanted.whatsapp_to_phone_number == PHONE
    assert (wanted.room_name, wanted.participant_identity) == (f"call-{call_id}", RELATIVE)
    assert (wanted.whatsapp_phone_number_id, wanted.whatsapp_api_key) == ("1000", "a-token")
    assert wanted.destination_country == "in" and wanted.ringing_timeout.seconds == 45
    assert wanted.whatsapp_biz_opaque_callback_data == call_id
    assert not wanted.agents, "the AI is there already"
    assert row(home)["state"] == "calling"
    assert said(ring(home, call_id)) == (409, "rung_already")
    assert home.money == [("hold",)]


def test_metas_half_of_the_connection_goes_to_livekit(home):
    assert connects(home) == 200
    [(name, wanted)] = home.connector
    assert name == "connect" and wanted.whatsapp_call_id == THEIR_CALL
    assert (wanted.sdp.type, wanted.sdp.sdp) == ("answer", SDP)
    connects(home, "USER_INITIATED", "offer")
    assert did(home) == ["connect"], "nobody answers calls to our number"


def test_only_one_place_in_the_code_can_ring_a_whatsapp():
    found = [
        path.name
        for path in (ROOT / "backend/src").rglob("*.py")
        for _ in re.findall(r"dial_whatsapp_call\(", path.read_text(encoding="utf-8"))
    ]
    assert found == ["whatsapp.py"]


def test_nobody_is_rung_who_hasnt_allowed_it(home):
    assert said(press(home)) == (409, NoWhatsApp.NOT_ALLOWED)
    ask(home)
    assert said(press(home)) == (409, NoWhatsApp.NOT_ALLOWED)
    assert home.livekit.rooms == {}
    assert press(home, "line").status_code == 404, "that way is off"
    assert ways(home) == ("not_here", NoWhatsApp.NOT_ALLOWED)
    answers(home, is_permanent=True)
    assert ways(home) == ("not_here", None)


@pytest.mark.parametrize(("how", "why"), [("no", NoWhatsApp.REFUSED), ("stop", Refusal.STOPPED)])
def test_a_no_of_the_last_moment_still_counts(home, monkeypatch, how, why):
    allow(home)
    call_id = ready(home)
    take = store.take_answer

    async def and_they_say_no(call):
        if how == "no":
            permission(home)["state"] = "refused"
        else:
            home.aai["stopped_at"] = datetime.now(UTC).isoformat()
        return await take(call)

    monkeypatch.setattr(store, "take_answer", and_they_say_no)
    assert said(ring(home, call_id)) == (409, why)
    assert home.connector == [] and home.livekit.rooms == {}


def test_only_numbers_in_india(home):
    keeps(home, home.tara, home.aai, "+14155550100")
    assert said(ask(home)) == (409, NoDial.OTHER_COUNTRY)
    assert said(press(home)) == (409, NoDial.OTHER_COUNTRY)
    keeps(home, home.tara, home.aai, INDIAN)
    allow(home)
    assert ring(home, ready(home)).status_code == 204


def test_neither_the_number_nor_whatsapps_ids_are_kept_or_logged(home, caplog, monkeypatch):
    """Their number is inside those IDs."""
    caplog.set_level(logging.DEBUG)
    allow(home)
    call_id = ready(home)
    ring(home, call_id)
    goes(home, "RINGING")
    ends(home)
    kept = str(home.db.tables) + caplog.text
    assert PHONE[1:] not in kept and THEIR_CALL not in kept and "wamid" not in kept
    assert asyncio.run(dialled.their_id(UUID(call_id), home.user(home.tara)["id"])) == THEIR_CALL

    async def fails(_wanted):
        raise livekit.ServerError("unavailable", f"no route to {PHONE}", status=503)

    monkeypatch.setattr(livekit.LiveKitAPI.connector, "dial_whatsapp_call", fails)
    assert said(ring(home, ready(home))) == (502, Unreached.NOT_PLACED)
    assert PHONE[1:] not in caplog.text
    assert home.money[-2:] == [("hold",), ("release",)]


def test_how_far_it_got_never_goes_back(home):
    allow(home)
    call_id = ready(home)
    ring(home, call_id)
    goes(home, "RINGING")
    assert row(home)["state"] == "ringing"
    goes(home, "ACCEPTED", call_id)
    goes(home, "RINGING")
    goes(home, "REJECTED")
    assert row(home)["state"] == "picked_up"
    ends(home)
    goes(home, "ACCEPTED")
    assert row(home)["state"] == "over" and row(home)["over_at"]
    assert did(home) == ["dial", "disconnect"], "LiveKit has to know that they hung up"
    wanted = home.connector[-1][1]
    assert wanted.disconnect_reason == meta.ENDS.USER_INITIATED and not wanted.whatsapp_api_key


def test_they_can_pick_up_before_we_know_its_id(home):
    """Meta's message may overtake LiveKit's answer. It has our own ID of the call."""
    allow(home)
    call_id = ready(home)

    async def at_once():
        await dialled.reached(UUID(call_id), Step.PICKED_UP)

    home.dials = at_once
    ring(home, call_id)
    assert row(home)["state"] == "picked_up" and row(home)["their_key"]


def test_the_user_can_change_their_mind(home):
    allow(home)
    call_id = ready(home)
    ring(home, call_id)
    stop = f"/api/calls/{call_id}/dial"
    home.livekit.rooms[f"call-{call_id}"].metadata = CallStatus(RINGING).dump()
    assert home.tara.delete(stop).status_code == 204
    assert did(home) == ["dial", "disconnect"] and home.livekit.rooms == {}
    wanted = home.connector[-1][1]
    assert (wanted.whatsapp_call_id, wanted.whatsapp_api_key) == (THEIR_CALL, "a-token")


def test_also_while_the_call_is_being_placed(home):
    allow(home)
    call_id = ready(home)

    async def the_room_goes():
        home.livekit.rooms.clear()

    home.dials = the_room_goes
    ring(home, call_id)
    assert did(home) == ["dial", "disconnect"]


# --- the AI's side


@pytest.fixture
def call(monkeypatch):
    """Only the part until somebody is on the line. `meta` is what Meta told our server."""
    made = WhatsAppCall.__new__(WhatsAppCall)
    made.companion, made.left, made.told, made.over = None, False, [], []
    made.record = SimpleNamespace(id="a-call", user=SimpleNamespace(id=1))
    made.ctx = SimpleNamespace(room=Room(), shutdown=lambda reason: made.over.append(reason))
    made.money = money(monkeypatch)
    made.save = lambda _write: None
    made.meta = Step.WAITING

    async def publish(status):
        made.told.append((status.state, status.outcome))

    async def hang_up():
        made.over.append("out of the room")

    async def end():
        made.over.append("hung up")

    async def find(_call_id):
        if isinstance(made.meta, Exception):
            raise made.meta
        return SimpleNamespace(state=made.meta)

    made.publish, made.hang_up, made.end_on_whatsapp = publish, hang_up, end
    monkeypatch.setattr(dialled, "find", find)
    for name, seconds in (("LOOK_EVERY", 0.001), ("ASK_EVERY", 0), ("SAYS_NOTHING_FOR", 0.02)):
        monkeypatch.setattr(by_phone, name, seconds)
    monkeypatch.setattr(by_phone, "RUNG_WITHIN", 0.2)
    monkeypatch.setattr(by_phone, "IN_THE_ROOM_WITHIN", 0.1)
    return made


def goes_like(call, *steps):
    """Each step is what Meta says, or `True` and `False` for their seat in the room."""

    async def go():
        waiting = asyncio.create_task(call.they_come())
        for step in steps:
            await asyncio.sleep(0.02)
            assert not waiting.done(), "too early"
            here = call.ctx.room.remote_participants
            if step is True:
                here[RELATIVE] = SimpleNamespace(identity=RELATIVE, attributes={})
            elif step is False:
                left = here.pop(RELATIVE)
                left.disconnect_reason = None
                call.on_participant_left(left)
            else:
                call.meta = step
        return await waiting

    return asyncio.run(go())


def test_the_ai_begins_on_metas_word_and_not_when_they_are_in_the_room(call):
    """LiveKit may bring them in while it still rings."""
    assert goes_like(call, Step.CALLING, True, Step.RINGING, Step.PICKED_UP) is not None
    assert call.told == [(READY, None), (RINGING, None)] and not call.over
    assert call.picked_up_at and call.money == []


def test_nor_before_they_are_in_the_room(call):
    assert goes_like(call, Step.CALLING, Step.PICKED_UP, True) is not None
    assert not call.over


@pytest.mark.parametrize(
    ("steps", "outcome"),
    [
        ((Step.RINGING, True, Step.REFUSED), Unreached.BUSY),
        ((Step.CALLING, Step.FAILED), Unreached.NOT_REACHABLE),
        ((Step.RINGING, True, Step.OVER), Unreached.NOT_PICKED_UP),
        ((Step.RINGING, True, False), Unreached.NOT_PICKED_UP),
        ((Step.PICKED_UP,), Unreached.NOT_PLACED),
        ((), Unreached.NOT_PLACED),
    ],
)
def test_when_nobody_can_be_talked_to(call, steps, outcome):
    assert goes_like(call, *steps) is None
    assert call.told[-1] == ("ended", outcome)
    assert "hung up" in call.over and call.money == [("release",)]


def test_without_an_answer_from_the_database_the_ai_says_nothing(call):
    assert goes_like(call, True, store.StoreError("down")) is None
    assert call.told[-1] == ("ended", Unreached.NOT_PLACED) and "hung up" in call.over


def test_which_kind_of_call_the_worker_makes(home, monkeypatch):
    made = []
    monkeypatch.setattr(PhoneCall, "__init__", lambda self, *_: made.append(type(self)))

    async def go(way):
        record = await store.new_call(home.aai["id"], by_phone=True)
        await dialled.begin(record, way)
        return await by_phone.phone_call(None, SimpleNamespace(id=record), [], [])

    for way in (Way.LINE, Way.WHATSAPP):
        asyncio.run(go(way))
    assert made == [PhoneCall, WhatsAppCall]

    async def down(*_):
        raise store.StoreError("down")

    monkeypatch.setattr(dialled, "find", down)
    assert asyncio.run(by_phone.phone_call(None, SimpleNamespace(id=1), [], [])) is None
