"""One call for a whole family, each in their own language. Off unless FAMILY_CALL=1.

The host gets one link and sends it. Nobody is rung. Whoever opens it says their name and language,
that they are 18 or over, and that an AI may hear and translate them: without that there is no way in.
The AI comes once two languages are spoken. If there is no place for it, people still talk.
"""

import logging
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

import aiohttp
from fastapi import APIRouter, Depends, Header, HTTPException
from livekit import api as livekit
from pydantic import AfterValidator, BaseModel, Field

from .. import budget, store, switches
from ..config import agent_name
from ..core import family, limits
from ..core.language import Language
from ..core.lines import clean_name
from ..rooms import FamilyNote, FamilyStatus, family_room
from ..stores import family as calls
from ..stores.family import FamilyCall
from ..switches import Feature
from . import circles, places
from .who import MyUser

logger = logging.getLogger("elefonto.families")

TOKEN_LASTS = timedelta(minutes=2)  # a longer one would let someone back in who was taken out
EMPTY_FOR = 10 * 60  # seconds. Longer than a token, so nobody finds the room gone on their way in
AI_MINUTES = 35  # its place is taken so long at most, also if it breaks down
ON_ITS_WAY = 30  # seconds in which nobody else sends for it. The worker may have to wake up
TAKE_OUT_TRIES = 5
# After these the AI doesn't come back to the people who are still talking.
STAYS_AWAY = (FamilyNote.STOPPED, FamilyNote.REST)


def only_if_on() -> None:
    if not family.is_on():
        raise HTTPException(404, "There are no family calls")


def is_open() -> bool:
    """For a new link, and for bringing the AI. Whoever has a link may still talk to the others."""
    return family.is_on() and switches.allows(Feature.FAMILY_CALL)


router = APIRouter(prefix="/api/family", dependencies=[Depends(only_if_on)])

Name = Annotated[str, Field(max_length=100), AfterValidator(clean_name)]
Proof = Annotated[str, Field(min_length=1, max_length=200)]


class NewCall(BaseModel, extra="forbid"):
    language: Language  # of the host. Nothing is kept of it: they choose again when they come in
    name: Name | None = None
    circle_id: int | None = None  # it has one open call at most: a second press finds the first


class Started(BaseModel):
    id: UUID
    code: str
    host_key: str
    ends_at: datetime


class Look(BaseModel, extra="forbid"):
    """In the body and never in the address, so that it is in no log."""

    code: Proof | None = None
    seat: Proof | None = None  # for someone who was in it. The link may be a new one by now


class Seen(BaseModel):
    host: str | None
    people: int
    room_for: int
    languages: list[Language]
    state: Literal["open", "full", "over"]
    ai: bool  # whether an AI may translate this call


class Join(Look):
    name: Name
    language: Language
    agreed: Literal[True]  # for themselves, that an AI hears and translates everyone
    adult: Literal[True]
    host_key: Proof | None = None
    id: UUID | None = None  # the host may send this instead of the code


class Joined(BaseModel):
    id: UUID
    url: str
    token: str
    identity: str
    seat: str
    ai: bool
    ends_at: datetime


class Seat(BaseModel, extra="forbid"):
    seat: Proof
    # The host wants it back after someone sent it away. The page asks them first.
    again: bool = False


class Speaks(BaseModel, extra="forbid"):
    seat: Proof
    language: Language


class HasAi(BaseModel):
    ai: bool


class Someone(BaseModel):
    identity: str
    name: str
    language: Language | None
    host: bool


class HostView(BaseModel):
    ends_at: datetime
    state: Literal["open", "full"]
    code: str
    people: list[Someone]


class NewLink(BaseModel):
    code: str


def _secret() -> str:
    return os.environ["LIVEKIT_API_SECRET"]


def _code(call: FamilyCall) -> str:
    return family.code(_secret(), call.id, call.links)


def _over() -> HTTPException:
    return HTTPException(404, "over")


def _check_host(call_id: UUID, key: str) -> None:
    if not family.is_host(_secret(), call_id, key):
        raise HTTPException(403, "This call isn't yours")


async def _of_host(call_id: UUID, x_host_key: Annotated[str, Header()]) -> FamilyCall:
    _check_host(call_id, x_host_key)
    if (call := await calls.find(call_id)) is None:
        raise _over()
    return call


AsHost = Annotated[FamilyCall, Depends(_of_host)]


async def _find(given: Look) -> tuple[FamilyCall, str | None]:
    """The call, and who they are in it if they were there before."""
    if given.seat:
        if (known := family.read_seat(_secret(), given.seat)) is None:
            raise _over()
        found, identity = await calls.find(known[0]), known[1]
    else:
        key = given.code and family.code_key(_secret(), given.code)
        found, identity = await calls.find_by_code(key) if key else None, None
    if found is None:
        raise _over()
    if identity in found.taken_out:
        raise HTTPException(409, "out")
    return found, identity


