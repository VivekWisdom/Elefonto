"""Spaces with an account that nobody opens any more (`core/unused.py`). Only days and counts are read here,
never a name or anything from inside a space."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date

from .. import store

PAGE = 200
_COLUMNS = "id,last_used_on,unused_told_on,unused_reminded,unused_reminded_on"
# The owner, and whoever may use the phone line, are never meant.
MEANT = {"auth_user_id": "not.is.null", "is_owner": "is.false", "phone_access": "is.false"}


@dataclass(frozen=True)
class Space:
    user_id: int
    last_used_on: date
    told_on: date
    reminded: int
    reminded_on: date | None


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


async def was_told(user_id: int) -> bool:
    params = {"id": f"eq.{user_id}", "select": "unused_told_on"}
    rows = await store._send("GET", "users", params=params)
    return bool(rows and rows[0]["unused_told_on"])


async def tell(user_id: int, today: date) -> None:
    """Only the first time counts."""
    params = {"id": f"eq.{user_id}", "unused_told_on": "is.null"} | MEANT
    await store._send("PATCH", "users", params=params, json={"unused_told_on": today.isoformat()})


async def anyone_since(day: date) -> bool:
    params = {"last_used_on": f"gte.{day}", "select": "id", "limit": 1}
    return bool(await store._send("GET", "users", params=params))


async def not_used_since(day: date) -> AsyncIterator[Space]:
    """Everyone who was told and whose last day is that one or an earlier one."""
    after = 0
    while True:
        params = MEANT | {
            "unused_told_on": "not.is.null",
            "last_used_on": f"lte.{day}",
            "id": f"gt.{after}",
            "select": _COLUMNS,
            "order": "id",
            "limit": PAGE,
        }
        rows = await store._send("GET", "users", params=params)
        for row in rows:
            yield Space(
                row["id"],
                date.fromisoformat(row["last_used_on"]),
                date.fromisoformat(row["unused_told_on"]),
                row["unused_reminded"],
                _day(row["unused_reminded_on"]),
            )
        if len(rows) < PAGE:
            return
        after = rows[-1]["id"]


def _as_read(space: Space) -> dict:
    """Matches only while they haven't come back, and nobody else has gone on with it."""
    return MEANT | {
        "id": f"eq.{space.user_id}",
        "last_used_on": f"eq.{space.last_used_on}",
        "unused_reminded": f"eq.{space.reminded}",
    }


async def remind(space: Space, today: date) -> bool:
    """Written down before it is sent. False: they have come back meanwhile."""
    values = {"unused_reminded_on": today.isoformat()}
    # An old reminder from before their last day counts no more.
    valid = space.reminded_on is not None and space.reminded_on > space.last_used_on
    values["unused_reminded"] = space.reminded + 1 if valid else 1
    params = _as_read(space)
    return bool(
        await store._send(
            "PATCH", "users", prefer="return=representation", params=params, json=values
        )
    )


async def still_unused(space: Space) -> bool:
    params = _as_read(space) | {"select": "id"}
    return bool(await store._send("GET", "users", params=params))


async def _any(table: str, **params) -> list[dict]:
    try:
        return await store._send("GET", table, params=params)
    except store.Missing:
        return []  # its migration isn't there, so nobody has any


async def held(user_id: int, today: date) -> bool:
    """Whether something is still to come, or paid for: a call that the AI makes by itself, a reminder for a
    day ahead, minutes they bought, or a phone that tells the family of long calls without this app being
    opened. An old reminder that repeats holds nothing: it rings nobody."""
    whose = {"people.user_id": f"eq.{user_id}", "select": "id,people!inner(id)", "limit": 1}
    if await _any("timed_calls", next_at="not.is.null", **whose):
        return True
    if await _any("reminders", on_date=f"gte.{today}", **whose):
        return True
    if await _any("long_call_watches", user_id=f"eq.{user_id}", select="user_id", limit=1):
        return True
    bought = await _any(
        "phone_minutes",
        user_id=f"eq.{user_id}",
        payment="not.is.null",
        ends_at=f"gt.{store._now()}",
        select="seconds,used,taken",
    )
    return any(one["used"] + one["taken"] < one["seconds"] for one in bought)


async def count() -> dict[str, int]:
    """For the admin page. Never who."""
    asked = {
        "first": {"unused_reminded": "eq.1"},
        "second": {"unused_reminded": "eq.2"},
        "not_told": {"unused_told_on": "is.null"},
    }
    return {
        name: await store._count("users", MEANT | params | {"select": "id"})
        for name, params in asked.items()
    }
