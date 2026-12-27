"""The user tells the elephant on Today what to do. Off unless TELL=1.

A recording goes in and a card comes out. Nothing is called, saved or changed here: the card's button
goes through the ordinary routes, with their consent, hours, stops and limits. The recording and the
words are never kept or logged.
"""

import os
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .. import store
from ..core import incoming, limits, reminders, tell
from ..core.language import Language
from ..core.rules import Person, Refusal, why_not_call
from ..core.tell import Outcome, Page, Task
from ..sarvam import dictate, prism, voice
from .accounts import connected
from .circles import TimeZone
from .who import MyUser

router = APIRouter(prefix="/api")

CHECK_SECONDS = 4  # the user waits, but danger must not be missed


def is_on() -> bool:
    return os.environ.get("TELL") == "1"


class Someone(BaseModel):
    id: int
    name: str
    relation: str | None = None  # only where the user has to choose between people
    is_practice: bool | None = None
    # Only for a call.
    connected: bool | None = None  # they have an account too, and are rung directly
    cannot_ring: Refusal | None = None


class ToRemind(BaseModel):
    """For the calendar's own form. Nothing is saved until the user sends it."""

    person_id: int | None
    date: date | None
    time: str | None
    note: str | None
    repeat: reminders.Repeat | None


class Card(BaseModel):
    outcome: Outcome
    checked: bool = True  # whether we could tell if someone is in danger. If not, 112 is shown too
    task: Task | None = None
    person: Someone | None = None
    could_be: list[Someone] | None = None
    word: str | None = None  # a name that nobody here has
    page: Page | None = None
    draft: ToRemind | None = None
    said: str | None = None  # only where the user has to see what was heard


def someone(person: Person, task: Task | None, *, to_choose: bool = False) -> Someone:
    from .app import hides_hours

    shown = Someone(id=person.id, name=person.name)
    if to_choose:
        shown.relation, shown.is_practice = person.relation or None, person.is_practice
    if task is Task.CALL:
        reason = why_not_call(person, datetime.now(UTC))
        shown.connected = connected(person)
        shown.cannot_ring = None if hides_hours(person, reason) else reason
    return shown


def card_for(found: tell.Understood, said: str, *, checked: bool) -> Card:
    draft = found.draft
    return Card(
        outcome=found.outcome,
        checked=checked,
        task=found.task,
        person=someone(found.person, found.task) if found.person else None,
        could_be=[someone(one, found.task, to_choose=True) for one in found.could_be]
        if found.outcome is Outcome.WHO
        else None,
        word=found.word,
        page=found.page,
        draft=draft
        and ToRemind(
            person_id=draft.person_id,
            date=draft.on_date,
            time=draft.at_time and f"{draft.at_time:%H:%M}",
            note=draft.note,
            repeat=draft.repeat,
        ),
        said=said if draft or found.outcome is Outcome.MISSED else None,
    )


@router.post("/tell", response_model_exclude_none=True)
async def tell_the_elephant(request: Request, user: MyUser, timezone: TimeZone) -> Card:
    from .app import allow, spoken

    if not is_on():
        raise HTTPException(404, "Off")
    clip = await spoken(request)
    people = tell.who_may_be_meant([person for person, _ in await store.people_of(user.id)])
    offered, now = tell.offered(people), datetime.now(ZoneInfo(timezone))
    await allow(limits.Kind.TELL, user)
    names = [person.name for person in offered]
    written = await dictate.write_down(clip, names, tell.form_rules(offered, now))
    if not written.text:
        raise voice.BadRecording(voice.Problem.SILENT, "We couldn't hear anything. Try again.")
    language = incoming.language_of(written.text, Language(user.language))
    answers = await prism.ask_safely(
        CHECK_SECONDS, voice.client(), tell.DANGER, prism.turn(written.text, language)
    )
    danger = tell.in_danger(answers, written.form)
    if danger:
        return Card(outcome=Outcome.DANGER)  # and nothing else
    found = tell.understand(written.form, written.text, written.heard, people, now)
    return card_for(found, written.text, checked=danger is not None)
