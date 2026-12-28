"""The most that the service may cost in a day, and how much of it is used. The database adds it up."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from .. import store
from .costs import priced

EVERYONE, EACH = WHOSE = ("everyone", "each")  # together, and one account
TRY_AGAIN = timedelta(minutes=1)  # after a notification that reached nobody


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
    # Turned into what we count with here, so that a strange answer fails now and not in a call.
    everyone, each = (None if found[one] is None else int(found[one]) for one in WHOSE)
    over = frozenset(int(one) for one in found["over"])
    return Kept(everyone, each, date.fromisoformat(found["day"]), float(found["spent"]), over)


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
        json=row | {"told_on": None, "told_percent": None, "tell_after": None},
    )


async def news() -> int:
    """80 or 100, once a day each, when everyone together has used that much of the amount. Else 0."""
    return await store._send("POST", "rpc/news_of_daily_limit", json={"prices": priced()})


async def not_told(percent: int, day: date) -> None:
    """Take back that the owner was told: nobody was reached. Only this mark and only of this day, so
    never one that somebody else has made since."""
    params = {
        "whose": f"eq.{EVERYONE}",
        "told_on": f"eq.{day.isoformat()}",
        "told_percent": f"eq.{percent}",
    }
    again = (datetime.now(UTC) + TRY_AGAIN).isoformat()
    row = {"told_on": None, "told_percent": None, "tell_after": again}
    await store._send("PATCH", "daily_limits", params=params, json=row)
