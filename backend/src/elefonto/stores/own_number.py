"""The user's own number, for a call that comes to their phone. Locked with their own key, opened only
for such a call, and shown back only as its last four digits."""

from .. import store
from ..core import incoming, kept_words
from ..core.kept_words import Locked, Unreadable
from . import messages


def _place(user_id: int) -> str:
    return f"own-phone:{user_id}"


async def save(user_id: int, phone: str) -> None:
    key = await messages.key_of(user_id, make=True)
    found = kept_words.lock_texts(key, {"phone": phone}, _place(user_id))
    await _set(user_id, found.nonce, found.text)


async def remove(user_id: int) -> None:
    await _set(user_id, None, None)


async def _set(user_id: int, nonce: str | None, text: str | None) -> None:
    row = {"own_phone_nonce": nonce, "own_phone_locked": text}
    await store._send("PATCH", "users", params={"id": f"eq.{user_id}"}, json=row)


async def of(user_id: int) -> str | None:
    if not kept_words.has_key():
        return None
    rows = await store._send("GET", "users", params={"id": f"eq.{user_id}"})
    if not rows or not rows[0].get("own_phone_locked"):  # nor before the migration
        return None
    if not (key := await messages.key_of(user_id)):
        return None
    try:
        found = Locked(rows[0]["own_phone_nonce"], rows[0]["own_phone_locked"])
        return kept_words.open_texts(key, found, _place(user_id))["phone"]
    except Unreadable:
        return None


async def ending(user_id: int) -> str | None:
    phone = await of(user_id)
    return incoming.ending(phone) if phone else None
