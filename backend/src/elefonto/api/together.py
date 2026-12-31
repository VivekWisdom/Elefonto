"""Press Call, their ordinary phone rings, and the two talk (voice-agents/together.md).

The user waits in a room of LiveKit without any AI. Sarvam's agent rings the person, says that it is an AI
and asks whether they can talk now. It asks us before it puts them through, and is told yes once, only
while the user is still there. Then their phone call comes into that room by an address that is good for
this one call.

Off without TOGETHER=1 and all that ringing by Sarvam needs.
"""

import asyncio
import hashlib
import hmac
import logging
import math
import os
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

import aiohttp
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response
from livekit import api
from pydantic import BaseModel, Field, ValidationError

from .. import budget, faults, notify, phone_line, phone_money, phones, store, switches, usage
from ..core import availability, incoming, limits
from ..core import together as rules
from ..core.incoming import Via
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.prices import Service, Unit
from ..core.ring_out import NoRing, knows_of, why_not_ring
from ..core.rules import Person, Refusal
from ..core.today import talked_at
from ..core.together import NoTogether, Outcome, State
from ..core.ways import Way
from ..rooms import HOST, waiting_room
from ..sarvam import ring_out
from ..stores import line as lines
from ..stores import live, numbers, own_number
from ..stores import ring_out as rung
from ..stores import together as calls
from ..stores.together import Together
from ..switches import Feature
from . import bring_in
from . import ring_out as ringing
from .help import MyUser

logger = logging.getLogger("elefonto.together")
router = APIRouter()

NOT_HERE = "No phones are rung here"
WEBHOOK = f"{notify.SITE}/api/line/together/rang"
A_DAY = timedelta(days=1)
KEPT = timedelta(days=2)
SEEN_EVERY = timedelta(
    seconds=15
)  # the page asks each second, and that needn't be written each time
BACK_WITHIN = 12  # seconds, for a page that lost the network
ANSWERS_WITHIN = 1.5  # seconds. The agent waits two, and somebody waits for the agent


class Wanted(BaseModel, extra="forbid"):
    confirmed: bool = False  # the user knows it is outside the times that suit them
    to_phone: bool = False  # the user's own phone, in place of this page


class NewCall(BaseModel):
    id: UUID
    person: str
    url: str | None = None  # None: the user's own phone rings
    token: str | None = None


class View(BaseModel):
    state: State
    outcome: Outcome | None
    help: UUID | None = None  # they may need help: the alert, which has everything to do now


class DidTalk(BaseModel, extra="forbid"):
    talked: bool


class OwnNumber(BaseModel, extra="forbid"):
    phone: Annotated[str, Field(max_length=40)]


class Ending(BaseModel):
    ending: str | None


# --- whether, and whom


def may_use(user: store.User) -> tuple[ring_out.Settings, phone_line.Settings] | None:
    """Both settings, or None while this is off. For whom: as for every ring by Sarvam."""
    if not phones.puts_through() or not switches.allows(Feature.TOGETHER):
        return None
    return ringing.may_use(user)


def using(user: MyUser) -> tuple[ring_out.Settings, phone_line.Settings]:
    if not (found := may_use(user)):
        raise HTTPException(404, NOT_HERE)
    return found


Using = Annotated[tuple[ring_out.Settings, phone_line.Settings], Depends(using)]


async def _by_the_rules(
    person: Person, now: datetime, but: UUID | None = None
) -> Refusal | NoRing | NoTogether | None:
    """Consent, a stop, and the yes to calls of this kind. `but`: the call that is being made."""
    told = await rung.told(person.id)
    if told is None:
        return NoRing.NOT_TOLD
    unclear_at = await ringing.unclear_since(person, await rung.latest(person.id), now)
    reason = why_not_ring(
        person, now, told_at=told.at, unclear_at=unclear_at, languages=frozenset(rules.ASKS)
    )
    if reason in (None, Refusal.OUTSIDE_HOURS) and not knows_of(person, told.connect_at):
        return NoRing.NOT_TOLD
    if reason or but:
        return reason
    times, before = await calls.lately(person.id, now - A_DAY)
    other_ways = await store.rung_since(person.id, now - A_DAY)
    return rules.why_not_again(person, times + other_ways, before, now)


