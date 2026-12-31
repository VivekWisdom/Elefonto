"""Texts from one account to another, without a link. Off unless there is a chat, CHAT=1.

Nobody reads them but the two: no AI, no check and no log. Whoever sends one learns only that it
was sent. Never whether it was read, whether the other one was told, or that their hours are over.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import AfterValidator, AwareDatetime, BaseModel, Field

from .. import notify, rings, store, switches
from ..core import hours, limits, message
from ..core.chat import LONGEST, Writing
from ..core.rules import Person, Refusal, connected, why_not_reach
from ..stores import accounts, my_hours, reports, trust
from ..stores import direct_texts as texts
from ..stores.direct_texts import AT_ONCE, Side
from ..switches import Feature
from . import chat
from .who import MyAccount, MyPerson

logger = logging.getLogger("elefonto.reports")
router = APIRouter(prefix="/api/people/{person_id}/chat/texts")


class ToWrite(BaseModel, extra="forbid"):
    """Kept exactly as it was typed. The page makes the ID, and sends the same one when it doesn't
    know whether a text arrived."""

    id: UUID
    text: Annotated[str, Field(max_length=LONGEST), AfterValidator(message.exact)]


class Agreed(BaseModel):
    writing: Writing | None  # None: the two aren't connected


class Shown(BaseModel, extra="forbid"):
    ids: Annotated[list[UUID], Field(min_length=1, max_length=AT_ONCE)]


class ToReport(BaseModel, extra="forbid"):
    """Never the text itself: we read that from the user's own copy, or anyone could make one up."""

    reason: reports.Reason
    with_text: bool  # the page says that the admin then reads this one
    end: bool  # the connection too


async def _their_side(user: store.User, person: Person) -> tuple[store.User, Person]:
    """The other account, and what they call this user. Refuses when either of the two may not get a
    text from the other. What the other one decided is never told apart from "not connected"."""
    if not person.is_adult:
        raise HTTPException(409, "adults_only")
    now = datetime.now(UTC)
    if reason := why_not_reach(person, now):
        raise HTTPException(409, reason)
    if not connected(person):
        raise HTTPException(409, Refusal.NO_CONSENT)
    other, theirs = await asyncio.gather(
        store.find_user_by_id(person.linked_user_id),
        accounts.find_linked(person.linked_user_id, user.id),
    )
    may = theirs and theirs.is_adult and connected(theirs) and not why_not_reach(theirs, now)
    if other is None or not may:
        raise HTTPException(409, Refusal.NO_CONSENT)
    return other, theirs


@router.get("/agreed")
async def who_agreed(user: MyAccount, person: MyPerson) -> Agreed:
    """For an open page that waits for the other one's yes."""
    chat.only_if_on()
    return Agreed(writing=await chat.writing_with(user.id, person))


@router.post("/agreed")
async def agree(user: MyAccount, person: MyPerson) -> Agreed:
    """The user's own yes to texts, once. Many were connected before there were any."""
    chat.only_if_open()
    await _their_side(user, person)
    await accounts.agree_to_texts(person.id)
    return Agreed(writing=await chat.writing_with(user.id, person))


@router.post("", status_code=201)
async def write(
    user: MyAccount, person: MyPerson, wanted: ToWrite, later: BackgroundTasks
) -> chat.TextOne:
    from .app import allow

    chat.only_if_on()
    me = Side(user.id, person.id)
    if already := await texts.sent(me, wanted.id):  # it arrived, whatever was switched off since
        return chat.TextOne.of(already)
    chat.only_if_open()
    other, theirs = await _their_side(user, person)
    if (state := await chat.writing_with(user.id, person)) is not Writing.ON:
        raise HTTPException(409, f"texts_{state}")
    await allow(limits.Kind.DIRECT_TEXT, user)
    is_new = await texts.add(me, Side(other.id, theirs.id), wanted.id, wanted.text)
    if is_new:
        # After the answer, so that how long it takes says nothing about their phones or hours.
        later.add_task(_tell, other, theirs)
    if (mine := await texts.sent(me, wanted.id)) is None:
        raise HTTPException(404, "This text was deleted")
    return chat.TextOne.of(mine)


async def _tell(user: store.User, writer: Person) -> None:
    """Who, never what. Not in the hours in which their phone may not ring: then it is on Today."""
    try:
        mine = await my_hours.read(user.id)
    except store.StoreError:
        return
    if not hours.allow(mine.ring_hours, mine.timezone or rings.HOME, datetime.now(UTC)):
        return
    note = notify.Note(notify.Kind.WROTE, writer, replaces=f"wrote:{writer.id}")
    await asyncio.gather(rings.say_wrote(user, writer), notify.tell(user, note))


@router.get("")
async def new_ones(
    user: MyAccount,
    person: MyPerson,
    after: AwareDatetime | None = None,
    have: Annotated[list[UUID], Query(max_length=AT_ONCE)] = [],  # noqa: B006
) -> list[chat.TextOne]:
    """For an open page, which asks every few seconds."""
    chat.only_if_on()
    found = await texts.since(Side(user.id, person.id), after, have)
    return [chat.TextOne.of(row) for row in found]


@router.post("/seen", status_code=204)
async def seen(user: MyAccount, person: MyPerson, shown: Shown) -> None:
    """The user's chat has these on the screen, so they go from Today. Whoever wrote them never
    learns it."""
    chat.only_if_on()
    await texts.saw(person.id, shown.ids)


def takes_reports() -> bool:
    return chat.is_on() and switches.allows(Feature.REPORTS)


@router.post("/{text_id}/report", status_code=204)
async def report(
    user: MyAccount, person: MyPerson, text_id: UUID, wanted: ToReport, later: BackgroundTasks
) -> None:
    """For the owner of the app. The other one never learns of it, also not from what ends: that looks
    like any other end. It works once the two aren't connected any more, too."""
    from .app import allow

    if not takes_reports():
        raise HTTPException(404, "There are no reports")
    found = await texts.theirs(Side(user.id, person.id), text_id)
    if found is None or not person.linked_user_id:
        raise HTTPException(404, "No such text")
    await allow(limits.Kind.REPORT, user)
    text = found["text"] if wanted.with_text and not found.get("broken") else None
    await reports.add(user.id, person.linked_user_id, text_id, wanted.reason, text)
    later.add_task(_tell_owner)
    if wanted.end and connected(person):
        await accounts.end(user.id, person.linked_user_id)
        await accounts.forget_invite(person.id)


async def _tell_owner() -> None:
    """Only that there is one. The report is saved, whatever goes wrong here."""
    try:
        if owner := await trust.owner():
            await notify.tell(owner, notify.Note(notify.Kind.REPORTED, replaces="reports"))
    except Exception as error:  # noqa: BLE001
        logger.warning("the owner wasn't told of a report (%s)", type(error).__name__)


@router.delete("/{text_id}", status_code=204)
async def forget(person: MyPerson, text_id: UUID) -> None:
    """The user's own copy."""
    await texts.forget(person.id, text_id)
