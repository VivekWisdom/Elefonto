"""Press Call, and their phone rings: a call through the app without a link. Through our own provider,
or on WhatsApp (api/whatsapp.py has what happens there before a call).

First the AI comes into the room and makes its first lines. Only once it says that it is ready does the
page ask for the ring, so nobody picks up to silence. The number is the one kept for this person, locked
with the user's own key. It goes to LiveKit in that one request, and we never log it.

Off without `DIAL=1` and a trunk. Which phones it reaches: core/dial.py.
"""

import contextlib
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

import aiohttp
from fastapi import APIRouter, HTTPException, Request
from google.protobuf.duration_pb2 import Duration
from livekit import api
from pydantic import BaseModel, Field

from .. import budget, phone_line, phone_money, phone_times, phones, store, switches
from .. import whatsapp as meta
from ..core import availability, dial, incoming, kept_words, limits
from ..core.dial import NoDial
from ..core.flow import Outcome, State
from ..core.ring_out import NoRing, is_unclear
from ..core.rules import Person, Refusal
from ..core.ways import Way
from ..rooms import HOST, READY, RELATIVE, RINGING, WAITING, CallStatus, room_name
from ..stores import dialled, numbers
from ..stores import ring_out as rings
from ..switches import Feature
from . import places
from . import whatsapp as asking
from .help import MyUser

logger = logging.getLogger("elefonto.dial")
router = APIRouter()

SILENT = "silent"  # as for a call in the app: never a word about the hours they chose
NOT_HERE = "No phones are rung here"
LARGEST_MESSAGE = 200_000  # bytes, from LiveKit
OLD_AFTER = dial.LONGEST + timedelta(minutes=10)
OLD_AT_ONCE = 50
ON_A_PHONE = (api.ParticipantInfo.Kind.SIP, api.ParticipantInfo.Kind.CONNECTOR)


@dataclass(frozen=True)
class Settings:
    trunk: str  # the way out to the phone network, at LiveKit
    phone_secret: str  # numbers are found only by keys made with it
    cleared: bool = False  # numbers in India may ring: see core/dial.py


def settings() -> Settings | None:
    trunk, line = os.environ.get("DIAL_TRUNK"), phone_line.settings()
    if os.environ.get("DIAL") != "1" or not trunk or not line or not kept_words.has_key():
        return None
    return Settings(trunk, line.phone_secret, os.environ.get("DIAL_CLEARED") == "1")


def may_use(user: store.User) -> Settings | None:
    """Only for the owner and accounts that the owner named, as for everything that rings phones."""
    named = phone_line.is_named(user) and user.expires_at is None
    return settings() if named and switches.allows(Feature.RING_OUT) else None


def has(user: store.User, way: Way) -> bool:
    if way is Way.WHATSAPP:
        return asking.may_use(user)
    return way is Way.LINE and may_use(user) is not None


class RingThem(BaseModel, extra="forbid"):
    confirmed: bool = False  # the user knows it is outside the times that suit them
    way: Literal[Way.LINE, Way.WHATSAPP] = Way.LINE


class Number(BaseModel, extra="forbid"):
    phone: Annotated[str, Field(max_length=40)] | None = None  # None: the one that is kept


class PhoneCall(BaseModel):
    id: UUID
    host_key: str
    person: str


# --- who may be rung


async def why_not_them(person: Person, now: datetime) -> str | None:
    """OUTSIDE_HOURS comes last, only for someone with an account, and is never shown as that."""
    if not (told := await rings.told(person.id)):
        return NoRing.NOT_TOLD
    last = await rings.latest(person.id)
    unclear = last and is_unclear(last.state, last.checked_at, last.created_at, now)
    unclear_at = last.created_at if last and unclear else None
    return dial.why_not_dial(person, now, told_at=told.at, unclear_at=unclear_at)


