"""The long-call alert: whose phone watches, whom they chose, and the calls of the last day. Never a
number, a name from the call or an app: the phone keeps those to itself."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from .. import store
from ..core import long_call
from ..core.rules import Person


@dataclass(frozen=True)
class LongCall:
    id: UUID
    user_id: int
    started_at: datetime
    created_at: datetime
    heard_at: datetime
    again_at: datetime | None
    ended_at: datetime | None
    fine_at: datetime | None


_TIMES = ("started_at", "created_at", "heard_at", "again_at", "ended_at", "fine_at")


def _call(row: dict) -> LongCall:
    at = {name: datetime.fromisoformat(row[name]) if row[name] else None for name in _TIMES}
    return LongCall(UUID(str(row["id"])), row["user_id"], **at)


def _today() -> str:
    """A row can wait for the clean-up a little longer than the day. Nobody sees it then."""
    return f"gt.{(datetime.now(UTC) - long_call.KEPT).isoformat()}"


# --- the switch


async def switch_on(user_id: int, session_key: str, key_hash: str) -> None:
    """On this phone. Another one that watched before stops."""
    await switch_off(user_id)
    row = {"user_id": user_id, "session_key": session_key, "key_hash": key_hash}
    await store._send("POST", "long_call_watches", json=row)


async def switch_off(user_id: int) -> None:
    await store._send("DELETE", "long_call_watches", params={"user_id": f"eq.{user_id}"})


async def is_watched(user_id: int) -> bool:
    params = {
        "user_id": f"eq.{user_id}",
        "select": "user_id,sessions!inner(expires_at)",
        "sessions.expires_at": f"gt.{store._now()}",
    }
    return bool(await store._send("GET", "long_call_watches", params=params))


async def whose_phone(key_hash: str) -> store.User | None:
    params = {
        "key_hash": f"eq.{key_hash}",
        "select": f"sessions!inner(expires_at),user:users({store.USER_COLUMNS})",
        "sessions.expires_at": f"gt.{store._now()}",
    }
    rows = await store._send("GET", "long_call_watches", params=params)
    user = store._user(rows[0]["user"]) if rows else None
    return None if user and user.expired else user


# --- who is told


async def linked(user_id: int) -> list[Person]:
    """The user's own people who have an account, as far as the user's own rows tell."""
    params = {
        "user_id": f"eq.{user_id}",
        "linked_user_id": "not.is.null",
        "stopped_at": "is.null",
        "order": "id",
    }
    return [store._pick(Person, row) for row in await store._send("GET", "people", params=params)]


async def chosen(user_id: int) -> list[Person]:
    """Of the user's own people. Only a choice made since the two were connected, so that ending it
    and connecting again doesn't bring an old one back."""
    params = {
        "people.user_id": f"eq.{user_id}",
        "select": "chosen_at,people!inner(*)",
        "order": "person_id",
    }
    rows = await store._send("GET", "long_call_people", params=params)
    return [
        store._pick(Person, row["people"])
        for row in rows
        if row["people"]["consent_at"]
        and datetime.fromisoformat(row["chosen_at"])
        >= datetime.fromisoformat(row["people"]["consent_at"])
    ]


async def choose(every_id: Collection[int], person_ids: Collection[int]) -> None:
    """`every_id`: all of the user's own people, whose choice this replaces."""
    if every_id:
        params = {"person_id": f"in.({','.join(map(str, every_id))})"}
        await store._send("DELETE", "long_call_people", params=params)
    if person_ids:
        now = store._now()
        rows = [{"person_id": each, "chosen_at": now} for each in person_ids]
        await store._send("POST", "long_call_people", json=rows)


# --- the calls


async def begin(call_id: UUID, user_id: int, started_at: datetime) -> bool:
    """False if we have it already. The database decides, so two at once can't both begin it."""
    return await store._add_once(
        "long_calls",
        id=str(call_id),
        user_id=user_id,
        started_at=started_at.isoformat(),
        heard_at=store._now(),
    )


async def too_many(user_id: int) -> bool:
    """Counted here and not in `usage`, whose rows stay: nobody needs to know next month that there
    was such a call."""
    params = {
        "user_id": f"eq.{user_id}",
        "created_at": _today(),
        "select": "id",
        "limit": long_call.MOST_A_DAY + 1,
    }
    return len(await store._send("GET", "long_calls", params=params)) > long_call.MOST_A_DAY


async def forget(call_id: UUID) -> None:
    await store._send("DELETE", "long_calls", params={"id": f"eq.{call_id}"})


async def forget_all(user_id: int) -> None:
    await store._send("DELETE", "long_calls", params={"user_id": f"eq.{user_id}"})


async def find(user_id: int, call_id: UUID) -> LongCall | None:
    """The user's own call."""
    params = {"id": f"eq.{call_id}", "user_id": f"eq.{user_id}", "created_at": _today()}
    rows = await store._send("GET", "long_calls", params=params)
    return _call(rows[0]) if rows else None


async def heard(call_id: UUID, *, ended_at: datetime | None) -> None:
    """The phone said that it goes on, or that it is over. It can go on again after a short break."""
    params = {"id": f"eq.{call_id}", "fine_at": "is.null"}
    values = {"heard_at": store._now(), "ended_at": ended_at and ended_at.isoformat()}
    await store._send("PATCH", "long_calls", params=params, json=values)


async def _once(call_id: UUID, column: str, **only_if: str) -> bool:
    params = {"id": f"eq.{call_id}", column: "is.null"} | only_if
    row = {column: store._now()}
    return bool(await store._send("PATCH", "long_calls", params=params, json=row))


async def tell_again(call_id: UUID) -> bool:
    """True once."""
    return await _once(call_id, "again_at", fine_at="is.null")


async def say_fine(call_id: UUID) -> bool:
    """True once."""
    return await _once(call_id, "fine_at")


async def rows_told(call_id: UUID) -> set[int]:
    """The rows of `note_told`."""
    params = {"call_id": f"eq.{call_id}", "select": "person_id"}
    rows = await store._send("GET", "long_calls_told", params=params)
    return {row["person_id"] for row in rows}


async def note_told(call_id: UUID, their_rows: Collection[int]) -> None:
    """`their_rows`: for each one who is told, their own row about the user."""
    if their_rows:
        rows = [{"call_id": str(call_id), "person_id": each} for each in their_rows]
        await store._send(
            "POST",
            "long_calls_told",
            prefer="resolution=ignore-duplicates",
            params={"on_conflict": "call_id,person_id"},
            json=rows,
        )


async def lately(user_id: int) -> list[LongCall]:
    """The user's own calls that somebody was told of, newest first."""
    params = {"user_id": f"eq.{user_id}", "created_at": _today(), "order": "created_at.desc"}
    return [_call(row) for row in await store._send("GET", "long_calls", params=params)]


async def told_to(user_id: int, call_id: UUID | None = None) -> list[tuple[LongCall, Person]]:
    """What this user was told of others, with their own row about each."""
    params = {
        "people.user_id": f"eq.{user_id}",
        "long_calls.created_at": _today(),
        "select": "call_id,people!inner(*),long_calls!inner(*)",
    }
    if call_id:
        params["call_id"] = f"eq.{call_id}"
    rows = await store._send("GET", "long_calls_told", params=params)
    found = [(_call(row["long_calls"]), store._pick(Person, row["people"])) for row in rows]
    return sorted(found, key=lambda one: one[0].started_at, reverse=True)


async def forget_old() -> None:
    before = (datetime.now(UTC) - long_call.KEPT).isoformat()
    await store._send("DELETE", "long_calls", params={"created_at": f"lt.{before}"})
