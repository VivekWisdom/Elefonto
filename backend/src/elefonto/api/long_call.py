"""The long-call alert: the switch, what the phone that watches tells us, and what the family sees.

Off unless LONG_CALLS=1. The phone speaks up only once a call is long, and says only how long. Whoever
it is about chose who hears of it, sees each alert as it goes out, and can say "I'm fine". They learn
that an alert went out, never whether it was seen or that somebody's hours are over.
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .. import notify, rings, store, switches
from ..core import long_call
from ..core.long_call import State
from ..core.rules import Person, connected
from ..stores import accounts
from ..stores import long_call as kept
from ..switches import Feature
from . import phone
from .direct_texts import _their_side as both_sides
from .who import MyAccount, me, my_account


def only_if_on() -> None:
    if not long_call.is_on():
        raise HTTPException(404, "Off")


router = APIRouter(prefix="/api/long-calls", dependencies=[Depends(only_if_on)])

LONG, FINE, OVER = notify.LONG_CALLS
People = Annotated[list[int], Field(min_length=1, max_length=long_call.MOST_PEOPLE)]


class Chosen(BaseModel, extra="forbid"):
    people: People


class Key(BaseModel):
    key: str  # for the phone that watches. It can do nothing but this


class OneOfThem(BaseModel):
    id: int
    name: str
    told: bool


class MyAlert(BaseModel):
    id: UUID
    at: datetime  # when it went out
    minutes: int
    state: State
    twice: bool
    told: list[str]


class Mine(BaseModel):
    on: bool
    paused: bool  # switched off on the admin page: no new alert goes out, whatever they chose
    people: list[OneOfThem]  # who can be chosen
    alerts: list[MyAlert]  # of the last day


class Word(BaseModel, extra="forbid"):
    """All that the phone ever says of a call. A short one is refused: nobody should hear of it."""

    call: UUID  # made up by the phone
    minutes: Annotated[
        int,
        Field(
            ge=(long_call.FIRST - long_call.EARLY) // timedelta(minutes=1),
            le=long_call.KEPT // timedelta(minutes=1),
        ),
    ]
    over: bool = False


class Said(BaseModel):
    told: list[str]  # by the names the user gave them
    alerts: int  # how many went out about this call, for the phone to show each once
    fine: bool = False


class Told(BaseModel):
    """What someone who was told sees. All of it is in their notification or worked out from it."""

    id: UUID
    person_id: int
    name: str
    minutes: int
    state: State


@dataclass(frozen=True)
class Hears:
    """Someone who is told: the user's row about them, their account, and their row about the user."""

    person: Person
    account: store.User
    theirs: Person


def _allowed() -> bool:
    return switches.allows(Feature.LONG_CALLS)


async def _who_hears(user: store.User) -> list[Hears]:
    """Those the user chose and is still connected with, on both sides, all of them adults."""
    if not user.adult_said_at:
        return []
    found = []
    for person in await accounts.with_their_side(user.id, await kept.chosen(user.id)):
        try:
            account, theirs = await both_sides(user, person)
        except HTTPException:  # ended, stopped, or not an adult. Nothing says which
            continue
        if account.adult_said_at:
            found.append(Hears(person, account, theirs))
    return found


async def _can_choose(user: store.User) -> list[Person]:
    people = await accounts.with_their_side(user.id, await kept.linked(user.id))
    return [one for one in people if one.is_adult and connected(one)]


# --- the switch, on their own screens


async def _choose(user: store.User, wanted: list[int]) -> None:
    if not set(wanted) <= {one.id for one in await _can_choose(user)}:
        raise HTTPException(409, "not_connected")
    every = [one.id for one in await kept.linked(user.id)]
    await kept.choose(every, sorted(set(wanted)))


def _minutes(call: kept.LongCall, now: datetime) -> int:
    spent = long_call.lasted(
        now,
        started_at=call.started_at,
        heard_at=call.heard_at,
        ended_at=call.ended_at,
        fine_at=call.fine_at,
    )
    return spent // timedelta(minutes=1)


def _state(call: kept.LongCall, now: datetime) -> State:
    return long_call.state_of(
        now, heard_at=call.heard_at, ended_at=call.ended_at, fine_at=call.fine_at
    )


@router.get("")
async def read_mine(user: MyAccount) -> Mine:
    now, hears = datetime.now(UTC), {one.theirs.id: one.person for one in await _who_hears(user)}
    told = {one.id for one in hears.values()}
    alerts = []
    for call in await kept.lately(user.id):
        names = [hears[each].name for each in await kept.rows_told(call.id) if each in hears]
        alerts.append(
            MyAlert(
                id=call.id,
                at=call.created_at,
                minutes=_minutes(call, now),
                state=_state(call, now),
                twice=call.again_at is not None,
                told=sorted(names),
            )
        )
    people = [
        OneOfThem(id=one.id, name=one.name, told=one.id in told) for one in await _can_choose(user)
    ]
    on = await kept.is_watched(user.id)
    return Mine(on=on, paused=not _allowed(), people=people, alerts=alerts)


@router.put("")
async def switch_on(
    user: MyAccount, chosen: Chosen, space: Annotated[str | None, Cookie()] = None
) -> Key:
    """Only from the phone that will watch, so its sign-in ends this too. The key is for that phone."""
    from . import app

    if not _allowed():
        raise HTTPException(404, "Off")
    session = app.key_of(space) if space else ""
    if not session.startswith(store.SIGNED_IN):
        raise HTTPException(403, "sign_in_first")
    if not user.adult_said_at:
        raise HTTPException(409, "adults_only")
    await _choose(user, chosen.people)
    key = secrets.token_urlsafe(32)
    await kept.switch_on(user.id, session, phone.fingerprint(key))
    return Key(key=key)


