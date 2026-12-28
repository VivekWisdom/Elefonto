"""The places for the AI. LiveKit's plan has only a few, and a call without one would be silence.

A room has a status from the moment we open it for the AI. A call between two accounts has none, and
once the AI has left, its room no longer counts: two people who talk take no place.
"""

import asyncio
import contextlib
import logging
import random
import time
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

import aiohttp
from fastapi import HTTPException
from livekit import api

from .. import store
from ..config import agent_name
from ..core import limits
from ..core.flow import State
from ..rooms import ACTOR, WAITING, CallStatus, FamilyStatus, family_call_id, room_name

logger = logging.getLogger("elefonto.places")

AI_IS_GONE = {State.CONNECTED, State.HELP, State.ENDED}
EMPTY_FOR = 60  # seconds. After a call it keeps the outcome readable
TRIES = 3  # when several people answer at the same moment
TRY_AGAIN = (0.2, 0.8)  # seconds, by chance, so that they don't meet again
GLANCE_LASTS = 0.75  # seconds
GLANCE_TAKES = 3


def has_ai(room: api.Room) -> bool:
    """Whether the AI is in it, or on its way. A made-up Mammi who stays with the user is one too:
    the worker is busy with her until she hangs up, and then the room is empty."""
    if family_call_id(room.name):
        return FamilyStatus.load(room.metadata).has_ai
    status = CallStatus.load(room.metadata)
    if status is None:
        return False
    she_stays = status.acted and status.state == State.CONNECTED and room.num_participants > 0
    return she_stays or status.state not in AI_IS_GONE


def room_for_ai(*, actor: bool = False) -> api.RoomConfiguration:
    """For the token too: if the room closed before they got in, LiveKit makes it again from this."""
    return api.RoomConfiguration(
        max_participants=3,  # the relative, the user and the AI
        empty_timeout=EMPTY_FOR,
        departure_timeout=EMPTY_FOR,
        agents=[api.RoomAgentDispatch(agent_name=agent_name(), metadata=ACTOR if actor else "")],
    )


def _comes_before(room: api.Room, mine: api.Room) -> bool:
    """Whether it has the better right to a place. Two rooms made in the same moment each count for
    the other, or both could believe that they were first."""
    if not has_ai(room) or room.name == mine.name:
        return False
    if family_call_id(room.name):  # it takes its place first and looks afterwards, so it has one
        return True
    waiting = CallStatus.load(room.metadata).state == WAITING
    return not waiting or _made_at(room) <= _made_at(mine)


def _made_at(room: api.Room) -> int:
    return room.creation_time_ms or room.creation_time * 1000


async def _all(livekit: api.LiveKitAPI) -> Sequence[api.Room]:
    return (await livekit.room.list_rooms(api.ListRoomsRequest())).rooms


async def open_room(
    call_id: UUID, *, actor: bool = False, again: bool = False, looked: bool = False
) -> bool:
    """Brings the AI into a room for this call, or raises 429 `busy`. False if it is there already.

    The room comes first and the count after it, so that a burst can't slip by. The AI is sent for
    only once the place is certain: one more than the plan allows could cost another call its own.
    `again`: they may have been in this room before. `looked`: there was a free place just now.
    """
    from .app import active_calls

    name = room_name(call_id)
    async with api.LiveKitAPI() as livekit:
        if again and await _still_open(livekit, name):
            return False
        for left in reversed(range(TRIES)):
            if not looked and await active_calls(livekit) >= limits.ai_places():
                break
            looked = False
            mine = await livekit.room.create_room(
                api.CreateRoomRequest(
                    name=name,
                    max_participants=3,
                    empty_timeout=EMPTY_FOR,
                    departure_timeout=EMPTY_FOR,
                    metadata=CallStatus(WAITING).dump(),
                )
            )
            try:
                before = sum(_comes_before(room, mine) for room in await _all(livekit))
                if before < limits.ai_places():
                    await livekit.agent_dispatch.create_dispatch(
                        api.CreateAgentDispatchRequest(
                            agent_name=agent_name(), room=name, metadata=ACTOR if actor else ""
                        )
                    )
                    return True
            except Exception:
                await _close(livekit, name)
                raise
            await _close(livekit, name)
            if left:
                await asyncio.sleep(random.uniform(*TRY_AGAIN))
    raise HTTPException(429, limits.TooMany.BUSY)


async def _still_open(livekit: api.LiveKitAPI, name: str) -> bool:
    """Whether they can go back in: the AI waits there, or someone who needs or talks to them. A
    room where the call is over would be silent, so it goes."""
    found = await livekit.room.list_rooms(api.ListRoomsRequest(names=[name]))
    room = next(iter(found.rooms), None)
    if room is None:
        return False
    if has_ai(room):
        return True
    status = CallStatus.load(room.metadata)
    if status and status.state != State.ENDED and room.num_participants:
        return True
    await _close(livekit, name)
    return False


async def _close(livekit: api.LiveKitAPI, name: str) -> None:
    """If this fails, LiveKit closes the empty room by itself after a minute."""
    try:
        await livekit.room.delete_room(api.DeleteRoomRequest(room=name))
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        logger.warning("a room wasn't closed (%s)", type(error).__name__)


async def close(call_id: UUID) -> None:
    async with api.LiveKitAPI() as livekit:
        await _close(livekit, room_name(call_id))


async def bring_in(call: store.Call, pays: store.User) -> bool:
    """Someone answers: the AI comes, and it counts as one of the link's answers and one of the
    day's calls. Whoever is refused loses neither. False if another answer was first."""
    from .app import active_calls, allow

    again = call.answers > 0
    if not again:  # or the place may be their own
        async with api.LiveKitAPI() as livekit:
            if await active_calls(livekit) >= limits.ai_places():
                raise HTTPException(429, limits.TooMany.BUSY)
    if not await store.take_answer(call):
        return False
    opened = False
    try:
        opened = await open_room(call.id, again=again, looked=not again)
        await allow(limits.Kind.CALL, pays)
    except Exception:
        with contextlib.suppress(store.StoreError):
            await store.give_answer_back(call)
        if opened:
            await close(call.id)
        raise
    return True


# --- what open pages ask for


@dataclass(frozen=True)
class _Glance:
    loop: asyncio.AbstractEventLoop
    at: float
    task: asyncio.Task[Sequence[api.Room]]

    @property
    def is_fresh(self) -> bool:
        if self.loop is not asyncio.get_running_loop() or time.monotonic() - self.at > GLANCE_LASTS:
            return False
        return not self.task.done() or not (self.task.cancelled() or self.task.exception())


_glance: _Glance | None = None


async def _look() -> Sequence[api.Room]:
    try:
        async with asyncio.timeout(GLANCE_TAKES), api.LiveKitAPI() as livekit:
            return await _all(livekit)
    except TimeoutError:
        raise aiohttp.ServerTimeoutError("no list of rooms") from None


async def glance() -> Sequence[api.Room]:
    """All rooms, as they were less than a second ago. Every open call page asks each second, and
    LiveKit's free plan answers 1,000 requests a minute. So this server asks once for all of them."""
    global _glance
    if _glance is None or not _glance.is_fresh:
        loop = asyncio.get_running_loop()
        _glance = _Glance(loop, time.monotonic(), loop.create_task(_look()))
    # Whoever stops waiting doesn't stop it for the others.
    return await asyncio.shield(_glance.task)
