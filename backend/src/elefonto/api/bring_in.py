"""A call at a set time that brings the user in (voice-agents/bring-in.md). Off without BRING_ME_IN=1, the
version of the agent for one of the two ways, and everything that calls at set times need.

`api/timed_calls.py` rings, as for every such call. Here is what comes after: before each reply the agent
at Sarvam asks `/api/line/what-next`, with what they just said, as the agent heard it. Prism reads it,
`core/bring_in.py` decides, and the agent gets one word. What they said is neither logged nor saved here.
"""

import asyncio
import hmac
import logging
import math
import os
from contextlib import suppress
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from .. import faults, notify, phone_line, phone_money, store, switches, usage
from ..core import bring_in as rules
from ..core import incoming
from ..core import together as talks
from ..core.bring_in import Comes, Heard, Say, State
from ..core.incoming import Via
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.prices import Service, Unit
from ..core.rules import Person
from ..core.today import talked_at
from ..sarvam import bring_in, voice
from ..stores import bring_in as kept
from ..stores import live, numbers, own_number
from ..stores import ring_out as rung
from ..stores.bring_in import Brought
from ..switches import Feature
from .help import MyUser

logger = logging.getLogger("elefonto.bring_in")
router = APIRouter()

ANSWERS_WITHIN = 1.5  # seconds for all of it. Somebody waits in silence meanwhile
READS_WITHIN = 1.0  # of them, for Prism
LARGEST = 20_000  # bytes. One answer is far less


# --- whether, and how


def ways() -> dict[Comes, int]:
    """With the version of the agent for each."""
    return rules.ways() if switches.allows(Feature.BRING_IN) else {}


async def goes_to(user: store.User, comes: Comes, theirs: str | None, code: str) -> str | None:
    """Where the agent puts them through to. None: the user's own number is missing, or it is the very
    one that is rung."""
    if comes is Comes.PAGE:
        return talks.address(code, os.environ["TOGETHER_SIP"].strip())
    mine = await own_number.of(user.id)
    return mine if mine and mine != theirs else None


# --- the agent's side, before each of its replies


class Asks(BaseModel):
    """Nothing in it can give an order. What they said only answers the questions that we ask of Prism.
    A model fills in the last two, so they may be missing or of any kind."""

    ring: str
    interaction: str = ""
    said: Any = None  # by them, just now
    asked: Any = None  # by the agent, right before


class Next(BaseModel):
    """`goes_to` is filled in only with `connect`. The agent's transfer takes it from here, so without our
    word it has nobody to ring, whatever its model does by itself."""

    say: Say
    goes_to: str = ""


@router.post("/api/line/what-next")
async def what_next(
    request: Request, tasks: BackgroundTasks, authorization: Annotated[str, Header()] = ""
) -> Next:
    """In doubt `chat`: they go on talking to the AI, and nobody is connected."""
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
    answer = Answer(tasks)
    try:
        async with asyncio.timeout(ANSWERS_WITHIN):
            asked = Asks.model_validate_json(await body_of(request, LARGEST))
            ring_id = _ringing().ring_of(asked.ring, lines[0])
            call = ring_id and await kept.find(ring_id)
            if call:
                await answer.find(call, asked)
    except Exception as error:  # noqa: BLE001  its text could repeat what was said
        logger.warning("an answer to the agent wasn't sure (%s)", type(error).__name__)
    return Next(say=answer.say, goes_to=answer.goes_to if answer.say is Say.CONNECT else "")


def _ringing():
    from . import ring_out

    return ring_out


