"""Calls that the AI is having on the phone right now, with someone on the user's list. Never a number,
and nothing that is said."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core.incoming import Via, marked, via_of

LASTS = timedelta(minutes=10)  # the agent ends a call after 5, in case we never hear of its end
KEPT = timedelta(days=1)
# Our row is made while the agent answers, so a bit after the start that Sarvam names.
NOTED_WITHIN = timedelta(seconds=30)
TOO_CLOSE = timedelta(seconds=10)  # calls that began like this can't be told apart by their start


@dataclass(frozen=True)
class Live:
    id: UUID
    person_id: int
    name: str
    started_at: datetime
    join_pressed_at: datetime | None  # the user wants to be put through
    told_agent_at: datetime | None  # the agent was told so
    ended_at: datetime | None


def _still_on() -> dict[str, str]:
    return {"ended_at": "is.null", "started_at": f"gt.{(datetime.now(UTC) - LASTS).isoformat()}"}


async def begin(user_id: int, person_id: int, via: Via) -> UUID:
    row = {"user_id": user_id, "person_id": person_id}
    if via is not Via.FIRST:
        row["id"] = str(marked(uuid4(), via))  # otherwise the database makes one
    return UUID((await store._send("POST", "line_calls", json=row))[0]["id"])


def _live(row: dict) -> Live:
    times = ("started_at", "join_pressed_at", "told_agent_at", "ended_at")
    at = {name: datetime.fromisoformat(row[name]) if row[name] else None for name in times}
    return Live(UUID(row["id"]), row["person_id"], row["people"]["name"], **at)


async def find(user_id: int, live_id: UUID) -> Live | None:
    """Only if it is this user's."""
    params = {"id": f"eq.{live_id}", "user_id": f"eq.{user_id}", "select": "*,people(name)"}
    rows = await store._send("GET", "line_calls", params=params)
    return _live(rows[0]) if rows else None


async def lately(user_id: int) -> list[Live]:
    """Every call to this user that began in the last minutes, also if it is over, newest first."""
    params = {
        "user_id": f"eq.{user_id}",
        "started_at": _still_on()["started_at"],
        "select": "*,people(name)",
        "order": "started_at.desc",
    }
    return [_live(row) for row in await store._send("GET", "line_calls", params=params)]


async def recent(user_id: int, person_id: int, via: Via) -> list[Live]:
    """Every call from this person to that number that can still be going on, and those that just
    ended."""
    params = {
        "user_id": f"eq.{user_id}",
        "person_id": f"eq.{person_id}",
        "started_at": _still_on()["started_at"],
        "select": "*,people(name)",
    }
    calls = [_live(row) for row in await store._send("GET", "line_calls", params=params)]
    return [call for call in calls if via_of(call.id) is via]


def only_one(calls: Sequence[Live]) -> Live | None:
    """The call that is going on, if there can be no doubt which. Anyone can fake a number, and the
    agent tells us only the number, so of two calls neither may be put through."""
    going_on = [call for call in calls if not call.ended_at]
    if len(going_on) != 1:
        return None
    [one] = going_on
    # Of two that began together, the end of the other may have been noted on this one's row.
    near = [call for call in calls if abs(call.started_at - one.started_at) < TOO_CLOSE]
    return one if near == [one] else None


async def press_join(user_id: int, live_id: UUID) -> None:
    params = {"id": f"eq.{live_id}", "user_id": f"eq.{user_id}", "join_pressed_at": "is.null"}
    pressed = {"join_pressed_at": store._now()}
    await store._send("PATCH", "line_calls", params=params | _still_on(), json=pressed)


async def tell_agent(live_id: UUID) -> bool:
    """True once for each press. The database decides, so two at once can't both get it."""
    params = {"id": f"eq.{live_id}", "join_pressed_at": "not.is.null", "told_agent_at": "is.null"}
    told = {"told_agent_at": store._now()}
    return bool(await store._send("PATCH", "line_calls", params=params | _still_on(), json=told))


async def needs_help(user_id: int, person_id: int, since: datetime, via: Via) -> UUID | None:
    """The latest alert that they were told to call 112, if there is one since then from a call to
    that number."""
    params = {
        "user_id": f"eq.{user_id}",
        "person_id": f"eq.{person_id}",
        "created_at": f"gte.{since.isoformat()}",
        "select": "call_id",
        "order": "created_at.desc",
    }
    alerts = [
        UUID(row["call_id"]) for row in await store._send("GET", "help_alerts", params=params)
    ]
    return next((each for each in alerts if via_of(each) is via), None)


async def end(person_ids: Sequence[int], at: datetime | None, via: Via) -> int | None:
    """The call to that number that Sarvam says started at that time is over. Whose it was, if it was
    still going on for us. Only the nearest one ends: they may have rung again before we heard of the
    first."""
    params = {"person_id": f"in.({','.join(map(str, person_ids))})", "select": "id,started_at"}
    if at is None:
        rows = await _of(via, params | _still_on())
        if len(rows) != 1:
            return None  # the others end by themselves after LASTS
    else:
        # Also the ended ones, because the same end can be delivered twice.
        params["started_at"] = f"gte.{(at - NOTED_WITHIN).isoformat()}"
        rows = await _of(via, params)

    def away(row: dict) -> timedelta:
        return abs(datetime.fromisoformat(row["started_at"]) - at) if at else timedelta()

    nearest = min(rows, key=away, default=None)
    if nearest is None or away(nearest) > NOTED_WITHIN:
        return None
    params = {"id": f"eq.{nearest['id']}", "ended_at": "is.null"}
    ended = {"ended_at": store._now()}
    done = await store._send("PATCH", "line_calls", params=params, json=ended)
    return done[0]["person_id"] if done else None


async def _of(via: Via, params: dict) -> list[dict]:
    rows = await store._send("GET", "line_calls", params=params)
    return [row for row in rows if via_of(UUID(row["id"])) is via]


async def forget_old() -> None:
    before = (datetime.now(UTC) - KEPT).isoformat()
    await store._send("DELETE", "line_calls", params={"started_at": f"lt.{before}"})
