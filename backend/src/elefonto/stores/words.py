"""The saved words of chats, locked, and who may have them. The key of a user never leaves the
stores: the chat with one person is locked with it too (`messages.py`, `direct_texts.py`).

Every read asks for the user's own rows, and only of a call whose recap could be written.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from .. import store, switches
from ..core import kept_words
from ..core.kept_words import Chat, Keep, Locked, Unreadable
from ..core.rules import Person
from ..switches import Feature

PAGE = 200


@dataclass(frozen=True)
class Setting:
    keep_words: Keep | None = None
    keep_words_since: str | None = None

    @property
    def undecided(self) -> bool:
        """A new account that hasn't read about it. The app says it once, and with that switches it on.
        Whoever switched it off, or had an account before that, has neither."""
        return self.keep_words is None and self.keep_words_since is not None


@dataclass(frozen=True)
class Theirs:
    """What the person decided. Only for their own page and the worker, never for the user."""

    words_refused_at: str | None = None
    words_deleted_at: str | None = None
    is_adult: bool = True  # not a decision, but it can change while they talk


@dataclass(frozen=True)
class Saved:
    call_id: UUID
    made_at: datetime
    person: str
    chat: Chat


# --- the choices


async def setting(user_id: int) -> Setting:
    params = {"id": f"eq.{user_id}", "select": "keep_words,keep_words_since"}
    rows = await store._send("GET", "users", params=params)
    return store._pick(Setting, rows[0]) if rows else Setting()


async def does(user: store.User) -> bool:
    """Whether this user keeps the words of chats at all. Not while that is switched off for everyone:
    then nothing is written down, and nobody may be told that it is."""
    if not kept_words.is_on() or not user.auth_user_id:
        return False
    await switches.fresh()
    if not switches.allows(Feature.WORDS):
        return False
    return (await setting(user.id)).keep_words is not None


async def choose(user_id: int, keep: Keep | None) -> None:
    """A shorter time counts for what is already saved too. See the migration."""
    await store._send("POST", "rpc/choose_words", json={"owner": user_id, "choice": keep})


async def theirs(person_id: int) -> Theirs | None:
    """None: they are gone."""
    params = {"id": f"eq.{person_id}", "select": "words_refused_at,words_deleted_at,is_adult"}
    rows = await store._send("GET", "people", params=params)
    return store._pick(Theirs, rows[0]) if rows else None


async def refuse(person_id: int) -> str:
    """From now on, until they take it back themselves. Returns when, for `refusal_proof`."""
    await store._send(
        "PATCH",
        "people",
        params={"id": f"eq.{person_id}", "words_refused_at": "is.null"},
        json={"words_refused_at": store._now()},
    )
    found = await theirs(person_id)
    if found is None or not found.words_refused_at:
        raise store.StoreError("the refusal wasn't saved")
    return found.words_refused_at


async def allow_again(person_id: int) -> None:
    params = {"id": f"eq.{person_id}"}
    await store._send("PATCH", "people", params=params, json={"words_refused_at": None})


async def may_write(call: store.Call, person: Person) -> Keep | None:
    """Whether a chat on this call may be written down at all. `person` is who is on the line."""
    if not kept_words.is_on() or not call.user.auth_user_id or not person.may_chat:
        return None
    return await wanted(call)


async def wanted(call: store.Call) -> Keep | None:
    """How long the words of this call may be kept. None: not at all."""
    allowed, mine, them = await asyncio.gather(
        switches.surely_allows(Feature.WORDS), setting(call.user.id), theirs(call.person.id)
    )
    if not allowed:
        return None
    if not (mine.keep_words and mine.keep_words_since and them) or them.words_refused_at:
        return None
    if not them.is_adult:
        return None
    if call.created_at < datetime.fromisoformat(mine.keep_words_since):
        return None
    if them.words_deleted_at and datetime.fromisoformat(them.words_deleted_at) > call.created_at:
        return None
    return Keep(mine.keep_words)


# --- the key


async def _read_key(user_id: int) -> bytes | None:
    params = {"user_id": f"eq.{user_id}", "select": "nonce,wrapped"}
    rows = await store._send("GET", "word_keys", params=params)
    return kept_words.open_key(Locked(*rows[0].values()), user_id) if rows else None


async def _key(user_id: int) -> bytes:
    """Made for the first chat. If two are made at once, both use the one that was saved first."""
    if key := await _read_key(user_id):
        return key
    _, locked = kept_words.new_key(user_id)
    await store._send(
        "POST",
        "word_keys",
        prefer="resolution=ignore-duplicates",
        params={"on_conflict": "user_id"},
        json={"user_id": user_id, "nonce": locked.nonce, "wrapped": locked.text},
    )
    if key := await _read_key(user_id):
        return key
    raise Unreadable


async def key_of(user_id: int, *, make: bool = False) -> bytes | None:
    """None: this user has none yet, so nothing of theirs is locked. Never with `make`."""
    try:
        return await (_key if make else _read_key)(user_id)
    except Unreadable:
        raise store.StoreError("the key can't be opened") from None


# --- the chats


async def _is_newest(call: store.Call) -> bool:
    """Not if the link was answered again since."""
    params = {"id": f"eq.{call.id}", "answers": f"eq.{call.answers}", "select": "id"}
    return bool(await store._send("GET", "calls", params=params))


async def save(call: store.Call, chat: Chat) -> bool:
    """False: somebody decided otherwise, also in the moment while it was saved."""
    keep = await wanted(call)
    if keep is None or not await _is_newest(call):
        return False
    ends = kept_words.delete_at(keep, call.created_at)
    locked = kept_words.lock_chat(await _key(call.user.id), chat, call.id, call.user.id)
    row = {
        "call_id": str(call.id),
        "user_id": call.user.id,
        "person_id": call.person.id,
        "answers": call.answers,
        "made_at": call.created_at.isoformat(),
        "delete_at": ends and ends.isoformat(),
        "nonce": locked.nonce,
        "ciphertext": locked.text,
    }
    await store._send(
        "POST",
        "saved_words",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "call_id"},
        json=row,
    )
    if await wanted(call) is keep:
        return True
    await forget_call(call.id)
    return False


async def forget_call(call_id: UUID) -> None:
    await store._send("DELETE", "saved_words", params={"call_id": f"eq.{call_id}"})


async def forget_all(user_id: int) -> None:
    """The key stays until the user goes: a chat that is being saved now may need it."""
    await store._send("DELETE", "saved_words", params={"user_id": f"eq.{user_id}"})


async def forget_theirs(person_id: int) -> None:
    """First the time, so that a chat which isn't saved yet never will be."""
    params = {"id": f"eq.{person_id}"}
    await store._send("PATCH", "people", params=params, json={"words_deleted_at": store._now()})
    await store._send("DELETE", "saved_words", params={"person_id": f"eq.{person_id}"})


