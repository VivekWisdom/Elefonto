"""The saved words of chats: the user's choice and what they can do with them, and what the person
on the line can say about it.

Off without `KEEP_WORDS=1` and a `WORDS_KEY`: then none of this is there. The user gets only their
own. The other person uses the link of the call, or their own account, and is never shown a word.
"""

import hmac
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, BaseModel, Field

from .. import store, switches
from ..config import app_name
from ..core import kept_words, lasting
from ..core.kept_words import Keep, Line, Unreadable
from ..core.language import Language, in_language
from ..stores import lasting as lines
from ..stores import timed_words
from ..stores import words as saved
from ..switches import Feature
from .direct import MyCall, _only
from .my_hours import _known
from .who import MyAccount, MyPerson

LOOKED_THROUGH = 500  # chats, for one search
FOUND = 50
PROOFS = 1400  # characters: twenty of them


def only_if_on() -> None:
    if not kept_words.is_on():
        raise HTTPException(404, "Nothing is written down")


router = APIRouter(prefix="/api", dependencies=[Depends(only_if_on)])
TimeZone = Annotated[str, AfterValidator(_known)]


class LineView(BaseModel):
    by_person: bool
    text: str


class ChatView(BaseModel):
    language: Language
    lines: list[LineView]


class Choice(BaseModel, extra="forbid"):
    keep: Keep | None  # None: off


class ChoiceView(Choice):
    undecided: bool  # nobody told them yet, so nothing is kept. The app does, and switches it on
    any_saved: bool
    endless: bool  # some of it has no end yet, so choosing a year makes it shorter


class ToFind(BaseModel, extra="forbid"):
    """In the body and never in the address, so that it is in no log."""

    text: Annotated[str, Field(min_length=2, max_length=80)]


class FoundView(ChatView):
    """Only the lines that have it."""

    call_id: UUID
    made_at: datetime


class AboutMe(BaseModel):
    """Whether anything is written down of what this user said to the AI on calls with others.
    Never whose app has it."""

    any: bool


class TheirView(BaseModel):
    writes_for: str | None  # who the chat is written down for. None: it isn't, whatever the reason
    refused: bool  # only for the browser in which they said no
    saved: bool  # whether there is something to delete


class Proof(BaseModel):
    """One, or all that a browser has, with commas: it may have a link from several users."""

    proof: Annotated[str, Field(max_length=PROOFS)]


def _lines(lines: tuple[Line, ...] | list[Line]) -> list[LineView]:
    return [LineView(by_person=line.by_person, text=line.text) for line in lines]


# --- the user's own


@router.get("/words")
async def read_choice(user: MyAccount) -> ChoiceView:
    mine = await saved.setting(user.id)
    return ChoiceView(
        keep=mine.keep_words,
        undecided=mine.undecided,
        any_saved=await saved.has_any("user_id", user.id),
        endless=await saved.has_any("user_id", user.id, delete_at="is.null"),
    )


@router.put("/words", status_code=204)
async def choose(user: MyAccount, wanted: Choice) -> None:
    paused = wanted.keep is not None and not switches.allows(Feature.WORDS)
    # Nothing new is written down. Whoever chose a time before can still change it or end it.
    if paused and (await saved.setting(user.id)).keep_words is None:
        raise HTTPException(409, "paused")
    await saved.choose(user.id, wanted.keep)


@router.delete("/words", status_code=204)
async def delete_all(user: MyAccount) -> None:
    await saved.forget_all(user.id)


@router.get("/words/about-me")
async def anything_about_me(user: MyAccount) -> AboutMe:
    rows = await saved.rows_about(user.id)
    return AboutMe(
        any=await saved.any_about(user.id)
        or await timed_words.any_about(rows)
        or (lasting.is_on() and await lines.any_of(rows))
    )


@router.delete("/words/about-me", status_code=204)
async def delete_about_me(user: MyAccount) -> None:
    await saved.forget_about(user.id)
    for person_id in await saved.rows_about(user.id):
        await timed_words.forget_theirs(person_id)
        if lasting.is_on():
            await lines.forget_all(person_id)


@router.get("/words/file")
async def download(user: MyAccount, timezone: TimeZone) -> Response:
    """Everything, as plain text."""
    ai, zone = app_name(), ZoneInfo(timezone)
    try:
        chats = await saved.all_of(user.id)
    except Unreadable:
        raise HTTPException(500, "It can't be opened") from None

    async def written() -> AsyncIterator[str]:
        yield f"{ai}\n"
        async for one in chats:
            yield f"\n{one.made_at.astimezone(zone):%Y-%m-%d %H:%M} · {one.person}\n"
            for line in one.chat.lines:
                yield f"{one.person if line.by_person else ai}: {line.text}\n"

    headers = {
        "Content-Disposition": 'attachment; filename="chats.txt"',
        "Cache-Control": "no-store",
    }
    return StreamingResponse(written(), media_type="text/plain; charset=utf-8", headers=headers)


