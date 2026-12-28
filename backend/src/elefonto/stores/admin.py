"""What the admin page keeps: whose a phone line is, which features are off, and who changed what.

It reads accounts, and of those only what the page shows. Never anything from inside a space, except
one row for a call that comes in: whoever rings, on the list of the account that the line belongs to.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from .. import store
from ..core.rules import Person

SHOWN = 50
LINE, FEATURE = "line:", "feature:"  # how a key begins


@dataclass(frozen=True)
class Kept:
    off: frozenset[str] = frozenset()  # features
    # By line, the ID of its account. None: that account was deleted. Not in here: never linked.
    lines: Mapping[str, int | None] = field(default_factory=dict)


@dataclass(frozen=True)
class Home:
    """The account that a line was linked to, and who rings, if they are on its list."""

    user: store.User | None
    person: Person | None


@dataclass(frozen=True)
class Account:
    """All that an admin sees of one."""

    id: int
    name: str
    email: str | None
    created_at: str
    phone_access: bool
    is_owner: bool


@dataclass(frozen=True)
class Change:
    at: datetime
    by_user: int
    what: str
    about_user: int | None
    old_value: str | None
    new_value: str | None


ACCOUNT = "id,name,email,created_at,phone_access,is_owner"


# --- what is kept


def _kept(rows: list[dict]) -> Kept:
    return Kept(
        off=frozenset(
            row["key"].removeprefix(FEATURE)
            for row in rows
            if row["key"].startswith(FEATURE) and row["is_on"] is False
        ),
        lines={
            row["key"].removeprefix(LINE): row["user_id"]
            for row in rows
            if row["key"].startswith(LINE)
        },
    )


async def read() -> Kept:
    return _kept(
        await store._send("GET", "service_settings", params={"select": "key,is_on,user_id"})
    )


async def read_for_call(line: str, phone_key: str | None) -> tuple[Kept, Home | None]:
    """The same, and in that one request whose the line is and who rings. A call waits for this, so
    nothing may be asked for one after the other. The link is named for the reason in `line.py`."""
    who = ",people!people_user_id_fkey(*)" if phone_key else ""
    params = {"select": f"key,is_on,user_id,user:users({store.USER_COLUMNS}{who})"}
    if phone_key:
        params["user.people.phone_key"] = f"eq.{phone_key}"
    rows = await store._send("GET", "service_settings", params=params)
    row = next((one for one in rows if one["key"] == LINE + line), None)
    if row is None:
        return _kept(rows), None
    if row["user"] is None:
        return _kept(rows), Home(None, None)
    people = row["user"].get("people")
    person = store._pick(Person, people[0]) if people else None
    return _kept(rows), Home(store._user(row["user"]), person)


async def _keep(row: dict) -> None:
    await store._send(
        "POST",
        "service_settings",
        prefer="resolution=merge-duplicates",
        params={"on_conflict": "key"},
        json=row,
    )


async def link(line: str, user_id: int) -> None:
    await _keep({"key": LINE + line, "user_id": user_id})


async def switch(feature: str, *, on: bool) -> None:
    await _keep({"key": FEATURE + feature, "is_on": on})


# --- accounts


async def accounts() -> list[Account]:
    """The ones that may use the phone line first, then the newest."""
    params = {
        "auth_user_id": "not.is.null",
        "select": ACCOUNT,
        "order": "phone_access.desc,created_at.desc",
        "limit": SHOWN,
    }
    return [store._pick(Account, row) for row in await store._send("GET", "users", params=params)]


async def with_email(part: str) -> list[Account]:
    """Everyone whose email has this in it, the exact one first. The email stays out of the address."""
    rows = await store._send("POST", "rpc/find_accounts", json={"wanted": part})
    return [store._pick(Account, row) for row in rows]


async def the_one_with(email: str) -> Account | None:
    """None also if there are two, because nobody could tell which is meant."""
    exact = [one for one in await with_email(email) if (one.email or "").lower() == email]
    return exact[0] if len(exact) == 1 else None


async def by_id(user_ids: Iterable[int]) -> dict[int, Account]:
    """Those that are still there."""
    wanted = sorted(set(user_ids))
    if not wanted:
        return {}
    params = {"id": f"in.({','.join(map(str, wanted))})", "select": ACCOUNT}
    rows = await store._send("GET", "users", params=params)
    return {row["id"]: store._pick(Account, row) for row in rows}


# --- the log. The database lets nobody change or delete a line, our server neither


async def write_down(
    by_user: int, what: str, old: object, new: object, about_user: int | None = None
) -> None:
    """Before the change. If this fails, nothing may be changed."""
    row = {
        "by_user": by_user,
        "what": what,
        "about_user": about_user,
        "old_value": None if old is None else str(old),
        "new_value": str(new),
    }
    await store._send("POST", "admin_log", json=row)


async def newest_changes() -> list[Change]:
    params = {
        "select": "at,by_user,what,about_user,old_value,new_value",
        "order": "id.desc",
        "limit": SHOWN,
    }
    return [
        store._pick(Change, row) for row in await store._send("GET", "admin_log", params=params)
    ]
