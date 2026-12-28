"""What was used, added up by day, account, service and feature. The database does the adding, so that
thousands of users don't mean millions of rows, and no row about one use leaves it."""

from datetime import datetime

from .. import store
from ..core.prices import prices

CLEAN_UP = "clean_up"


async def add(rows: list[dict]) -> None:
    await store._send("POST", "rpc/add_costs", json={"used": rows})


def priced() -> list[dict]:
    """The prices of today, for the sums that the database makes."""
    return [
        {"service": service, "unit": unit, "price": float(price)}
        for (service, unit), price in prices().items()
    ]


async def read(who: int | None = None) -> dict:
    """The sums of everything, or of one account."""
    return await store._send("POST", "rpc/read_costs", json={"prices": priced(), "who": who})


async def read_overview() -> dict:
    return await store._send("POST", "rpc/read_overview", json={"prices": priced()})


async def seen(user_id: int) -> None:
    """They used the app today. The database writes it once a day, and only the day."""
    await store._send("POST", "rpc/used_today", json={"who": user_id})


async def forget_old() -> None:
    """Kept for 13 months, so that a month can be compared with the same one a year ago."""
    try:
        await store._send("POST", "rpc/forget_old_costs", json={})
    except store.Missing:
        pass  # before the migration there is nothing


async def ran(what: str) -> None:
    """That something which runs by itself has just run, for the admin page."""
    try:
        await store._send(
            "POST",
            "last_runs",
            prefer="resolution=merge-duplicates",
            params={"on_conflict": "what"},
            json={"what": what, "at": store._now()},
        )
    except store.Missing:
        pass


async def last_run(what: str) -> datetime | None:
    params = {"what": f"eq.{what}", "select": "at"}
    rows = await store._send("GET", "last_runs", params=params)
    return datetime.fromisoformat(rows[0]["at"]) if rows else None
