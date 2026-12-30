"""What the AI remembers of someone for longer than a few chats (`core/lasting.py`). Locked with the
user's own key."""

import json
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from .. import store
from ..core import kept_words, lasting, locked
from ..core.companion import Memory
from ..core.kept_words import Locked, Unreadable
from ..core.lasting import Change, Line, Note, Said
from ..core.recap import Kind
from ..core.rules import Person
from . import messages

_TABLE = "lasting_notes"


def _place(line_id: UUID | str, user_id: int) -> str:
    return f"lasting:{line_id}:{user_id}"


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


async def said_by(person_id: int) -> Said | None:
    """None: they are gone."""
    params = {"id": f"eq.{person_id}", "select": "is_adult,memory_told_at,memory_refused_at"}
    rows = await store._send("GET", "people", params=params)
    if not rows:
        return None
    [row] = rows
    return Said(row["is_adult"], _time(row["memory_told_at"]), _time(row["memory_refused_at"]))


async def they_agreed(person_id: int) -> None:
    """To the message that says it. Leaves `memory_refused_at` as it is: that is theirs."""
    params = {"id": f"eq.{person_id}", "stopped_at": "is.null", "stop_heard_at": "is.null"}
    await store._send("PATCH", "people", params=params, json={"memory_told_at": store._now()})


async def goes_on(person: Person) -> bool:
    """Asked before a new yes to calls is saved: whether an earlier yes to being remembered counted. Then
    `they_agreed` renews it. A yes to calls alone never makes one."""
    if not lasting.is_on() or not lasting.may_have(person):
        return False
    try:
        return lasting.knows_of(person, await said_by(person.id))
    except store.StoreError:
        return False  # then they are asked once more


# --- the lines


def _open(key: bytes, user_id: int, row: dict) -> Line | None:
    locked = Locked(row["nonce"], row["ciphertext"])
    try:
        texts = kept_words.open_texts(key, locked, _place(row["id"], user_id))
    except Unreadable:
        return None
    return Line(
        UUID(row["id"]),
        Kind(row["kind"]),
        texts["text"],
        datetime.fromisoformat(row["heard_at"]),
        row["by_user"],
        tuple(row["notes"]),
        json.loads(texts["texts"] or "{}"),
    )


def _locked(key: bytes, user_id: int, line_id: UUID, text: str, texts: Mapping[str, str]) -> dict:
    inside = {"text": text, "texts": json.dumps(dict(texts), ensure_ascii=False)}
    locked = kept_words.lock_texts(key, inside, _place(line_id, user_id))
    return {"nonce": locked.nonce, "ciphertext": locked.text}


async def of(user_id: int, person_id: int) -> list[Line]:
    """Oldest first. One that can't be opened is left out."""
    params = {"user_id": f"eq.{user_id}", "person_id": f"eq.{person_id}", "order": "heard_at.asc"}
    rows = await store._send("GET", _TABLE, params=params)
    key = await messages.key_of(user_id) if rows else None
    found = [_open(key, user_id, row) for row in rows] if key else []
    return [each for each in found if each]


async def keep_texts(user_id: int, line: Line, texts: Mapping[str, str]) -> None:
    """Its translations. Not if the user has put it right meanwhile."""
    key = await messages.key_of(user_id, make=True)
    params = {"id": f"eq.{line.id}", "user_id": f"eq.{user_id}", "by_user": "is.false"}
    values = _locked(key, user_id, line.id, line.text, texts)
    await store._send("PATCH", _TABLE, params=params, json=values)


async def leave_out(person_id: int, notes: Sequence[int]) -> None:
    """The AI doesn't get these notes any more, or it would say again what is no longer true."""
    if not notes:
        return
    params = {"person_id": f"eq.{person_id}", "id": f"in.({','.join(map(str, notes))})"}
    await store._send("PATCH", "memories", params=params, json={"left_out_at": store._now()})


async def forget_from(person_id: int, notes: Collection[int]) -> None:
    """Nothing the AI remembers comes from these notes any more. A line in the user's own words comes from
    none, so it stays. By number only, so that one which can't be opened goes as well."""
    params = {"person_id": f"eq.{person_id}", "select": "id,notes"}
    rows = await store._send("GET", _TABLE, params=params)
    gone = [row for row in rows if set(row["notes"]) & set(notes)]
    await leave_out(person_id, [note for row in gone for note in row["notes"]])
    for row in gone:
        await store._send("DELETE", _TABLE, params={"id": f"eq.{row['id']}"})


async def _still_there(person_id: int, notes: Collection[int]) -> set[int]:
    which = {"person_id": f"eq.{person_id}", "id": f"in.({','.join(map(str, notes))})"}
    rows = await store._send("GET", "memories", params=which | {"select": "id"})
    return {row["id"] for row in rows}


async def put_right(user_id: int, person_id: int, line: Line, text: str) -> None:
    await leave_out(person_id, line.notes)
    key = await messages.key_of(user_id, make=True)
    values = _locked(key, user_id, line.id, text, {}) | {"by_user": True, "notes": []}
    params = {"id": f"eq.{line.id}", "user_id": f"eq.{user_id}"}
    await store._send("PATCH", _TABLE, params=params, json=values)


async def forget(user_id: int, person_id: int, lines: Sequence[Line]) -> None:
    """What they come from goes first, so that a failure in between never brings one back."""
    await leave_out(person_id, [note for line in lines for note in line.notes])
    for line in lines:
        params = {"id": f"eq.{line.id}", "user_id": f"eq.{user_id}"}
        await store._send("DELETE", _TABLE, params=params)


