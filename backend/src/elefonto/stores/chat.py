"""What a chat with one person is made of. It only reads: nothing is stored for the chat itself."""

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from .. import store
from ..core import chat
from ..core.chat import Entry, Kind
from ..core.rules import Person

_SENT = "id,wrote,says,language,voice_id,created_at,opened_at"
_ANSWER = "id,answer,answer_shown,answered_at,urgent"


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
    person: Person, zone: ZoneInfo, before: datetime | None = None
) -> tuple[list[Entry], bool]:
    """The newest part of it, or the part before a moment. Oldest first."""
    sent, answers, recaps, talked = await asyncio.gather(
        _messages(person.id, _SENT, "created_at", before),
        _messages(person.id, _ANSWER, "answered_at", before),
        store.past_recaps(person.id, before=before, at_most=chat.PAGE + 1),
        store.every_talk_of(person.id),
    )
    # The user plays the practice person, so the two of them never talked.
    days = [] if person.is_practice else chat.talks(talked, zone)
    return chat.newest(
        _entries(Kind.MESSAGE, sent, "created_at")
        + _entries(Kind.ANSWER, answers, "answered_at")
        + _entries(Kind.RECAP, recaps, "created_at")
        + [one for one in days if before is None or one.at < before]
    )


async def asked_for_help(person: Person) -> dict | None:
    """The newest answer in which they may need help, unless the two have talked since."""
    rows = await _messages(person.id, _ANSWER, "answered_at", None, urgent="is.true", limit=1)
    if not rows:
        return None
    talked = person.last_talked_at and datetime.fromisoformat(person.last_talked_at)
    if talked and talked > datetime.fromisoformat(rows[0]["answered_at"]):
        return None
    return rows[0]