async def forget_person(person_id: int) -> None:
    await store._send("DELETE", "saved_words", params={"person_id": f"eq.{person_id}"})


async def forget_due() -> None:
    """The daily clean-up. Switched off, the tables may not even be there."""
    if not kept_words.is_on():
        return
    await store._send("DELETE", "saved_words", params={"delete_at": f"lte.{store._now()}"})
    await store._send("POST", "rpc/forget_old_rounds", json={})


# --- about someone who has an account, in the spaces of others


async def rows_about(user_id: int) -> list[int]:
    """The rows that others have about them, also after either side ended the connection."""
    params = {"linked_user_id": f"eq.{user_id}", "select": "id"}
    return [row["id"] for row in await store._send("GET", "people", params=params)]


async def any_about(user_id: int) -> bool:
    if not (rows := await rows_about(user_id)):
        return False
    params = {"person_id": f"in.({','.join(map(str, rows))})", "select": "call_id", "limit": "1"}
    return bool(await store._send("GET", "saved_words", params=params))


async def forget_about(user_id: int) -> None:
    """Everything they said to the AI, whoever it was for. The others aren't told."""
    for person_id in await rows_about(user_id):
        await forget_theirs(person_id)


def _still_kept(**more: str) -> dict:
    """The daily clean-up may be late, but nobody reads what should be gone."""
    return {"or": f"(delete_at.is.null,delete_at.gt.{store._now()})", **more}


async def _rows(user_id: int, **more) -> list[dict]:
    params = _still_kept(
        user_id=f"eq.{user_id}",
        select="call_id,answers,made_at,nonce,ciphertext,"
        "people!inner(name),calls!inner(recap,answers)",
        **{"calls.recap": "eq.ready"},
        **more,
    )
    return await store._send("GET", "saved_words", params=params)


def _newest(rows: list[dict]) -> list[dict]:
    """Without what an earlier round of the same call left."""
    return [row for row in rows if row["answers"] == row["calls"]["answers"]]


def _open(key: bytes, user_id: int, row: dict) -> Saved:
    call_id = UUID(row["call_id"])
    chat = kept_words.open_chat(key, Locked(row["nonce"], row["ciphertext"]), call_id, user_id)
    return Saved(call_id, datetime.fromisoformat(row["made_at"]), row["people"]["name"], chat)


async def of_call(user_id: int, call_id: UUID) -> Saved | None:
    rows = _newest(await _rows(user_id, call_id=f"eq.{call_id}"))
    key = await _read_key(user_id) if rows else None
    return _open(key, user_id, rows[0]) if key else None


async def of_person(user_id: int, person_id: int, *, at_most: int) -> list[Saved]:
    """Newest first."""
    rows = _newest(
        await _rows(user_id, person_id=f"eq.{person_id}", order="made_at.desc", limit=str(at_most))
    )
    key = await _read_key(user_id) if rows else None
    return [_open(key, user_id, row) for row in rows] if key else []


async def all_of(user_id: int) -> AsyncIterator[Saved]:
    """Oldest first. The key is opened here, so that trouble with it shows before anything is sent."""
    return _in_parts(user_id, await _read_key(user_id))


async def _in_parts(user_id: int, key: bytes | None) -> AsyncIterator[Saved]:
    """The database gives only so many rows at a time."""
    seen, since = set(), None
    while key:
        more = {"made_at": f"gte.{since}"} if since else {}
        rows = await _rows(user_id, order="made_at.asc,call_id.asc", limit=str(PAGE), **more)
        new = [row for row in rows if row["call_id"] not in seen]
        for row in _newest(new):
            yield _open(key, user_id, row)
        if len(rows) < PAGE or not new:
            return
        seen, since = {row["call_id"] for row in rows}, rows[-1]["made_at"]


async def which_have(user_id: int, call_ids: list[str]) -> set[str]:
    """Of these calls, the ones whose words can be read."""
    if not call_ids:
        return set()
    params = _still_kept(
        user_id=f"eq.{user_id}",
        call_id=f"in.({','.join(call_ids)})",
        select="call_id,answers,calls!inner(answers)",
    )
    rows = await store._send("GET", "saved_words", params=params)
    return {row["call_id"] for row in _newest(rows)}


async def has_any(column: str, value: int, **more: str) -> bool:
    params = _still_kept(**{column: f"eq.{value}"}, select="call_id", limit="1") | more
    return bool(await store._send("GET", "saved_words", params=params))
