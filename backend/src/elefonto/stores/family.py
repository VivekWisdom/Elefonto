"""Family calls: only which link leads where, and who was taken out. Gone once a call is over, or after
a day. Never who was in it, a language or a word.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from .. import store
from ..core import family

_ALL = f"*,users({store.USER_COLUMNS})"


@dataclass(frozen=True)
class FamilyCall:
    id: UUID
    host: store.User
    host_name: str  # what the others read before they come in
    created_at: datetime
    links: int = 0  # how often there was a new one
    taken_out: tuple[str, ...] = ()
    ai_since: str | None = None  # when the AI was last sent for

    @property
    def ends_at(self) -> datetime:
        return self.created_at + family.LINK_LASTS


def _read(row: dict) -> FamilyCall | None:
    found = FamilyCall(
        id=UUID(row["id"]),
        host=store._user(row["users"]),
        host_name=row["host_name"],
        created_at=datetime.fromisoformat(row["created_at"]),
        links=row["links"],
        taken_out=tuple(row["taken_out"]),
        ai_since=row["ai_since"],
    )
    return None if family.is_over(found.created_at, datetime.now(UTC)) else found


async def add(
    host: store.User, host_name: str, secret: str, circle_id: int | None = None
) -> FamilyCall | None:
    """None: that circle has an open call already. The database knows it, also of two at once."""
    new = uuid4()
    row = {
        "id": str(new),
        "user_id": host.id,
        "host_name": host_name,
        "code_key": family.code_key(secret, family.code(secret, new, 0)),
    }
    if circle_id is None:
        saved = await store._send("POST", "family_calls", json=row)
    else:
        await forget_old(circle_id)  # its row stays until the clean-up, and there is room for one
        saved = await store._send(
            "POST",
            "family_calls",
            prefer="resolution=ignore-duplicates",
            params={"on_conflict": "circle_id"},
            json=row | {"circle_id": circle_id},
        )
    if not saved:
        return None
    return FamilyCall(new, host, host_name, datetime.fromisoformat(saved[0]["created_at"]))


async def of_circle(user_id: int, circle_id: int) -> FamilyCall | None:
    return await _find(user_id=f"eq.{user_id}", circle_id=f"eq.{circle_id}")


async def _find(**wanted: str) -> FamilyCall | None:
    rows = await store._send("GET", "family_calls", params=wanted | {"select": _ALL})
    return _read(rows[0]) if rows else None


async def find(call: UUID) -> FamilyCall | None:
    return await _find(id=f"eq.{call}")


async def find_by_code(code_key: str) -> FamilyCall | None:
    return await _find(code_key=f"eq.{code_key}")


async def open_ones(user_id: int) -> int:
    since = (datetime.now(UTC) - family.LINK_LASTS).isoformat()
    params = {"user_id": f"eq.{user_id}", "created_at": f"gt.{since}"}
    return await store._count("family_calls", params)


async def take_out(call: FamilyCall, identity: str, secret: str) -> FamilyCall | None:
    """They stay out, and the link they had lets nobody in any more. None if another change came
    first: every change makes a new link, so the count of links tells."""
    links = call.links + 1
    out = [*dict.fromkeys([*call.taken_out, identity])]
    row = {
        "links": links,
        "taken_out": out,
        "code_key": family.code_key(secret, family.code(secret, call.id, links)),
    }
    params = {"id": f"eq.{call.id}", "links": f"eq.{call.links}"}
    if not await store._send("PATCH", "family_calls", params=params, json=row):
        return None
    return replace(call, links=links, taken_out=tuple(out))


async def send_for_ai(call: FamilyCall) -> FamilyCall | None:
    """Only one of those who come in at the same moment may. None for all the others."""
    now = store._now()
    before = f"eq.{call.ai_since}" if call.ai_since else "is.null"
    params = {"id": f"eq.{call.id}", "ai_since": before}
    row = {"ai_since": now}
    written = await store._send("PATCH", "family_calls", params=params, json=row)
    return replace(call, ai_since=written[0]["ai_since"]) if written else None


async def ai_didnt_come(call: FamilyCall) -> None:
    """So that the next one who comes in may try again."""
    params = {"id": f"eq.{call.id}", "ai_since": f"eq.{call.ai_since}"}
    await store._send("PATCH", "family_calls", params=params, json={"ai_since": None})


async def forget(call: UUID) -> None:
    await store._send("DELETE", "family_calls", params={"id": f"eq.{call}"})


async def forget_old(circle_id: int | None = None) -> None:
    before = (datetime.now(UTC) - family.LINK_LASTS).isoformat()
    params = {"created_at": f"lte.{before}"}
    if circle_id is not None:
        params["circle_id"] = f"eq.{circle_id}"
    await store._send("DELETE", "family_calls", params=params)
