"""Texts between two connected accounts. Each has their own copy, locked with their own key.

No AI and no check reads them, and nothing here logs one. Only `api/direct_texts.py` and the chat
use this table, and a test looks for others. Writing puts a row into the other one's space, as a
call does. Everything else asks only for the user's own rows.
"""

import asyncio
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core import chat, kept_words
from ..core.kept_words import Locked, Unreadable
from .messages import key_of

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


def shown(row: dict, user_id: int, key: bytes | None) -> dict:
    """One that can't be opened stands there empty and marked. It hides none of the others."""
    try:
        return opened(row, user_id, key)
    except store.StoreError:
        return {name: row[name] for name in ("id", "mine", "created_at")} | chat.BROKEN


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
    return shown(rows[0], me.user_id, await key_of(me.user_id)) if rows else None


async def theirs(me: Side, row_id: UUID) -> dict | None:
    """One that the other one wrote, from the user's own copy. It may be one that can't be opened."""
    rows = await _rows(me.person_id, id=f"eq.{row_id}", mine="is.false")
    return shown(rows[0], me.user_id, await key_of(me.user_id)) if rows else None


async def before(person_id: int, when: datetime | None) -> list[dict]:
    """The newest ones, or those before a moment, still locked. Newest first."""
    more = {"created_at": f"lt.{when.isoformat()}"} if when else {}
    return await _rows(person_id, order="created_at.desc", limit=chat.PAGE + 1, **more)


async def since(me: Side, when: datetime | None, have: Collection[UUID] = ()) -> list[dict]:
    """What is new for an open page, oldest first. It names what it has already, or else the last
    text and the key would be read again every time."""
    more = {"created_at": f"gt.{(when - LATE).isoformat()}"} if when else {}
    if have:
        more["id"] = f"not.in.({','.join(map(str, have))})"
    rows = await _rows(me.person_id, order="created_at.asc", limit=AT_ONCE, **more)
    key = await key_of(me.user_id) if rows else None
    return [shown(row, me.user_id, key) for row in rows]


async def saw(person_id: int, ids: Collection[UUID]) -> None:
    """The user's own chat showed these. Only what the other one wrote, in the user's own rows: the
    other one's copy says nothing of it."""
    params = {
        "id": f"in.({','.join(map(str, ids))})",
        "person_id": f"eq.{person_id}",
        "mine": "is.false",
        "seen_at": "is.null",
        "select": "id",
    }
    await store._send("PATCH", "direct_texts", params=params, json={"seen_at": store._now()})


async def forget(person_id: int, row_id: UUID) -> None:
    """The user's own copy. The other one keeps theirs."""
    params = {"id": f"eq.{row_id}", "person_id": f"eq.{person_id}"}
    await store._send("DELETE", "direct_texts", params=params)


async def forget_all(person_id: int) -> None:
    await store._send("DELETE", "direct_texts", params={"person_id": f"eq.{person_id}"})


async def unseen_from(user_id: int) -> list[dict]:
    """For Today: whose texts the user hasn't seen, however old, the last one to write first."""
    params = {
        "user_id": f"eq.{user_id}",
        "select": "id,name,direct_texts!inner(created_at)",
        "direct_texts.mine": "is.false",
        "direct_texts.seen_at": "is.null",
        "direct_texts.order": "created_at.desc",
        "direct_texts.limit": 1,
    }
    found = await store._send("GET", "people", params=params)
    last = lambda who: datetime.fromisoformat(who["direct_texts"][0]["created_at"])
    return sorted(found, key=last, reverse=True)
