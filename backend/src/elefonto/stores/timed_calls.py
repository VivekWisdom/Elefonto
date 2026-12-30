"""The calls that the AI makes at a time the user set. The number and the words are locked with the
user's own key, and gone from the row as soon as nothing more is due."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from uuid import UUID, uuid4

from .. import store
from ..core import kept_words, timed_calls
from ..core.bring_in import Comes
from ..core.kept_words import Locked, Unreadable
from ..core.reminders import Repeat
from ..core.timed_calls import Plan, Result
from . import messages

_OVER = {"next_at": None, "tell_at": None, "nonce": None, "ciphertext": None}
AT_ONCE = 20  # that one press of the timer looks at. The next is a minute later


@dataclass(frozen=True)
class Timed:
    id: UUID
    person_id: int
    plan: Plan
    tell_before: int | None
    next_at: datetime | None  # None: over
    tell_at: datetime | None
    result: Result | None
    result_at: datetime | None
    locked: Locked | None
    comes: Comes | None = None  # how the user comes in. None: the AI talks to them


@dataclass(frozen=True)
class Inside:
    phone: str
    wrote: str | None  # as the user typed it. None: the usual question
    says: str | None  # what they approved


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _timed(row: dict) -> Timed:
    return Timed(
        id=UUID(row["id"]),
        person_id=row["person_id"],
        plan=Plan(
            on_date=date.fromisoformat(row["on_date"]),
            at_time=time.fromisoformat(row["at_time"]),
            timezone=row["timezone"],
            repeat=Repeat(row["repeat"]) if row["repeat"] else None,
        ),
        tell_before=row["tell_before"],
        next_at=_time(row["next_at"]),
        tell_at=_time(row["tell_at"]),
        result=Result(row["result"]) if row["result"] else None,
        result_at=_time(row["result_at"]),
        locked=Locked(row["nonce"], row["ciphertext"]) if row["ciphertext"] else None,
        comes=Comes(row["comes"]) if row.get("comes") else None,
    )


def _text(when: datetime | None) -> str | None:
    return when and when.astimezone(UTC).isoformat()


def _place(timed_id: UUID, user_id: int) -> str:
    return f"timed:{timed_id}:{user_id}"


# --- the user's


async def of_user(user_id: int, **more: str) -> list[Timed]:
    """Only about this user's own people. Those still to come first."""
    params = {
        "people.user_id": f"eq.{user_id}",
        "select": "*,people!inner(user_id)",
        "order": "created_at",
    }
    rows = await store._send("GET", "timed_calls", params=params | more)
    found = [_timed(row) for row in rows]
    return sorted(found, key=lambda one: one.next_at or datetime.max.replace(tzinfo=UTC))


async def of_person(user_id: int, person_id: int) -> list[Timed]:
    return await of_user(user_id, person_id=f"eq.{person_id}")


async def one_of(user_id: int, timed_id: UUID) -> Timed | None:
    found = await of_user(user_id, id=f"eq.{timed_id}")
    return found[0] if found else None


async def opened(timed: Timed, user_id: int, key: bytes | None = None) -> Inside | None:
    """None: it is over, or can't be opened."""
    if timed.locked is None:
        return None
    try:
        key = key or await messages.key_of(user_id)
        if key is None:
            return None
        return Inside(**kept_words.open_texts(key, timed.locked, _place(timed.id, user_id)))
    except Unreadable:
        return None


async def save(
    user_id: int,
    person_id: int,
    plan: Plan,
    moment: datetime,
    tell_before: int | None,
    inside: Inside,
    *,
    old: Timed | None = None,
    comes: Comes | None = None,
) -> UUID:
    """A new one, or another in the place of `old`, whose outcome so far stays."""
    timed_id = old.id if old else uuid4()
    texts: Mapping[str, str | None] = {
        "phone": inside.phone,
        "wrote": inside.wrote,
        "says": inside.says,
    }
    key = await messages.key_of(user_id, make=True)
    locked = kept_words.lock_texts(key, texts, _place(timed_id, user_id))
    row = {
        "on_date": plan.on_date.isoformat(),
        "at_time": f"{plan.at_time:%H:%M}",
        "timezone": plan.timezone,
        "repeat": plan.repeat,
        "tell_before": tell_before,
        "next_at": _text(moment),
        "tell_at": _text(timed_calls.tell_at(moment, tell_before)),
        "nonce": locked.nonce,
        "ciphertext": locked.text,
    }
    if comes or (old and old.comes):  # not named otherwise: its migration may not be there yet
        row["comes"] = comes
    if old:
        await store._send("PATCH", "timed_calls", params={"id": f"eq.{timed_id}"}, json=row)
    else:
        new = {"id": str(timed_id), "person_id": person_id} | row
        await store._send("POST", "timed_calls", json=new)
    return timed_id


async def forget(timed_id: UUID) -> None:
    await store._send("DELETE", "timed_calls", params={"id": f"eq.{timed_id}"})


# --- the timer's


async def due(now: datetime) -> list[tuple[Timed, int]]:
    """With whose each is."""
    at = _text(now)
    params = {
        "or": f'(next_at.lte."{at}",tell_at.lte."{at}")',
        "select": "*,people!inner(user_id)",
        "order": "next_at",
        "limit": str(AT_ONCE),
    }
    rows = await store._send("GET", "timed_calls", params=params)
    return [(_timed(row), row["people"]["user_id"]) for row in rows]


async def claim_notice(timed: Timed) -> bool:
    """False: another run of the timer has it, or the user changed something meanwhile."""
    params = {"id": f"eq.{timed.id}", "tell_at": f"eq.{_text(timed.tell_at)}"}
    return bool(await store._send("PATCH", "timed_calls", params=params, json={"tell_at": None}))


async def go_on(timed: Timed, after: datetime, result: Result | None = None) -> bool:
    """On to the next time, or it is over and the number goes. The database lets one of two at once
    through, so a moment that was taken once can't ring again. False: it was taken already."""
    moment = timed_calls.next_at(timed.plan, after)
    row = {
        "next_at": _text(moment),
        "tell_at": _text(timed_calls.tell_at(moment, timed.tell_before)),
    }
    if result:
        row |= {"result": result, "result_at": store._now()}
    params = {"id": f"eq.{timed.id}", "next_at": f"eq.{_text(timed.next_at)}"}
    changed = row if moment else row | _OVER
    return bool(await store._send("PATCH", "timed_calls", params=params, json=changed))


async def ended(timed_id: UUID, result: Result) -> None:
    row = {"result": result, "result_at": store._now()}
    await store._send("PATCH", "timed_calls", params={"id": f"eq.{timed_id}"}, json=row)


async def end_all(person_id: int) -> None:
    """The database does the same by itself at a stop."""
    params = {"person_id": f"eq.{person_id}", "next_at": "not.is.null"}
    await store._send("PATCH", "timed_calls", params=params, json=_OVER)


async def forget_old() -> None:
    """The daily clean-up. Before the migration there is nothing to clean."""
    before = _text(datetime.now(UTC) - timed_calls.KEPT)
    params = {"next_at": "is.null", "or": f'(result_at.is.null,result_at.lt."{before}")'}
    try:
        await store._send("DELETE", "timed_calls", params=params)
    except store.Missing:
        return
