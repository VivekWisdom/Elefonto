"""What is kept of calls at set times, and what the AI noticed in it. Locked with the user's own key.

Apart from `saved_words` on purpose: no AI reads those, and `/privacy` says so."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from .. import store
from ..core import kept_words, noticed
from ..core.kept_words import Chat, Locked, Unreadable
from ..core.noticed import Read
from . import messages, words


@dataclass(frozen=True)
class Noticed:
    lines: tuple[str, ...]
    made_at: datetime


def _place(person_id: int, user_id: int) -> str:
    return f"noticed:{person_id}:{user_id}"


async def may_keep(user_id: int, person_id: int, began: datetime) -> bool:
    """Not if they are gone, under 18, said that nothing may be written down, or had it deleted since."""
    them = await words.theirs(person_id)
    if them is None or not them.is_adult or them.words_refused_at:
        return False
    deleted = them.words_deleted_at and datetime.fromisoformat(them.words_deleted_at)
    return not (deleted and deleted > began)


async def save(call: store.Call, chat: Chat) -> bool:
    """False: somebody decided otherwise, also in the moment while it was saved."""
    if not await may_keep(call.user.id, call.person.id, call.created_at):
        return False
    key = await messages.key_of(call.user.id, make=True)
    locked = kept_words.lock_chat(key, chat, call.id, call.user.id)
    row = {
        "call_id": str(call.id),
        "user_id": call.user.id,
        "person_id": call.person.id,
        "made_at": call.created_at.isoformat(),
        "nonce": locked.nonce,
        "ciphertext": locked.text,
    }
    await store._add_once("timed_words", key="call_id", **row)
    # The user could read the recap before this, and may have deleted it with all that was said.
    params = {"id": f"eq.{call.id}", "recap": "eq.ready", "select": "id"}
    has_recap = await store._send("GET", "calls", params=params)
    if has_recap and await may_keep(call.user.id, call.person.id, call.created_at):
        return True
    await store._send("DELETE", "timed_words", params={"call_id": f"eq.{call.id}"})
    return False


async def _rows(user_id: int, **more: str) -> list[dict]:
    return await store._send("GET", "timed_words", params={"user_id": f"eq.{user_id}", **more})


def _open(key: bytes, user_id: int, row: dict) -> Read | None:
    locked = Locked(row["nonce"], row["ciphertext"])
    try:
        chat = kept_words.open_chat(key, locked, UUID(row["call_id"]), user_id)
    except Unreadable:
        return None
    return Read(datetime.fromisoformat(row["made_at"]), chat)


async def last_of(user_id: int, person_id: int) -> list[Read]:
    """The newest ones, oldest first."""
    rows = await _rows(
        user_id,
        person_id=f"eq.{person_id}",
        order="made_at.desc",
        limit=str(noticed.NEWEST),
    )
    key = await messages.key_of(user_id) if rows else None
    found = [_open(key, user_id, row) for row in reversed(rows)] if key else []
    return [each for each in found if each]


async def of_call(user_id: int, call_id: UUID) -> Read | None:
    rows = await _rows(user_id, call_id=f"eq.{call_id}")
    key = await messages.key_of(user_id) if rows else None
    return _open(key, user_id, rows[0]) if key else None


async def which_have(user_id: int, person_id: int) -> list[tuple[UUID, datetime]]:
    rows = await _rows(user_id, person_id=f"eq.{person_id}", order="made_at.desc", limit="50")
    return [(UUID(row["call_id"]), datetime.fromisoformat(row["made_at"])) for row in rows]


# --- what was noticed


async def save_noticed(user_id: int, person_id: int, lines: Sequence[str]) -> None:
    """In the place of what was there. Nothing noticed takes the old away too."""
    if not lines:
        await forget_noticed(person_id)
        return
    key = await messages.key_of(user_id, make=True)
    texts = {"lines": json.dumps(list(lines), ensure_ascii=False)}
    locked = kept_words.lock_texts(key, texts, _place(person_id, user_id))
    row = {
        "person_id": person_id,
        "user_id": user_id,
        "made_at": datetime.now(UTC).isoformat(),
        "nonce": locked.nonce,
        "ciphertext": locked.text,
    }
    await store._send(
        "POST",
        "noticed",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "person_id"},
        json=row,
    )


async def are_there(user_id: int, person_id: int, calls: Sequence[Read]) -> bool:
    """Whether the words of all these calls are still kept."""
    left = {at for _, at in await which_have(user_id, person_id)}
    return all(call.at in left for call in calls)


async def read_noticed(user_id: int, person_id: int) -> Noticed | None:
    params = {"user_id": f"eq.{user_id}", "person_id": f"eq.{person_id}"}
    rows = await store._send("GET", "noticed", params=params)
    key = await messages.key_of(user_id) if rows else None
    if not key:
        return None
    locked = Locked(rows[0]["nonce"], rows[0]["ciphertext"])
    try:
        texts = kept_words.open_texts(key, locked, _place(person_id, user_id))
    except Unreadable:
        return None
    lines = tuple(json.loads(texts["lines"]))
    return Noticed(lines, datetime.fromisoformat(rows[0]["made_at"]))


async def forget_noticed(person_id: int) -> None:
    await store._send("DELETE", "noticed", params={"person_id": f"eq.{person_id}"})


# --- deleting. What was noticed came from the words, so it goes with them


async def forget_call(call_id: UUID) -> bool:
    """False if there was nothing."""
    return bool(await store._send("DELETE", "timed_words", params={"call_id": f"eq.{call_id}"}))


async def forget_person(person_id: int) -> None:
    await store._send("DELETE", "timed_words", params={"person_id": f"eq.{person_id}"})
    await forget_noticed(person_id)


async def any_about(person_ids: Sequence[int]) -> bool:
    """Before the migration there is nothing."""
    if not person_ids:
        return False
    rows = f"in.({','.join(map(str, person_ids))})"
    params = {"person_id": rows, "select": "call_id", "limit": "1"}
    try:
        return bool(await store._send("GET", "timed_words", params=params))
    except store.Missing:
        return False


async def forget_theirs(person_id: int) -> None:
    """For someone who has it deleted themselves. `words.forget_theirs` has noted when."""
    try:
        await forget_person(person_id)
    except store.Missing:
        return