async def why_not_this_way(user: store.User, person: Person, way: Way, now: datetime) -> str | None:
    """The number and what they allowed. Nothing about when."""
    phone = await numbers.of(user.id, person.id)
    if phone is None:
        return NoRing.NO_NUMBER
    if way is Way.WHATSAPP:
        return await asking.why_not_ring(user, person, phone, now)
    using = settings()
    return dial.why_not_reach(phone, cleared=bool(using and using.cleared))


async def why_not(user: store.User, person: Person, way: Way, now: datetime) -> str | None:
    """Everything but what the day has left. OUTSIDE_HOURS only if nothing else is in the way."""
    reason = await why_not_them(person, now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        return reason
    return (
        await why_not_this_way(user, person, way, now)
        or await phone_money.why_not(user, person, way)
        or reason
    )


async def _works(user: store.User, person: Person, way: Way) -> str | None:
    """Before any press, so the hours that somebody chose in their account aren't told."""
    if not has(user, way):
        return asking.OFF
    now = datetime.now(UTC)
    reason = await why_not(user, person, way, now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        return reason
    return await rung_enough(person, now)


async def why_not_line(user: store.User, person: Person) -> str | None:
    """Why their ordinary phone can't ring through our own provider now. None: it can."""
    return await _works(user, person, Way.LINE)


async def why_not_whatsapp(user: store.User, person: Person) -> str | None:
    return await _works(user, person, Way.WHATSAPP)


async def rung_enough(person: Person, now: datetime) -> NoDial | None:
    rang = await store.rung_since(person.id, now - store.A_DAY)
    return NoDial.ENOUGH_TODAY if rang >= dial.A_DAY else None


# --- a call


@router.post("/api/people/{person_id}/phone-call")
async def start(user: MyUser, person_id: int, wanted: RingThem) -> PhoneCall:
    """The AI gets ready. Nothing rings yet."""
    from .app import OUTSIDE_THEIR_TIMES, allow, host_key, my_person

    if not has(user, wanted.way):
        raise HTTPException(404, NOT_HERE)
    person, now = await my_person(person_id, user), datetime.now(UTC)
    reason = await why_not(user, person, wanted.way, now)
    if reason == asking.OFF:
        raise HTTPException(404, NOT_HERE)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        raise HTTPException(409, reason)
    if availability.suits_now(person, now) is False and not wanted.confirmed:
        raise HTTPException(409, OUTSIDE_THEIR_TIMES)
    if enough := await rung_enough(person, now):
        raise HTTPException(409, enough)
    if reason:
        # The day's limit comes first, as at any other hour, or the answer would tell their hours.
        if user.is_visitor and (full := await budget.used_up(limits.Kind.CALL, user)):
            raise HTTPException(429, full)
        raise HTTPException(409, SILENT)
    await finish_old()
    call_id = await store.new_call(person.id, by_phone=True)
    opened = False
    try:
        if not await dialled.begin(call_id, wanted.way) and wanted.way is not Way.LINE:
            raise HTTPException(404, NOT_HERE)  # the migration is missing
        opened = await places.open_room(call_id)
        await allow(limits.Kind.CALL, user)
    except Exception:
        if opened:
            await places.close(call_id)
        with contextlib.suppress(store.StoreError):
            await store.forget_call(call_id)
        raise
    return PhoneCall(id=call_id, host_key=host_key(call_id), person=person.name)


async def my_call(user: store.User, call_id: UUID) -> store.Call:
    call = await store.find_call(call_id)
    if call is None or call.kind != "phone" or call.user.id != user.id:
        raise HTTPException(404, "There is no such call")
    return call


@router.post("/api/calls/{call_id}/dial", status_code=204)
async def ring(user: MyUser, call_id: UUID, sent: Number) -> None:
    """One press, one ring. Never a second one by itself, whatever goes wrong."""
    from .app import read_status

    call = await my_call(user, call_id)
    way = await dialled.way_of(call_id)
    if not has(user, way):
        raise HTTPException(404, NOT_HERE)
    phone = await number_of(user, call.person, sent.phone)
    status = await read_status(None, call_id)
    if status is None or status.state != READY:
        raise HTTPException(409, "not_ready")
    if call.answers or not await store.take_answer(call):
        raise HTTPException(409, "rung_already")
    # Last of all, and read again, so that a "stop calling me" of this very moment still counts.
    now_known = await store.find_call(call_id)
    if now_known is None:
        raise HTTPException(404, "There is no such call")
    person = now_known.person
    reason = await why_not_them(person, datetime.now(UTC)) or await why_not_this_way(
        user, person, way, datetime.now(UTC)
    )
    reason = reason or await phone_money.hold(user, person, call_id, way)
    if reason:
        await places.close(call_id)
        raise HTTPException(409, SILENT if reason is Refusal.OUTSIDE_HOURS else reason)
    try:
        if way is Way.WHATSAPP:
            await place_on_whatsapp(phone, call_id, user)
        else:
            await place(settings(), phone, call_id)
    except HTTPException:
        await phone_money.release(call_id)
        raise


@router.delete("/api/calls/{call_id}/dial", status_code=204)
async def never_mind(user: MyUser, call_id: UUID) -> None:
    """The phone stops ringing. Not once somebody has picked up: then the AI ends it, or the user joins."""
    from .app import read_status

    call = await my_call(user, call_id)
    status = await read_status(None, call_id)
    if status and status.state not in (WAITING, READY, RINGING):
        raise HTTPException(409, "picked_up")
    await places.close(call_id)  # the worker then gives back what was set aside for it
    await hang_up_on_whatsapp(call)


async def hang_up_on_whatsapp(call: store.Call) -> None:
    if phones.whatsapp() and (their_id := await dialled.their_id(call.id, call.user.id)):
        await meta.hang_up(their_id)


async def number_of(user: store.User, person: Person, typed: str | None) -> str:
    """The number that is kept. One that the page sends has to be the same, so that a slip can't
    ring a stranger."""
    kept = await numbers.of(user.id, person.id)
    if typed is not None:
        try:
            typed = incoming.clean_phone(typed)
        except ValueError:
            raise HTTPException(422, "Not a phone number") from None
        if kept is not None and typed != kept:
            raise HTTPException(409, "other_number")
    if kept is None:
        raise HTTPException(409, await why_no_number(person))
    return kept


async def why_no_number(person: Person) -> str:
    """It goes with a stop, and then that is the reason."""
    reason = await why_not_them(person, datetime.now(UTC))
    return reason if reason and reason is not Refusal.OUTSIDE_HOURS else NoRing.NO_NUMBER


async def place(using: Settings, phone: str, call_id: UUID) -> None:
    """The only place that makes an ordinary phone ring for a call through the app. Who picks up sits
    where somebody with a link would, so the call goes on in the same way."""
    if dial.why_not_reach(phone, cleared=using.cleared):
        raise HTTPException(409, NoDial.NOT_CLEARED)
    wanted = api.CreateSIPParticipantRequest(
        sip_trunk_id=using.trunk,
        sip_call_to=phone,
        room_name=room_name(call_id),
        participant_identity=RELATIVE,
        hide_phone_number=True,  # or everyone in the room could read it
        ringing_timeout=Duration(seconds=int(dial.RINGS_FOR.total_seconds())),
        max_call_duration=Duration(seconds=int(dial.LONGEST.total_seconds())),
    )
    try:
        # By itself its library sends a request again that failed. This one would ring twice.
        async with api.LiveKitAPI(failover=False) as livekit:
            if dial.is_pretend(phone) or await stays_in_india(livekit, using.trunk):
                await livekit.sip.create_sip_participant(wanted)
                return
            logger.error("the trunk for calls to phones isn't set to India")
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        # Its text could repeat the number. The worker ends the call when nobody comes.
        logger.warning("a phone wasn't rung (%s)", type(error).__name__)
    raise HTTPException(502, dial.Unreached.NOT_PLACED)


async def stays_in_india(livekit: api.LiveKitAPI, trunk: str) -> bool:
    """A call to a number in India has to begin there. LiveKit does that for a trunk whose
    `destination_country` is India, so without it no such number rings."""
    wanted = api.ListSIPOutboundTrunkRequest(trunk_ids=[trunk])
    found = (await livekit.sip.list_outbound_trunk(wanted)).items
    return any(
        one.sip_trunk_id == trunk and one.destination_country.lower() == dial.COUNTRY
        for one in found
    )


async def place_on_whatsapp(phone: str, call_id: UUID, user: store.User) -> None:
    from .app import read_status

    line = phone_line.settings()
    try:
        their_id = await meta.place(phone, call_id)
    except meta.NotPlaced as error:
        logger.warning("a WhatsApp wasn't rung (%s)", error)
        raise HTTPException(502, dial.Unreached.NOT_PLACED) from None
    try:
        key = asking.key_of(their_id, line)
        await dialled.is_calling(call_id, user.id, their_id, key)
    except store.StoreError:  # nobody could hang up later
        await meta.hang_up(their_id)
        raise
    async with api.LiveKitAPI() as livekit:
        gone = await read_status(livekit, call_id) is None
    if gone:  # the user changed their mind before we knew its ID
        await meta.hang_up(their_id)


# --- when it is over


@router.post("/api/livekit/webhook", status_code=204)
async def from_livekit(request: Request) -> None:
    """LiveKit tells us who left a room. That is how we learn how long the two talked, because the AI
    isn't there any more. Only for calls to phones: nothing is done or kept for any other room."""
    from .app import body_of

    if settings() is None and not phones.whatsapp():
        raise HTTPException(404, NOT_HERE)
    body = await body_of(request, LARGEST_MESSAGE)
    try:
        receiver = api.WebhookReceiver(api.TokenVerifier())
        event = receiver.receive(body.decode(), request.headers.get("authorization") or "")
    except Exception:  # noqa: BLE001  its library raises plain ones
        raise HTTPException(403, "Not allowed") from None
    try:
        call_id = UUID(event.room.name.removeprefix("call-"))
    except ValueError:
        return
    who = event.participant
    if event.event == "room_finished":
        await phone_times.they_left(call_id)
    elif event.event == "participant_left" and who.identity == RELATIVE:
        if who.kind in ON_A_PHONE:
            await phone_times.they_left(call_id)
    elif event.event == "participant_left" and who.identity == HOST:
        await the_user_hung_up(call_id, event)


async def the_user_hung_up(call_id: UUID, event: api.WebhookEvent) -> None:
    """Then their phone hangs up too, instead of staying on in an empty room. Never where they may need
    help, and not when the user's connection only broke off."""
    status = CallStatus.load(event.room.metadata)
    talked = status and status.state == State.CONNECTED and status.outcome == Outcome.CONNECTED
    pressed = event.participant.disconnect_reason == api.DisconnectReason.CLIENT_INITIATED
    if not talked or not pressed or await dialled.find(call_id) is None:
        return
    if call := await store.find_call(call_id):
        await hang_up_on_whatsapp(call)
    leaving = api.RoomParticipantIdentity(room=event.room.name, identity=RELATIVE)
    try:
        async with api.LiveKitAPI() as livekit:
            await livekit.room.remove_participant(leaving)
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:  # they may have gone
        logger.info("hanging up hit %s", type(error).__name__)


async def finish_old() -> None:
    """Calls that must be over by now, in case nobody told us. Also a step of the daily clean-up."""
    if settings() is None and not phones.whatsapp():
        return
    old: Sequence[dialled.Dialled] = ()
    try:
        old = await dialled.left_open(datetime.now(UTC) - OLD_AFTER, OLD_AT_ONCE)
    except store.StoreError as error:
        logger.warning("old calls to phones couldn't be looked up (%s)", type(error).__name__)
    for call in old:
        if call.picked_up_at and not call.over_at:  # one by WhatsApp has no longest time of its own
            await places.close(call.call_id)
    await phone_times.finish_old(list(old))
