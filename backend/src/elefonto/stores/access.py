"""Which accounts may use the phone line."""

from .. import store


async def emails() -> list[str]:
    params = {
        "phone_access": "is.true",
        "email": "not.is.null",
        "select": "email",
        "order": "email",
    }
    return [row["email"] for row in await store._send("GET", "users", params=params)]


async def change(email: str, *, allowed: bool) -> bool:
    """Whether somebody has signed in with it. A function of the database, because the filter of an
    ordinary request is in its address, and addresses end up in logs."""
    wanted = {"wanted": email, "allowed": allowed}
    return await store._send("POST", "rpc/set_phone_access", json=wanted) is True
