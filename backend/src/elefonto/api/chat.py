"""One chat for each person. Off unless CHAT=1 and there is a key to lock it with (WORDS_KEY).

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

from .. import switches
from ..core import kept_words
from ..core.chat import Entry, Kind, needs_help
from ..core.language import Language
from ..stores import chat as chats
from ..switches import Feature
from .my_hours import _known as known_timezone
from .who import MyPerson, MyUser

router = APIRouter(prefix="/api")


def is_on() -> bool:
    return os.environ.get("CHAT") == "1" and kept_words.has_key()


def only_if_on() -> None:
    if not is_on():
        raise HTTPException(404, "There is no chat")


def only_if_open() -> None:
    """For a new text. What was sent stays there to be read and answered."""
    only_if_on()
    if not switches.allows(Feature.CHAT):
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
    urgent: bool  # an answer to it was a call for help, so deleting it is asked once more


class AnswerOne(BaseModel):
    kind: Literal[Kind.ANSWER] = Kind.ANSWER
    at: datetime
    id: UUID  # of the message it belongs to
    text: str  # as they said it
    shown: str | None  # in the language of the user's screens
    urgent: bool  # they may need help, and the two haven't talked since


class RecapOne(BaseModel):
    kind: Literal[Kind.RECAP] = Kind.RECAP
    at: datetime
    recap: dict  # a `PastRecap`, as on the person's page


class TalkedOne(BaseModel):
    kind: Literal[Kind.TALKED] = Kind.TALKED
    at: datetime


class TextOne(BaseModel):
    """Between two accounts. Never whether the other one has read it."""

    kind: Literal[Kind.TEXT] = Kind.TEXT
    at: datetime
    id: UUID  # of the user's own copy
    text: str
    mine: bool  # the user wrote it

    @classmethod
    def of(cls, row: dict) -> "TextOne":
        return cls(at=row["created_at"], id=row["id"], text=row["text"], mine=row["mine"])


class ChatView(BaseModel):
    entries: list[SentOne | AnswerOne | TextOne | RecapOne | TalkedOne]  # oldest first
    more: bool  # there is something before them


def _answer(row: dict, *, at: str, urgent: bool) -> AnswerOne:
    return AnswerOne(
        at=at,
        id=row["id"],
        text=row["answer"],
        shown=row["answer_shown"],
        urgent=urgent,
    )


def _sent(row: dict) -> SentOne:
    return SentOne(
        at=row["created_at"],
        id=row["id"],
        text=row["wrote"],
        says=row["says"] if row["says"] != row["wrote"] else None,
        language=row["language"],
        in_voice=row["approved"] is not None,
        opened=row["opened_at"] is not None,
        urgent=row["urgent"],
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
    entries, more = await chats.read(user.id, person, ZoneInfo(timezone), before)
    rows = [one.row for one in entries if one.kind is Kind.RECAP]
    recaps = iter(await as_past_recaps(user, person, rows))

    def shown(one: Entry) -> SentOne | AnswerOne | TextOne | RecapOne | TalkedOne:
        match one.kind:
            case Kind.MESSAGE:
                return _sent(one.row)
            case Kind.ANSWER:
                urgent = needs_help(one.row["urgent_at"], person.last_talked_at)
                return _answer(one.row, at=one.row["answered_at"], urgent=urgent)
            case Kind.TEXT:
                return TextOne.of(one.row)
            case Kind.RECAP:
                return RecapOne(at=one.at, recap=next(recaps).model_dump(mode="json"))
            case Kind.TALKED:
                return TalkedOne(at=one.at)

    return ChatView(entries=[shown(one) for one in entries], more=more)


@router.delete("/people/{person_id}/chat", status_code=204)
async def forget_chat(person: MyPerson) -> None:
    """The user's own copy of every text, with the answers. Links that were sent stop working."""
    await chats.forget(person.id)


@router.get("/people/{person_id}/chat/help")
async def read_help(user: MyUser, person: MyPerson) -> AnswerOne | None:
    """They may need help. It stands above the page, and is asked for by itself: so no translation
    and nothing else in the chat can hold it up, or hide it by failing."""
    only_if_on()
    found = await chats.asked_for_help(user.id, person)
    return found and _answer(found, at=found["urgent_at"], urgent=True)
