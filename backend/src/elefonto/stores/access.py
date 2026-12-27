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
    """Whether somebody has signed in with it. It is kept in small letters, as in `sign_in.py`."""
    params = {"email": f"eq.{email}", "auth_user_id": "not.is.null", "select": "id"}
    return bool(await store._send("PATCH", "users", params=params, json={"phone_access": allowed}))