async def why_not(user: store.User, person: Person) -> str | None:
    """Why their phone can't ring in this way now. None: it can. For `api/phones.py`, and for a press."""
    if not may_use(user):
        return NOT_HERE
    if person.linked_user_id is not None:
        return NoTogether.HAS_ACCOUNT
    if reason := await _by_the_rules(person, datetime.now(UTC)):
        return reason
    phone = await numbers.of(user.id, person.id)
    if phone is None:
        return NoRing.NO_NUMBER
    if not phone.startswith(ringing.COUNTRY):
        return NoTogether.OTHER_COUNTRY
    return await phone_money.why_not(user, person, Way.AGENT)


# --- the user's side


@router.post("/api/people/{person_id}/together")
async def begin(user: MyUser, person_id: int, wanted: Wanted, _on: Using) -> NewCall:
    """The user goes into the room, or says that their own phone should ring. Nothing rings yet."""
    from .app import OUTSIDE_THEIR_TIMES, my_person

    person, now = await my_person(person_id, user), datetime.now(UTC)
    if reason := await why_not(user, person):
        raise HTTPException(409, reason)
    if availability.suits_now(person, now) is False and not wanted.confirmed:
        raise HTTPException(409, OUTSIDE_THEIR_TIMES)
    if full := await budget.used_up(limits.Kind.TOGETHER, user):
        raise HTTPException(429, full)
    if wanted.to_phone and not await own_number.of(user.id):
        raise HTTPException(409, "no_own_number")
    call_id, code = await calls.new(person.id, to_phone=wanted.to_phone)
    if wanted.to_phone:
        return NewCall(id=call_id, person=person.name)
    return NewCall(
        id=call_id, person=person.name, url=os.environ["LIVEKIT_URL"], token=_token(code)
    )


def _token(code: str) -> str:
    """Into the one room, as the user. Nobody else gets a token for it: the other one comes by phone."""
    room = api.RoomConfiguration(max_participants=2, empty_timeout=120, departure_timeout=20)
    may = api.VideoGrants(
        room_join=True,
        room=waiting_room(code),
        can_publish_sources=["microphone"],
        can_publish_data=False,
    )
    made = api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
    made = made.with_identity(HOST).with_ttl(rules.LONGEST).with_grants(may)
    return made.with_room_config(room).to_jwt()


async def _my_call(call_id: UUID, user: MyUser) -> Together:
    call = await calls.find(call_id)
    if call is None or call.user.id != user.id:
        raise HTTPException(404, "There is no such call")
    return call


MyCall = Annotated[Together, Depends(_my_call)]


async def _here(code: str) -> tuple[bool, bool]:
    """Whether the user is in the room, and whether a phone is."""
    try:
        async with api.LiveKitAPI() as livekit:
            wanted = api.ListParticipantsRequest(room=waiting_room(code))
            found = (await livekit.room.list_participants(wanted)).participants
    except api.ServerError:  # there is no such room, or not any more
        return False, False
    by_phone = [one for one in found if one.kind == api.ParticipantInfo.Kind.SIP]
    return any(one.identity == HOST for one in found), bool(by_phone)


