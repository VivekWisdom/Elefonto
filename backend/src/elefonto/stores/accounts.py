"""Two people with an account each, connected.

Each keeps their own row about the other, with everything that hangs on it. What is read here from
the other one's space is only what decides whether they may be rung.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from .. import store
from ..core import chat, kept_words, lasting
from ..core.rules import Person, TheirSide
from . import lasting as lines
from . import words

INVITE_LASTS = timedelta(days=7)


@dataclass(frozen=True)
class Taken:
    """An invitation that was accepted just now."""

    made_at: datetime
    tells_of_texts: bool  # whoever sent it knew that the two could write to each other


async def with_their_side(user_id: int, people: list[Person]) -> list[Person]:
    """Someone whose answer is missing keeps no side, and `why_not_call` then refuses."""
    linked = [str(one.linked_user_id) for one in people if one.linked_user_id]
    if not linked:
        return people
    params = {
        "user_id": f"in.({','.join(linked)})",
        "linked_user_id": f"eq.{user_id}",
        "select": "user_id,stopped_at,consent_at,users(ring_hours,timezone)",
    }
    sides = {
        row["user_id"]: TheirSide(
            agreed=bool(row["consent_at"]) and not row["stopped_at"], **row["users"]
        )
        for row in await store._send("GET", "people", params=params)
    }
    return [replace(one, their_side=sides.get(one.linked_user_id)) for one in people]


async def find_linked(user_id: int, linked_user_id: int) -> Person | None:
    """This user's own row about that account."""
    params = {"user_id": f"eq.{user_id}", "linked_user_id": f"eq.{linked_user_id}"}
    rows = await store._send("GET", "people", params=params)
    if not rows:
        return None
    return (await with_their_side(user_id, [store._pick(Person, rows[0])]))[0]


async def has_any(user_id: int) -> bool:
    """Whether this user is connected with anyone, as far as their own rows tell."""
    params = {
        "user_id": f"eq.{user_id}",
        "linked_user_id": "not.is.null",
        "stopped_at": "is.null",
        "select": "id",
        "limit": 1,
    }
    return bool(await store._send("GET", "people", params=params))


def _texts(agreed_at: str | None) -> dict:
    """Only while there is a chat: before that the column may not be there. Nothing is lost by it,
    because a yes from before the two were connected again doesn't count."""
    return {"texts_agreed_at": agreed_at} if chat.is_on() else {}


async def link(
    person_id: int, linked_user_id: int, *, told_of_mood: bool, told_of_texts: bool
) -> None:
    """They both said yes just now, which also takes back an earlier ending. Only for a row that
    is about nobody else's account."""
    now = store._now()
    params = {
        "id": f"eq.{person_id}",
        "or": f"(linked_user_id.is.null,linked_user_id.eq.{linked_user_id})",
    }
    values = {
        "linked_user_id": linked_user_id,
        "consent_at": now,
        "mood_told_at": now if told_of_mood else None,
        "stopped_at": None,
        "stop_heard_at": None,
    } | _texts(now if told_of_texts else None)
    if not await store._send("PATCH", "people", params=params, json=values):
        raise store.StoreError("this person has another account")


async def end(user_id: int, other_id: int) -> None:
    """For both, and for good: only a new invite that is accepted brings it back."""
    mine = f"and(user_id.eq.{user_id},linked_user_id.eq.{other_id})"
    theirs = f"and(user_id.eq.{other_id},linked_user_id.eq.{user_id})"
    params = {"or": f"({mine},{theirs})", "stopped_at": "is.null"}
    values = {"stopped_at": store._now()} | _texts(None)
    await store._send("PATCH", "people", params=params, json=values)


def _counts(row: dict) -> bool:
    agreed, connected = row["texts_agreed_at"], row["consent_at"]
    if not agreed or not connected:
        return False
    return datetime.fromisoformat(agreed) >= datetime.fromisoformat(connected)


