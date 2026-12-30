"""Someone on the user's list is on the phone with the AI right now: the page that says so, and Join.

Join never rings anyone from here. It only answers the agent's question whether the user wants to be
put through. The number that the agent then transfers to is set at Sarvam, so this works only on the
owner's own line, never for a call to the shared number, nor for another account that the line was
linked to. Once an emergency is noted nobody is put through: they were told to hang up and
call 112. The page then opens the alert, whoever's line it is.
"""

import asyncio
import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from .. import phone_line, store, switches
from ..core.incoming import via_of
from ..stores import live
from ..stores.live import Live
from ..switches import Feature
from . import bring_in, by_link
from .help import MyUser

logger = logging.getLogger("elefonto.live")
router = APIRouter()

GOES_THROUGH_WITHIN = timedelta(seconds=45)  # after the agent was told
ANSWERS_WITHIN = 1.5  # seconds. The agent waits 2, and a "yes" that it misses is used up


class LiveView(BaseModel):
    # joining: the user pressed, and their phone should ring. missed: it didn't work.
    state: Literal["on", "joining", "missed", "over"]
    name: str
    person_id: int
    can_join: bool = False
    help: UUID | None = None  # they may need help: the alert to open instead of this page
    # A call that the AI placed at a set time, to bring the user in. Then only this says how it goes.
    brings: bring_in.BroughtView | None = None
    # A call by link, or through our own line. The page where it was made has the button for it.
    by_link: bool = False
    was_free: bool = False  # and only then: they could have talked, and it came to nothing


class OnTheLine(BaseModel):
    id: UUID  # of the page about this call
    name: str
    help: UUID | None  # they may need help: the alert to open instead
    free: bool = False  # they said that they can talk with the user now


def may_join(user: store.User, live_id: UUID) -> bool:
    """Only a call to the user's own number."""
    line = phone_line.settings()
    on = line is not None and line.joins and switches.allows(Feature.JOIN)
    own = on and line.user_id == user.id and line.puts_through(user.id)
    return own and via_of(live_id) is line.via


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


@router.get("/api/live")
async def who_is_on(user: MyUser) -> list[OnTheLine]:
    """For Today, because the alert is easy to miss. One line for each person. Someone who may need
    help stays for a while after the call too: Today knows of it by itself only once the call has
    been checked."""
    calls = await live.lately(user.id)
    helps = await asyncio.gather(*(_needs_help(call, user) for call in calls))
    found: dict[int, OnTheLine] = {}
    for call, help_id in zip(calls, helps, strict=True):
        one = OnTheLine(id=call.id, name=call.name, help=help_id)
        if help_id:
            found[call.person_id] = one
        elif not call.ended_at and not call.told_agent_at:
            found.setdefault(call.person_id, one)
    for call, help_id in await bring_in.on_now(user):
        if help_id or not (known := found.get(call.person.id)) or not known.help:
            found[call.person.id] = OnTheLine(
                id=call.id, name=call.person.name, help=help_id, free=not help_id
            )
    return list(found.values())


@router.get("/api/live/{live_id}")
async def read_live(live_id: UUID, user: MyUser) -> LiveView:
    if brought := await bring_in.find_mine(live_id, user) if bring_in.rules.ways() else None:
        seen, help_id = await bring_in.look(brought)
        return LiveView(
            state="over" if seen.state is bring_in.State.OVER else "on",
            name=brought.person.name,
            person_id=brought.person.id,
            help=help_id,
            brings=seen,
        )
    call = await live.find(user.id, live_id)
    if call is None:
        return await _by_link(live_id, user)
    help_id = await _needs_help(call, user)
    state, can_join = state_of(call, datetime.now(UTC)), False
    if state in ("on", "joining") and not call.told_agent_at:
        if not help_id and may_join(user, live_id) and await is_only_one(call, user):
            can_join = state == "on"
        else:
            state = "on"  # also if they had pressed: nobody is put through now
    return LiveView(
        state=state, name=call.name, person_id=call.person_id, can_join=can_join, help=help_id
    )


async def _by_link(call_id: UUID, user: store.User) -> LiveView:
    call = await by_link.find_mine(call_id, user)
    seen = await by_link.look(call)
    return LiveView(
        state="over" if seen.over else "on",
        name=call.person.name,
        person_id=call.person.id,
        help=seen.help,
        by_link=True,
        was_free=seen.was_free,
    )


async def _needs_help(call: Live, user: store.User) -> UUID | None:
    return await live.needs_help(user.id, call.person_id, call.started_at, via_of(call.id))


async def is_only_one(call: Live, user: store.User) -> bool:
    one = live.only_one(await live.recent(user.id, call.person_id, via_of(call.id)))
    return one is not None and one.id == call.id


@router.post("/api/live/{live_id}/join", status_code=204)
async def put_them_through(live_id: UUID, user: MyUser) -> None:
    """The agent hears of it when it asks next."""
    if not may_join(user, live_id):
        raise HTTPException(404, "Nobody can be put through here")
    call = await my_live(live_id, user)
    if await _needs_help(call, user) or not await is_only_one(call, user):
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
    from .app import body_of, the_lines

    line = phone_line.whose(
        the_lines(),
        lambda one: hmac.compare_digest(
            authorization.encode(), f"Bearer {one.hook_secret}".encode()
        ),
    )
    if line is None:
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
    user, person = await phone_line.reach(phone, line)
    if not user or not person or not switches.allows(Feature.JOIN):
        return False
    if not line.puts_through(user.id):
        return False
    call = live.only_one(await live.recent(user.id, person.id, line.via))
    if call is None or call.join_pressed_at is None or call.told_agent_at:
        return False
    if await live.needs_help(user.id, person.id, call.started_at, line.via):
        return False
    return await live.tell_agent(call.id)