@router.post("/api/together/{call_id}/ring", status_code=204)
async def ring(user: MyUser, call: MyCall, on: Using) -> None:
    """One press, one ring. Never a second one by itself, whatever goes wrong."""
    using, line = on
    if call.at.rang_at or call.at.ended_at:
        raise HTTPException(409, "rung_already")
    if not call.to_phone and not (await _here(call.code))[0]:
        raise HTTPException(409, "not_in_room")
    if not await calls.rings(call.id):  # pressed twice at once
        raise HTTPException(409, "rung_already")
    try:
        if full := await budget.use(limits.Kind.TOGETHER, user):
            raise HTTPException(429, full)
        await _allowed(user, call)
        phone, goes_to = await _numbers(user, call)
    except Exception:
        await calls.forget(call.id)  # nothing rang, so it doesn't count
        await phone_money.release(call.id)
        raise
    language = Language(call.person.language)
    try:
        attempt = await ring_out.place(
            using,
            phone,
            language,
            rules.opening(user.name, language),
            rules.named(user.name, language),
            ringing.ticket_for(call.id, line),
            WEBHOOK,
            version=int(os.environ["TOGETHER_AGENT_VERSION"]),
            goes_to=goes_to,
        )
    except ring_out.NotPlaced as error:
        logger.warning("a phone wasn't rung (%s)", error)
        await _over(call, Outcome.FAILED)
        await calls.checked(call.id)  # nobody picked up, so nobody said stop
        raise HTTPException(502, "It couldn't be rung") from None
    if attempt:
        await calls.placed(call.id, attempt)


async def _allowed(user: store.User, call: Together) -> None:
    """Asked again after the press: since the page was opened they may have asked us to stop."""
    if reason := await phone_money.hold(user, call.person, call.id, Way.AGENT):
        raise HTTPException(409, reason)
    # Last of all, so that a "stop calling me" of this very moment still counts.
    person = await store.find_person(user.id, call.person.id)
    if person is None:
        raise HTTPException(404, NOT_HERE)
    if reason := await _by_the_rules(person, datetime.now(UTC), but=call.id):
        raise HTTPException(409, reason)


async def _numbers(user: store.User, call: Together) -> tuple[str, str]:
    """Whom to ring, and where the agent puts them through to."""
    phone = await numbers.of(user.id, call.person.id)
    if phone is None:
        raise HTTPException(409, NoRing.NO_NUMBER)
    if not phone.startswith(ringing.COUNTRY):
        raise HTTPException(409, NoTogether.OTHER_COUNTRY)
    if not call.to_phone:
        return phone, rules.address(call.code, os.environ["TOGETHER_SIP"].strip())
    if not (mine := await own_number.of(user.id)):
        raise HTTPException(409, "no_own_number")
    return phone, mine


@router.get("/api/together/{call_id}")
async def how_it_goes(call: MyCall) -> View:
    seen = await _how_it_goes(call)
    seen.help = await _needs_help(call)
    return seen


async def _needs_help(call: Together) -> UUID | None:
    """Only while the AI has them, or had them last. In doubt the notification still tells the user."""
    if not call.at.answered_at or call.at.told_agent_at:
        return None
    try:
        since = call.at.rang_at
        return await live.needs_help(call.user.id, call.person.id, since, Via.RING_OUT)
    except store.StoreError:
        return None


async def _how_it_goes(call: Together) -> View:
    now = datetime.now(UTC)
    if late := rules.overdue(call.at, now):
        await _over(call, late)
        return View(state=State.ENDED, outcome=late)
    state = rules.state_of(call.at)
    if state is State.TALKING and await _is_used_up(call, now):
        await _over(call, Outcome.TALKED)
        await _close(call.code)
        return View(state=State.ENDED, outcome=Outcome.TALKED)
    if state is State.TALKING and now - (call.at.seen_at or call.at.talked_at) > SEEN_EVERY:
        await calls.seen(call.id)
    return View(state=state, outcome=call.outcome)


async def _is_used_up(call: Together, now: datetime) -> bool:
    """Whether the two have talked for as long as the user's minutes reach. In doubt they go on."""
    agent, _ = rules.seconds(call.at, None)
    try:
        most = await phone_money.may_talk(call.user, call.id, agent_seconds=agent)
    except store.StoreError:
        return False
    return most is not None and (now - call.at.talked_at).total_seconds() > most


