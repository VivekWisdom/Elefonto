"""One missed call to a number of ours, and the user is told who rang. Off unless MISSED_CALLS=1.

The provider of the number asks us what to do with each call. We always say: refuse it, before anyone
picks up, so that it costs the caller nothing. Only then we look who it was. A number can be faked, so
the caller learns nothing, nothing rings back by itself, and the user is told only that a call came from
that number.
"""

import asyncio
import hmac
import logging
import os
import time
from datetime import UTC, datetime
from functools import partial
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel

from .. import faults, notify, phone_line, phones, rings, store, switches
from ..core import hours, incoming
from ..core import missed as rules
from ..stores import missed, my_hours
from ..stores.line import Reached
from . import phones as phone_ways
from .who import MyUser

logger = logging.getLogger("elefonto.missed")
router = APIRouter()

READ_WITHIN = 2  # seconds. A call waits for our answer

gate = rules.Gate()


def _secret() -> str | None:
    """The one in the address. None: this is off."""
    secret = (os.environ.get("MISSED_SECRET") or "").strip()
    long_enough = len(secret) >= phone_line.SECRET_LENGTH
    return secret if long_enough and phones.takes_missed_calls() else None


def _is_ours(shown: str) -> bool:
    secret = _secret()
    return bool(secret) and hmac.compare_digest(shown.encode(), secret.encode())


# --- the provider's side


@router.get("/api/line/missed/{secret}")
def asked_the_wrong_way() -> Response:
    """The address belongs into the provider's settings with POST. With GET the caller's number would be
    in the address, and so in logs. So nothing is read here, but the call is refused all the same."""
    return Response(rules.REFUSED, media_type=rules.MEDIA)


@router.post("/api/line/missed/{secret}")
async def someone_rings(secret: str, request: Request, tasks: BackgroundTasks) -> Response:
    """The same answer for everyone, whatever goes wrong, and before the database is asked anything."""
    if _is_ours(secret) and (key := await _who(request)):
        tasks.add_task(note, key)
    return Response(rules.REFUSED, media_type=rules.MEDIA)


async def _who(request: Request) -> str | None:
    """The number becomes a scrambled form at once, and exists nowhere else."""
    try:
        async with asyncio.timeout(READ_WITHIN):
            body = b""
            async for part in request.stream():
                body += part
                if len(body) > rules.LARGEST:
                    return None
        line = phone_line.settings()
        return line and incoming.phone_key(rules.phone_in(body), line.phone_secret)
    except Exception as error:  # noqa: BLE001  whatever came, the call is refused as always
        logger.warning("a missed call from nobody we could know (%s)", type(error).__name__)
        return None


# --- once the call is refused


async def note(key: str) -> None:
    """Never raises."""
    if not gate.lets_in(key, time.monotonic()):
        return
    try:
        await switches.fresh()
        found = [
            one
            for one in await store.twice(partial(missed.on_lists, key))
            if phone_ways.may_take_missed(one.user)
        ]
        if not found:
            return  # and nothing is left of it
        rows = await store.twice(partial(missed.they_rang, found))
    except store.Missing:
        return  # before the migration this is off
    except Exception as error:  # noqa: BLE001
        logger.error("a missed call wasn't noted (%s)", type(error).__name__)
        await faults.note(faults.Fault.SAVE)
        return
    await asyncio.gather(*(_tell(one, rows[one.person.id]) for one in found))


async def _tell(reached: Reached, missed_id: UUID) -> None:
    """Not in the hours in which their own phone may not ring: then it is only on Today."""
    user, person = reached.user, reached.person
    try:
        mine = await my_hours.read(user.id)
        if not hours.allow(mine.ring_hours, mine.timezone or rings.HOME, datetime.now(UTC)):
            return
        if not await missed.may_tell(missed_id):
            return
        tag = f"missed:{person.id}"
        await asyncio.gather(
            rings.say_missed(user, person, tag),
            notify.tell(user, notify.Note(notify.Kind.MISSED, person, replaces=tag)),
        )
    except Exception as error:  # noqa: BLE001  it is on Today, and the others are still told
        logger.warning("nobody was told of a missed call (%s)", type(error).__name__)


# --- the user's side


class MissedView(BaseModel):
    id: UUID
    person_id: int
    name: str
    at: datetime


class MissedCalls(BaseModel):
    number: str | None = None  # to give to their people. None: nothing new comes at the moment
    calls: list[MissedView] = []


@router.get("/api/missed-calls")
async def missed_calls(user: MyUser) -> MissedCalls:
    """What came stays readable while the owner of the app has this switched off."""
    if _secret() is None or not phone_line.is_named(user):
        return MissedCalls()
    try:
        found = await missed.of_user(user.id)
    except store.Missing:
        return MissedCalls()
    number = os.environ["MISSED_NUMBER"].strip() if phone_ways.may_take_missed(user) else None
    return MissedCalls(
        number=number,
        calls=[MissedView(id=m.id, person_id=m.person_id, name=m.name, at=m.at) for m in found],
    )


@router.delete("/api/missed-calls/{missed_id}", status_code=204)
async def seen(user: MyUser, missed_id: UUID) -> None:
    """The answer is the same for one that isn't theirs, which stays."""
    if _secret() is None:
        raise HTTPException(404, "Off")
    await missed.forget(user.id, missed_id)