class Answer:
    """`say` is right at every moment, because the time can run out in the middle. A stop and an emergency
    are said also when saving them fails: that goes on after the answer."""

    def __init__(self, tasks: BackgroundTasks) -> None:
        self.say, self.goes_to, self.tasks = Say.CHAT, "", tasks

    async def find(self, call: Brought, asked: Asks) -> None:
        now, at = datetime.now(UTC), call.at
        usage.count_for(call.user)
        usage.doing(For.RING_OUT)
        said = _text(asked.said)
        if at.answered_at is None:
            await kept.answered(call.id, now)
        if at.free_at and not at.noticed_at:  # the first try was lost
            self.tasks.add_task(tell_free, call.id)
        helps, heard, _ = await asyncio.gather(
            _was_told_112(call), _listen(call, said, _text(asked.asked)), switches.fresh()
        )
        if not said:
            logger.error("the agent didn't send what they said")
            if not at.answers:
                self.tasks.add_task(faults.note, faults.Fault.CALL)
        say = rules.next_word(at, heard, now, helps=helps)
        if call.person.stopped_at and say is not Say.HELP:
            say = Say.STOP
        if heard.stop:
            self.tasks.add_task(_they_said_stop, call)
        elif heard.may_stop:
            self.tasks.add_task(_they_may_have_said_stop, call, now)
        if say is Say.CONNECT:  # the only one that has to be true in the database first
            await self._connect(call, now)
        else:
            self.say = say
        if say is Say.HELP:
            self.tasks.add_task(_help, call, asked.interaction)
        elif say in (Say.STOP, Say.GOODBYE, Say.END):
            self.tasks.add_task(is_over, call.id)
        if say in (Say.HELP, Say.STOP):
            await kept.block(call.id, say)
        elif say is Say.TOLD:
            self.tasks.add_task(tell_free, call.id)
            await kept.free(call)
        elif self.say is not Say.CONNECT:
            await kept.came(call, read=heard.read, other=heard.other)

    async def _connect(self, call: Brought, now: datetime) -> None:
        if call.comes not in ways() or not switches.allows(Feature.TIMED_CALLS):
            return
        if call.comes is Comes.PAGE and not (await _here(call.code))[0]:
            return
        theirs = await numbers.of(call.user.id, call.person.id)
        to = await goes_to(call.user, call.comes, theirs, call.code)
        if to and await kept.connect(call, now):
            self.say, self.goes_to = Say.CONNECT, to


def _text(sent: object) -> str:
    return sent.strip() if isinstance(sent, str) else ""


async def _listen(call: Brought, said: str, asked: str) -> Heard:
    if not said:
        return Heard(read=False)
    language, first = Language(call.person.language), rules.is_first(call.at)
    return await bring_in.listen(
        voice.client(),
        said,
        rules.opening(call.user.name, language) if first else asked,
        call.user.name,
        language,
        READS_WITHIN,
        first=first,
        other=call.at.other_at is not None,
    )


async def _was_told_112(call: Brought) -> bool:
    return bool(await _needs_help(call))


async def _needs_help(call: Brought) -> UUID | None:
    return await live.needs_help(call.user.id, call.person.id, call.at.rang_at, Via.RING_OUT)


# --- after the answer. None of these raises: what is left undone the check after the call still finds


async def _they_said_stop(call: Brought) -> None:
    """At once, as on every other call that we make."""
    try:
        await store.twice(lambda: store.stop_calls(call.person.id))
    except store.StoreError as error:
        logger.error("a stop couldn't be saved during a call (%s)", type(error).__name__)


async def _they_may_have_said_stop(call: Brought, now: datetime) -> None:
    """Our calls pause until the user has asked them. Prism reads all of it again after the call."""
    try:
        await store.twice(lambda: store.may_have_stopped(call.person.id, now))
    except store.StoreError as error:
        logger.error("a possible stop couldn't be saved (%s)", type(error).__name__)


async def _help(call: Brought, interaction: str) -> None:
    """The same alert as the agent's own (`api/help.py`), so whichever comes first counts."""
    if interaction:
        call_id = incoming.id_for(interaction, Via.RING_OUT)
        await phone_line.alert(call_id, call.user, call.person, call.person.phone_ending or "")
    with suppress(store.StoreError):
        await store.twice(lambda: kept.block(call.id, Say.HELP))
    await is_over(call.id)


async def tell_free(ring_id: UUID) -> None:
    """Once for each call, and only while they are on the line."""
    try:
        call = await kept.find(ring_id)
        if call is None or rules.state_of(call.at, call.ring, datetime.now(UTC)) is not State.FREE:
            return
        if await kept.claim_notice(call.id):
            await _show(call, notify.Kind.FREE_NOW)
    except Exception as error:  # noqa: BLE001  the talk with them goes on
        logger.warning("nobody was told that they are free (%s)", type(error).__name__)


def _tag(call: Brought) -> str:
    """The one of the line that said that the AI rings them soon."""
    return f"timed:{call.timed_call or call.id}"


async def _show(call: Brought, kind: notify.Kind, *, only_phones: bool = False) -> None:
    free = kind is notify.Kind.FREE_NOW
    await notify.about_free(
        call.user,
        call.person,
        kind,
        _tag(call),
        call_id=str(call.id) if free else "",
        waits=notify.FREE_FOR if free else None,
        browsers=not only_phones,
    )