# --- the room


async def _room(server: livekit.LiveKitAPI, call: FamilyCall) -> livekit.Room | None:
    wanted = livekit.ListRoomsRequest(names=[family_room(call.id)])
    return next(iter((await server.room.list_rooms(wanted)).rooms), None)


async def _people(server: livekit.LiveKitAPI, call: FamilyCall) -> list[Someone]:
    return (await _who_is_there(server, call))[0]


async def _who_is_there(server: livekit.LiveKitAPI, call: FamilyCall) -> tuple[list[Someone], bool]:
    """The people, and whether the AI is with them. Two kinds go again as soon as anyone looks. Someone
    who was taken out may still hold a token for a minute, and LiveKit's own server takes it. And if
    many come in at once, all are let in before any of them is there. Then those who came last make
    way for the host: LiveKit counts only to twelve, and doesn't know whom a place is kept for."""
    wanted = livekit.ListParticipantsRequest(room=family_room(call.id))
    try:
        found = (await server.room.list_participants(wanted)).participants
    except livekit.ServerError as error:
        if error.code != livekit.ServerErrorCode.NOT_FOUND:
            raise
        return [], False
    agent = livekit.ParticipantInfo.Kind.AGENT
    guests = [
        one
        for one in found
        if one.kind != agent and one.identity not in (family.HOST, *call.taken_out)
    ]
    guests.sort(key=lambda one: (one.joined_at_ms or one.joined_at * 1000, one.identity))
    here = {one.identity for one in found}
    go = {*here.intersection(call.taken_out), *(one.identity for one in guests[family.GUESTS :])}
    for identity in sorted(go):
        try:
            await _remove(server, call, identity)
        except (
            livekit.ServerError
        ) as error:  # somebody else looked too, so they are leaving already
            logger.warning("someone too many wasn't removed (%s)", error.code)
    people = [
        Someone(
            identity=one.identity,
            name=one.name,
            language=_language(one.attributes.get("language")),
            host=one.identity == family.HOST,
        )
        for one in found
        if one.kind != agent and one.identity not in go
    ]
    return people, any(one.kind == agent for one in found)


def _room_for(people: list[Someone]) -> int:
    """How many more guests. The host always has a place."""
    return max(0, family.GUESTS - sum(not one.host for one in people))


async def _remove(server: livekit.LiveKitAPI, call: FamilyCall, identity: str) -> None:
    who = livekit.RoomParticipantIdentity(
        room=family_room(call.id), identity=identity, revoke_token_ts=int(time.time())
    )
    try:
        await server.room.remove_participant(who)
    except livekit.ServerError as error:
        if error.code != livekit.ServerErrorCode.NOT_FOUND:  # they have gone already
            raise


def _language(value: str | None) -> Language | None:
    return Language(value) if value in set(Language) else None


def _config() -> livekit.RoomConfiguration:
    """For the token too: if the room is gone when they come, LiveKit makes it again from this. It
    counts only people, not the AI, and nobody gets past it, whoever they are."""
    return livekit.RoomConfiguration(
        max_participants=family.LARGEST, empty_timeout=EMPTY_FOR, departure_timeout=EMPTY_FOR
    )


async def _open(server: livekit.LiveKitAPI, call: FamilyCall) -> livekit.Room:
    return await server.room.create_room(
        livekit.CreateRoomRequest(
            name=family_room(call.id),
            max_participants=family.LARGEST,
            empty_timeout=EMPTY_FOR,
            departure_timeout=EMPTY_FOR,
            metadata=FamilyStatus().dump(),
        )
    )


async def _say(server: livekit.LiveKitAPI, call: FamilyCall, status: FamilyStatus) -> None:
    await server.room.update_room_metadata(
        livekit.UpdateRoomMetadataRequest(room=family_room(call.id), metadata=status.dump())
    )


# --- the AI


async def _with_ai(
    server: livekit.LiveKitAPI, call: FamilyCall, status: FamilyStatus, is_there: bool
) -> bool:
    """Whether the AI is there or on its way. Never raises: people talk without it too. If it broke
    down, the status still says that it is there, but it isn't among them."""
    if status.has_ai and is_there:
        return True
    if call.ai_since and (status.has_ai or status.note is None):
        asked = datetime.now(UTC) - datetime.fromisoformat(call.ai_since)
        if asked < timedelta(seconds=ON_ITS_WAY):
            return True
    if status.note in STAYS_AWAY:
        return False
    await switches.fresh()  # nobody with an account has to be among them, so it wasn't read yet
    if not is_open():
        return False
    try:
        if (mine := await calls.send_for_ai(call)) is None:
            return True  # someone who came at the same moment sends for it
        if await _bring(server, call):
            return True
        await calls.ai_didnt_come(mine)
        await _say(server, call, FamilyStatus(note=FamilyNote.NO_PLACE))
    except (store.StoreError, livekit.ServerError, aiohttp.ClientError, TimeoutError) as error:
        logger.warning("no AI for a family call (%s)", type(error).__name__)
    return False


