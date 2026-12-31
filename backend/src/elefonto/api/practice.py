"""Who may answer a practice call: only the user who made it.

Nobody asks the practice person for a yes, and the user can give them any name. So a link to such a
call must be worth nothing to anyone else, or the AI would talk to someone who never agreed.

Their side opens in the browser that has the user's space. The phone app shows one page at a time, so
there it opens in the phone's browser, which doesn't know the user. For that the app's page gets a
ticket at the press. It is for this one call, lives for a minute and works once: that browser hands it
in as the page opens, and keeps a cookie for this call instead. By the time anyone could copy the
address, the ticket is spent.
"""

import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import store
from ..config import local_owner

router = APIRouter(prefix="/api/calls")

TICKET_LASTS = timedelta(minutes=1)
COOKIE = "side"
ONLY_YOURS = "practice_only"


class Ticket(BaseModel):
    ticket: str


class Side(BaseModel, extra="forbid"):
    ticket: Annotated[str, Field(max_length=200)] | None = None


async def who_asks(space: Annotated[str | None, Cookie()] = None) -> store.User | None:
    """The user whose space this browser has, or nobody."""
    from .app import user_key

    return await store.find_user(user_key(space)) if space or local_owner() else None


Asks = Annotated[store.User | None, Depends(who_asks)]


def _ticket_key(call_id: UUID, ticket: str) -> str:
    """Among the sessions, which end by themselves. No cookie can open one with such a key."""
    return f"side:{hashlib.sha256(f'{call_id}:{ticket}'.encode()).hexdigest()}"


def _kept(call_id: UUID) -> str:
    secret = os.environ["LIVEKIT_API_SECRET"].encode()
    return hmac.new(secret, f"side:{call_id}".encode(), hashlib.sha256).hexdigest()


def refuse_anyone_else(call: store.Call, asks: store.User | None, side: str | None) -> None:
    if not call.person.is_practice or (asks and asks.id == call.user.id):
        return
    if side and hmac.compare_digest(side.encode(), _kept(call.id).encode()):
        return
    raise HTTPException(403, ONLY_YOURS)


async def _practice_call(call_id: UUID) -> store.Call:
    from .app import LINK_LASTS

    call = await store.find_call(call_id)
    now = datetime.now(UTC)
    if (
        call is None
        or not call.person.is_practice
        or call.user.links_are_over
        or now - call.created_at > LINK_LASTS
    ):
        raise HTTPException(404, "This link has expired")
    return call


@router.post("/{call_id}/ticket")
async def make_ticket(call_id: UUID, asks: Asks, x_host_key: Annotated[str, Header()]) -> Ticket:
    """For the phone app, at the press on "Open their side"."""
    from .app import as_host

    call = await _practice_call(as_host(call_id, x_host_key))
    refuse_anyone_else(call, asks, None)
    ticket = secrets.token_urlsafe(32)
    await store.open_session(_ticket_key(call_id, ticket), call.user.id, TICKET_LASTS)
    return Ticket(ticket=ticket)


@router.post("/{call_id}/side", status_code=204)
async def open_side(
    call_id: UUID,
    request: Request,
    response: Response,
    asks: Asks,
    sent: Side,
    side: Annotated[str | None, Cookie()] = None,
) -> None:
    """Asked as the page of a practice call opens, so that anyone else learns at once that it isn't
    for them. Answering asks again."""
    from .app import LINK_LASTS, host_of, is_local

    call = await _practice_call(call_id)
    if sent.ticket and await store.take_session(_ticket_key(call_id, sent.ticket)):
        response.set_cookie(
            COOKIE,
            _kept(call_id),
            max_age=int(LINK_LASTS.total_seconds()),
            path=f"/api/calls/{call_id}",
            httponly=True,
            samesite="strict",
            secure=not is_local(host_of(request)),
        )
        return
    refuse_anyone_else(call, asks, side)
