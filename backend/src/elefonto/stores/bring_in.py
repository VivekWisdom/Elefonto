"""Calls at a set time that bring the user in. They are rows of `phone_rings`, one for each ring, so none
can count twice. Never a number, and nothing that was said."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from .. import store
from ..core import bring_in
from ..core.bring_in import Comes, Say, Times
from ..core.rules import Person

_WHO = f"people(*,user:users!people_user_id_fkey({store.USER_COLUMNS}))"
_OPEN = {"ended_at": "is.null", "blocked_at": "is.null", "told_agent_at": "is.null"}
_TIMES = (
    *("answered_at", "free_at", "noticed_at", "join_pressed_at", "told_agent_at"),
    *("blocked_at", "talked_at", "seen_at", "ended_at", "other_at"),
)
_NUMBERS = ("answers", "read_turns", "free_turn")
_COLUMNS = ("created_at", "comes", *_NUMBERS, "blocked_for", "talked", *_TIMES)


@dataclass(frozen=True)
class Brought:
    id: UUID
    ring: str  # how it went, as Sarvam says: "ringing" until then
    timed_call: UUID | None
    code: str
    at: Times
    person: Person
    user: store.User

    @property
    def comes(self) -> Comes:
        return self.at.comes


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _times(row: dict) -> Times:
    return Times(
        rang_at=datetime.fromisoformat(row["created_at"]),
        comes=Comes(row["comes"]),
        answers=row["answers"] or 0,
        read_turns=row["read_turns"] or 0,
        free_turn=row["free_turn"],
        blocked_for=row["blocked_for"],
        talked=row["talked"],
        **{name: _time(row[name]) for name in _TIMES},
    )


def _brought(row: dict) -> Brought:
    return Brought(
        id=UUID(row["id"]),
        ring=row["state"],
        timed_call=UUID(row["timed_call"]) if row["timed_call"] else None,
        code=row["code"],
        at=_times(row),
        person=store._pick(Person, row["people"]),
        user=store._user(row["people"]["user"]),
    )


async def _all(**which: str) -> list[Brought]:
    params = {"select": f"*,{_WHO}", "order": "created_at.desc", "limit": 20} | which
    return [_brought(row) for row in await store._send("GET", "phone_rings", params=params)]


async def find(ring_id: UUID) -> Brought | None:
    """None also for a ring that brings nobody in."""
    rows = await store._send(
        "GET", "phone_rings", params={"id": f"eq.{ring_id}", "select": f"*,{_WHO}"}
    )
    return _brought(rows[0]) if rows and rows[0].get("comes") else None


async def by_code(code: str) -> Brought | None:
    found = await _all(code=f"eq.{code}")
    return found[0] if found else None


async def lately(user_id: int, now: datetime) -> list[Brought]:
    """This user's that may still go on, the newest first."""
    rows = await store._send(
        "GET",
        "phone_rings",
        params={
            "comes": "not.is.null",
            "created_at": f"gt.{(now - bring_in.HEARD_WITHIN).isoformat()}",
            "people.user_id": f"eq.{user_id}",
            "select": f"*,{_WHO.replace('people(', 'people!inner(')}",
            "order": "created_at.desc",
        },
    )
    return [_brought(row) for row in rows]


async def not_known(user_id: int, since: datetime) -> list[Brought]:
    """That came to the user's own phone, and nobody has told us whether the two talked."""
    rows = await store._send(
        "GET",
        "phone_rings",
        params={
            "comes": f"eq.{Comes.PHONE}",
            "told_agent_at": f"gt.{since.isoformat()}",
            "talked": "is.null",
            "people.user_id": f"eq.{user_id}",
            "select": f"*,{_WHO.replace('people(', 'people!inner(')}",
            "order": "told_agent_at.desc",
        },
    )
    return [_brought(row) for row in rows]


async def left_open(before: datetime) -> list[Brought]:
    """On the page, connected before then, and with no end that we know of."""
    return await _all(
        comes=f"eq.{Comes.PAGE}", told_agent_at=f"lt.{before.isoformat()}", ended_at="is.null"
    )


