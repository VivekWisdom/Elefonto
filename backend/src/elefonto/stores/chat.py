"""What a chat with one person is made of. It only reads and deletes: nothing is stored for the chat
itself."""

import asyncio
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


def _entries(kind: Kind, rows: list[dict], by: str) -> list[Entry]:
    return [Entry(kind, datetime.fromisoformat(row[by]), row) for row in rows]


async def read(
    user_id: int, person: Person, zone: ZoneInfo, before: datetime | None = None
) -> tuple[list[Entry], bool]:
    """The newest part of it, or the part before a moment. Oldest first."""
    sent, answers, texts, recaps, talked, key = await asyncio.gather(
        _messages(person.id, _SENT, "created_at", before),
        _messages(person.id, _ANSWER, "answered_at", before),
        direct_texts.before(person.id, before),
        store.past_recaps(person.id, before=before, at_most=chat.PAGE + 1),
        store.every_talk_of(person.id),
        messages.key_of(user_id),
    )
    sent, answers = (
        [messages.opened(row, user_id, key) for row in rows] for rows in (sent, answers)
    )
    texts = [direct_texts.opened(row, user_id, key) for row in texts]
    # The user plays the practice person, so the two of them never talked.
    days = [] if person.is_practice else chat.talks(talked, zone)
    return chat.newest(
        _entries(Kind.MESSAGE, sent, "created_at")
        + _entries(Kind.ANSWER, answers, "answered_at")
        + _entries(Kind.TEXT, texts, "created_at")
        + _entries(Kind.RECAP, recaps, "created_at")
        + [one for one in days if before is None or one.at < before]
    )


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