@router.get("/words/calls/{call_id}")
async def read_chat(call_id: UUID, user: MyAccount, response: Response) -> ChatView:
    response.headers["Cache-Control"] = "no-store"
    try:
        found = await saved.of_call(user.id, call_id)
    except Unreadable:
        raise HTTPException(500, "It can't be opened") from None
    if found is None:
        raise HTTPException(404, "No such chat")
    return ChatView(language=found.chat.language, lines=_lines(found.chat.lines))


@router.post("/people/{person_id}/words/search")
async def search(person: MyPerson, user: MyAccount, wanted: ToFind) -> list[FoundView]:
    """Newest first."""
    found = []
    try:
        chats = await saved.of_person(user.id, person.id, at_most=LOOKED_THROUGH)
    except Unreadable:
        raise HTTPException(500, "It can't be opened") from None
    for one in chats:
        if lines := kept_words.find_in(one.chat, wanted.text):
            found.append(
                FoundView(
                    call_id=one.call_id,
                    made_at=one.made_at,
                    language=one.chat.language,
                    lines=_lines(lines),
                )
            )
        if len(found) == FOUND:
            break
    return found


# --- the person on the line


class OnTheLine(BaseModel, arbitrary_types_allowed=True):
    """The call as it is in the space of the user who gets the recap, and their name for the one on
    the line."""

    call: store.Call
    user_name: str


async def _by_link(call_id: UUID) -> OnTheLine:
    call = await store.find_call(call_id)
    if call is None or call.kind != "jumbo":  # between two accounts: below
        raise HTTPException(404, "No such call")
    name = in_language(call.user.name, Language(call.person.language))
    return OnTheLine(call=call, user_name=name)


async def _by_account(mine: MyCall) -> OnTheLine:
    """Only the caller: it is their chat with the AI."""
    direct = _only(mine, caller=True)
    rung = direct.rung
    # The AI translates nothing there. See `worker/message.on_the_line`.
    person = replace(rung.person, translate_calls=False)
    call = store.Call(rung.call_id, direct.created_at, person, rung.user, rung.answers, "direct")
    return OnTheLine(call=call, user_name=direct.caller.person.name)


ByLink = Annotated[OnTheLine, Depends(_by_link)]
ByAccount = Annotated[OnTheLine, Depends(_by_account)]


async def _fits(person_id: int, proof: str) -> bool:
    them = await saved.theirs(person_id)
    if them is None or not them.words_refused_at:
        return False
    made = kept_words.refusal_proof(person_id, them.words_refused_at)
    return any(hmac.compare_digest(made.encode(), one.encode()) for one in proof.split(","))


@router.get("/calls/{call_id}/words")
async def what_happens(
    on: ByLink, x_words_proof: Annotated[str, Header(max_length=PROOFS)] = ""
) -> TheirView:
    """After a no, the page looks as if the user had never switched it on. Only the browser that has
    the proof is told, or the user could find out here, and take the no back."""
    person = on.call.person
    writes = await saved.may_write(on.call, person) is not None
    return TheirView(
        writes_for=on.user_name if writes else None,
        refused=bool(x_words_proof) and await _fits(person.id, x_words_proof),
        saved=await saved.has_any("person_id", person.id),
    )


@router.post("/calls/{call_id}/words/refuse")
async def refuse(on: ByLink) -> Proof:
    """For this call and all later ones. They talk as usual."""
    person_id = on.call.person.id
    at = await saved.refuse(person_id)
    return Proof(proof=kept_words.refusal_proof(person_id, at))


@router.post("/calls/{call_id}/words/allow", status_code=204)
async def allow_again(on: ByLink, given: Proof) -> None:
    if not await _fits(on.call.person.id, given.proof):
        raise HTTPException(403, "Not allowed")
    await saved.allow_again(on.call.person.id)


@router.delete("/calls/{call_id}/words", status_code=204)
async def delete_theirs(on: ByLink) -> None:
    """All of it, not only this call. A chat that is just being saved won't be."""
    await saved.forget_theirs(on.call.person.id)


@router.get("/direct/{call_id}/words")
async def what_happens_there(
    on: ByAccount, x_words_proof: Annotated[str, Header(max_length=PROOFS)] = ""
) -> TheirView:
    return await what_happens(on, x_words_proof)


@router.post("/direct/{call_id}/words/refuse")
async def refuse_there(on: ByAccount) -> Proof:
    return await refuse(on)


@router.post("/direct/{call_id}/words/allow", status_code=204)
async def allow_again_there(on: ByAccount, given: Proof) -> None:
    await allow_again(on, given)


@router.delete("/direct/{call_id}/words", status_code=204)
async def delete_theirs_there(on: ByAccount) -> None:
    await delete_theirs(on)