async def is_over(ring_id: UUID) -> None:
    """The AI's part, or all of it, has ended. What the user sees of it changes with that, once."""
    try:
        call = await kept.find(ring_id)
        if call is None or not await kept.end(call.id) or not call.at.free_at:
            return
        if call.at.blocked_for == Say.HELP or await _was_told_112(call):
            # In browsers the alert itself takes the other line away.
            return await _show(call, notify.Kind.CALL_OVER, only_phones=True)
        free = rules.was_free(call.at)
        await _show(call, notify.Kind.WAS_FREE if free else notify.Kind.CALL_OVER)
    except Exception as error:  # noqa: BLE001
        logger.warning("the end of a call wasn't noted (%s)", type(error).__name__)


# --- the user's side. The page is the one of `api/live.py`


class BroughtView(BaseModel):
    state: State
    comes: Comes
    was_free: bool


class Room(BaseModel):
    """None: the user's own phone rings."""

    url: str | None = None
    token: str | None = None


async def _mine(ring_id: UUID, user: MyUser) -> Brought:
    call = await find_mine(ring_id, user)
    if call is None:
        raise HTTPException(404, "No such call")
    return call


async def find_mine(ring_id: UUID, user: store.User) -> Brought | None:
    try:
        call = await kept.find(ring_id)
    except store.Missing:
        return None
    return call if call and call.user.id == user.id else None


Mine = Annotated[Brought, Depends(_mine)]


async def look(call: Brought) -> tuple[BroughtView, UUID | None]:
    """How it goes, and the alert if they may need help."""
    now, help_id = datetime.now(UTC), await _needs_help(call)
    state = rules.state_of(call.at, call.ring, now)
    if state is State.TALKING:
        if await _is_used_up(call, now):
            await end_talk(call)
            state = State.OVER
        elif now - (call.at.seen_at or call.at.talked_at) > _together().SEEN_EVERY:
            await kept.seen(call.id)
    elif help_id and not call.at.told_agent_at:
        state = State.OVER
    free = state in (State.OVER, State.DID_YOU_TALK) and rules.was_free(call.at) and not help_id
    return BroughtView(state=state, comes=call.comes, was_free=free), help_id


def _together():
    from . import together

    return together


async def _is_used_up(call: Brought, now: datetime) -> bool:
    agent, _ = talks.seconds(rules.as_together(call.at), None)
    try:
        most = await phone_money.may_talk(call.user, call.id, agent_seconds=agent)
    except store.StoreError:
        return False  # in doubt they go on
    return most is not None and (now - call.at.talked_at).total_seconds() > most


async def on_now(user: store.User) -> list[tuple[Brought, UUID | None]]:
    """For Today: whoever is free right now, and who may need help."""
    if not rules.ways():
        return []
    now = datetime.now(UTC)
    calls = await kept.lately(user.id, now)
    helps = await asyncio.gather(*(_needs_help(call) for call in calls))
    waiting = (State.FREE, State.PRESSED)
    return [
        (call, help_id)
        for call, help_id in zip(calls, helps, strict=True)
        if help_id or rules.state_of(call.at, call.ring, now) in waiting
    ]


@router.post("/api/brought/{ring_id}/join")
async def join(call: Mine) -> Room:
    """The agent hears of it when it asks next. Pressed again, it counts from then on."""
    state = rules.state_of(call.at, call.ring, datetime.now(UTC))
    if call.comes is Comes.PAGE and state in (State.CONNECTING, State.TALKING):
        return _room(call)  # that page was loaded again
    if call.comes not in ways() or call.person.stopped_at or await _needs_help(call):
        raise HTTPException(409, "too_late")
    if state not in (State.FREE, State.PRESSED) or not await kept.press(call.id):
        raise HTTPException(409, "too_late")
    return Room() if call.comes is Comes.PHONE else _room(call)


def _room(call: Brought) -> Room:
    return Room(url=os.environ["LIVEKIT_URL"], token=_together()._token(call.code))


@router.delete("/api/brought/{ring_id}/join", status_code=204)
async def not_now(call: Mine) -> None:
    await kept.not_now(call.id)


@router.post("/api/brought/{ring_id}/talked", status_code=204)
async def they_talk(call: Mine) -> None:
    """The page says so, and LiveKit has to say the same."""
    if call.at.talked_at or call.at.ended_at:
        return
    if not call.at.told_agent_at or await _here(call.code) != (True, True):
        raise HTTPException(409, "not_yet")
    await _talk(call)


async def _talk(call: Brought) -> None:
    if await kept.talk(call.id):
        await store.they_talked(call.person.id)


@router.delete("/api/brought/{ring_id}", status_code=204)
async def hang_up(call: Mine) -> None:
    """On the page. Before they were connected, the AI just goes on talking with them."""
    if call.at.told_agent_at:
        await end_talk(call)
        await _together()._close(call.code)
    else:
        await kept.not_now(call.id)


