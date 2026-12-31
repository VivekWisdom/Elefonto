"""Texts between two accounts that one of them reported. Only the admin page reads this.

What was written stands here only if whoever reported it sent it along, locked with their key, and only
until the report is closed.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID

from .. import store
from ..core import kept_words
from ..core.kept_words import Locked, Unreadable
from .messages import key_of

SHOWN = 100
KEPT = timedelta(days=90)  # after it was closed
_ALL = "id,by_user,about_user,text_id,reason,created_at,nonce,ciphertext,done_at"


class Reason(StrEnum):
    HARASSMENT = "harassment"
    FRAUD = "fraud"
    THREAT = "threat"
    OTHER = "other"


@dataclass(frozen=True)
class Report:
    id: int
    by_user: int
    about_user: int
    reason: Reason
    created_at: str
    done: bool
    text: str | None  # None: it wasn't sent along, or the report is closed
    broken: bool  # it was sent along and can't be opened


def _place(text_id: UUID | str, user_id: int) -> str:
    return f"report:{text_id}:{user_id}"


async def add(
    by_user: int, about_user: int, text_id: UUID, reason: Reason, text: str | None
) -> None:
    """It takes the place of an earlier one about the same text, also of its text."""
    locked = None
    if text is not None:
        key = await key_of(by_user, make=True)
        locked = kept_words.lock_texts(key, {"text": text}, _place(text_id, by_user))
    row = {
        "by_user": by_user,
        "about_user": about_user,
        "text_id": str(text_id),
        "reason": reason,
        "created_at": store._now(),
        "nonce": locked and locked.nonce,
        "ciphertext": locked and locked.text,
        "done_at": None,
    }
    await store._send(
        "POST",
        "text_reports",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "by_user,text_id"},
        json=row,
    )


async def newest() -> list[Report]:
    """The open ones first, and of each kind the newest."""
    params = {"select": _ALL, "order": "done_at.desc.nullsfirst,created_at.desc", "limit": SHOWN}
    return [await _opened(row) for row in await store._send("GET", "text_reports", params=params)]


async def _opened(row: dict) -> Report:
    """One that can't be opened hides no other."""
    text = None
    if row["ciphertext"]:
        try:
            key = await key_of(row["by_user"])
            if key is None:
                raise Unreadable
            place = _place(row["text_id"], row["by_user"])
            text = kept_words.open_texts(key, Locked(row["nonce"], row["ciphertext"]), place)[
                "text"
            ]
        except Unreadable:
            pass
    return Report(
        id=row["id"],
        by_user=row["by_user"],
        about_user=row["about_user"],
        reason=Reason(row["reason"]),
        created_at=row["created_at"],
        done=row["done_at"] is not None,
        text=text,
        broken=bool(row["ciphertext"]) and text is None,
    )


async def still_open() -> int:
    try:
        return await store._count("text_reports", {"done_at": "is.null"})
    except store.Missing:
        return 0  # its migration isn't there yet


async def find_open(which: int) -> bool | None:
    """Whether it is open. None: there is no such report."""
    params = {"id": f"eq.{which}", "select": "done_at"}
    rows = await store._send("GET", "text_reports", params=params)
    return rows[0]["done_at"] is None if rows else None


async def close(which: int) -> None:
    """The text goes with it."""
    params = {"id": f"eq.{which}", "done_at": "is.null"}
    done = {"done_at": store._now(), "nonce": None, "ciphertext": None}
    await store._send("PATCH", "text_reports", params=params, json=done)


async def forget_old() -> None:
    """Closed ones, 90 days later. An open one waits for the admin."""
    before = (datetime.now(UTC) - KEPT).isoformat()
    try:
        await store._send("DELETE", "text_reports", params={"done_at": f"lt.{before}"})
    except store.Missing:
        return  # its migration isn't there yet
