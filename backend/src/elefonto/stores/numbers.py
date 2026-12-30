"""The number of someone whose ordinary phone the AI may ring, locked with the user's own key, so that
the user types it once. Only the server opens it, to ring them. No answer and no log ever has it."""

from .. import store
from ..core import kept_words
from ..core.kept_words import Locked, Unreadable
from . import messages


def _place(user_id: int, phone_key: str) -> str:
    return f"phone:{user_id}:{phone_key}"


async def locked(user_id: int, phone: str, phone_key: str) -> dict[str, str]:
    """For the same write that saves `phone_key`: the database lets go of it with any other."""
    key = await messages.key_of(user_id, make=True)
    found = kept_words.lock_texts(key, {"phone": phone}, _place(user_id, phone_key))
    return {"phone_nonce": found.nonce, "phone_locked": found.text}


async def _row(user_id: int, person_id: int) -> dict | None:
    params = {"id": f"eq.{person_id}", "user_id": f"eq.{user_id}"}
    rows = await store._send("GET", "people", params=params)
    return rows[0] if rows and rows[0].get("phone_locked") else None  # none before the migration


async def has(user_id: int, person_id: int) -> bool:
    return await of(user_id, person_id) is not None


async def of(user_id: int, person_id: int) -> str | None:
    """None: it was never kept, it went with a stop, or it can't be opened. Then the user types it."""
    if not kept_words.has_key() or not (row := await _row(user_id, person_id)):
        return None
    if row["stopped_at"] or not (key := await messages.key_of(user_id)):
        return None
    try:
        found = Locked(row["phone_nonce"], row["phone_locked"])
        return kept_words.open_texts(key, found, _place(user_id, row["phone_key"]))["phone"]
    except Unreadable:
        return None