def _goes_on(call: FamilyCall) -> bool:
    """Whether the AI translated for them a moment ago. Then the day's money doesn't stop it in the
    middle of a talk, but it does stop a new one on the same link hours later."""
    if not call.ai_since:
        return False
    since = datetime.now(UTC) - datetime.fromisoformat(call.ai_since)
    return since < timedelta(minutes=AI_MINUTES)


async def _bring(server: livekit.LiveKitAPI, call: FamilyCall) -> bool:
    """It takes its place first and counts then, so that two calls at once can't both slip by. It is
    always a family's call, so calls that only try the app never stand in its way."""
    from .app import allow

    async def is_full() -> bool:
        rooms = (await server.room.list_rooms(livekit.ListRoomsRequest())).rooms
        others = [room for room in rooms if room.name != family_room(call.id)]
        return places.taken(others)[0] >= limits.ai_places()

    if await is_full():
        return False
    until = time.time() + AI_MINUTES * 60
    await _say(server, call, FamilyStatus(ai=True, until=until))
    try:
        if await is_full():
            raise HTTPException(429, limits.TooMany.BUSY)
        await allow(limits.Kind.FAMILY, call.host, goes_on=_goes_on(call))
        await server.agent_dispatch.create_dispatch(
            livekit.CreateAgentDispatchRequest(
                agent_name=agent_name(), room=family_room(call.id), metadata=""
            )
        )
    except HTTPException:
        return False
    except Exception:
        await _say(server, call, FamilyStatus(note=FamilyNote.FAILED))
        raise
    return True


# --- the routes


@router.post("", status_code=201)
async def start(user: MyUser, new: NewCall) -> Started:
    """Costs nothing yet. The AI counts when it comes, but whoever has used it up is told now."""
    if not is_open():
        raise HTTPException(404, "There are no family calls")
    if not user.is_kept:
        raise HTTPException(403, "sign_in_first")
    circle = await circles.my_circle(new.circle_id, user) if new.circle_id is not None else None
    if circle:
        if there := await calls.of_circle(user.id, circle.id):
            return _started(there)
        if circles.is_too_large(circle, await circles.may_be_in_one(user)):
            raise HTTPException(409, "too_many")
    if user.is_visitor and (reason := await budget.used_up(limits.Kind.FAMILY, user)):
        raise HTTPException(429, reason)
    if await calls.open_ones(user.id) >= family.LINKS_AT_ONCE:
        raise HTTPException(429, limits.TooMany.YOURS)
    name = new.name or clean_name(user.name)
    call = await calls.add(user, name, _secret(), circle.id if circle else None)
    if call is None and (call := await calls.of_circle(user.id, circle.id)) is None:
        raise HTTPException(503, "Please try again")  # it ended at this very moment
    return _started(call)


def _started(call: FamilyCall) -> Started:
    """With the host's key, so only for the signed-in user whose call it is."""
    key = family.host_key(_secret(), call.id)
    return Started(id=call.id, code=_code(call), host_key=key, ends_at=call.ends_at)


@router.get("/circles/{circle_id}")
async def open_call(user: MyUser, circle: circles.MyCircle) -> Started | None:
    """So that the circle's page shows it on every device where its owner is signed in."""
    call = await calls.of_circle(user.id, circle.id)
    return _started(call) if call else None


OVER = Seen(host=None, people=0, room_for=0, languages=[], state="over", ai=False)


@router.post("/look")
async def look(given: Look) -> Seen:
    try:
        call, _ = await _find(given)
    except HTTPException as error:
        if error.status_code != 404:
            raise
        return OVER
    if call.host.is_deactivated and not given.seat:
        return OVER
    async with livekit.LiveKitAPI() as server:
        people = await _people(server, call)
    room_for = _room_for(people)
    return Seen(
        host=call.host_name,
        people=len(people),
        room_for=room_for,
        languages=sorted({one.language for one in people if one.language}),
        state="open" if room_for else "full",
        ai=True,
    )


