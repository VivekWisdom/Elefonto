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


async def _not_remembered(person_id: int, notes: Collection[int]) -> None:
    """Nothing the AI remembers comes from them any more. A line in the user's own words comes from none,
    so it stays. By number only, so that one which can't be opened goes as well."""
    with suppress(store.Missing):  # before that migration
        params = {"person_id": f"eq.{person_id}", "select": "id,notes"}
        rows = await store._send("GET", "lasting_notes", params=params)
        gone = [row for row in rows if set(row["notes"]) & set(notes)]
        await lasting.leave_out(person_id, [note for row in gone for note in row["notes"]])
        for row in gone:
            await store._send("DELETE", "lasting_notes", params={"id": f"eq.{row['id']}"})


async def _made_from_them(person_id: int) -> None:
    """The title of their month and the questions. Which note one of them came from isn't known."""
    await store._send("DELETE", "months", params={"person_id": f"eq.{person_id}"})
    await store.forget_asks(person_id, used=True)


async def _mine(person_id: int, call_id: UUID | str) -> dict | None:
    row = await store.find_recap(person_id, call_id)
    return row if row and row["recap"] == "ready" else None


def without(row: dict, note_id: int) -> dict:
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
    return {
        "mood": mood,
        "mood_reason": reason,
        "mood_probability": None,
        "question": None,
        "translations": translations,
    }


async def forget_note(person_id: int, note_id: int) -> bool:
    """False if there is no such note about this person. The note itself goes last, so that after a
    failure the user can press again."""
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
    await _not_remembered(person_id, [note_id])
    await store.change_recap(row["id"], without(row, note_id))
    await _made_from_them(person_id)
    await store._send("DELETE", "memories", params=params)
    return True


async def forget_recap(person_id: int, call_id: UUID) -> bool:
    """With what was said on that call, which can only be read beside its recap. That there was a call
    stays, and how it went."""
    row = await _mine(person_id, call_id)
    if row is None:
        return False
    await _not_remembered(person_id, [note["id"] for note in row["memories"]])
    await _made_from_them(person_id)
    with suppress(store.Missing):
        await words.forget_call(call_id)
    with suppress(store.Missing):
        if await timed_words.forget_call(call_id):
            await timed_words.forget_noticed(person_id)
    params = {"call_id": f"eq.{call_id}", "kind": f"neq.{Kind.AVOID}"}
    await store._send("DELETE", "memories", params=params)
    empty = dict.fromkeys(("mood", "mood_reason", "mood_probability", "question"))
    others = {"recap": "none", "better_time": None, "suggested_at": None}
    await store.change_recap(row["id"], empty | {"translations": {}}, **others)
    return True
