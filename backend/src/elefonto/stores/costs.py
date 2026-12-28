"""What was used, added up by day, account, service and feature. The database does the adding, so that
thousands of users don't mean millions of rows, and no row about one use leaves it."""

from .. import store


async def add(rows: list[dict]) -> None:
    await store._send("POST", "rpc/add_costs", json={"used": rows})


async def forget_old() -> None:
    """Kept for 13 months, so that a month can be compared with the same one a year ago."""
    try:
        await store._send("POST", "rpc/forget_old_costs", json={})
    except store.Missing:
        pass  # before the migration there is nothing
