"""The guard: what it did with strangers, who is told of it, and a page to try it as a stranger.

Off without GUARD=1. For now only the owner can have calls answered, from that page: no phone number
leads to it yet. Whoever is told of its calls reads their own copies here.
"""

import base64
import hashlib
import hmac
import json
import os
import time
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from livekit import api as livekit
from pydantic import BaseModel, StringConstraints

from .. import store, switches, usage
from ..config import agent_name
from ..core import guard, limits
from ..core.guard import Guard, Line, Move, Outcome, Sign, State, Why
from ..core.language import Language
from ..core.prices import Feature
from ..core.words.guard import says
from ..rooms import RELATIVE
from ..sarvam import guard as checker
from ..sarvam import voice
from ..stores import guard as calls
from .who import MyPerson, MyUser


def only_if_on() -> None:
    if not guard.is_on():
        raise HTTPException(404, "Off")


router = APIRouter(prefix="/api/guard", dependencies=[Depends(only_if_on)])

SEAL_LASTS = 60 * 60  # seconds, for a call that is typed
LONGEST = 500  # letters of one thing a stranger says
TYPED_WITHIN = 5  # seconds. Nobody waits on a line, so a slow check may still count


def has_it(user: store.User) -> bool:
    """Also while it is switched off on the admin page: who is told stays the parent's own choice."""
    return guard.is_on() and user.is_owner


def may_try(user: store.User) -> bool:
    return has_it(user) and switches.allows(switches.Feature.GUARD)


async def _who_tries(user: MyUser) -> store.User:
    if not may_try(user):
        raise HTTPException(404, "Off")
    return user


async def _whose_calls(user: MyUser) -> store.User:
    if not has_it(user):
        raise HTTPException(404, "Off")
    return user


Tries = Annotated[store.User, Depends(_who_tries)]
Parent = Annotated[store.User, Depends(_whose_calls)]


# --- what it did


class Step(BaseModel):
    why: Why | None
    state: State
    lines: list[Line]
    signs: list[Sign]  # everything it had noticed by then


class Seen(BaseModel):
    id: UUID
    created_at: datetime
    language: Language  # that the call began in, and mostly that of the message
    name: str | None  # whose phone it was, as the user calls them. None: the user's own
    outcome: Outcome
    signs: list[Sign]
    worrying: bool
    unchecked: bool
    message: str | None


class Told(BaseModel):
    person_id: int
    name: str
    told: bool


class Page(BaseModel):
    may_try: bool
    calls: list[Seen]  # newest first
    family: list[Told]  # whom the user can have told of their own calls


class WhoIsTold(BaseModel, extra="forbid"):
    told: bool


@router.get("")
async def read(user: MyUser) -> Page:
    rows = await calls.lately(user.id)
    family = await calls.who_may_be_told(user.id) if has_it(user) else []
    return Page(
        may_try=may_try(user),
        calls=[Seen(name=(row.pop("people") or {}).get("name"), **row) for row in rows],
        family=[Told(person_id=one.id, name=one.name, told=told) for one, told in family],
    )


@router.delete("/calls/{call_id}", status_code=204)
async def forget(user: MyUser, call_id: UUID) -> None:
    await calls.forget(user.id, call_id)


@router.put("/told/{person_id}", status_code=204)
async def tell_them(_user: Parent, person: MyPerson, wanted: WhoIsTold) -> None:
    """The user's own decision, about their own calls."""
    if wanted.told and not (person.linked_user_id and person.is_adult and not person.stopped_at):
        raise HTTPException(409, "not_connected")
    await calls.set_told(person.id, wanted.told)


# --- a call by voice, from the page


class NewCall(BaseModel, extra="forbid"):
    language: Language | None = None  # None: the guard finds it out


class Access(BaseModel):
    id: UUID
    url: str
    token: str


class Going(BaseModel):
    state: State
    outcome: Outcome | None
    rings: bool  # one of the user's phones, right now
    steps: list[Step]
    worrying: bool
    message: str | None


