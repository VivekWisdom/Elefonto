"""Press Call, and their phone rings: a call through the app without a link.

First the AI comes into the room and makes its first lines. Only once it says that it is ready does the
page send the number, and then the phone rings, so nobody picks up to silence. The number goes to
LiveKit in that one request. We never store or log it.

Off without `DIAL=1` and a trunk. It reaches only pretend phones: see core/dial.py.
"""

import contextlib
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import aiohttp
from fastapi import APIRouter, Depends, HTTPException
from google.protobuf.duration_pb2 import Duration
from livekit import api
from pydantic import BaseModel, Field

from .. import phone_line, store, switches
from ..core import availability, dial, incoming, limits
from ..core.dial import NoDial
from ..rooms import READY, RELATIVE, RINGING, WAITING, room_name
from ..switches import Feature
from . import places
from .help import MyUser

logger = logging.getLogger("elefonto.dial")
router = APIRouter()


@dataclass(frozen=True)
class Settings:
    trunk: str  # the way out to the phone network, at LiveKit
    phone_secret: str  # numbers are saved only as keys made with it


def settings() -> Settings | None:
    trunk, line = os.environ.get("DIAL_TRUNK"), phone_line.settings()
    if os.environ.get("DIAL") != "1" or not trunk or not line:
        return None
    return Settings(trunk, line.phone_secret)


def may_use(user: store.User) -> Settings | None:
    """Only for the owner and accounts that the owner named, as for everything that rings phones."""
    named = phone_line.is_named(user) and user.expires_at is None
    return settings() if named and switches.allows(Feature.RING_OUT) else None


def using(user: MyUser) -> Settings:
    if not (found := may_use(user)):
        raise HTTPException(404, "No phones are rung here")
    return found


Using = Annotated[Settings, Depends(using)]


class RingThem(BaseModel, extra="forbid"):
    confirmed: bool = False  # the user knows it is outside the times that suit them


class Number(BaseModel, extra="forbid"):
    phone: Annotated[str, Field(max_length=40)]


class PhoneCall(BaseModel):
    id: UUID
    host_key: str
    person: str


async def refuse_if_not_allowed(person, now: datetime) -> None:
    if reason := dial.why_not_dial(person, now):
        raise HTTPException(409, reason)
    if await store.rung_since(person.id, now - store.A_DAY) >= dial.A_DAY:
        raise HTTPException(409, NoDial.ENOUGH_TODAY)


@router.post("/api/people/{person_id}/phone-call")
async def start(user: MyUser, person_id: int, wanted: RingThem, _on: Using) -> PhoneCall:
    """The AI gets ready. Nothing rings yet."""
    from .app import OUTSIDE_THEIR_TIMES, allow, host_key, my_person

    person, now = await my_person(person_id, user), datetime.now(UTC)
    await refuse_if_not_allowed(person, now)
    if availability.suits_now(person, now) is False and not wanted.confirmed:
        raise HTTPException(409, OUTSIDE_THEIR_TIMES)
    call_id = await store.new_call(person.id, by_phone=True)
    opened = False
    try:
        opened = await places.open_room(call_id)
        await allow(limits.Kind.CALL, user)
    except Exception:
        if opened:
            await places.close(call_id)
        with contextlib.suppress(store.StoreError):
            await store.forget_call(call_id)
        raise
    return PhoneCall(id=call_id, host_key=host_key(call_id), person=person.name)


@router.post("/api/calls/{call_id}/dial", status_code=204)
async def ring(user: MyUser, call_id: UUID, sent: Number, on: Using) -> None:
    """One press, one ring. Never a second one by itself, whatever goes wrong."""
    from .app import read_status

    call = await store.find_call(call_id)
    if call is None or call.kind != "phone" or call.user.id != user.id:
        raise HTTPException(404, "There is no such call")
    phone = await number_of(user, call, sent.phone, on)
    if not dial.may_reach(phone):
        raise HTTPException(409, NoDial.NOT_CLEARED)
    status = await read_status(None, call_id)
    if status is None or status.state != READY:
        raise HTTPException(409, "not_ready")
    if call.answers or not await store.take_answer(call):
        raise HTTPException(409, "rung_already")
    # Last of all, and read again, so that a "stop calling me" of this very moment still counts.
    now_known = await store.find_call(call_id)
    if now_known is None:
        raise HTTPException(404, "There is no such call")
    if reason := dial.why_not_dial(now_known.person, datetime.now(UTC)):
        await places.close(call_id)
        raise HTTPException(409, reason)
    await place(on.trunk, phone, call_id)


@router.delete("/api/calls/{call_id}/dial", status_code=204)
async def never_mind(user: MyUser, call_id: UUID) -> None:
    """The phone stops ringing. Not once somebody has picked up: then the AI ends it, or the user joins."""
    from .app import read_status

    call = await store.find_call(call_id)
    if call is None or call.kind != "phone" or call.user.id != user.id:
        raise HTTPException(404, "There is no such call")
    status = await read_status(None, call_id)
    if status and status.state not in (WAITING, READY, RINGING):
        raise HTTPException(409, "picked_up")
    await places.close(call_id)


async def number_of(user: store.User, call: store.Call, typed: str, on: Settings) -> str:
    """Only the number saved for this very person, so that a slip can't ring a stranger."""
    try:
        phone = incoming.clean_phone(typed)
    except ValueError:
        raise HTTPException(422, "Not a phone number") from None
    known = await store.find_by_phone(user.id, incoming.phone_key(phone, on.phone_secret))
    if known is None or known.id != call.person.id:
        raise HTTPException(409, "other_number")
    return phone


async def place(trunk: str, phone: str, call_id: UUID) -> None:
    """The only place that makes a phone ring for a call through the app. Who picks up sits where
    somebody with a link would, so the call goes on in the same way."""
    wanted = api.CreateSIPParticipantRequest(
        sip_trunk_id=trunk,
        sip_call_to=phone,
        room_name=room_name(call_id),
        participant_identity=RELATIVE,
        hide_phone_number=True,  # or everyone in the room could read it
        ringing_timeout=Duration(seconds=int(dial.RINGS_FOR.total_seconds())),
        max_call_duration=Duration(seconds=int(dial.LONGEST.total_seconds())),
    )
    try:
        async with api.LiveKitAPI() as livekit:
            await livekit.sip.create_sip_participant(wanted)
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        # Its text could repeat the number. The worker ends the call when nobody comes.
        logger.warning("a phone wasn't rung (%s)", type(error).__name__)
        raise HTTPException(502, dial.Unreached.NOT_PLACED) from None