@router.post("/join")
async def join(given: Join) -> Joined:
    if given.host_key and given.id:
        call = await _of_host(given.id, given.host_key)
    else:
        call, identity = await _find(given)
    if call.host.is_deactivated and not given.seat:  # whoever talks already can come back
        raise _over()
    if given.host_key:
        _check_host(call.id, given.host_key)
        identity = family.HOST
    identity = identity or f"p{secrets.token_hex(6)}"
    async with livekit.LiveKitAPI() as server:
        room = await _room(server, call) or await _open(server, call)
        everyone, ai_is_there = await _who_is_there(server, call)
        others = [one for one in everyone if one.identity != identity]
        if identity != family.HOST and not _room_for(others):
            raise HTTPException(409, "full")
        status = FamilyStatus.load(room.metadata)
        if not others and status.note and not status.has_ai:
            # A new talk on the same link, whatever became of the AI in the one before.
            status = FamilyStatus()
            await _say(server, call, status)
        languages = {one.language for one in others if one.language} | {given.language}
        ai = family.needs_ai(languages) and await _with_ai(server, call, status, ai_is_there)
    return Joined(
        id=call.id,
        url=os.environ["LIVEKIT_URL"],
        token=_token(call, identity, given),
        identity=identity,
        seat=family.seat(_secret(), call.id, identity),
        ai=ai,
        ends_at=call.ends_at,
    )


@router.post("/ai")
async def bring_the_ai(given: Seat) -> HasAi:
    """A page asks when it sees two languages and no AI, because people came in at the same moment. Only
    what LiveKit says about who is there counts."""
    call, identity = await _find(Look(seat=given.seat))
    async with livekit.LiveKitAPI() as server:
        room = await _room(server, call)
        people, ai_is_there = await _who_is_there(server, call)
        languages = {one.language for one in people if one.language}
        if room is None or not family.needs_ai(languages):
            return HasAi(ai=False)
        status = FamilyStatus.load(room.metadata)
        if status.note == FamilyNote.STOPPED and given.again and identity == family.HOST:
            # Everyone hears its hello once more, and may send it away again.
            status = FamilyStatus(note=FamilyNote.EMPTY)
        return HasAi(ai=await _with_ai(server, call, status, ai_is_there))


@router.post("/language")
async def speak_another(given: Speaks) -> HasAi:
    """The only thing about themselves that someone can change during the call. A page can't do it by
    itself: with that right it could also take the host's name, which stands in captions and beside
    112."""
    call, identity = await _find(Look(seat=given.seat))
    async with livekit.LiveKitAPI() as server:
        try:
            await server.room.update_participant(
                livekit.UpdateParticipantRequest(
                    room=family_room(call.id),
                    identity=identity,
                    attributes={"language": given.language},
                )
            )
        except livekit.ServerError as error:
            if error.code != livekit.ServerErrorCode.NOT_FOUND:
                raise
            raise HTTPException(409, "not_in") from None
    return await bring_the_ai(Seat(seat=given.seat))


def _token(call: FamilyCall, identity: str, given: Join) -> str:
    attributes = {"name": given.name, "language": given.language}
    if identity == family.HOST:
        attributes["host"] = "1"
    return (
        livekit.AccessToken(os.environ["LIVEKIT_API_KEY"], _secret())
        .with_identity(identity)
        .with_name(given.name)
        .with_attributes(attributes)
        .with_ttl(TOKEN_LASTS)
        .with_grants(
            livekit.VideoGrants(
                room_join=True,
                room=family_room(call.id),
                can_publish_sources=["microphone"],
                can_publish_data=True,  # "please say that again", and sending the AI away
                can_update_own_metadata=False,  # who they are was said at the door
            )
        )
        .with_room_config(_config())
        .to_jwt()
    )


@router.get("/{call_id}")
async def read(call: AsHost) -> HostView:
    async with livekit.LiveKitAPI() as server:
        people = await _people(server, call)
    state = "open" if _room_for(people) else "full"
    return HostView(ends_at=call.ends_at, state=state, code=_code(call), people=people)


@router.delete("/{call_id}", status_code=204)
async def end(call: AsHost) -> None:
    """For everyone. The link first: nobody may come in again while the room closes."""
    await calls.forget(call.id)
    async with livekit.LiveKitAPI() as server:
        try:
            await server.room.delete_room(livekit.DeleteRoomRequest(room=family_room(call.id)))
        except livekit.ServerError as error:
            if error.code != livekit.ServerErrorCode.NOT_FOUND:
                raise


@router.delete("/{call_id}/people/{identity}")
async def take_out(call: AsHost, identity: str) -> NewLink:
    """They stay out: their seat is gone, and the link they know leads nowhere any more. So the host
    gets a new one for whoever is still missing."""
    if identity == family.HOST:
        raise HTTPException(422, "The host ends the call instead")
    changed: FamilyCall | None = call
    for _ in range(TAKE_OUT_TRIES):
        if done := await calls.take_out(changed, identity, _secret()):
            break
        if (changed := await calls.find(call.id)) is None:
            raise _over()
    else:
        raise store.StoreError("PATCH family_calls: too many at once")
    async with livekit.LiveKitAPI() as server:
        await _remove(server, done, identity)
    return NewLink(code=_code(done))
