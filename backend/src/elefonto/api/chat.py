"""One chat for each person. Off unless CHAT=1 and there is a key to lock it with (WORDS_KEY).

Only the user can read it. It has the AI's recaps in it, so nothing here may ever be given to the
person it is about: what they can open is in `messages.py`, one message at a time.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, AwareDatetime, BaseModel

from .. import switches
from ..core import chat
from ..core.chat import Entry, Kind, Writing, needs_help
from ..core.language import Language
from ..core.rules import Person, connected
from ..stores import accounts
from ..stores import chat as chats
from ..switches import Feature
from .my_hours import _known as known_timezone
from .who import MyPerson, MyUser

router = APIRouter(prefix="/api")


def is_on() -> bool:
    return chat.is_on()


def is_open() -> bool:
    """New texts can be written, so what someone reads before a yes has to speak of them."""
    return is_on() and switches.allows(Feature.CHAT)


def only_if_on() -> None:
    if not is_on():
        raise HTTPException(404, "There is no chat")


def only_if_open() -> None:
    """For a new text. What was sent stays there to be read and answered."""
    if not is_open():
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
    broken: bool = False  # it can't be opened, and `text` is empty


class AnswerOne(BaseModel):
    kind: Literal[Kind.ANSWER] = Kind.ANSWER
    at: datetime
    id: UUID  # of the message it belongs to
    text: str  # as they said it
    shown: str | None  # in the language of the user's screens
    urgent: bool  # they may need help, and the two haven't talked since
    broken: bool = False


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
    broken: bool = False

    @classmethod
    def of(cls, row: dict) -> "TextOne":
        given = {name: row[name] for name in ("id", "text", "mine")}
        return cls(at=row["created_at"], broken=row.get("broken", False), **given)


class ChatView(BaseModel):
    entries: list[SentOne | AnswerOne | TextOne | RecapOne | TalkedOne]  # oldest first
    more: bool  # there is something before them
    # The next three are only with the newest part.
    has_texts: bool  # somewhere in the whole chat, so there is something to delete
    had_help: bool  # an answer in the whole chat was a call for help
    writing: Writing | None  # with a connected account


def _answer(row: dict, *, at: str, urgent: bool) -> AnswerOne:
    return AnswerOne(
        at=at,
        id=row["id"],
        text=row["answer"],
        shown=row["answer_shown"],
        urgent=urgent,
        broken=row.get("broken", False),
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
        broken=row.get("broken", False),
    )


async def writing_with(user_id: int, person: Person) -> Writing | None:
    if not connected(person):
        return None
    return chat.writing(*await accounts.texts_agreed(user_id, person.linked_user_id))


@router.get("/people/{person_id}/chat")
async def read_chat(
    user: MyUser,
    person: MyPerson,
    timezone: Annotated[str, AfterValidator(known_timezone)],
    before: AwareDatetime | None = None,
) -> ChatView:
    from .app import as_past_recaps

    only_if_on()
    page = await chats.read(user.id, person, ZoneInfo(timezone), before)
    rows = [one.row for one in page.entries if one.kind is Kind.RECAP]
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

    return ChatView(
        entries=[shown(one) for one in page.entries],
        more=page.more,
        has_texts=page.has_texts,
        had_help=page.had_help,
        writing=None if before else await writing_with(user.id, person),
    )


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
