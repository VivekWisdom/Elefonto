"""Calls that the AI is having on the phone right now, with someone on the user's list. Never a number,
and nothing that is said."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from .. import store

LASTS = timedelta(minutes=10)  # the agent ends a call after 5, in case we never hear of its end
KEPT = timedelta(days=1)
# Our row is made while the agent answers, so a bit after the start that Sarvam names. If they ring
# again at once, the end of the first call must not end the second.
NOTED_WITHIN = timedelta(seconds=30)


@dataclass(frozen=True)
class Live:
    person_id: int
    name: str
    started_at: datetime
    join_pressed_at: datetime | None  # the user wants to be put through
    told_agent_at: datetime | None  # the agent was told so
    ended_at: datetime | None


def _still_on() -> dict[str, str]:
    return {"ended_at": "is.null", "started_at": f"gt.{(datetime.now(UTC) - LASTS).isoformat()}"}


async def begin(user_id: int, person_id: int) -> UUID:
    """Someone has one call at a time, so a press for an earlier one can't count for this one."""
    earlier = {"person_id": f"eq.{person_id}", "ended_at": "is.null"}
    await store._send("PATCH", "line_calls", params=earlier, json={"ended_at": store._now()})
    row = {"user_id": user_id, "person_id": person_id}
    return UUID((await store._send("POST", "line_calls", json=row))[0]["id"])


async def find(user_id: int, live_id: UUID) -> Live | None:
    """Only if it is this user's."""
    params = {"id": f"eq.{live_id}", "user_id": f"eq.{user_id}", "select": "*,people(name)"}
    rows = await store._send("GET", "line_calls", params=params)
    if not rows:
        return None
    times = ("started_at", "join_pressed_at", "told_agent_at", "ended_at")
    at = {name: datetime.fromisoformat(rows[0][name]) if rows[0][name] else None for name in times}
    return Live(person_id=rows[0]["person_id"], name=rows[0]["people"]["name"], **at)


async def press_join(user_id: int, live_id: UUID) -> None:
    params = {"id": f"eq.{live_id}", "user_id": f"eq.{user_id}", "join_pressed_at": "is.null"}
    pressed = {"join_pressed_at": store._now()}
    await store._send("PATCH", "line_calls", params=params | _still_on(), json=pressed)


def _pressed(user_id: int, person_id: int) -> dict[str, str]:
    return _still_on() | {
        "user_id": f"eq.{user_id}",
        "person_id": f"eq.{person_id}",
        "join_pressed_at": "not.is.null",
        "told_agent_at": "is.null",
    }


async def pressed_since(user_id: int, person_id: int) -> datetime | None:
    """When the call started for which the user pressed Join, if the agent doesn't know it yet."""
    params = _pressed(user_id, person_id) | {"select": "started_at"}
    rows = await store._send("GET", "line_calls", params=params)
    return datetime.fromisoformat(rows[0]["started_at"]) if rows else None


async def tell_agent(user_id: int, person_id: int) -> bool:
    """True once for each press. The database decides, so two at once can't both get it."""
    params, told = _pressed(user_id, person_id), {"told_agent_at": store._now()}
    return bool(await store._send("PATCH", "line_calls", params=params, json=told))


async def needs_help(user_id: int, person_id: int, since: datetime) -> bool:
    """Whether the agent has told them to call 112 since then."""
    params = {
        "user_id": f"eq.{user_id}",
        "person_id": f"eq.{person_id}",
        "created_at": f"gte.{since.isoformat()}",
        "select": "call_id",
    }
    return bool(await store._send("GET", "help_alerts", params=params))


async def end(person_ids: Sequence[int], at: datetime) -> None:
    """The call that started at that time is over."""
    params = {
        "person_id": f"in.({','.join(map(str, person_ids))})",
        "ended_at": "is.null",
        "started_at": f"lte.{(at + NOTED_WITHIN).isoformat()}",
    }
    await store._send("PATCH", "line_calls", params=params, json={"ended_at": store._now()})


async def forget_old() -> None:
    before = (datetime.now(UTC) - KEPT).isoformat()
    await store._send("DELETE", "line_calls", params={"started_at": f"lt.{before}"})
