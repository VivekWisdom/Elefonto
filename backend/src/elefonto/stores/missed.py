"""Missed calls from people on a user's list: whose list, who, and when. One row for each person, however
often they ring. Never a number, and nothing about anyone who is on no list."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from .. import store
from ..core.missed import KEPT, TOLD_AGAIN_AFTER
from . import line
from .line import Reached


@dataclass(frozen=True)
class Missed:
    id: UUID
    person_id: int
    name: str
    at: datetime


async def on_lists(phone_key: str) -> list[Reached]:
    """Everyone who has this number on their list and may use this at all. A space that ends by itself
    is left out here already, so it can't take up the limit."""
    return await line.having(phone_key, **{"user.expires_at": "is.null"})


async def they_rang(found: Sequence[Reached]) -> dict[int, UUID]:
    """The row of each, by the ID of the person. A later call only moves its time on."""
    now = store._now()
    rows = await store._send(
        "POST",
        "missed_calls",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "person_id"},
        json=[{"user_id": one.user.id, "person_id": one.person.id, "at": now} for one in found],
    )
    return {row["person_id"]: UUID(row["id"]) for row in rows}


async def may_tell(missed_id: UUID) -> bool:
    """True once in ten minutes. The database decides, so two calls at once can't both get it."""
    before = (datetime.now(UTC) - TOLD_AGAIN_AFTER).isoformat()
    params = {"id": f"eq.{missed_id}", "or": f'(told_at.is.null,told_at.lt."{before}")'}
    told = {"told_at": store._now()}
    return bool(await store._send("PATCH", "missed_calls", params=params, json=told))


async def of_user(user_id: int) -> list[Missed]:
    """Newest first, until the two have talked."""
    params = {
        "user_id": f"eq.{user_id}",
        "at": f"gt.{(datetime.now(UTC) - KEPT).isoformat()}",
        "select": "id,person_id,at,people(name,last_talked_at)",
        "order": "at.desc",
    }
    found = []
    for row in await store._send("GET", "missed_calls", params=params):
        who, at = row["people"], datetime.fromisoformat(row["at"])
        talked = who["last_talked_at"]
        if not talked or datetime.fromisoformat(talked) < at:
            found.append(Missed(UUID(row["id"]), row["person_id"], who["name"], at))
    return found


async def forget(user_id: int, missed_id: UUID) -> None:
    """Only if it is this user's."""
    params = {"id": f"eq.{missed_id}", "user_id": f"eq.{user_id}"}
    await store._send("DELETE", "missed_calls", params=params)


async def forget_old() -> None:
    """The daily clean-up, also once this is switched off. Before the migration there is nothing. Those
    who have talked since are gone already: the database sees to that."""
    before = (datetime.now(UTC) - KEPT).isoformat()
    try:
        await store._send("DELETE", "missed_calls", params={"at": f"lt.{before}"})
    except store.Missing:
        return
