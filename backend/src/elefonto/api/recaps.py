"""The user deletes one note of a recap, or the whole recap."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from ..stores import recaps
from .who import MyPerson

router = APIRouter(prefix="/api/people/{person_id}")


@router.delete("/notes/{note_id}", status_code=204)
async def forget_note(person: MyPerson, note_id: int) -> None:
    if not await recaps.forget_note(person.id, note_id):
        raise HTTPException(404, "No such note")


@router.delete("/recaps/{call_id}", status_code=204)
async def forget_recap(person: MyPerson, call_id: UUID) -> None:
    if not await recaps.forget_recap(person.id, call_id):
        raise HTTPException(404, "No such recap")
