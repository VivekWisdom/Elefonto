"""What the AI remembers of someone for longer than a few chats: the user reads it, puts it right and
deletes it. The person themselves can have all of it forgotten, on the page of any call.

Off without `LASTING_MEMORY=1` and a `WORDS_KEY`. The user never learns that somebody had it forgotten:
there is then nothing on the page, as with someone who hasn't talked to the AI yet.
"""

import hmac
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field

from .. import lasting as job
from .. import store, usage
from ..core import kept_words, lasting
from ..core.language import Language
from ..core.lasting import Line
from ..core.prices import Feature as For
from ..core.recap import Kind
from ..core.rules import Person
from ..sarvam import translate, voice
from ..stores import lasting as kept
from .who import MyAccount, MyPerson

may_use = job.may_use
FORGOTTEN = "forgotten"  # in the proof, apart from that of a no to writing down


def only_if_on() -> None:
    if not lasting.is_on():
        raise HTTPException(404, "Nothing lasts")


router = APIRouter(prefix="/api", dependencies=[Depends(only_if_on)])


async def _real(person: MyPerson) -> Person:
    if not lasting.may_have(person):
        raise HTTPException(404, "Nothing lasts of them")
    return person


Real = Annotated[Person, Depends(_real)]


class LineView(BaseModel):
    id: UUID
    text: str
    is_plan: bool
    by_user: bool
    heard_at: datetime


class View(BaseModel):
    on: bool  # whether anything new is remembered at all
    told: bool  # whether they said yes to the message that speaks of it
    lines: list[LineView]


class Right(BaseModel, extra="forbid"):
    text: Annotated[str, Field(min_length=1, max_length=lasting.LONGEST)]


class Agreed(BaseModel, extra="forbid"):
    agreed: Literal[True]


# --- the user's side


async def _in_their_language(user: store.User, person: Person, lines: list[Line]) -> dict:
    """What each line says on the user's screens. Translated once. One that can't be stays in English."""
    from . import app

    language = Language(user.language)
    if language is Language.ENGLISH:
        return {}
    new = [one for one in lines if not one.by_user and language not in one.texts]
    found: dict[str, str] = {}
    if new and await app.may_translate(user):
        usage.doing(For.TRANSLATION)
        found = await translate.into(voice.client(), language, person, [one.text for one in new])
        for one in new:
            if text := found.get(one.text):
                await kept.keep_texts(user.id, one, dict(one.texts) | {language: text})
    return {
        one.id: one.texts.get(language) or found.get(one.text) or one.text
        for one in lines
        if not one.by_user
    }


@router.get("/people/{person_id}/remembers")
async def read(user: MyAccount, person: Real, response: Response) -> View:
    """Everything that is there: nothing about them is remembered out of sight."""
    response.headers["Cache-Control"] = "no-store"
    said = await kept.said_by(person.id)
    lines = await kept.of(user.id, person.id)
    shown = await _in_their_language(user, person, lines)
    return View(
        on=job.may_use(user),
        told=lasting.knows_of(person, said),
        lines=[
            LineView(
                id=one.id,
                text=shown.get(one.id, one.text),
                is_plan=one.kind is Kind.PLAN,
                by_user=one.by_user,
                heard_at=one.heard_at,
            )
            for one in reversed(lines)
        ],
    )


@router.post("/people/{person_id}/remembers/yes", status_code=204)
async def they_agreed(user: MyAccount, person: Real, _said_yes: Agreed) -> None:
    """To the message which says that the AI remembers. Never a yes to calls: that has to be there."""
    if not job.may_use(user):
        raise HTTPException(404, "Nothing lasts")
    if not person.consent_at or person.stopped_at or person.stop_heard_at:
        raise HTTPException(409, "no_consent")
    await kept.they_agreed(person.id)


async def _one(user: MyAccount, person: Real, line_id: UUID) -> Line:
    found = next((one for one in await kept.of(user.id, person.id) if one.id == line_id), None)
    if found is None:
        raise HTTPException(404, "No such line")
    return found


OneLine = Annotated[Line, Depends(_one)]


@router.put("/people/{person_id}/remembers/{line_id}", status_code=204)
async def put_right(user: MyAccount, person: Real, line: OneLine, right: Right) -> None:
    text = " ".join(right.text.split())
    if not text:
        raise HTTPException(422, "empty")
    await kept.put_right(user.id, person.id, line, text)


@router.delete("/people/{person_id}/remembers/{line_id}", status_code=204)
async def forget_one(user: MyAccount, person: Real, line: OneLine) -> None:
    await kept.forget(user.id, person.id, [line])


@router.delete("/people/{person_id}/remembers", status_code=204)
async def forget_all(_user: MyAccount, person: Real) -> None:
    await kept.forget_all(person.id)


# --- the person's own side, on the page of a call


class TheirView(BaseModel):
    remembers: bool  # it can be forgotten here
    refused: bool  # and that was done in this very browser


class Proof(BaseModel, extra="forbid"):
    proof: Annotated[str, Field(max_length=1400)]


async def _them(call_id: UUID) -> Person:
    call = await store.find_call(call_id)
    if call is None or call.kind != "jumbo" or not call.user.auth_user_id:
        raise HTTPException(404, "No such call")
    return await _real(call.person)


Them = Annotated[Person, Depends(_them)]


def _fits(person_id: int, refused_at: datetime | None, proof: str) -> bool:
    if refused_at is None:
        return False
    made = kept_words.refusal_proof(person_id, refused_at.isoformat(), FORGOTTEN)
    return any(hmac.compare_digest(made.encode(), one.encode()) for one in proof.split(","))


@router.get("/calls/{call_id}/remembers")
async def what_is_remembered(
    person: Them, x_memory_proof: Annotated[str, Header(max_length=1400)] = ""
) -> TheirView:
    """After a no it looks the same to everyone else: the user has the link too, and could find out here."""
    said = await kept.said_by(person.id)
    refused = bool(said and _fits(person.id, said.refused_at, x_memory_proof))
    return TheirView(remembers=not refused, refused=refused)


@router.post("/calls/{call_id}/remembers/forget")
async def forget_me(person: Them) -> Proof:
    """Everything, and nothing new until they allow it again themselves."""
    at = await kept.refuse(person.id)
    return Proof(proof=kept_words.refusal_proof(person.id, at.isoformat(), FORGOTTEN))


@router.post("/calls/{call_id}/remembers/allow", status_code=204)
async def allow_again(person: Them, given: Proof) -> None:
    said = await kept.said_by(person.id)
    if not said or not _fits(person.id, said.refused_at, given.proof):
        raise HTTPException(403, "Not allowed")
    await kept.allow_again(person.id)