@router.post("/api/together/{call_id}/talked", status_code=204)
async def they_talk(call: MyCall) -> None:
    """The page says so, and LiveKit has to say the same: the user and a phone in that room."""
    if call.at.talked_at or call.at.ended_at:
        return
    if not call.at.told_agent_at or await _here(call.code) != (True, True):
        raise HTTPException(409, "not_yet")
    if await calls.talk(call.id):
        await store.they_talked(call.person.id)


@router.post("/api/together/{call_id}/did-you-talk", status_code=204)
async def the_user_says(call_id: UUID, user: MyUser, said: DidTalk) -> None:
    """After a call on the user's own phone, about which nobody else can know it. The first answer
    counts. A second one, or one from another page, changes nothing. A call at a set time that brought
    the user in is asked about in the same way."""
    if await bring_in.the_user_says(call_id, user, said.talked):
        return
    call = await _my_call(call_id, user)
    if not rules.is_handed_over(call.at):
        raise HTTPException(409, "not_asked")
    if not call.at.ended_at:
        await _over(call, Outcome.UNKNOWN)
    if await calls.they_say(call.id, said.talked) and said.talked:
        await store.they_talked(call.person.id, call.at.told_agent_at)


async def not_known(user: store.User, people: dict[int, Person]) -> list[tuple[UUID, str]]:
    """For Today: the calls after which only the user can say whether the two talked, and with whom."""
    if not phones.puts_through():
        return []
    now = datetime.now(UTC)
    return [
        (call_id, people[person_id].name)
        for call_id, person_id, at in await calls.not_known(user.id)
        if person_id in people and rules.asks_the_user(at, talked_at(people[person_id]), now)
    ]


@router.delete("/api/together/{call_id}", status_code=204)
async def hang_up(call: MyCall) -> None:
    """A phone that rings can't be stopped. If they pick up, the AI takes a message."""
    if call.at.ended_at:
        return
    if not call.at.rang_at:
        await calls.forget(call.id)
    elif call.at.talked_at:
        await _over(call, Outcome.TALKED)
    elif call.at.told_agent_at:
        await _over(call, Outcome.UNKNOWN if call.to_phone else Outcome.NO_TALK)
    # Else it goes on without the user: the agent finds nobody in the room, and takes a message.
    if not call.to_phone:
        await _close(call.code)


async def _close(code: str) -> None:
    """If this fails, LiveKit closes the empty room by itself."""
    try:
        async with api.LiveKitAPI() as livekit:
            await livekit.room.delete_room(api.DeleteRoomRequest(room=waiting_room(code)))
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        logger.warning("a room wasn't closed (%s)", type(error).__name__)


async def _count(call: Together, agent: float, talk: float) -> bool:
    if agent or talk:
        return await phone_money.settle(call.id, agent_seconds=agent, talk_seconds=talk)
    await phone_money.release(call.id)
    return True


async def _over(call: Together, outcome: Outcome, told: float | None = None) -> None:
    """Once for each call. `told`: Sarvam's length of it, in seconds."""
    if not await calls.end(call.id, outcome):
        return
    now = await calls.find(call.id)
    agent, talk = rules.seconds(now.at if now else call.at, told)
    await _count(call, agent, talk)
    if talk:
        usage.count_for(call.user)
        usage.doing(For.TOGETHER)
        usage.note(Service.PUT_THROUGH, {Unit.PULSES: math.ceil(talk / 30)})


# --- the user's own number


def rings_own(user: MyUser) -> None:
    """A press for a call, or a call at a set time, can make the user's own phone ring."""
    if not may_use(user) and not (ringing.may_use(user) and bring_in.ways()):
        raise HTTPException(404, NOT_HERE)


RingsOwn = Annotated[None, Depends(rings_own)]


@router.get("/api/me/own-number")
async def read_own_number(user: MyUser, _on: RingsOwn) -> Ending:
    return Ending(ending=await own_number.ending(user.id))