async def forget_all(person_id: int) -> None:
    """Also one that can't be opened, and what waits to be looked at."""
    params = {"person_id": f"eq.{person_id}"}
    rows = await store._send("GET", _TABLE, params=params | {"select": "notes"})
    await leave_out(person_id, [note for row in rows for note in row["notes"]])
    waiting = {"person_id": f"eq.{person_id}", "looked_at": "is.null"}
    await store._send("PATCH", "memories", params=waiting, json={"looked_at": store._now()})
    await store._send("DELETE", _TABLE, params=params)


# --- after a call


async def _notes(person_id: int, params: dict) -> list[dict]:
    rows = await store._send("GET", "memories", params=params)
    return await store.opened(rows, locked.NOTE, person_id=person_id)


async def new_notes(person_id: int, since: datetime) -> list[Note]:
    """The ones nobody has looked at yet, oldest first. Nothing from before they were told."""
    kinds = ",".join(lasting.LOOKED_AT)
    params = {
        "person_id": f"eq.{person_id}",
        "kind": f"in.({kinds})",
        "looked_at": "is.null",
        "left_out_at": "is.null",
        "created_at": f"gte.{since.isoformat()}",
        "select": store.NOTE_COLUMNS,
        "order": "id.asc",
        "limit": str(lasting.AT_ONCE),
    }
    return [
        Note(row["id"], Kind(row["kind"]), row["text"], datetime.fromisoformat(row["created_at"]))
        for row in await _notes(person_id, params)
    ]


async def save(
    user_id: int, person_id: int, notes: Sequence[Note], lines: Sequence[Line], change: Change
) -> None:
    """What is new first. If it breaks off, the notes are looked at again, and the same text isn't added
    twice."""
    key = await messages.key_of(user_id, make=True)
    for note in change.new:
        line_id = uuid4()
        await store._send(
            "POST",
            _TABLE,
            json={
                "id": str(line_id),
                "person_id": person_id,
                "user_id": user_id,
                "kind": note.kind,
                "notes": [note.id],
                "heard_at": note.at.isoformat(),
            }
            | _locked(key, user_id, line_id, note.text, {}),
        )
    of = {line.id: line for line in lines}
    for line_id, note in change.heard.items():
        if line_id in change.gone:
            continue
        values = {"heard_at": note.at.isoformat(), "notes": [*of[line_id].notes, note.id]}
        params = {"id": f"eq.{line_id}", "user_id": f"eq.{user_id}", "by_user": "is.false"}
        await store._send("PATCH", _TABLE, params=params, json=values)
    for line_id in change.gone:
        params = {"id": f"eq.{line_id}", "user_id": f"eq.{user_id}", "by_user": "is.false"}
        await store._send("DELETE", _TABLE, params=params)
    await leave_out(person_id, change.leave_out)
    looked = {"person_id": f"eq.{person_id}", "id": f"in.({','.join(str(n.id) for n in notes)})"}
    await store._send("PATCH", "memories", params=looked, json={"looked_at": store._now()})
    # The model took a while. The user may have deleted a note meanwhile, and that came too early for
    # its line. Deleting cleans up again after the note is gone, so nothing slips in between.
    mine = {note.id for note in notes}
    if gone := mine - await _still_there(person_id, mine):
        await forget_from(person_id, gone)


# --- for a call


async def told(person_id: int, most: int) -> list[Memory]:
    """The newest ordinary notes that still count."""
    params = {
        "person_id": f"eq.{person_id}",
        "kind": f"neq.{Kind.AVOID}",
        "left_out_at": "is.null",
        "select": store.NOTE_COLUMNS,
        "order": "id.desc",
        "limit": str(most),
    }
    rows = await _notes(person_id, params)
    return [
        Memory(Kind(row["kind"]), row["text"], datetime.fromisoformat(row["created_at"]))
        for row in reversed(rows)
    ]


async def avoided(person_id: int) -> list[Memory]:
    """All of it, however old."""
    params = {
        "person_id": f"eq.{person_id}",
        "kind": f"eq.{Kind.AVOID}",
        "select": store.NOTE_COLUMNS,
        "order": "id.asc",
    }
    rows = await _notes(person_id, params)
    return [
        Memory(Kind.AVOID, row["text"], datetime.fromisoformat(row["created_at"])) for row in rows
    ]


# --- what they decide themselves


async def refuse(person_id: int) -> datetime:
    """Everything goes, in every place where it could come from. First the time, so that a call that is
    being looked at now adds nothing. What they'd rather not talk about stays, for their own sake."""
    now = datetime.now(UTC)
    params = {"id": f"eq.{person_id}"}
    at = {"memory_refused_at": now.isoformat()}
    await store._send("PATCH", "people", params=params, json=at)
    await store._send("DELETE", _TABLE, params={"person_id": f"eq.{person_id}"})
    told = {"person_id": f"eq.{person_id}", "kind": f"neq.{Kind.AVOID}", "left_out_at": "is.null"}
    values = {"left_out_at": store._now(), "looked_at": store._now()}
    await store._send("PATCH", "memories", params=told, json=values)
    return now


async def allow_again(person_id: int) -> None:
    params = {"id": f"eq.{person_id}"}
    await store._send("PATCH", "people", params=params, json={"memory_refused_at": None})


async def any_of(person_ids: Sequence[int]) -> bool:
    if not person_ids:
        return False
    params = {"person_id": f"in.({','.join(map(str, person_ids))})", "select": "id", "limit": "1"}
    return bool(await store._send("GET", _TABLE, params=params))
