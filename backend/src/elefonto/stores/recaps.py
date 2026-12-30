"""One note, or a whole recap, that the user deletes. What was made from it goes too: a line that the AI
remembers, a question, a title, a translation, and the reason for a mood.

What they'd rather not talk about is in no recap that the user sees. It stays, for their own sake, and
the user isn't told of it.
"""

from collections.abc import Collection
from contextlib import suppress
from uuid import UUID

from .. import store
from ..core import recap
from ..core.recap import Kind
from . import lasting, timed_words, words


async def _forget_what_came_from(person_id: int, notes: Collection[int]) -> None:
    """Which note a title or a question came from isn't known, so all of those go."""
    with suppress(store.Missing):  # before that migration
        await lasting.forget_from(person_id, notes)
    await store.forget_titles(person_id)
    await store.forget_asks(person_id, used=True)


def _lines(row: dict) -> set[str]:
    said = {row.get(name) for name in ("question", "mood_reason", "better_time")}
    return ({note["text"] for note in row.get("memories", ())} | said) - {None}


async def _drop_translations(person_id: int, row: dict, gone: Collection[str]) -> None:
    left = {
        language: {line: said for line, said in lines.items() if line not in gone}
        for language, lines in row["translations"].items()
    }
    if left != row["translations"]:
        await store.save_translations(None, row["id"], left, person_id=person_id)


async def keep_translations(user_id: int, person_id: int, row: dict, translations: dict) -> None:
    """`row` is as it was read. Translating took a while, and the user may have deleted some of it."""
    await store.save_translations(user_id, row["id"], translations)
    now = await store.find_recap(person_id, row["id"])
    if now is None:
        return
    if row.get("better_time"):
        params = {"id": f"eq.{row['id']}", "select": "better_time"}
        now |= (await store._send("GET", "calls", params=params))[0]
    await _drop_translations(person_id, now, _lines(row) - _lines(now))


async def _mine(person_id: int, call_id: UUID | str) -> dict | None:
    row = await store.find_recap(person_id, call_id)
    return row if row and row["recap"] == "ready" else None


def without(row: dict, note_id: int) -> tuple[dict, dict]:
    """What is left of the recap's own row. The question may be about that note, so it goes."""
    [gone] = [note["text"] for note in row["memories"] if note["id"] == note_id]
    left = [note["text"] for note in row["memories"] if note["id"] != note_id]
    mood, reason = row["mood"], row["mood_reason"]
    if reason and not recap.fixed_reason(reason) and gone in reason:
        reason = " ".join(text for text in left if text in reason) or None
    elif recap.fixed_reason(reason) is recap.FixedReason.IN_THE_NOTES and not left:
        reason = None
    if not reason:
        mood = None  # never a mood without a reason
    kept = {*left, reason}
    translations = {
        language: {line: said for line, said in lines.items() if line in kept}
        for language, lines in row["translations"].items()
    }
    return store.NOTHING_SAID | {"mood": mood, "mood_reason": reason}, translations


async def forget_note(person_id: int, note_id: int) -> bool:
    """False if there is no such note about this person. The note itself goes after what was made from it,
    so that after a failure the user can press again. Then once more what was being made just then."""
    params = {
        "id": f"eq.{note_id}",
        "person_id": f"eq.{person_id}",
        "kind": f"neq.{Kind.AVOID}",
        "select": "call_id",
    }
    rows = await store._send("GET", "memories", params=params)
    row = await _mine(person_id, rows[0]["call_id"]) if rows else None
    if row is None:
        return False
    await _forget_what_came_from(person_id, [note_id])
    says, translations = without(row, note_id)
    await store.change_recap(person_id, row["id"], says, translations)
    await store._send("DELETE", "memories", params=params)
    await _forget_what_came_from(person_id, [note_id])
    if now := await store.find_recap(person_id, row["id"]):
        await _drop_translations(person_id, now, _lines(row) - _lines(now))
    return True


async def forget_recap(person_id: int, call_id: UUID) -> bool:
    """With what was said on that call, which can only be read beside its recap. That there was a call
    stays, and how it went."""
    row = await _mine(person_id, call_id)
    if row is None:
        return False
    notes = [note["id"] for note in row["memories"]]
    await _forget_what_came_from(person_id, notes)
    with suppress(store.Missing):
        await words.forget_call(call_id)
    with suppress(store.Missing):
        if await timed_words.forget_call(call_id):
            await timed_words.forget_noticed(person_id)
    params = {"call_id": f"eq.{call_id}", "kind": f"neq.{Kind.AVOID}"}
    await store._send("DELETE", "memories", params=params)
    await _forget_what_came_from(person_id, notes)
    others = {"recap": "none", "better_time": None, "suggested_at": None}
    await store.change_recap(person_id, row["id"], store.NOTHING_SAID, {}, **others)
    return True