@router.post("/calls")
async def ring_the_guard(user: Tries, new: NewCall) -> Access:
    from .app import access, active_calls, allow

    async with livekit.LiveKitAPI() as server:
        if await active_calls(server) >= limits.ai_places():
            raise HTTPException(429, limits.TooMany.BUSY)
    await allow(limits.Kind.GUARD, user)
    # What it begins with, until the caller has said something.
    begins = new.language or Language(user.language)
    call_id = await calls.new(user.id, begins, finds_language=new.language is None)
    room = livekit.RoomConfiguration(
        max_participants=3,  # the stranger, the guard and the one it puts them through to
        empty_timeout=60,
        departure_timeout=20,
        agents=[livekit.RoomAgentDispatch(agent_name=agent_name())],
    )
    found = access(call_id, RELATIVE, room)
    return Access(id=call_id, url=found.url, token=found.token)


@router.get("/calls/{call_id}")
async def how_it_goes(user: MyUser, call_id: UUID) -> Going:
    row = await calls.mine(user.id, call_id)
    if row is None:
        raise HTTPException(404, "No such call")
    until = row["rings_until"] and datetime.fromisoformat(row["rings_until"])
    return Going(
        **{key: row[key] for key in ("state", "outcome", "steps", "worrying", "message")},
        rings=bool(until and until > datetime.now(UTC) and not row["answered_at"]),
    )


# --- the same, typed. Nothing of it is saved, and nobody is told or rung


Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST)]


class Typed(BaseModel, extra="forbid"):
    language: Language
    said: Words | Literal[""] = ""  # empty: the call begins
    nobody_came: bool = False  # instead: the phone rang, and nobody picked up
    call: Annotated[str, StringConstraints(max_length=20_000)] | None = None  # sealed, as it came


class Says(BaseModel):
    line: Line
    text: str


class Turn(BaseModel):
    call: str  # for the next turn
    state: State
    says: list[Says]
    why: Why | None
    signs: list[Sign]  # all that it has noticed until now
    outcome: Outcome | None
    worrying: bool
    unchecked: bool
    message: str | None  # once the call is over: what would be passed on
    checked_in: int | None  # milliseconds


def _seal_of(text: str, user_id: int) -> str:
    secret = os.environ["SUPABASE_SECRET_KEY"].encode()
    return hmac.new(secret, f"guard:{user_id}:{text}".encode(), hashlib.sha256).hexdigest()


def seal(found: Guard, user: store.User) -> str:
    """The browser keeps the call between two turns, and can't change what was found in it."""
    kept = json.dumps({"until": int(time.time()) + SEAL_LASTS, "call": found.dump()})
    text = base64.urlsafe_b64encode(kept.encode()).decode()
    return f"{text}.{_seal_of(text, user.id)}"


def unseal(sealed: str, user: store.User) -> Guard:
    text, _, seal_ = sealed.partition(".")
    if not hmac.compare_digest(seal_.encode(), _seal_of(text, user.id).encode()):
        raise HTTPException(409, "Not a call of this page")
    kept = json.loads(base64.urlsafe_b64decode(text))
    if kept["until"] < time.time():
        raise HTTPException(409, "over")
    return Guard.load(kept["call"])


@router.post("/try")
async def try_it(user: Tries, typed: Typed) -> Turn:
    """One turn of a call that is typed. The same guard and the same checks as on a real one."""
    from .app import allow

    found, took, move = Guard(), None, None
    if typed.call is None:
        move = found.begin()
    else:
        found = unseal(typed.call, user)
        if found.state is State.ENDED:
            raise HTTPException(409, "over")
        if typed.nobody_came:
            move = found.nobody_came()
        elif typed.said:
            await allow(limits.Kind.GUARD_TURN, user)
            usage.doing(Feature.GUARD)
            began = time.perf_counter()
            heard = await checker.hear(
                voice.client(),
                typed.said,
                typed.language,
                asked=" ".join(says(line, typed.language) for line in found.last_lines),
                before=" ".join(found.told),
                asked_to_check=found.asks_to_check,
                seconds=TYPED_WITHIN,
            )
            took = round((time.perf_counter() - began) * 1000)
            found.note(heard)
            move = found.decide()
    return _turn(found, move, typed.language, user, took)


def _turn(
    found: Guard, move: Move | None, language: Language, user: store.User, took: int | None
) -> Turn:
    report = found.report()
    over = found.state is State.ENDED
    return Turn(
        call=seal(found, user),
        state=found.state,
        says=[Says(line=line, text=says(line, language)) for line in (move.lines if move else ())],
        why=move and move.why,
        signs=found.seen(),
        outcome=found.outcome if over else None,
        worrying=found.is_worrying,
        unchecked=found.unchecked,
        message=report["message"] if over else None,
        checked_in=took,
    )
