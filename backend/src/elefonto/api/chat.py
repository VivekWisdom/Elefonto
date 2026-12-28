"""One chat for each person. Off unless CHAT=1.

Only the user can read it. It has the AI's recaps in it, so nothing here may ever be given to the
person it is about: what they can open is in `messages.py`, one message at a time.
"""

import os
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, AwareDatetime, BaseModel

from ..core.chat import Entry, Kind
from ..core.language import Language
from ..stores import chat as chats
from .my_hours import _known as known_timezone
from .who import MyPerson, MyUser

router = APIRouter(prefix="/api")


def is_on() -> bool:
    return os.environ.get("CHAT") == "1"


def only_if_on() -> None:
    if not is_on():
        raise HTTPException(404, "There is no chat")


class SentOne(BaseModel):
    kind: Literal[Kind.MESSAGE] = Kind.MESSAGE
    at: datetime
    id: UUID
    text: str  # as the user wrote it
    says: str | None  # what the voice said, if that was a translation
    language: Language  # of `says`
    in_voice: bool  # or else as text
    opened: bool


class AnswerOne(BaseModel):
    kind: Literal[Kind.ANSWER] = Kind.ANSWER
    at: datetime
    id: UUID  # of the message it belongs to
    text: str  # as they said it
    shown: str | None  # in the language of the user's screens
    urgent: bool


class RecapOne(BaseModel):
    kind: Literal[Kind.RECAP] = Kind.RECAP
    at: datetime
    recap: dict  # a `PastRecap`, as on the person's page


class TalkedOne(BaseModel):
    kind: Literal[Kind.TALKED] = Kind.TALKED
    at: datetime


class ChatView(BaseModel):
    entries: list[SentOne | AnswerOne | RecapOne | TalkedOne]  # oldest first
    more: bool  # there is something before them
    help: AnswerOne | None  # they may need help. It stands above the chat, never only in it


def _answer(row: dict) -> AnswerOne:
    return AnswerOne(
        at=row["answered_at"],
        id=row["id"],
        text=row["answer"],
        shown=row["answer_shown"],
        urgent=row["urgent"],
    )


def _sent(row: dict) -> SentOne:
    return SentOne(
        at=row["created_at"],
        id=row["id"],
        text=row["wrote"],
        says=row["says"] if row["says"] != row["wrote"] else None,
        language=row["language"],
        in_voice=row["voice_id"] is not None,
        opened=row["opened_at"] is not None,
    )


@router.get("/people/{person_id}/chat")
async def read_chat(
    user: MyUser,
    person: MyPerson,
    timezone: Annotated[str, AfterValidator(known_timezone)],
    before: AwareDatetime | None = None,
) -> ChatView:
    from .app import as_past_recaps

    only_if_on()
    entries, more = await chats.read(person, ZoneInfo(timezone), before)
    rows = [one.row for one in entries if one.kind is Kind.RECAP]
    recaps = iter(await as_past_recaps(user, person, rows))

    def shown(one: Entry) -> SentOne | AnswerOne | RecapOne | TalkedOne:
        match one.kind:
            case Kind.MESSAGE:
                return _sent(one.row)
            case Kind.ANSWER:
                return _answer(one.row)
            case Kind.RECAP:
                return RecapOne(at=one.at, recap=next(recaps).model_dump(mode="json"))
            case Kind.TALKED:
                return TalkedOne(at=one.at)

    found = await chats.asked_for_help(person)
    return ChatView(
        entries=[shown(one) for one in entries], more=more, help=found and _answer(found)
    )
