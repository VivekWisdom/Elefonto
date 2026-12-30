"""Calls through the app that made a phone ring: which way, how far they got and when. Never a number.

Before the migration a call by phone goes on without all this, and there are none by WhatsApp."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from .. import store
from ..core import kept_words
from ..core.dial import BEFORE, Step
from ..core.kept_words import Locked, Unreadable
from ..core.ways import Way
from . import messages


@dataclass(frozen=True)
class Dialled:
    call_id: UUID
    way: Way
    state: Step
    picked_up_at: datetime | None = None
    ai_left_at: datetime | None = None
    over_at: datetime | None = None


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _read(row: dict) -> Dialled:
    times = {name: _time(row[name]) for name in ("picked_up_at", "ai_left_at", "over_at")}
    return Dialled(UUID(row["call_id"]), Way(row["way"]), Step(row["state"]), **times)


async def _change(params: dict, **values) -> Dialled | None:
    """None: there is no such row, or it isn't as `params` want it."""
    try:
        rows = await store._send("PATCH", "dialled_calls", params=params, json=values)
    except store.Missing:
        return None
    return _read(rows[0]) if rows else None


async def begin(call_id: UUID, way: Way) -> bool:
    """False before the migration."""
    try:
        row = {"call_id": str(call_id), "way": way}
        await store._send("POST", "dialled_calls", json=row)
    except store.Missing:
        return False
    return True


async def find(call_id: UUID) -> Dialled | None:
    try:
        rows = await store._send("GET", "dialled_calls", params={"call_id": f"eq.{call_id}"})
    except store.Missing:
        return None
    return _read(rows[0]) if rows else None


async def way_of(call_id: UUID) -> Way:
    found = await find(call_id)
    return found.way if found else Way.LINE


# --- how far it got on WhatsApp


def _place(call_id: UUID) -> str:
    return f"whatsapp:{call_id}"


async def is_calling(call_id: UUID, user_id: int, their_id: str, their_key: str) -> None:
    """WhatsApp has taken the call. Its ID is locked: their number is inside it."""
    key = await messages.key_of(user_id, make=True)
    found = kept_words.lock_texts(key, {"id": their_id}, _place(call_id))
    values = {"their_key": their_key, "their_nonce": found.nonce, "their_locked": found.text}
    await _change({"call_id": f"eq.{call_id}"}, **values)
    await reached(call_id, Step.CALLING)


async def reached(call_id: UUID, step: Step) -> Dialled | None:
    """None if it had come further already, or there is no such call."""
    before = ",".join(BEFORE[step])
    params = {"call_id": f"eq.{call_id}", "state": f"in.({before})"}
    return await _change(params, state=step)


async def behind(their_key: str) -> UUID | None:
    params = {"their_key": f"eq.{their_key}"}
    try:
        rows = await store._send("GET", "dialled_calls", params=params)
    except store.Missing:
        return None
    return UUID(rows[0]["call_id"]) if rows else None


async def their_id(call_id: UUID, user_id: int) -> str | None:
    """WhatsApp's own ID, to hang up. None: there is none, or it can't be opened."""
    try:
        rows = await store._send("GET", "dialled_calls", params={"call_id": f"eq.{call_id}"})
    except store.Missing:
        return None
    if not rows or not rows[0]["their_locked"] or not (key := await messages.key_of(user_id)):
        return None
    try:
        locked = Locked(rows[0]["their_nonce"], rows[0]["their_locked"])
        return kept_words.open_texts(key, locked, _place(call_id))["id"]
    except Unreadable:
        return None


# --- how long it took


async def picked_up(call_id: UUID, at: datetime) -> None:
    await _change({"call_id": f"eq.{call_id}"}, picked_up_at=at.isoformat())


async def ai_left(
    call_id: UUID, picked_up_at: datetime, at: datetime, *, over: bool
) -> Dialled | None:
    """`over`: nobody is left on the line."""
    params = {"call_id": f"eq.{call_id}"}
    values = {"picked_up_at": picked_up_at.isoformat(), "ai_left_at": at.isoformat()}
    found = await _change(params, **values)
    if found and over and not found.over_at:
        found = await is_over(call_id, at) or await find(call_id)
    return found


async def is_over(call_id: UUID, at: datetime) -> Dialled | None:
    """The first who says so counts. None if we knew."""
    params = {"call_id": f"eq.{call_id}", "over_at": "is.null"}
    return await _change(params, over_at=at.isoformat())


async def left_open(before: datetime, most: int) -> list[Dialled]:
    params = {"created_at": f"lt.{before.isoformat()}", "order": "created_at.asc", "limit": most}
    try:
        return [_read(row) for row in await store._send("GET", "dialled_calls", params=params)]
    except store.Missing:
        return []


async def forget(calls: Iterable[UUID]) -> None:
    ids = ",".join(map(str, calls))
    await store._send("DELETE", "dialled_calls", params={"call_id": f"in.({ids})"})
