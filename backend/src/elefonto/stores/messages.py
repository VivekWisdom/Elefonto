"""Messages in the user's own voice, texts by a link, and the answers to them. Words only: no sound
is kept. They are locked with the user's own key, and stay until the user deletes them.

No AI's memory, recap or question may ever be made from this table. Only `api/messages.py` and the
chat read it, and a test looks for others."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core import kept_words
from ..core.kept_words import Locked, Unreadable
from ..core.message import ANSWERS, TRIES, Message, fingerprint
from ..core.rules import Person
from . import words

LATELY = timedelta(days=2)  # how long an answer shows on Today
AT_ONCE = 5  # how often a write is tried again because another one came first
_COUNTS = ("opens", "answers", "tries")
_ALL = "*,people(*,users(*,voices(*)))"
WROTE = "id,approved,wrote,says,nonce,ciphertext"  # what `opened` needs for what the user wrote
ANSWER = "id,answer,answer_shown,answer_nonce,answer_ciphertext"  # and for the answer
_LOCKED = "locked"  # stands in `approved` instead of the fingerprint, which is locked too


@dataclass(frozen=True)
class Sent:
    id: UUID
    message: Message
    approved: str | None  # the fingerprint of what the user heard. None: a text
    voice_is_gone: bool  # it was deleted or recorded again, and the link ended with it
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


# --- the lock


def _place(part: str, message_id: UUID | str, user_id: int) -> str:
    return f"message:{part}:{message_id}:{user_id}"


async def key_of(user_id: int, *, make: bool = False) -> bytes | None:
    """None: this user has none yet, so nothing of theirs is locked. Never with `make`."""
    try:
        return await (words._key if make else words._read_key)(user_id)
    except Unreadable:
        raise store.StoreError("the key can't be opened") from None


def opened(row: dict, user_id: int, key: bytes | None) -> dict:
    """The row with its words in their plain columns. Rows from before the lock have them there."""
    row = dict(row)
    for part, nonce, text in (
        ("wrote", "nonce", "ciphertext"),
        ("answer", "answer_nonce", "answer_ciphertext"),
    ):
        locked = Locked(row.pop(nonce, None), row.pop(text, None))
        if locked.text is None:
            continue
        try:
            if key is None:
                raise Unreadable
            row |= kept_words.open_texts(key, locked, _place(part, row["id"], user_id))
        except Unreadable:
            raise store.StoreError("a message can't be opened") from None
    return row


def _locked_answer(key: bytes, row: dict, user_id: int, answer: str, shown: str | None) -> dict:
    texts = {"answer": answer, "answer_shown": shown}
    locked = kept_words.lock_texts(key, texts, _place("answer", row["id"], user_id))
    return {
        "answer": None,
        "answer_shown": None,
        "answer_nonce": locked.nonce,
        "answer_ciphertext": locked.text,
    }


# --- one message


async def add(user_id: int, message: Message, code_key: str) -> None:
    message_id = uuid4()
    texts = {"wrote": message.wrote, "says": message.says}
    if not message.is_text:
        texts["approved"] = fingerprint(message)
    key = await key_of(user_id, make=True)
    locked = kept_words.lock_texts(key, texts, _place("wrote", message_id, user_id))
    row = {
        "id": str(message_id),
        "person_id": message.person_id,
        "voice_id": message.voice_id,
        "language": message.language,
        "nonce": locked.nonce,
        "ciphertext": locked.text,
        "approved": None if message.is_text else _LOCKED,
        "code_key": code_key,
    }
    await store._send("POST", "messages", json=row)


async def _wrote(row: dict, user_id: int) -> dict:
    """Empty if it can't be opened: they can still answer, ask for help and say stop."""
    only = {name: row[name] for name in WROTE.split(",")}
    try:
        return opened(only, user_id, await key_of(user_id))
    except store.StoreError:
        return only | {"wrote": "", "says": ""}


async def find(code_key: str) -> Sent | None:
    params = {"code_key": f"eq.{code_key}", "select": _ALL}
    rows = await store._send("GET", "messages", params=params)
    if not rows:
        return None
    row, user = rows[0], store._user(rows[0]["people"]["users"])
    [person] = await store._known(user.id, [store._pick(Person, row["people"])])
    row |= await _wrote(row, user.id)
    return Sent(
        id=UUID(row["id"]),
        message=store._pick(Message, row),
        approved=row["approved"],
        voice_is_gone=row["approved"] is not None and row["voice_id"] is None,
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
    columns = ",".join({*compared, *_COUNTS, *ANSWER.split(",")})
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
    new = {"answered_at": now}
    if urgent:
        new |= {"urgent": True, "urgent_at": now}
    key = await key_of(sent.user.id, make=True)
    whole = text

    def under(found: dict) -> dict:
        nonlocal whole
        before = opened(found, sent.user.id, key)["answer"]
        whole = "\n".join(filter(None, [before, text]))
        return new | _locked_answer(key, found, sent.user.id, whole, None)

    # Every answer changes the time, so the same time means the same answer.
    written = await _change(sent, ("answered_at",), under)
    return written and Saved(whole, written["answered_at"])


async def save_translation(sent: Sent, saved: Saved, text: str) -> None:
    """Only while the answer is still the one that was translated."""
    if (key := await key_of(sent.user.id)) is None:
        return
    params = {"id": f"eq.{sent.id}", "answered_at": f"eq.{saved.at}"}
    row = _locked_answer(key, {"id": sent.id}, sent.user.id, saved.answer, text)
    await store._send("PATCH", "messages", params=params, json=row)


async def sent_to(user_id: int, person_id: int) -> list[dict]:
    """In the user's voice, also one that is gone since. Texts are only in the chat."""
    params = {
        "person_id": f"eq.{person_id}",
        "approved": "not.is.null",
        "select": f"{WROTE},created_at,opened_at,answered_at,urgent,{ANSWER.removeprefix('id,')}",
        "order": "created_at.desc",
        "limit": 20,
    }
    rows = await store._send("GET", "messages", params=params)
    key = await key_of(user_id) if rows else None
    return [opened(row, user_id, key) for row in rows]


async def forget(person_id: int, message_id: UUID) -> None:
    params = {"id": f"eq.{message_id}", "person_id": f"eq.{person_id}"}
    await store._send("DELETE", "messages", params=params)


async def forget_answer(person_id: int, message_id: UUID) -> None:
    """Only the answer. What the user wrote stays, and its link goes on."""
    params = {"id": f"eq.{message_id}", "person_id": f"eq.{person_id}"}
    gone = dict.fromkeys(
        ("answer", "answer_shown", "answer_nonce", "answer_ciphertext", "answered_at", "urgent_at")
    )
    await store._send("PATCH", "messages", params=params, json=gone | {"urgent": False})


async def forget_all(person_id: int) -> None:
    await store._send("DELETE", "messages", params={"person_id": f"eq.{person_id}"})


async def answered_lately(user_id: int, *, texts: bool) -> list[dict]:
    params = {
        "people.user_id": f"eq.{user_id}",
        "answered_at": f"gt.{(datetime.now(UTC) - LATELY).isoformat()}",
        "select": "urgent_at,people!inner(id,name,last_talked_at)",
        "order": "answered_at.desc",
    }
    if not texts:
        params["approved"] = "not.is.null"
    return await store._send("GET", "messages", params=params)