@router.put("/api/me/own-number", status_code=204)
async def save_own_number(user: MyUser, sent: OwnNumber, _on: RingsOwn) -> None:
    try:
        phone = incoming.clean_phone(sent.phone)
    except ValueError:
        raise HTTPException(422, "Not a phone number") from None
    if not phone.startswith(ringing.COUNTRY):
        raise HTTPException(409, NoTogether.OTHER_COUNTRY)
    await own_number.save(user.id, phone)


@router.delete("/api/me/own-number", status_code=204)
async def remove_own_number(user: MyUser) -> None:
    """Also while this is off: what was saved can always be taken away."""
    if await own_number.of(user.id):
        await own_number.remove(user.id)


# --- the agent's side, in the middle of the call


class Asks(BaseModel):
    """Two values that the agent was given or that are fixed at Sarvam. Nothing that was said."""

    ring: str
    what: Literal["answered", "connect"]


class Connect(BaseModel):
    connect: Literal["yes", "no"]


@router.post("/api/line/together")
async def the_agent_asks(request: Request, authorization: Annotated[str, Header()] = "") -> Connect:
    """`answered`: somebody has picked up. `connect`: they said yes, may they be put through? In doubt,
    no, and the agent takes a message."""
    from .app import body_of, the_lines

    lines = the_lines()
    line = phone_line.whose(
        lines,
        lambda one: hmac.compare_digest(
            authorization.encode(), f"Bearer {one.hook_secret}".encode()
        ),
    )
    if line is None:
        raise HTTPException(403, "Not allowed")
    yes = False
    try:
        async with asyncio.timeout(ANSWERS_WITHIN):
            asked = Asks.model_validate_json(await body_of(request))
            ring_id = ringing.ring_of(asked.ring, lines[0])
            call = ring_id and await calls.find(ring_id)
            if call and asked.what == "answered":
                await calls.answered(call.id)
            elif call:
                yes = await _may_come(call)
    except Exception as error:  # noqa: BLE001  the person then goes on talking to the AI
        logger.warning("nobody was put through (%s)", type(error).__name__)
    return Connect(connect="yes" if yes else "no")


async def _may_come(call: Together) -> bool:
    """Once for each call, only while the user waits, and never after a stop or an emergency."""
    if rules.state_of(call.at) not in (State.RINGING, State.ASKING):
        return False
    if call.user.is_deactivated or call.person.stopped_at:
        return False
    if not switches.allows(Feature.TOGETHER):
        return False
    since = call.at.rang_at
    if await live.needs_help(call.user.id, call.person.id, since, Via.RING_OUT):
        return False
    if not call.to_phone and not (await _here(call.code))[0]:
        return False
    return await calls.tell_agent(call.id)


# --- Sarvam's side, after the call


@router.post("/api/line/together/rang", status_code=204, response_model=None)
async def it_rang(request: Request, tasks: BackgroundTasks) -> Response | None:
    """How it went. Read once, and never logged or kept."""
    from .app import body_of, the_line

    line, body = the_line(), await body_of(request)
    try:
        sent = ringing.Rang.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Not a finished call") from None  # its text would repeat the call
    metadata = (sent.webhook_config and sent.webhook_config.metadata) or {}
    ring_id = ringing.ring_of(metadata.get("ring"), line)
    call = ring_id and await calls.find(ring_id)
    if not call or call.attempt_id not in (None, sent.attempt_id):
        raise HTTPException(403, "Not allowed")
    if sent.status != "connected":
        await _over(call, Outcome(sent.status))
        await calls.checked(call.id)
        return None
    turns, whole = ringing.said_in(sent)
    theirs = any(by_them for by_them, _ in turns)
    if call.at.told_agent_at:
        # What they said to the AI was "yes". There is nothing to pass on, but a stop still counts.
        if theirs:
            tasks.add_task(ringing.look_again, call, _finished(call, sent, turns), calls.checked)
    else:
        await ringing.they_spoke(
            call,
            sent.interaction_id or sent.attempt_id,
            turns,
            tasks,
            whole=whole,
            mark=calls.checked,
        )
    if whole and not theirs:
        await calls.checked(call.id)
    if not whole:
        logger.error("a phone we rang was answered, but not all that was said came")
        tasks.add_task(faults.note, faults.Fault.RECAP)
    length = ringing.length_of(sent)
    await _note_costs(call, length)
    if not call.at.told_agent_at:
        found = Outcome.MESSAGE if theirs else Outcome.NO_TALK
        await _over(call, found, length)
    now = await calls.find(call.id)
    over = now and (now.at.ended_at or rules.is_handed_over(now.at))
    if over and not await _count(call, *rules.seconds(now.at, length)):
        # Everything else is done. Sarvam sends the news again, and then the minutes are counted.
        return Response(status_code=503)
    return None