async def texts_agreed(user_id: int, other_id: int) -> tuple[bool, bool]:
    """Who of the two said yes to texts since they were connected: this user, and the other one."""
    mine = f"and(user_id.eq.{user_id},linked_user_id.eq.{other_id})"
    theirs = f"and(user_id.eq.{other_id},linked_user_id.eq.{user_id})"
    params = {"or": f"({mine},{theirs})", "select": "user_id,consent_at,texts_agreed_at"}
    rows = await store._send("GET", "people", params=params)
    said = {row["user_id"] for row in rows if _counts(row)}
    return user_id in said, other_id in said


async def confirm(user_id: int, person: Person) -> None:
    """They still say yes to calls. The time has to be a new one, because a stop from an older call
    can reach us late, or twice (`store.may_have_stopped`). That is no new connection, so a yes to
    texts that counted goes on counting."""
    texts = {}
    if person.linked_user_id and chat.is_on():
        mine, _ = await texts_agreed(user_id, person.linked_user_id)
        if mine:
            now = store._now()
            texts = {"consent_at": now} | _texts(now)
    lasts = await lines.goes_on(person)
    await store.record_consent(person.id, **texts)
    if lasts:
        await lines.they_agreed(person.id)


async def agree_to_texts(person_id: int) -> None:
    """The user's own yes, in their own row."""
    await store._send(
        "PATCH", "people", params={"id": f"eq.{person_id}"}, json=_texts(store._now())
    )


async def leave_all(user_id: int) -> None:
    """Their account goes. For the others it is as if they never had one, and nobody rings them
    before they are asked again. Without it they couldn't delete what was written down any more, so
    that goes first."""
    if kept_words.is_on():
        await words.forget_about(user_id)
    if lasting.is_on():
        for person_id in await words.rows_about(user_id):
            await lines.forget_all(person_id)
    params = {"linked_user_id": f"eq.{user_id}"}
    values = {"linked_user_id": None, "consent_at": None} | _texts(None)
    await store._send("PATCH", "people", params=params, json=values)


# --- invites


async def save_invite(person_id: int, code_hash: str, *, tells_of_texts: bool) -> None:
    """Replaces the one before, so only the newest works."""
    ends = (datetime.now(UTC) + INVITE_LASTS).isoformat()
    row = {"person_id": person_id, "code_hash": code_hash, "expires_at": ends}
    if chat.is_on():
        row["tells_of_texts"] = tells_of_texts
    else:  # nothing of the one before may stay in its row
        await forget_invite(person_id)
    await store._send(
        "POST",
        "account_invites",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "person_id"},
        json=row,
    )


async def invited(user_id: int) -> set[int]:
    """Whose invitation is still open."""
    params = {
        "expires_at": f"gt.{store._now()}",
        "people.user_id": f"eq.{user_id}",
        "select": "person_id,people!inner(id)",
    }
    rows = await store._send("GET", "account_invites", params=params)
    return {row["person_id"] for row in rows}


async def find_invite(code_hash: str) -> store.Paired | None:
    """Who sent it, and which of their people it is for. Looking doesn't use it."""
    still = f"gt.{store._now()}"
    row = await store._by_hash("account_invites", "code_hash", code_hash, expires_at=still)
    return store.Paired(**store._paired(row)) if row else None


async def take_invite(code_hash: str) -> Taken | None:
    """Uses it up. None if someone was first."""
    params = {"code_hash": f"eq.{code_hash}", "expires_at": f"gt.{store._now()}"}
    rows = await store._send("DELETE", "account_invites", params=params)
    if not rows:
        return None
    made_at = datetime.fromisoformat(rows[0]["expires_at"]) - INVITE_LASTS
    return Taken(made_at, bool(rows[0].get("tells_of_texts")))


async def forget_invite(person_id: int) -> None:
    await store._send("DELETE", "account_invites", params={"person_id": f"eq.{person_id}"})


async def forget_old_invites() -> None:
    params = {"expires_at": f"lte.{store._now()}"}
    await store._send("DELETE", "account_invites", params=params)
