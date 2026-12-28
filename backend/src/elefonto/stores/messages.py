"""Messages in the user's own voice, texts, and the answers to them. Words only: no sound is kept.

No AI's memory, recap or question may ever be made from this table. Only `api/messages.py` and the
chat read it, and a test looks for others."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from .. import store
from ..core.message import ANSWERS, KEPT, TRIES, Message, fingerprint
from ..core.rules import Person

LATELY = timedelta(days=2)  # how long an answer shows on Today
AT_ONCE = 5  # how often a write is tried again because another one came first
_COUNTS = ("opens", "answers", "tries")
_ALL = "*,people(*,users(*,voices(*)))"


@dataclass(frozen=True)
class Sent:
    id: UUID
    message: Message
    approved: str | None  # the fingerprint of what the user heard. None: a text
    created_at: datetime
    opens: int
    answers: int
    tries: int
    person: Person
    user: store.User


@dataclass(frozen=True)
class Saved:
    answer: str  # all of it, with what they said before
    at: str


async def add(message: Message, code_key: str) -> None:
    row = {
        "person_id": message.person_id,
        "voice_id": message.voice_id,
        "language": message.language,
        "wrote": message.wrote,
        "says": message.says,
        "approved": None if message.is_text else fingerprint(message),
        "code_key": code_key,
    }
    await store._send("POST", "messages", json=row)


async def find(code_key: str) -> Sent | None:
    params = {"code_key": f"eq.{code_key}", "select": _ALL}
    rows = await store._send("GET", "messages", params=params)
    if not rows:
        return None
    row, user = rows[0], store._user(rows[0]["people"]["users"])
    [person] = await store._known(user.id, [store._pick(Person, row["people"])])
    return Sent(
        id=UUID(row["id"]),
        message=store._pick(Message, row),
        approved=row["approved"],
        created_at=datetime.fromisoformat(row["created_at"]),
        opens=row["opens"],
        answers=row["answers"],
        tries=row["tries"],
        person=person,
        user=user,
    )


async def _change(
    sent: Sent, compared: tuple[str, ...], change: Callable[[dict], dict | None]
) -> dict | None:
    """Reads it, and writes only if nobody has written in between, else it starts again. So nothing
    that comes at the same time is lost or counted wrongly. None: it is gone, or `change` says no.

    What is compared stands in the address of the request, so never the words of an answer.
    """
    this = {"id": f"eq.{sent.id}"}
    columns = ",".join({*compared, *_COUNTS, "answer"})
    for _ in range(AT_ONCE):
        rows = await store._send("GET", "messages", params=this | {"select": columns})
        if not rows or (new := change(rows[0])) is None:
            return None
        same = {
            one: "is.null" if rows[0][one] is None else f"eq.{rows[0][one]}" for one in compared
        }
        if written := await store._send("PATCH", "messages", params=this | same, json=new):
            return written[0]
    raise store.StoreError("PATCH messages: too many at once")


async def _count(sent: Sent, most: dict[str, int], by: int = 1, **values) -> bool:
    """Counts first, so that pressing twice at once can't slip by."""

    def change(row: dict) -> dict | None:
        if by > 0 and any(row[column] >= limit for column, limit in most.items()):
            return None
        return {column: max(0, row[column] + by) for column in most} | values

    return await _change(sent, tuple(most), change) is not None


async def take_open(sent: Sent) -> bool:
    return await _count(sent, {"opens": sent.message.opens}, opened_at=store._now())


async def give_back_open(sent: Sent) -> None:
    await _count(sent, {"opens": sent.message.opens}, -1)


async def take_answer(sent: Sent) -> bool:
    return await _count(sent, {"answers": ANSWERS, "tries": TRIES})


async def give_back_answer(sent: Sent, *, cost_nothing: bool) -> None:
    """It wasn't passed on, so it doesn't count. The try still does, if it cost something."""
    most = {"answers": ANSWERS} | ({"tries": TRIES} if cost_nothing else {})
    await _count(sent, most, -1)


async def save_answer(sent: Sent, text: str, *, urgent: bool) -> Saved | None:
    """A second answer goes under the first, also when both come at once. None: it is gone."""
    now = store._now()
    row = {"answer_shown": None, "answered_at": now}
    if urgent:
        row |= {"urgent": True, "urgent_at": now}

    def under(found: dict) -> dict:
        return row | {"answer": "\n".join(filter(None, [found["answer"], text]))}

    # Every answer changes the time, so the same time means the same answer.
    written = await _change(sent, ("answered_at",), under)
    return written and Saved(written["answer"], written["answered_at"])


async def save_translation(sent: Sent, saved: Saved, text: str) -> None:
    """Only while the answer is still the one that was translated."""
    params = {"id": f"eq.{sent.id}", "answered_at": f"eq.{saved.at}"}
    await store._send("PATCH", "messages", params=params, json={"answer_shown": text})


async def sent_to(person_id: int) -> list[dict]:
    """In the user's voice. Texts are only in the chat."""
    params = {
        "person_id": f"eq.{person_id}",
        "voice_id": "not.is.null",
        "select": "id,wrote,created_at,opened_at,answer,answer_shown,answered_at,urgent",
        "order": "created_at.desc",
        "limit": 20,
    }
    return await store._send("GET", "messages", params=params)


async def forget(person_id: int, message_id: UUID) -> None:
    params = {"id": f"eq.{message_id}", "person_id": f"eq.{person_id}"}
    await store._send("DELETE", "messages", params=params)


async def answered_lately(user_id: int, *, texts: bool) -> list[dict]:
    params = {
        "people.user_id": f"eq.{user_id}",
        "answered_at": f"gt.{(datetime.now(UTC) - LATELY).isoformat()}",
        "select": "urgent_at,people!inner(id,name,last_talked_at)",
        "order": "answered_at.desc",
    }
    if not texts:
        params["voice_id"] = "not.is.null"
    return await store._send("GET", "messages", params=params)


async def forget_old() -> None:
    before = (datetime.now(UTC) - KEPT).isoformat()
    await store._send("DELETE", "messages", params={"created_at": f"lt.{before}"})
