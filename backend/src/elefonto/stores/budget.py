"""The most that the service may cost in a day, and how much of it is used. The database adds it up."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from .. import store
from .costs import priced

EVERYONE, EACH = WHOSE = ("everyone", "each")  # together, and one account


@dataclass(frozen=True)
class Kept:
    """In whole rupees. None: no limit."""

    everyone: int | None = None
    each: int | None = None
    day: date | None = None  # the one in India that the rest is about
    spent: float = 0  # by everyone together, as our own estimate
    over: frozenset[int] = frozenset()  # accounts that have reached the amount for each


async def read() -> Kept:
    found = await store._send("POST", "rpc/read_daily_limits", json={"prices": priced()})
    return Kept(
        found["everyone"],
        found["each"],
        date.fromisoformat(found["day"]),
        found["spent"],
        frozenset(found["over"]),
    )


async def limits() -> Mapping[str, int | None]:
    """What is set, without adding anything up."""
    rows = await store._send("GET", "daily_limits", params={"select": "whose,rupees"})
    return dict.fromkeys(WHOSE) | {row["whose"]: row["rupees"] for row in rows}


async def change(whose: str, rupees: int | None) -> None:
    if rupees is None:
        await store._send("DELETE", "daily_limits", params={"whose": f"eq.{whose}"})
        return
    # A new amount is new, also when the owner was told today that the old one was used up.
    row = {"whose": whose, "rupees": rupees, "changed_at": store._now()}
    await store._send(
        "POST",
        "daily_limits",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "whose"},
        json=row | {"told_on": None, "told_percent": None},
    )


async def news() -> int:
    """80 or 100, once a day each, when everyone together has used that much of the amount. Else 0."""
    return await store._send("POST", "rpc/news_of_daily_limit", json={"prices": priced()})