async def _here(code: str) -> tuple[bool, bool]:
    return await _together()._here(code)


async def end_talk(call: Brought) -> None:
    """Of a talk in the room, once. Of one on the user's own phone only Sarvam knows the length."""
    if not await kept.end(call.id):
        return
    now = await kept.find(call.id)
    agent, talk = seconds(now or call, None)
    await phone_money.settle(call.id, agent_seconds=agent, talk_seconds=talk)
    if talk:
        usage.count_for(call.user)
        usage.doing(For.TOGETHER)
        usage.note(Service.PUT_THROUGH, {Unit.PULSES: math.ceil(talk / 30)})
    if call.at.free_at:
        await _show(call, notify.Kind.CALL_OVER)


def seconds(call: Brought, told: float | None) -> tuple[float, float]:
    """With the AI, and the two alone. `told`: Sarvam's length of the whole call."""
    return talks.seconds(rules.as_together(call.at), told)


# --- did they talk?


async def the_user_says(ring_id: UUID, user: store.User, talked: bool) -> bool:
    """False if there is no such call of theirs."""
    call = await find_mine(ring_id, user)
    if call is None:
        return False
    if not talks.is_handed_over(rules.as_together(call.at)):
        raise HTTPException(409, "not_asked")
    if await kept.they_say(call.id, talked) and talked:
        await store.they_talked(call.person.id, call.at.told_agent_at)
    return True


async def not_known(user: store.User, people: dict[int, Person]) -> list[tuple[UUID, str]]:
    """For Today, beside those of `api/together.py`."""
    if not rules.ways():
        return []
    now = datetime.now(UTC)
    return [
        (call.id, people[call.person.id].name)
        for call in await kept.not_known(user.id, now - kept.KEPT)
        if call.person.id in people
        and talks.asks_the_user(rules.as_together(call.at), talked_at(people[call.person.id]), now)
    ]


async def were_free(calls: list[UUID | str]) -> set[str]:
    """For the recaps of calls that we placed. In doubt they say nothing about it."""
    ours = [each for each in map(str, calls) if incoming.via_of(UUID(each)) is Via.RING_OUT]
    if not ours or not rules.ways():
        return set()
    try:
        return await kept.were_free(ours)
    except store.StoreError:
        return set()


# --- when Sarvam tells us how it went (`it_rang` in `api/ring_out.py`)


def before_the_two(ring: rung.Rung, turns: list[rules.Turn]) -> tuple[list[rules.Turn], bool]:
    """What the recap may be made of, and whether that is all there was."""
    if ring.told_agent_at is None:
        return turns, True
    before, after = rules.before_the_two(turns)
    return before, not any(theirs for theirs, _ in after)


async def lengths(ring: rung.Rung, told: float | None) -> tuple[float, float]:
    call = await kept.find(ring.id)
    return seconds(call, told) if call else (told or 0, 0)


async def link(ring: rung.Rung, call_id: UUID) -> None:
    """So that the recap can say that they were free."""
    try:
        await kept.chat(ring.id, call_id)
    except store.StoreError as error:
        logger.warning("a recap wasn't linked to its call (%s)", type(error).__name__)


async def sarvam_is_done(ring: rung.Rung) -> None:
    """Of a talk in the room this is only the end of the AI's part, if they were connected."""
    if ring.told_agent_at and ring.comes == Comes.PAGE:
        return
    await is_over(ring.id)


# --- LiveKit's side: who came into the room, and who left


async def they_came(code: str) -> None:
    call = await _by_code(code)
    if call and call.at.told_agent_at and not call.at.ended_at:
        await _talk(call)


async def somebody_left(code: str, by_phone: bool) -> None:
    call = await _by_code(code)
    if call is None or call.at.ended_at or not call.at.told_agent_at:
        return
    if not by_phone:  # the user may only have lost the network
        await asyncio.sleep(_together().BACK_WITHIN)
        if (await _here(code))[0]:
            return
    await end_talk(call)
    await _together()._close(code)


async def _by_code(code: str) -> Brought | None:
    try:
        return await kept.by_code(code)
    except store.StoreError:
        return None


# --- every day


async def tidy_up() -> None:
    """Ends the talks in a room that nobody told us the end of."""
    if not rules.ways():
        return
    now = datetime.now(UTC)
    for call in await kept.left_open(now - talks.COMES_WITHIN):
        if talks.overdue(rules.as_together(call.at), now):
            await end_talk(call)
