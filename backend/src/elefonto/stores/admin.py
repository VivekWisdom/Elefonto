"""What the admin page keeps: whose a phone line is, which features are off, and who changed what.

It reads accounts, and of those only what the page shows. Never anything from inside a space, except
one row for a call that comes in: whoever rings, on the list of the account that the line belongs to.
"""

import logging
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime

from .. import store
from ..core.rules import Person
from .costs import priced

logger = logging.getLogger("elefonto.admin")

SHOWN = 50
LINE, FEATURE = "line:", "feature:"  # how a key begins
FAILED = "failed:"  # before it in the log, when that change didn't go through


@dataclass(frozen=True)
class Kept:
    off: frozenset[str] = frozenset()  # features
    # By line, the ID of its account. None: that account was deleted. Not in here: never linked.
    lines: Mapping[str, int | None] = field(default_factory=dict)
    since: Mapping[str, datetime] = field(default_factory=dict)  # by line, when it was linked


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
class Listed(Account):
    last_used_on: str | None  # a day, and never a time
    rupees: float  # what it cost in the last 28 days


@dataclass(frozen=True)
class Known(Account):
    last_used_on: str | None
    calls_month: int  # that they started: no samples, and no practice


@dataclass(frozen=True)
class Page:
    total: int
    accounts: list[Listed]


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


KEPT = "key,is_on,user_id,changed_at"


def _kept(rows: list[dict]) -> Kept:
    linked = [row for row in rows if row["key"].startswith(LINE)]
    return Kept(
        off=frozenset(
            row["key"].removeprefix(FEATURE)
            for row in rows
            if row["key"].startswith(FEATURE) and row["is_on"] is False
        ),
        lines={row["key"].removeprefix(LINE): row["user_id"] for row in linked},
        since={
            row["key"].removeprefix(LINE): datetime.fromisoformat(row["changed_at"])
            for row in linked
        },
    )


async def read() -> Kept:
    return _kept(await store._send("GET", "service_settings", params={"select": KEPT}))


async def read_for_call(line: str, phone_key: str | None) -> tuple[Kept, Home | None]:
    """The same, and in that one request whose the line is and who rings. A call waits for this, so
    nothing may be asked for one after the other. The link is named for the reason in `line.py`."""
    who = ",people!people_user_id_fkey(*)" if phone_key else ""
    params = {"select": f"{KEPT},user:users({store.USER_COLUMNS}{who})"}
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
        json=row | {"changed_at": store._now()},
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


async def page_of_accounts(sorted_by: str, page: int, wanted: str | None = None) -> Page:
    """`SHOWN` of them, sorted by "newest", "active" or "cost". `wanted` is a part of an email, which
    stays out of the address."""
    asked = {"prices": priced(), "sorted": sorted_by, "page": page, "wanted": wanted}
    found = await store._send("POST", "rpc/list_accounts", json=asked)
    return Page(found["total"], [store._pick(Listed, row) for row in found["accounts"]])


async def one(user_id: int) -> Known | None:
    row = await store._send("POST", "rpc/read_account", json={"who": user_id})
    return store._pick(Known, row) if row else None


async def with_email(part: str) -> list[Account]:
    """Everyone whose email has this in it, the exact one first. The email stays out of the address."""
    rows = await store._send("POST", "rpc/find_accounts", json={"wanted": part})
    return [store._pick(Account, row) for row in rows]


async def all_with(email: str) -> list[Account]:
    """Exactly this one. Two accounts can have it, when someone made theirs anew at Google."""
    return [one for one in await with_email(email) if (one.email or "").lower() == email]


async def the_one_with(email: str) -> Account | None:
    """None also if there are two, because nobody could tell which is meant."""
    exact = await all_with(email)
    return exact[0] if len(exact) == 1 else None


async def by_id(user_ids: Iterable[int]) -> dict[int, Account]:
    """Those that are still there."""
    wanted = sorted(set(user_ids))
    if not wanted:
        return {}
    params = {"id": f"in.({','.join(map(str, wanted))})", "select": ACCOUNT}
    rows = await store._send("GET", "users", params=params)
    return {row["id"]: store._pick(Account, row) for row in rows}


async def deactivated_among(user_ids: Iterable[int]) -> set[int]:
    wanted = sorted(set(user_ids))
    if not wanted:
        return set()
    params = {
        "id": f"in.({','.join(map(str, wanted))})",
        "deactivated_at": "not.is.null",
        "select": "id",
    }
    return {row["id"] for row in await store._send("GET", "users", params=params)}


# --- the log. The database lets nobody change a line, or delete one of the last year, our server neither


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


@asynccontextmanager
async def written_down(
    by_user: int, what: str, old: object, new: object, about_users: Iterable[int | None] = (None,)
) -> AsyncIterator[None]:
    """Around a change. The log is written before it, and if the change then fails, a second line says
    so: the first one can't be taken back."""
    about = list(about_users)
    for each in about:
        await write_down(by_user, what, old, new, each)
    try:
        yield
    except Exception:
        try:
            for each in about:
                await write_down(by_user, FAILED + what, old, new, each)
        except store.StoreError as error:
            logger.error("nor was it written down that a change failed (%s)", type(error).__name__)
        raise


async def had_line(line: str, since: datetime | None, until: datetime) -> list[int]:
    """Whose this line was at any moment between the two, before what it is now, as the log has it.
    Without `since`, everyone who ever had it until then."""
    params = {"what": f"eq.{LINE}{line}", "select": "at,old_value", "order": "id.asc"}
    if since:
        params["at"] = f"gt.{since.isoformat()}"
    found = []
    for row in await store._send("GET", "admin_log", params=params):
        if row["old_value"]:
            found.append(int(row["old_value"]))
        if datetime.fromisoformat(row["at"]) > until:
            break  # whoever had it after this one never had it then
    return list(dict.fromkeys(found))


async def forget_old_changes() -> None:
    """Those older than a year. Before the migration there is no log."""
    try:
        await store._send("POST", "rpc/forget_old_changes", json={})
    except store.Missing:
        pass


async def newest_changes() -> list[Change]:
    params = {
        "select": "at,by_user,what,about_user,old_value,new_value",
        "order": "id.desc",
        "limit": SHOWN,
    }
    return [
        store._pick(Change, row) for row in await store._send("GET", "admin_log", params=params)
    ]