@router.put("/people", status_code=204)
async def change_people(user: MyAccount, chosen: Chosen) -> None:
    await _choose(user, chosen.people)


@router.delete("", status_code=204)
async def switch_off(user: MyAccount) -> None:
    """What was told of them goes too, so that nobody goes on looking at it."""
    await kept.switch_off(user.id)
    await kept.forget_all(user.id)


# --- from the phone that watches


async def _by_key(authorization: str) -> store.User:
    scheme, _, key = authorization.partition(" ")
    user = None
    if scheme.lower() == "bearer" and key:
        user = await kept.whose_phone(phone.fingerprint(key))
        await switches.fresh()
    if user is None:
        raise HTTPException(401, "This phone doesn't watch any more")
    return user


async def _watching(authorization: Annotated[str, Header()] = "") -> store.User:
    return await _by_key(authorization)


async def _watching_or_me(
    request: Request,
    authorization: Annotated[str, Header()] = "",
    space: Annotated[str | None, Cookie()] = None,
) -> store.User:
    if authorization:
        return await _by_key(authorization)
    return await my_account(await me(request, space))


def _tell(later: BackgroundTasks, call_id: UUID, hears: list[Hears], kind: notify.Kind) -> None:
    """After the answer, so that how long it takes says nothing about their phones."""
    for one in hears:
        note = notify.Note(kind, one.theirs, str(call_id))
        later.add_task(rings.say_long_call, one.account, one.theirs, call_id, kind)
        later.add_task(notify.tell, one.account, note)


@router.post("/word")
async def hear_word(
    word: Word, later: BackgroundTasks, user: Annotated[store.User, Depends(_watching)]
) -> Said:
    """The same word twice tells nobody twice. The answer says all that went out so far, because the
    phone may have missed an earlier one, and has to show each alert to its owner. While it is switched
    off on the admin page no new alert goes out. The end of one that did still does."""
    call, hears = await kept.find(user.id, word.call), await _who_hears(user)
    rows = await kept.rows_told(word.call) if call else set()
    if not rows:  # nobody has heard of it yet, also if we broke off in the middle of that
        if not _allowed() or not hears or not await _begin(word, user, new=call is None):
            return Said(told=[], alerts=0)
        await kept.note_told(word.call, [one.theirs.id for one in hears])
        if word.over:
            await kept.heard(word.call, ended_at=datetime.now(UTC))
        _tell(later, word.call, hears, OVER if word.over else LONG)
        return Said(told=_names(hears), alerts=1)
    told, alerts = [one for one in hears if one.theirs.id in rows], 1 + bool(call.again_at)
    if call.fine_at:
        return Said(told=_names(told), alerts=alerts, fine=True)
    # By the phone's own count, because it may tell us only later.
    ended = call.started_at + timedelta(minutes=word.minutes) if word.over else None
    await kept.heard(word.call, ended_at=ended)
    if word.over:
        if not call.ended_at:
            _tell(later, word.call, told, OVER)
    elif _allowed() and _again_now(word, call) and hears and await kept.tell_again(word.call):
        await kept.note_told(word.call, [one.theirs.id for one in hears])
        _tell(later, word.call, hears, LONG)
        told, alerts = hears, 2
    return Said(told=_names(told), alerts=alerts)


def _again_now(word: Word, call: kept.LongCall) -> bool:
    long_enough = timedelta(minutes=word.minutes) >= long_call.AGAIN - long_call.EARLY
    return long_enough and call.again_at is None


def _names(hears: list[Hears]) -> list[str]:
    return sorted(one.person.name for one in hears)


async def _begin(word: Word, user: store.User, *, new: bool) -> bool:
    """False if a broken phone has made up too many calls today, or if this one is in good hands
    already: the same word at the same moment."""
    started = datetime.now(UTC) - timedelta(minutes=word.minutes)
    if new and not await kept.begin(word.call, user.id, started):
        return False
    if await kept.too_many(user.id):
        await kept.forget(word.call)
        return False
    return True


@router.post("/{call_id}/fine", status_code=204)
async def i_am_fine(
    call_id: UUID, later: BackgroundTasks, user: Annotated[store.User, Depends(_watching_or_me)]
) -> None:
    """Their own word for it, on the alert or on their page. It ends this alert, and the others hear
    of it once."""
    if await kept.find(user.id, call_id) is None:
        raise HTTPException(404, "No such call")
    if await kept.say_fine(call_id):
        rows = await kept.rows_told(call_id)
        hears = [one for one in await _who_hears(user) if one.theirs.id in rows]
        _tell(later, call_id, hears, FINE)


# --- for those who are told


async def _told(user: store.User, call_id: UUID | None = None) -> list[Told]:
    """Only while the two are connected: ending it takes this away at once."""
    now, every = datetime.now(UTC), await kept.told_to(user.id, call_id)
    people = await accounts.with_their_side(user.id, [person for _, person in every])
    return [
        Told(
            id=call.id,
            person_id=person.id,
            name=person.name,
            minutes=_minutes(call, now),
            state=_state(call, now),
        )
        for (call, _), person in zip(every, people, strict=True)
        if connected(person)
    ]


@router.get("/told")
async def who_is_on_one(user: MyAccount) -> list[Told]:
    """For Today, because a notification is easy to miss."""
    return [one for one in await _told(user) if one.state is State.ON]


@router.get("/told/{call_id}")
async def read_told(call_id: UUID, user: MyAccount) -> Told:
    if found := await _told(user, call_id):
        return found[0]
    raise HTTPException(404, "No such call")
