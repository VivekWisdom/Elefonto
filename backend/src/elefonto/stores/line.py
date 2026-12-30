"""The shared phone number: on whose lists a caller is, and each user's two switches."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .. import store
from ..core.rules import Person

TURNED_AWAY = "turned_away"  # counted like usage, but it limits nothing
MOST_FOUND = 10
COUNTED_KEPT = timedelta(days=7)  # far longer than Sarvam tries to deliver a call


@dataclass(frozen=True)
class Reached:
    """One of those a call may be for."""

    user: store.User
    person: Person | None  # who rings, on that user's list


@dataclass(frozen=True)
class Switches:
    line_on: bool = False
    only_my_people: bool = False


async def on_lists(phone_key: str) -> list[Reached]:
    """Everyone who has this number on their list and switched the shared line on, always in the
    same order. Only accounts that the owner named, and the owner (`phone_line.is_named`): the
    database leaves the others out, so they can't take up the limit."""
    return await having(phone_key, **{"user.line_on": "is.true"})


async def having(phone_key: str, **only_if: str) -> list[Reached]:
    """The only query that looks into more than one space, so it is used for nothing but an incoming
    call: `on_lists`, and `on_lists` in `missed.py`. The link is named, because people could point at
    users in a second way."""
    params = {
        "phone_key": f"eq.{phone_key}",
        "user.or": "(is_owner.is.true,phone_access.is.true)",
        "select": f"*,user:users!people_user_id_fkey!inner({store.USER_COLUMNS})",
        "order": "user_id",
        "limit": MOST_FOUND,
    }
    rows = await store._send("GET", "people", params=params | only_if)
    found = [Reached(store._user(row["user"]), store._pick(Person, row)) for row in rows]
    return [each for each in found if not each.user.expired]


async def switches(user_id: int) -> Switches:
    params = {"id": f"eq.{user_id}", "select": "line_on,only_my_people"}
    rows = await store._send("GET", "users", params=params)
    return store._pick(Switches, rows[0]) if rows else Switches()


async def count_turned_away(user_id: int) -> None:
    """Only that it happened. Nothing about who rang."""
    await store._send("POST", "usage", json={"kind": TURNED_AWAY, "user_id": user_id})


async def turned_away_today(user_id: int) -> int:
    since = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    params = {
        "kind": f"eq.{TURNED_AWAY}",
        "user_id": f"eq.{user_id}",
        "created_at": f"gte.{since}",
    }
    return await store._count("usage", params)


async def first_time(mark: str) -> bool:
    """Whether the length of this call wasn't counted yet. `mark` is made from the call's ID and can't
    be turned back, and the row says nothing else: no number, no account, no length. Like a limit, it
    is written first and then looked for, so of two deliveries at once only one is the first."""
    row = {"kind": store.COUNTED_CALL, "network": mark}
    mine = (await store._send("POST", "usage", json=row))[0]["id"]
    since = (datetime.now(UTC) - COUNTED_KEPT).isoformat()
    params = {
        "kind": f"eq.{store.COUNTED_CALL}",
        "network": f"eq.{mark}",
        "created_at": f"gte.{since}",
        "id": f"lt.{mine}",
        "select": "id",
        "limit": 1,
    }
    return not await store._send("GET", "usage", params=params)


async def forget_counted() -> None:
    before = (datetime.now(UTC) - COUNTED_KEPT).isoformat()
    params = {"kind": f"eq.{store.COUNTED_CALL}", "created_at": f"lt.{before}"}
    await store._send("DELETE", "usage", params=params)
