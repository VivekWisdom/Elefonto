"""Texts between two connected accounts. Each has their own copy, locked with their own key.

No AI and no check reads them, and nothing here logs one. Only `api/direct_texts.py` and the chat
use this table, and a test looks for others. Writing puts a row into the other one's space, as a
call does. Everything else asks only for the user's own rows.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core import chat, kept_words
from ..core.kept_words import Locked, Unreadable
from .messages import LATELY, key_of

_OWN = "id,mine,created_at,nonce,ciphertext"
# The database gives a text its time before others can see it, so one can turn up a little late.
LATE = timedelta(seconds=10)
AT_ONCE = 100  # new ones in one answer


@dataclass(frozen=True)
class Side:
    """Whose space, and which row there is about the other one."""

    user_id: int
    person_id: int


def _place(row_id: UUID | str, user_id: int) -> str:
    return f"text:{row_id}:{user_id}"


def opened(row: dict, user_id: int, key: bytes | None) -> dict:
    locked = Locked(row["nonce"], row["ciphertext"])
    try:
        if key is None:
            raise Unreadable
        texts = kept_words.open_texts(key, locked, _place(row["id"], user_id))
    except Unreadable:
        raise store.StoreError("a text can't be opened") from None
    return {name: row[name] for name in ("id", "mine", "created_at")} | texts


async def add(sender: Side, other: Side, text_id: UUID, text: str) -> bool:
    """Both copies at once, or none. False if the other one had it already: then it was sent twice."""
    keys = await asyncio.gather(*(key_of(side.user_id, make=True) for side in (sender, other)))
    rows = []
    for side, key in zip((sender, other), keys, strict=True):
        row_id = uuid4()
        locked = kept_words.lock_texts(key, {"text": text}, _place(row_id, side.user_id))
        rows.append(
            {
                "id": str(row_id),
                "person_id": side.person_id,
                "text_id": str(text_id),
                "mine": side is sender,
                "nonce": locked.nonce,
                "ciphertext": locked.text,
            }
        )
    added = await store._send(
        "POST",
        "direct_texts",
        prefer="resolution=ignore-duplicates",
        params={"on_conflict": "person_id,text_id,mine"},
        json=rows,
    )
    return any(not row["mine"] for row in added)


async def _rows(person_id: int, **more) -> list[dict]:
    params = {"person_id": f"eq.{person_id}", "select": _OWN} | more
    return await store._send("GET", "direct_texts", params=params)


async def sent(me: Side, text_id: UUID) -> dict | None:
    """The user's own copy of what they sent."""
    rows = await _rows(me.person_id, text_id=f"eq.{text_id}", mine="is.true")
    return opened(rows[0], me.user_id, await key_of(me.user_id)) if rows else None


async def before(person_id: int, when: datetime | None) -> list[dict]:
    """The newest ones, or those before a moment, still locked. Newest first."""
    more = {"created_at": f"lt.{when.isoformat()}"} if when else {}
    return await _rows(person_id, order="created_at.desc", limit=chat.PAGE + 1, **more)


async def since(me: Side, when: datetime | None) -> list[dict]:
    """What is new for an open page, oldest first. Some of it the page may have already."""
    more = {"created_at": f"gt.{(when - LATE).isoformat()}"} if when else {}
    rows = await _rows(me.person_id, order="created_at.asc", limit=AT_ONCE, **more)
    key = await key_of(me.user_id) if rows else None
    return [opened(row, me.user_id, key) for row in rows]


async def forget(person_id: int, row_id: UUID) -> None:
    """The user's own copy. The other one keeps theirs."""
    params = {"id": f"eq.{row_id}", "person_id": f"eq.{person_id}"}
    await store._send("DELETE", "direct_texts", params=params)


async def forget_all(person_id: int) -> None:
    await store._send("DELETE", "direct_texts", params={"person_id": f"eq.{person_id}"})


async def wrote_lately(user_id: int) -> list[dict]:
    """The people whose text is the last thing between the two of them, for Today."""
    params = {
        "people.user_id": f"eq.{user_id}",
        "created_at": f"gt.{(datetime.now(UTC) - LATELY).isoformat()}",
        "select": "mine,created_at,people!inner(id,name,last_talked_at)",
        "order": "created_at.desc",
    }
    newest: dict[int, dict] = {}
    for row in await store._send("GET", "direct_texts", params=params):
        newest.setdefault(row["people"]["id"], row)

    def waits(row: dict) -> bool:
        talked = row["people"]["last_talked_at"]
        since = datetime.fromisoformat(row["created_at"])
        return not row["mine"] and not (talked and datetime.fromisoformat(talked) > since)

    return [row["people"] for row in newest.values() if waits(row)]
