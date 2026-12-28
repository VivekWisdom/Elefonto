"""Which accounts may use the phone line."""

from .. import store


async def change(email: str, *, allowed: bool) -> bool:
    """Whether somebody has signed in with it. A function of the database, because the filter of an
    ordinary request is in its address, and addresses end up in logs."""
    wanted = {"wanted": email, "allowed": allowed}
    return await store._send("POST", "rpc/set_phone_access", json=wanted) is True
