"""Each time the user had the AI ring someone's ordinary phone. The number is never in here."""

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID, uuid4

from .. import store
from ..core.rules import Person


@dataclass(frozen=True)
class Ring:
    id: UUID
    created_at: datetime
    state: str  # ringing, connected, no_answer, busy or failed
    attempt_id: str | None
    # When what they said had been looked at, or there was nothing to look at.
    checked_at: datetime | None = field(default=None, kw_only=True)
    timed_call: UUID | None = field(default=None, kw_only=True)  # None: a press
    # Of a call that brings the user in (`stores/bring_in.py`), and None for every other one.
    comes: str | None = field(default=None, kw_only=True)
    told_agent_at: datetime | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class Told:
    at: datetime | None  # they said yes to a message that spoke of these calls
    # And to the one that speaks of calls at a set time (`core/timed_calls.py`).
    timed_at: datetime | None = None
    # And that spoke of the AI connecting the two, and of the recording going on while they talk.
    connect_at: datetime | None = None
    knows_connect: bool = True  # False: the migration for it isn't there yet


@dataclass(frozen=True)
class Rung(Ring):
    person: Person
    user: store.User


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _ring(row: dict) -> dict:
    return {
        "id": UUID(row["id"]),
        "created_at": datetime.fromisoformat(row["created_at"]),
        "state": row["state"],
        "attempt_id": row["attempt_id"],
        "checked_at": _time(row.get("checked_at")),
        "timed_call": UUID(row["timed_call"]) if row.get("timed_call") else None,
        "comes": row.get("comes"),
        "told_agent_at": _time(row.get("told_agent_at")),
    }


async def told(person_id: int) -> Told | None:
    """None: the migration isn't there yet, or the person is gone. Then no phone may ring."""
    rows = await store._send("GET", "people", params={"id": f"eq.{person_id}"})
    if not rows or "phone_told_at" not in rows[0]:
        return None
    [row] = rows
    return Told(
        _time(row["phone_told_at"]),
        _time(row.get("timed_told_at")),
        _time(row.get("connect_told_at")),
        "connect_told_at" in row,
    )


def _yes(now: str, timed: bool, connects: bool) -> dict[str, str]:
    """`timed`: the message spoke of calls at set times. That one speaks of a press too. `connects`: it
    said that the AI may connect the two."""
    more = {"timed_told_at": timed, "connect_told_at": connects}
    return {"phone_told_at": now} | {name: now for name, said in more.items() if said}


async def they_agreed(person_id: int, *, timed: bool = False, connects: bool = False) -> None:
    """All in one write and with one time: an older `phone_told_at` doesn't count."""
    now = store._now()
    await store.record_consent(person_id, consent_at=now, **_yes(now, timed, connects))


async def also_by_phone(person_id: int, *, timed: bool = False, connects: bool = False) -> None:
    """For someone with an account. `consent_at` stays: it says when the two were connected."""
    params = {"id": f"eq.{person_id}", "stopped_at": "is.null", "stop_heard_at": "is.null"}
    await store._send("PATCH", "people", params=params, json=_yes(store._now(), timed, connects))


async def claim(
    person_id: int,
    on_day: date,
    timed_call: UUID | None = None,
    comes: str | None = None,
    code: str | None = None,
) -> UUID | None:
    """The one try for this day, or None if it is gone. The database decides, so pressing twice at
    once can't ring twice, nor a press and the timer. `comes`, `code`: of a call that brings the user
    in. No other names them, so that it doesn't need their migration."""
    ring_id = uuid4()
    row = {"id": str(ring_id), "person_id": person_id, "on_day": on_day.isoformat()}
    if timed_call:
        row["timed_call"] = str(timed_call)
    if comes:
        row |= {"comes": comes, "code": code}
    new = await store._add_once("phone_rings", key="person_id,on_day", **row)
    return ring_id if new else None


async def give_back(ring_id: UUID) -> None:
    """Only when nothing was sent to Sarvam."""
    await store._send("DELETE", "phone_rings", params={"id": f"eq.{ring_id}"})


async def placed(ring_id: UUID, attempt_id: str) -> None:
    params = {"id": f"eq.{ring_id}"}
    await store._send("PATCH", "phone_rings", params=params, json={"attempt_id": attempt_id})


async def end(ring_id: UUID, state: str) -> bool:
    """False if we knew before: an ending counts once."""
    params = {"id": f"eq.{ring_id}", "state": "eq.ringing"}
    return bool(await store._send("PATCH", "phone_rings", params=params, json={"state": state}))


async def checked(ring_id: UUID) -> None:
    params = {"id": f"eq.{ring_id}"}
    await store._send("PATCH", "phone_rings", params=params, json={"checked_at": store._now()})


async def was_checked(call_id: UUID) -> bool:
    """`phone_line.take` looks for a stop before anything else, and marks the call as failed when it
    can't. A recap that failed later looks the same, and then we ask once too often."""
    params = {"id": f"eq.{call_id}", "select": "recap"}
    rows = await store._send("GET", "calls", params=params)
    return bool(rows) and rows[0]["recap"] in ("ready", "none")


async def latest(person_id: int) -> Ring | None:
    params = {"person_id": f"eq.{person_id}", "order": "created_at.desc", "limit": 1}
    rows = await store._send("GET", "phone_rings", params=params)
    return Ring(**_ring(rows[0])) if rows else None


async def find(ring_id: UUID) -> Rung | None:
    who = f"people(*,user:users!people_user_id_fkey({store.USER_COLUMNS}))"
    params = {"id": f"eq.{ring_id}", "select": f"*,{who}"}
    rows = await store._send("GET", "phone_rings", params=params)
    if not rows:
        return None
    person = rows[0]["people"]
    user = store._user(person["user"])
    return Rung(**_ring(rows[0]), person=store._pick(Person, person), user=user)


async def they_answered(call_id: UUID, person_id: int, at: datetime) -> bool:
    """A chat like any other, which the user started. False if it is there already."""
    return await store._add_once(
        "calls",
        id=str(call_id),
        person_id=person_id,
        created_at=at.isoformat(),
        ended_at=store._now(),
        outcome="companion",
        recap="writing",
    )
