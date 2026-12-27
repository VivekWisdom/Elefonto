"""Someone on the user's list is on the phone with the AI right now: the page that says so, and Join.

Join never rings anyone from here. It only answers the agent's question whether the user wants to be
put through. The number that the agent then transfers to is set at Sarvam, so this works only on the
owner's own line. After an emergency nobody is put through: they were told to hang up and call 112.
"""

import asyncio
import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from .. import phone_line, store
from ..stores import live
from ..stores.live import Live
from .help import MyUser

logger = logging.getLogger("elefonto.live")
router = APIRouter()

GOES_THROUGH_WITHIN = timedelta(seconds=45)  # after the agent was told
ANSWERS_WITHIN = 4  # seconds. The agent waits 5, and a "yes" that it misses is used up


class LiveView(BaseModel):
    # joining: the user pressed, and their phone should ring. missed: it didn't work.
    state: Literal["on", "joining", "missed", "over"]
    name: str
    person_id: int
    can_join: bool = False


def may_join(user: store.User) -> bool:
    line = phone_line.settings()
    return line is not None and line.joins and line.user_id == user.id


def state_of(call: Live, now: datetime) -> str:
    # Sarvam's part can end when it puts them through, while the user's phone is still ringing.
    if call.told_agent_at and now - call.told_agent_at < GOES_THROUGH_WITHIN:
        return "joining"
    if call.ended_at or now - call.started_at >= live.LASTS:
        return "over"
    if call.told_agent_at:
        return "missed"
    return "joining" if call.join_pressed_at else "on"


async def my_live(live_id: UUID, user: store.User) -> Live:
    if call := await live.find(user.id, live_id):
        return call
    raise HTTPException(404, "No such call")


@router.get("/api/live/{live_id}")
async def read_live(live_id: UUID, user: MyUser) -> LiveView:
    call = await my_live(live_id, user)
    state, can_join = state_of(call, datetime.now(UTC)), False
    if may_join(user) and state in ("on", "joining") and not call.told_agent_at:
        if await live.needs_help(user.id, call.person_id, call.started_at):
            state = "on"  # also if they had pressed: nobody is put through now
        else:
            can_join = state == "on"
    return LiveView(state=state, name=call.name, person_id=call.person_id, can_join=can_join)


@router.post("/api/live/{live_id}/join", status_code=204)
async def put_them_through(live_id: UUID, user: MyUser) -> None:
    """The agent hears of it when it asks next."""
    if not may_join(user):
        raise HTTPException(404, "Nobody can be put through here")
    call = await my_live(live_id, user)
    if state_of(call, datetime.now(UTC)) == "over" or await live.needs_help(
        user.id, call.person_id, call.started_at
    ):
        raise HTTPException(409, "They can't be put through now")
    await live.press_join(user.id, live_id)


# --- the agent at Sarvam, in the middle of a call


class Asking(BaseModel):
    """Anything else in the request is never read, because a caller could have said it."""

    phone: str | None = None  # null for a hidden number


class Connect(BaseModel):
    connect: Literal["yes", "no"]


@router.post("/api/line/join")
async def shall_i_connect(
    request: Request, authorization: Annotated[str, Header()] = ""
) -> Connect:
    """Whether the user pressed Join for the call that this caller is on. In doubt, no."""
    from .app import body_of, the_line

    line = the_line()
    if not hmac.compare_digest(authorization.encode(), f"Bearer {line.hook_secret}".encode()):
        raise HTTPException(403, "Not allowed")
    try:
        async with asyncio.timeout(ANSWERS_WITHIN):
            asking = Asking.model_validate_json(await body_of(request))
            yes = line.joins and await wants_them(asking.phone or "", line)
    except Exception as error:  # noqa: BLE001  the caller then goes on talking to the AI
        logger.warning("nobody was put through (%s)", type(error).__name__)
        yes = False
    return Connect(connect="yes" if yes else "no")


async def wants_them(phone: str, line: phone_line.Settings) -> bool:
    person = await phone_line.who_rang(phone, line)
    since = await live.pressed_since(line.user_id, person.id) if person else None
    if since is None or await live.needs_help(line.user_id, person.id, since):
        return False
    return await live.tell_agent(line.user_id, person.id)
