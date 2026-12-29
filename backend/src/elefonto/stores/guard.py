"""Calls that the guard answered. What happened, and never a number or what was said, but for one short
message that the caller knew of. Whoever is told of a call has a row of their own (`core/guard.py`)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core.language import Language
from ..core.rules import Person
from . import accounts

RINGS_FOR = timedelta(seconds=30)  # the same as when an account rings
STARTS_WITHIN = timedelta(minutes=5)  # a call that nobody came into by then is over
SHOWN = 20

_SHOWN = "id,created_at,language,state,outcome,signs,worrying,unchecked,message,steps"


@dataclass(frozen=True)
class GuardCall:
    """The row of the account whose phone it is about."""

    id: UUID
    user: store.User
    language: Language  # that it begins in
    finds_language: bool  # and it goes on in the one that the caller speaks
    created_at: datetime
    state: str
    message: str | None
    rings_until: datetime | None
    answered: bool
    ended: bool

    def rings(self, now: datetime) -> bool:
        return bool(
            self.rings_until and now < self.rings_until and not (self.answered or self.ended)
        )


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


async def new(user_id: int, language: Language, *, finds_language: bool) -> UUID:
    call_id = str(uuid4())
    row = {"id": call_id, "call_id": call_id, "user_id": user_id, "language": language}
    await store._send("POST", "guard_calls", json=row | {"finds_language": finds_language})
    return UUID(call_id)


async def _one(**params: str) -> GuardCall | None:
    wanted = {"person_id": "is.null", "select": "*,users(*,voices(*))", "limit": 1}
    rows = await store._send("GET", "guard_calls", params=wanted | params)
    if not rows:
        return None
    row = rows[0]
    return GuardCall(
        id=UUID(row["id"]),
        user=store._user(row["users"]),
        language=Language(row["language"]),
        finds_language=row["finds_language"],
        created_at=datetime.fromisoformat(row["created_at"]),
        state=row["state"],
        message=row["message"],
        rings_until=_time(row["rings_until"]),
        answered=row["answered_at"] is not None,
        ended=row["ended_at"] is not None,
    )


async def find(call_id: UUID) -> GuardCall | None:
    return await _one(id=f"eq.{call_id}")


async def ringing_for(user_id: int) -> GuardCall | None:
    """The newest call that rings this account now."""
    return await _one(
        user_id=f"eq.{user_id}",
        rings_until=f"gt.{store._now()}",
        answered_at="is.null",
        ended_at="is.null",
        order="created_at.desc",
    )


async def save(call_id: UUID, **values) -> None:
    """In every row about this call, so that whoever is told reads the same."""
    params = {"call_id": f"eq.{call_id}"}
    await store._send("PATCH", "guard_calls", params=params, json=values)


async def answer(call_id: UUID) -> bool:
    """False if it stopped ringing, or another of their phones was first."""
    now = store._now()
    params = {
        "id": f"eq.{call_id}",
        "answered_at": "is.null",
        "ended_at": "is.null",
        "rings_until": f"gt.{now}",
    }
    return bool(await store._send("PATCH", "guard_calls", params=params, json={"answered_at": now}))


async def tell(call: GuardCall, others: Sequence[tuple[store.User, Person]], **values) -> None:
    """A copy for each of them, in their own space. `values` are what is known by now."""
    rows = [
        {
            "id": str(uuid4()),
            "call_id": str(call.id),
            "user_id": user.id,
            "person_id": person.id,
            "created_at": call.created_at.isoformat(),
            "language": call.language,
        }
        | values
        for user, person in others
    ]
    if rows:
        await store._send(
            "POST",
            "guard_calls",
            prefer="resolution=ignore-duplicates",
            params={"on_conflict": "call_id,user_id"},
            json=rows,
        )


async def lately(user_id: int) -> list[dict]:
    """Newest first, also the ones on the phones of others, with the name the user gave them."""
    params = {
        "user_id": f"eq.{user_id}",
        "outcome": "not.is.null",
        "select": f"{_SHOWN},people(id,name)",
        "order": "created_at.desc",
        "limit": SHOWN,
    }
    return await store._send("GET", "guard_calls", params=params)


async def mine(user_id: int, call_id: UUID) -> dict | None:
    params = {
        "id": f"eq.{call_id}",
        "user_id": f"eq.{user_id}",
        "select": f"{_SHOWN},rings_until,answered_at,people(id,name)",
    }
    rows = await store._send("GET", "guard_calls", params=params)
    return rows[0] if rows else None


async def forget(user_id: int, call_id: UUID) -> None:
    """Only one's own row."""
    params = {"id": f"eq.{call_id}", "user_id": f"eq.{user_id}"}
    await store._send("DELETE", "guard_calls", params=params)


async def forget_old() -> None:
    """After as long as the calls from other numbers on the phone line."""
    before = (datetime.now(UTC) - store.OTHERS_KEPT).isoformat()
    try:
        await store._send("DELETE", "guard_calls", params={"created_at": f"lt.{before}"})
    except store.Missing:
        return  # its migration isn't there yet


# --- who else is told


def _is_told(row: dict) -> bool:
    agreed, connected = row["guard_told_at"], row["consent_at"]
    if not agreed or not connected:
        return False
    return datetime.fromisoformat(agreed) >= datetime.fromisoformat(connected)


async def who_may_be_told(user_id: int) -> list[tuple[Person, bool]]:
    """Adults with an account, connected with the user on both sides, and whether they are told."""
    params = {
        "user_id": f"eq.{user_id}",
        "linked_user_id": "not.is.null",
        "stopped_at": "is.null",
        "consent_at": "not.is.null",
        "is_adult": "is.true",
        "select": "*",
        "order": "id",
    }
    rows = await store._send("GET", "people", params=params)
    told = {row["id"]: _is_told(row) for row in rows}
    people = await accounts.with_their_side(user_id, [store._pick(Person, row) for row in rows])
    return [(one, told[one.id]) for one in people if one.their_side and one.their_side.agreed]


async def set_told(person_id: int, told: bool) -> None:
    values = {"guard_told_at": store._now() if told else None}
    await store._send("PATCH", "people", params={"id": f"eq.{person_id}"}, json=values)


async def told(user_id: int) -> list[tuple[store.User, Person]]:
    """Each of them, with their own row about this user."""
    found = []
    for person, is_told in await who_may_be_told(user_id):
        if not is_told:
            continue
        them = await store.find_user_by_id(person.linked_user_id)
        about_user = await accounts.find_linked(person.linked_user_id, user_id)
        if them and about_user:
            found.append((them, about_user))
    return found
