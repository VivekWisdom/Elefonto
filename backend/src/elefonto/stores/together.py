"""Calls to an ordinary phone after which the two talk. Never a number, and nothing that was said."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from .. import store
from ..core.rules import Person
from ..core.together import Outcome, Times, is_unclear, new_code

_TIMES = (
    *("created_at", "rang_at", "answered_at", "told_agent_at"),
    *("talked_at", "seen_at", "ended_at"),
)


@dataclass(frozen=True)
class Together:
    id: UUID
    code: str
    to_phone: bool
    at: Times
    outcome: Outcome | None
    attempt_id: str | None
    checked_at: datetime | None
    person: Person
    user: store.User

    # As the code that looks at a ring by the AI knows it (`api/ring_out.py`).
    @property
    def created_at(self) -> datetime:
        return self.at.rang_at or self.at.created_at


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _times(row: dict) -> Times:
    return Times(**{name: _time(row[name]) for name in _TIMES}, to_phone=row["to_phone"])


def _outcome(row: dict) -> Outcome | None:
    if row["outcome"]:
        return Outcome(row["outcome"])
    return Outcome.UNKNOWN if row["ended_at"] else None


async def new(person_id: int, *, to_phone: bool) -> tuple[UUID, str]:
    call_id, code = uuid4(), new_code()
    row = {"id": str(call_id), "person_id": person_id, "code": code, "to_phone": to_phone}
    await store._send("POST", "together_calls", json=row)
    return call_id, code


async def find(call_id: UUID) -> Together | None:
    return await _find(id=f"eq.{call_id}")


async def by_code(code: str) -> Together | None:
    return await _find(code=f"eq.{code}")


async def _find(**which: str) -> Together | None:
    who = f"people(*,user:users!people_user_id_fkey({store.USER_COLUMNS}))"
    params = which | {"select": f"*,{who}"}
    rows = await store._send("GET", "together_calls", params=params)
    if not rows:
        return None
    [row] = rows
    person = row["people"]
    return Together(
        id=UUID(row["id"]),
        code=row["code"],
        to_phone=row["to_phone"],
        at=_times(row),
        outcome=_outcome(row),
        attempt_id=row["attempt_id"],
        checked_at=_time(row["checked_at"]),
        person=store._pick(Person, person),
        user=store._user(person["user"]),
    )


async def lately(person_id: int, since: datetime) -> tuple[int, Times | None]:
    """How often their phone rang since then, and the last time."""
    params = {
        "person_id": f"eq.{person_id}",
        "rang_at": f"gt.{since.isoformat()}",
        "order": "rang_at.desc",
        "limit": 20,
    }
    rows = await store._send("GET", "together_calls", params=params)
    return len(rows), _times(rows[0]) if rows else None


async def unclear_at(person_id: int, now: datetime) -> datetime | None:
    """When their phone rang last, if nobody knows how that went. Before the migration: never."""
    params = {
        "person_id": f"eq.{person_id}",
        "rang_at": "not.is.null",
        "order": "rang_at.desc",
        "limit": 1,
    }
    try:
        rows = await store._send("GET", "together_calls", params=params)
    except store.Missing:
        return None
    if not rows or not is_unclear(_times(rows[0]), _time(rows[0]["checked_at"]), now):
        return None
    return _time(rows[0]["rang_at"])


async def _once(call_id: UUID, column: str, **more: str) -> bool:
    """Sets a time that isn't there yet. The database decides, so of two at once only one gets True."""
    params = {"id": f"eq.{call_id}", column: "is.null", "ended_at": "is.null"} | more
    row = {column: store._now()}
    return bool(await store._send("PATCH", "together_calls", params=params, json=row))


async def rings(call_id: UUID) -> bool:
    return await _once(call_id, "rang_at")


async def answered(call_id: UUID) -> bool:
    return await _once(call_id, "answered_at", rang_at="not.is.null")


async def tell_agent(call_id: UUID) -> bool:
    return await _once(call_id, "told_agent_at", rang_at="not.is.null")


async def talk(call_id: UUID) -> bool:
    return await _once(call_id, "talked_at", told_agent_at="not.is.null")


async def _set(call_id: UUID, **values: str) -> None:
    params = {"id": f"eq.{call_id}"}
    await store._send("PATCH", "together_calls", params=params, json=values)


async def placed(call_id: UUID, attempt_id: str) -> None:
    await _set(call_id, attempt_id=attempt_id)


async def seen(call_id: UUID) -> None:
    await _set(call_id, seen_at=store._now())


async def checked(call_id: UUID) -> None:
    await _set(call_id, checked_at=store._now())


async def end(call_id: UUID, outcome: Outcome, at: datetime | None = None) -> bool:
    """False if it was over already."""
    params = {"id": f"eq.{call_id}", "ended_at": "is.null"}
    known = None if outcome is Outcome.UNKNOWN else outcome
    row = {"ended_at": at.isoformat() if at else store._now(), "outcome": known}
    return bool(await store._send("PATCH", "together_calls", params=params, json=row))


async def outcome(call_id: UUID, found: Outcome) -> None:
    """Of a call that the user had left before it was known."""
    params = {"id": f"eq.{call_id}", "talked_at": "is.null"}
    await store._send("PATCH", "together_calls", params=params, json={"outcome": found})


async def they_say(call_id: UUID, talked: bool) -> bool:
    """The user's answer. Only the first one counts, and only where nobody else could know."""
    params = {
        "id": f"eq.{call_id}",
        "to_phone": "is.true",
        "told_agent_at": "not.is.null",
        "ended_at": "not.is.null",
        "outcome": "is.null",
    }
    row = {"outcome": Outcome.TALKED if talked else Outcome.NO_TALK}
    return bool(await store._send("PATCH", "together_calls", params=params, json=row))


async def not_known(user_id: int) -> list[tuple[UUID, int, Times]]:
    """The user's own calls that were put through to their phone, with whom, and how each went isn't
    known. The newest first. Before the migration there are none."""
    params = {
        "people.user_id": f"eq.{user_id}",
        "to_phone": "is.true",
        "told_agent_at": "not.is.null",
        "outcome": "is.null",
        "select": "*,people!inner(user_id)",
        "order": "told_agent_at.desc",
        "limit": 20,
    }
    try:
        rows = await store._send("GET", "together_calls", params=params)
    except store.Missing:
        return []
    return [(UUID(row["id"]), row["person_id"], _times(row)) for row in rows]


async def forget(call_id: UUID) -> None:
    """Only while nothing has rung."""
    await store._send("DELETE", "together_calls", params={"id": f"eq.{call_id}"})


async def open_ones(before: datetime) -> list[UUID]:
    """That began before then and have no end yet."""
    params = {
        "ended_at": "is.null",
        "created_at": f"lt.{before.isoformat()}",
        "select": "id",
        "limit": 100,
    }
    return [UUID(row["id"]) for row in await store._send("GET", "together_calls", params=params)]


async def forget_old(before: datetime) -> None:
    params = {"created_at": f"lt.{before.isoformat()}"}
    await store._send("DELETE", "together_calls", params=params)