async def _note_costs(call: Together, length: float | None) -> None:
    """Once, though Sarvam may say it twice, and often only after the page has ended the call. Of a talk
    on the user's own phone Sarvam alone knows the length. One in the room was noted at its end."""
    usage.count_for(call.user)
    usage.doing(For.TOGETHER)
    try:
        first = await lines.first_time(hashlib.sha256(call.id.bytes).hexdigest())
    except store.StoreError as error:
        logger.warning("the length of a call wasn't counted (%s)", type(error).__name__)
        return usage.missed()
    if first:
        agent, talk = rules.seconds(call.at, length)
        usage.on_the_phone(agent)
        if talk and call.to_phone:
            usage.note(Service.PUT_THROUGH, {Unit.PULSES: math.ceil(talk / 30)})


def _finished(call: Together, sent: ringing.Rang, turns: list) -> incoming.Finished:
    return incoming.Finished(
        id=incoming.id_for(sent.interaction_id or sent.attempt_id, Via.RING_OUT),
        phone=call.person.phone_ending or "",
        at=call.created_at,
        turns=turns,
        by_us=True,
    )


# --- LiveKit's side: who came and who left


def livekit_said(code: str, event: api.WebhookEvent, tasks: BackgroundTasks) -> None:
    """The page tells us the same, but it can crash, and then somebody would be left on a silent line."""
    by_phone = event.participant.kind == api.ParticipantInfo.Kind.SIP
    if event.event == "participant_left":
        tasks.add_task(_somebody_left, code, by_phone)
    elif event.event == "participant_joined" and by_phone:
        tasks.add_task(_they_came, code)


async def _by_code(code: str) -> Together | None:
    """None also before the migration of these calls: the other kind has none of them."""
    try:
        return await calls.by_code(code)
    except store.Missing:
        return None


async def _they_came(code: str) -> None:
    call = await _by_code(code)
    if call is None:
        await bring_in.they_came(code)
    elif not call.at.ended_at and await calls.talk(call.id):
        await store.they_talked(call.person.id)


async def _somebody_left(code: str, by_phone: bool) -> None:
    """When they hung up, it is over. The user may only have lost the network, and gets a moment."""
    call = await _by_code(code)
    if call is None:
        await bring_in.somebody_left(code, by_phone)
        return
    if call.at.ended_at:
        return
    if not by_phone:
        await asyncio.sleep(BACK_WITHIN)
        user_here, _ = await _here(code)
        if user_here:
            return
    if call.at.told_agent_at:
        now = await calls.by_code(code)
        await _over(call, Outcome.TALKED if now and now.at.talked_at else Outcome.NO_TALK)
        await _close(code)


# --- every day


async def tidy_up() -> None:
    """Ends those that nobody told us the end of, and forgets the old ones."""
    now = datetime.now(UTC)
    try:
        for call_id in await calls.open_ones(now - rules.RINGS_WITHIN):
            call = await calls.find(call_id)
            if call and (late := rules.overdue(call.at, now)):
                await _over(call, late)
        await calls.forget_old(now - KEPT)
    except store.Missing:
        return  # its migration isn't there yet
