"""Locks what was saved before `core/locked.py` was switched on. Only `scripts/lock_notes.py` uses it.

Each row is changed only if it is still as it was read, so it can run while people use the app, and
again after it broke off. Sample chats are made up and stay as they are.
"""

from collections import Counter
from collections.abc import AsyncIterator

from .. import store
from ..core import locked
from ..core.locked import Owner, Part

PAGE = 200
_MOOD = tuple(store.NOTHING_SAID)


async def _pages(table: str, **params: str) -> AsyncIterator[dict]:
    """In the order of the ID, because the rows that were locked leave the list."""
    after = None
    while True:
        more = {"id": f"gt.{after}"} if after is not None else {}
        asked = params | more | {"order": "id.asc", "limit": str(PAGE)}
        rows = await store._send("GET", table, params=asked)
        for row in rows:
            yield row
        if len(rows) < PAGE:
            return
        after = rows[-1]["id"]


async def _lock(
    table: str,
    who: Owner | None,
    part: Part,
    row: dict,
    empty: dict,
    which: dict | None = None,
) -> int:
    """How many: none if somebody changed it meanwhile. Without `who` it only counts."""
    if who is None:
        return 1
    says = {name: row[name] for name in empty}
    where = {"id": f"eq.{row['id']}"} if which is None else which
    values = part.lock(who, row, says, empty)
    where = where | {part.text: "is.null"}
    return len(await store._send("PATCH", table, params=where, json=values))


async def users() -> list[int]:
    return [row["id"] async for row in _pages("users", select="id")]


async def lock_all_of(user_id: int, *, only_count: bool) -> Counter[str]:
    """How many rows of each table were locked, or would be."""
    done: Counter[str] = Counter()
    params = {"user_id": f"eq.{user_id}", "select": "id"}
    people = [row["id"] async for row in _pages("people", **params)]
    made: list[Owner] = []

    async def who() -> Owner | None:
        """A key is made only for someone who has something to lock."""
        if only_count:
            return None
        if not made:
            made.append(await store.owner(user_id))
        return made[0]

    for person_id in people:
        about = {"person_id": f"eq.{person_id}"}
        done += await _notes_and_recaps(about, who)
        done += await _kept(about, who)
    others = {"user_id": f"eq.{user_id}", "ciphertext": "is.null", "recap": "eq.ready"}
    async for row in _pages("other_calls", **others, select="id,notes"):
        if row["notes"]:
            part = locked.OTHER_CALL
            done["other_calls"] += await _lock("other_calls", await who(), part, row, {"notes": []})
    return done


async def _notes_and_recaps(about: dict, who) -> Counter[str]:
    done: Counter[str] = Counter()
    columns = "id,call_id,kind,text,calls!inner(is_sample)"
    plain = {"ciphertext": "is.null", "calls.is_sample": "is.false", "select": columns}
    async for row in _pages("memories", **about, **plain):
        done["memories"] += await _lock("memories", await who(), locked.NOTE, row, {"text": ""})
    columns = f"id,{','.join(_MOOD)},translations,{locked.RECAP.text},{locked.TRANSLATIONS.text}"
    mine = {"is_sample": "is.false", "select": columns}
    async for row in _pages("calls", **about, **mine):
        if row[locked.RECAP.text] is None and any(row[name] is not None for name in _MOOD):
            empty = store.NOTHING_SAID
            done["recaps"] += await _lock("calls", await who(), locked.RECAP, row, empty)
        if row[locked.TRANSLATIONS.text] is None and row["translations"]:
            part, empty = locked.TRANSLATIONS, {"translations": {}}
            done["translations"] += await _lock("calls", await who(), part, row, empty)
    return done


async def _kept(about: dict, who) -> Counter[str]:
    done: Counter[str] = Counter()
    columns = f"id,person_id,text,for_jumbo,{locked.MOMENT.text}"
    async for row in _pages("moments", **about, select=columns):
        if row[locked.MOMENT.text] is None:
            done["moments"] += await _lock("moments", await who(), locked.MOMENT, row, {"text": ""})
        if row["for_jumbo"] is not None:
            # Only if the user hasn't taken it back or changed it meanwhile.
            where = {"id": f"eq.{row['id']}", "for_jumbo": "not.is.null"}
            part, empty = locked.FOR_JUMBO, {"for_jumbo": None}
            done["for_jumbo"] += await _lock("moments", await who(), part, row, empty, where)
    plain = {"ciphertext": "is.null", "english": "neq.-", "select": "id,call_id,english,texts"}
    async for row in _pages("asks", **about, **plain):
        empty = {"english": "", "texts": {}}
        done["asks"] += await _lock("asks", await who(), locked.ASK, row, empty)
    # One for each language, without an ID. It is made again from the lines when it is gone.
    months = about | {"ciphertext": "is.null", "title": "not.is.null"}
    rows = await store._send("GET", "months", params=months | {"select": "person_id"})
    done["months"] += len(rows)
    if rows and await who():
        await store._send("DELETE", "months", params=months)
    return done
