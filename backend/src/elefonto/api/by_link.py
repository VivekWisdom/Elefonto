"""A call by link, or to an ordinary phone through our own line, for the signed-in user who made it.

The key of a call lives only in the memory of the page that made it, so a reload or another tab used to
lose the call. Here its owner gets it again, by who they are and never by an address: no link and no
notification holds the key.
"""

import logging
from contextlib import suppress
from datetime import UTC, datetime
from uuid import UUID

import aiohttp
from fastapi import APIRouter, HTTPException
from livekit import api
from pydantic import BaseModel

from .. import notify, store
from ..core.flow import Outcome, State
from ..rooms import WAITING, WATCHING, CallStatus
from ..rooms import call_id as id_of
from .help import MyUser

logger = logging.getLogger("elefonto.by_link")
router = APIRouter()

KINDS = (
    "jumbo",
    "phone",
)  # the AI speaks first on both. Two accounts ring each other: api/direct.py
PLAYED = "acted_"  # how the outcome of a call with a made-up Mammi begins
WERE_FREE = (Outcome.COMPANION, Outcome.MISSED)  # both come only after their yes


class How(BaseModel):
    """What the page of the call shows, as `/api/calls/{id}` says it."""

    state: str
    outcome: str | None = None
    note: str | None = None
    seconds_left: float | None = None
    acted: bool = False


class Mine(BaseModel):
    id: UUID
    host_key: str
    person: str
    person_id: int
    language: str
    status: How


async def find_mine(call_id: UUID, user: store.User) -> store.Call:
    call = await store.find_call(call_id)
    if call is None or call.user.id != user.id or call.kind not in KINDS:
        raise HTTPException(404, "No such call")
    return call


async def how(call: store.Call) -> How:
    """Without a room it either waits for whoever has the link, or it is over."""
    from .app import LINK_LASTS, status

    found = await status(call.id)
    begun = call.answers or call.kind == "phone" or call.outcome
    if found.state == WAITING and (begun or datetime.now(UTC) - call.created_at > LINK_LASTS):
        outcome = (call.outcome or "").removeprefix(PLAYED) or None
        return How(state=State.ENDED, outcome=outcome)
    return How(**found.model_dump())


@router.get("/api/calls/{call_id}/mine")
async def find_again(call_id: UUID, user: MyUser) -> Mine:
    from .app import host_key

    call = await find_mine(call_id, user)
    return Mine(
        id=call.id,
        host_key=host_key(call.id),
        person=call.person.name,
        person_id=call.person.id,
        language=call.person.language,
        status=await how(call),
    )


async def is_in_front(call_id: UUID) -> None:
    """The page of this call says every few seconds that the user has it in front of them. Then the AI
    sends no notice on top. If it can't be passed on, there is one notice too many, never one too few."""
    from . import app

    with suppress(api.ServerError, aiohttp.ClientError, TimeoutError):
        await app.tell_the_ai(call_id, WATCHING)


class Seen(BaseModel):
    over: bool
    was_free: bool  # they could have talked, and it came to nothing
    help: UUID | None


async def look(call: store.Call) -> Seen:
    """For the page behind the notice."""
    now = await how(call)
    over = now.state == State.ENDED
    free = over and now.outcome in WERE_FREE and call.person.stopped_at is None
    return Seen(over=over, was_free=free, help=call.id if now.state == State.HELP else None)


async def livekit_said(event: api.WebhookEvent) -> None:
    """The two have hung up, and the AI left long before them. If the user was told "free now" for this
    call, that still stands on their phones."""
    if event.event != "room_finished":
        return
    try:
        call_id = UUID(id_of(event.room.name))
        status = CallStatus.load(event.room.metadata)
    except (ValueError, TypeError):  # another kind of room
        return
    # After any other end the worker has said how it went.
    if not status or not status.notice or status.outcome != Outcome.CONNECTED:
        return
    try:
        call = await store.find_call(call_id)
    except store.StoreError as error:
        logger.warning("the notice stays (%s)", type(error).__name__)
        return
    if call:
        await notify.about_free(call.user, call.person, notify.Kind.CALL_OVER, str(call.id))