async def were_free(chats: list[str]) -> set[str]:
    """Of these chats with a recap: those where they could have talked with the user, and it came to
    nothing."""
    params = {
        "chat_id": f"in.({','.join(chats)})",
        "comes": "not.is.null",
        "select": "chat_id," + ",".join(_COLUMNS),
    }
    rows = await store._send("GET", "phone_rings", params=params)
    return {row["chat_id"] for row in rows if bring_in.was_free(_times(row))}


# --- what happened. Where two may come at once the database decides, and only one gets True.


async def _set(ring_id: UUID, row: dict, **only_if: str) -> bool:
    params = {"id": f"eq.{ring_id}"} | only_if
    return bool(await store._send("PATCH", "phone_rings", params=params, json=row))


async def _once(ring_id: UUID, name: str, **only_if: str) -> bool:
    return await _set(ring_id, {name: store._now()}, **{name: "is.null"} | only_if)


async def answered(ring_id: UUID, at: datetime) -> bool:
    return await _set(ring_id, {"answered_at": at.isoformat()}, answered_at="is.null")


def _with_one_more(at: Times, *, read: bool) -> dict:
    return {"answers": at.answers + 1, "read_turns": at.read_turns + read}


async def came(call: Brought, *, read: bool, other: bool) -> None:
    """One more answer of theirs. Who has the phone changes only with one that was read."""
    row = _with_one_more(call.at, read=read)
    if read and other != bool(call.at.other_at):
        row["other_at"] = store._now() if other else None
    await _set(call.id, row)


async def free(call: Brought) -> bool:
    now = {"free_at": store._now(), "free_turn": call.at.answers + 1, "other_at": None}
    row = now | _with_one_more(call.at, read=True)
    return await _set(call.id, row, free_at="is.null", **_OPEN)


async def claim_notice(ring_id: UUID) -> bool:
    return await _once(ring_id, "noticed_at", free_at="not.is.null", **_OPEN)


async def press(ring_id: UUID) -> bool:
    row = {"join_pressed_at": store._now()}
    return await _set(ring_id, row, state="eq.ringing", free_at="not.is.null", **_OPEN)


async def not_now(ring_id: UUID) -> None:
    await _set(ring_id, {"join_pressed_at": None}, **_OPEN)


async def connect(call: Brought, now: datetime) -> bool:
    """True once for each call, and only while the user's press counts."""
    pressed = "not.is.null"
    if call.comes is Comes.PHONE:
        pressed = f"gte.{(now - bring_in.PRESS_LASTS).isoformat()}"
    return await _set(
        call.id,
        {"told_agent_at": store._now()},
        join_pressed_at=pressed,
        free_at="not.is.null",
        **_OPEN,
    )


async def block(ring_id: UUID, why: Say) -> bool:
    """Nobody is connected from now on. An emergency also takes the place of a stop."""
    row = {"blocked_at": store._now(), "blocked_for": why}
    if await _set(ring_id, row, blocked_at="is.null"):
        return True
    return why is Say.HELP and await _set(
        ring_id, {"blocked_for": why}, blocked_for=f"eq.{Say.STOP}"
    )


async def talk(ring_id: UUID) -> bool:
    return await _once(ring_id, "talked_at", told_agent_at="not.is.null", ended_at="is.null")


async def seen(ring_id: UUID) -> None:
    await _set(ring_id, {"seen_at": store._now()})


async def end(ring_id: UUID) -> bool:
    return await _once(ring_id, "ended_at")


async def they_say(ring_id: UUID, talked: bool) -> bool:
    """The user's answer, where nobody else can know it. The first one counts."""
    only_if = {"comes": f"eq.{Comes.PHONE}", "told_agent_at": "not.is.null", "talked": "is.null"}
    return await _set(ring_id, {"talked": talked}, **only_if)


async def chat(ring_id: UUID, call_id: UUID) -> None:
    await _set(ring_id, {"chat_id": str(call_id)}, chat_id="is.null")


KEPT = timedelta(days=2)  # so long Today asks whether the two talked
