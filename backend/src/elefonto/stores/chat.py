"""What a chat with one person is made of. It only reads and deletes: nothing is stored for the chat
itself."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .. import store
from ..core import chat
from ..core.chat import Entry, Kind
from ..core.rules import Person
from . import direct_texts, messages

_SENT = f"{messages.WROTE},language,created_at,opened_at,urgent"
_ANSWER = f"{messages.ANSWER},answered_at,urgent_at"


async def _messages(
    person_id: int, columns: str, by: str, before: datetime | None, **more: str
) -> list[dict]:
    params = {
        "person_id": f"eq.{person_id}",
        by: f"lt.{before.isoformat()}" if before else "not.is.null",
        "select": columns,
        "order": f"{by}.desc",
        "limit": chat.PAGE + 1,
    } | more
    return await store._send("GET", "messages", params=params)


@dataclass(frozen=True)
class Page:
    entries: list[Entry]  # oldest first
    more: bool  # there is something before them
    # Of the whole chat, also what isn't in these entries. Only with the newest part.
    has_texts: bool = False  # there is something to delete
    had_help: bool = False  # an answer in it was a call for help


def _shown(row: dict, user_id: int, key: bytes | None) -> dict:
    """One that can't be opened stands there empty and marked. It hides none of the others."""
    try:
        return messages.opened(row, user_id, key)
    except store.StoreError:
        empty = (
            {"wrote": "", "says": ""} if "wrote" in row else {"answer": "", "answer_shown": None}
        )
        return row | empty | chat.BROKEN


async def _had_help(person_id: int) -> bool:
    params = {"person_id": f"eq.{person_id}", "urgent": "is.true", "select": "id", "limit": 1}
    return bool(await store._send("GET", "messages", params=params))


async def _no() -> bool:
    return False


def _entries(kind: Kind, rows: list[dict], by: str) -> list[Entry]:
    return [Entry(kind, datetime.fromisoformat(row[by]), row) for row in rows]


async def read(
    user_id: int, person: Person, zone: ZoneInfo, before: datetime | None = None
) -> Page:
    """The newest part of it, or the part before a moment."""
    sent, answers, texts, recaps, talked, had_help, key = await asyncio.gather(
        _messages(person.id, _SENT, "created_at", before),
        _messages(person.id, _ANSWER, "answered_at", before),
        direct_texts.before(person.id, before),
        store.past_recaps(person.id, before=before, at_most=chat.PAGE + 1),
        store.every_talk_of(person.id),
        _no() if before else _had_help(person.id),
        messages.key_of(user_id),
    )
    sent, answers = ([_shown(row, user_id, key) for row in rows] for rows in (sent, answers))
    texts = [direct_texts.shown(row, user_id, key) for row in texts]
    # The user plays the practice person, so the two of them never talked.
    days = [] if person.is_practice else chat.talks(talked, zone)
    entries, more = chat.newest(
        _entries(Kind.MESSAGE, sent, "created_at")
        + _entries(Kind.ANSWER, answers, "answered_at")
        + _entries(Kind.TEXT, texts, "created_at")
        + _entries(Kind.RECAP, recaps, "created_at")
        + [one for one in days if before is None or one.at < before]
    )
    return Page(entries, more, bool(sent or texts), had_help)


async def forget(person_id: int) -> None:
    """Every text and message with this person, with the answers. The recaps and the days on which
    the two talked are no texts, and stay."""
    await asyncio.gather(messages.forget_all(person_id), direct_texts.forget_all(person_id))


async def asked_for_help(user_id: int, person: Person) -> dict | None:
    """The newest answer in which they may need help, unless the two have talked since. What they
    answered after it changes nothing. Without its words if they can't be opened."""
    rows = await _messages(person.id, _ANSWER, "urgent_at", None, limit=1)
    if not rows or not chat.needs_help(rows[0]["urgent_at"], person.last_talked_at):
        return None
    try:
        return messages.opened(rows[0], user_id, await messages.key_of(user_id))
    except store.StoreError:
        return rows[0] | {"answer": "", "answer_shown": None}
