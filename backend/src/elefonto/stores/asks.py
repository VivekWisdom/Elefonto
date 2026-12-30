"""Questions made from recaps. Each goes with its person, and with the call it came from."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from .. import store
from ..core import locked
from ..core.language import Language

# A row that says only "this call has had its turn", already used. So a call is tried once, also
# when nothing came of it.
MARK = "-"
KEPT_IN_MIND = 40  # the newest, to never ask the same again


@dataclass(frozen=True)
class Ask:
    id: int
    call_id: str
    english: str
    created_at: datetime
    # By language. Empty: a page is translating it, or it couldn't be done reliably.
    texts: Mapping[str, str] = field(default_factory=dict)
    used: bool = False

    @property
    def is_mark(self) -> bool:
        return self.english == MARK

    def text_in(self, language: Language) -> str | None:
        """None when it can't be shown: never English on another screen."""
        return self.english if language is Language.ENGLISH else self.texts.get(language) or None


async def of(person_id: int) -> list[Ask]:
    """Oldest first."""
    params = {
        "person_id": f"eq.{person_id}",
        "select": f"id,call_id,english,texts,created_at,used_at,{locked.ASK.columns}",
        "order": "id.desc",
        "limit": KEPT_IN_MIND,
    }
    rows = await store._send("GET", "asks", params=params)
    rows = await store.opened(rows, locked.ASK, person_id=person_id)
    return [
        Ask(
            row["id"],
            row["call_id"],
            row["english"],
            datetime.fromisoformat(row["created_at"]),
            row["texts"],
            row["used_at"] is not None,
        )
        for row in reversed(rows)
    ]


async def claim(person_id: int, call_id: str) -> int | None:
    """The mark for this call, or None if it has one: two open pages must not both make some."""
    row = {"person_id": person_id, "call_id": call_id, "english": MARK, "used_at": store._now()}
    mine = (await store._send("POST", "asks", json=row))[0]["id"]
    params = {"call_id": f"eq.{call_id}", "id": f"lt.{mine}", "select": "id"}
    if await store._send("GET", "asks", params=params):
        await give_back(mine)
        return None
    return mine


async def give_back(mark: int) -> None:
    await store._send("DELETE", "asks", params={"id": f"eq.{mark}"})


async def save(person_id: int, call_id: str, asks: Sequence[tuple[str, dict]]) -> None:
    if not asks:
        return
    who = await store.owner(person_id=person_id)
    rows = [
        {"person_id": person_id} | _locked(who, call_id, english, texts) for english, texts in asks
    ]
    await store._send("POST", "asks", json=rows)


def _locked(who: locked.Owner | None, call_id: str, english: str, texts: Mapping) -> dict:
    row, says = {"call_id": call_id}, {"english": english, "texts": dict(texts)}
    return row | locked.ASK.lock(who, row, says, {"english": "", "texts": {}})


async def _change_texts(ask_id: int, change: Callable[[dict], dict | None]) -> bool:
    """Only on top of what was read, so that two pages never undo each other's. False if there is
    nothing to change."""
    for _ in range(4):
        columns = f"person_id,call_id,english,texts,{locked.ASK.columns}"
        params = {"id": f"eq.{ask_id}", "select": columns}
        if not (rows := await store._send("GET", "asks", params=params)):
            return False
        [row] = await store.opened(rows, locked.ASK, person_id=rows[0]["person_id"])
        after = change(dict(row["texts"]))
        if after is None:
            return False
        if locked.ASK.is_in(rows[0]):  # a new one each time it is locked
            as_read = {"nonce": f"eq.{rows[0]['nonce']}"}
        else:
            before = json.dumps(row["texts"], ensure_ascii=False)
            as_read = {"texts": f"eq.{before}", "nonce": "is.null"}
        who = await store.owner(person_id=row["person_id"])
        new = _locked(who, row["call_id"], row["english"], after)
        params = {"id": f"eq.{ask_id}"} | as_read
        if await store._send("PATCH", "asks", params=params, json=new):
            return True
    return False


async def claim_text(ask_id: int, language: Language) -> bool:
    """False if another page is translating it, or it was tried before."""
    return await _change_texts(
        ask_id, lambda texts: None if language in texts else texts | {language: ""}
    )


async def set_text(ask_id: int, language: Language, text: str | None) -> None:
    """After `claim_text`. None gives the turn back."""

    def change(texts: dict) -> dict:
        others = {one: said for one, said in texts.items() if one != language}
        return others if text is None else others | {language: text}

    await _change_texts(ask_id, change)


async def use(person_id: int, ask_id: int) -> bool:
    """False if it isn't about this person."""
    params = {"id": f"eq.{ask_id}", "person_id": f"eq.{person_id}"}
    return bool(await store._send("PATCH", "asks", params=params, json={"used_at": store._now()}))
