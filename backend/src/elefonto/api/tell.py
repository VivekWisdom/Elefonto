"""The user tells the elephant on Today what to do. Off unless TELL=1.

A recording goes in and a card comes out. Nothing is called, saved or changed here: the card's button
goes through the ordinary routes, with their consent, hours, stops and limits. With TELL_SPEAKS=1 he
answers aloud (`api/answers.py`), and the card may say that no press is needed. He
never does without one what was typed. The recording and the words are never kept or logged. What came of it is counted (`stores/elephant.py`), and the words go back
to the page that sent them, with a ticket in case the user wants the maker to read them
(`api/elephant.py`).
"""

import asyncio
import os
from datetime import UTC, date, datetime, time
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints
from starlette.background import BackgroundTask, BackgroundTasks

from .. import store, usage
from ..core import elephant, limits, reminders, talk, tell
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.reminders import Reminder
from ..core.rules import Person, Refusal, why_not_call
from ..core.tell import Outcome, Page, Task
from ..sarvam import tell as listener
from ..sarvam import voice
from ..stores.elephant import count
from .accounts import connected
from .circles import TimeZone
from .who import MyUser

router = APIRouter(prefix="/api")

NAMES_SECONDS = 1.0  # for taking them out of a sentence


def is_on() -> bool:
    return os.environ.get("TELL") == "1"


def speaks() -> bool:
    """He also answers aloud, and does what can be undone without a press."""
    return is_on() and os.environ.get("TELL_SPEAKS") == "1"


def stays() -> bool:
    """He can also stay open over every page and listen for the next thing. Each sentence is still a
    request of its own, with its own check for danger and its own place in the daily limit."""
    return speaks() and os.environ.get("TELL_STAYS") == "1"


def talks() -> bool:
    """And a sentence may be about the one before (`core/talk.py`), or ask for two things."""
    return stays() and os.environ.get("TELL_TALKS") == "1"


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

    id: int | None = None  # of one that is there already
    person_id: int | None
    date: date | None
    time: str | None
    note: str | None
    repeat: reminders.Repeat | None


class Told(BaseModel):
    """What the user said, for the page that is open. It is kept nowhere."""

    text: str
    language: Language
    # What would be saved if they let the maker read it, and what proves that it is that.
    to_send: str | None = None
    ticket: str | None = None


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
    at_once: bool | None = None  # the screen may do it without a press. Only while he speaks
    told: Told | None = None  # never where someone may be in danger
    # Only in a conversation.
    was: ToRemind | None = None  # the reminder as it is now, for Undo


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


class Cards(Card):
    then: Card | None = None  # the second thing they asked for


def card_for(found: tell.Understood, said: str, *, checked: bool, at_once: bool = False) -> Card:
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
        at_once=True if at_once and checked and speaks() else None,
    )


def _to_remind(one: Reminder, on_date: date, at_time: time | None) -> ToRemind:
    return ToRemind(
        id=one.id,
        person_id=one.person_id,
        date=on_date,
        time=at_time and f"{at_time:%H:%M}",
        note=one.note,
        repeat=one.repeat,
    )


async def about_a_reminder(
    answer: listener.Answer,
    everyone: list[Person],
    user: store.User,
    now: datetime,
    follows: talk.Follows | None,
    last_id: int | None,
    *,
    alone: bool,
) -> Card:
    """Another day or time, or away with it. Which one it is has to be clear, or they see them all."""
    found, may = answer.found, alone and answer.checked and speaks()
    if found.task is Task.DROP and follows and talk.takes_back(answer.texts):
        # The page knows what he did last. Beside a form that isn't saved, it only closes that.
        if not may:  # without the check for danger he does nothing by himself
            return Card(outcome=Outcome.MISSED, checked=answer.checked)
        return Card(outcome=Outcome.CARD, checked=True, task=Task.DROP, at_once=True)
    if found.task is Task.MOVE and follows is talk.Follows.FORM:
        card = card_for(found, answer.said, checked=answer.checked)
        card.draft.person_id = found.person and found.person.id
        card.draft.date = talk.said_day(found, answer.form, answer.texts)
        return card
    people = {person.id: person for person in everyone if not person.stopped_at}
    coming = [
        (one, day)
        for one in await store.reminders_of(user.id)
        if one.person_id in people
        and (day := reminders.next_day(one, people[one.person_id], now.astimezone(UTC)))
    ]
    meant = talk.which(found, coming, last_id)
    if not meant:
        page = Card(outcome=Outcome.BY_HAND, checked=answer.checked, page=Page.CALENDAR)
        return page
    old, day = meant
    shown_on = old.on_date if old.repeat else day
    card = Card(
        outcome=Outcome.CARD,
        checked=answer.checked,
        task=found.task,
        person=someone(people[old.person_id], found.task),
        was=_to_remind(old, shown_on, old.at_time),
        said=answer.said,
    )
    if found.task is Task.MOVE:
        on_date = talk.said_day(found, answer.form, answer.texts) or shown_on
        at_time = talk.new_time(found, answer.form, answer.texts, old.at_time)
        card.draft = _to_remind(old, on_date, at_time)
        if may and old.id == last_id and talk.may_move(answer.texts, old, on_date, at_time, now):
            card.at_once = True
    return card


async def told(answer: listener.Answer, everyone: list[Person], user: store.User) -> Told | None:
    """Without a ticket the page doesn't ask whether the sentence may be sent. The card matters more, so
    it never waits long for one, and never fails with it."""
    found, language = answer.found, answer.language
    if found.outcome is Outcome.DANGER or not answer.checked:
        return None
    shown = Told(text=answer.said, language=language)
    # In a thread: many people and a long sentence can take a second, and others are waiting too.
    hide = asyncio.to_thread(elephant.without_names, answer.said, everyone, user.name, found.word)
    try:
        said = await asyncio.wait_for(hide, NAMES_SECONDS)
        sentence = elephant.Sentence(said, language, found.outcome, found.task)
        secret = os.environ["SUPABASE_SECRET_KEY"]
        ticket = elephant.ticket_for(sentence, user.id, datetime.now(UTC), secret)
    except Exception:  # noqa: BLE001
        return shown
    return shown.model_copy(update={"to_send": ticket and said, "ticket": ticket})


@router.post("/tell", response_model=Cards, response_model_exclude_none=True)
async def tell_the_elephant(
    request: Request,
    user: MyUser,
    timezone: TimeZone,
    after: BackgroundTasks,
    follows: talk.Follows | None = None,
    reminder_id: int | None = None,
) -> Card | Response:
    """In a conversation, `follows` is what was on the screen, and `reminder_id` what he saved last."""
    from .app import allow, bad_recording, spoken

    if not is_on():
        raise HTTPException(404, "Off")
    clip = await spoken(request)
    everyone = [person for person, _ in await store.people_of(user.id)]
    people = tell.who_may_be_meant(everyone)
    await allow(limits.Kind.TELL, user)
    now, usual = datetime.now(ZoneInfo(timezone)), Language(user.language)
    usage.doing(For.ELEPHANT)
    talking = talks()
    more = {"talks": True, "follows": follows} if talking else {}
    answer = await listener.listen(voice.client(), clip, people, now, usual, alone=speaks(), **more)
    if not answer.said:
        silent = voice.BadRecording(voice.Problem.SILENT, "We couldn't hear anything. Try again.")
        refused = await bad_recording(request, silent)  # raised, nothing could run after it
        refused.background = BackgroundTask(count, elephant.What.SILENT, usual, None)
        return refused
    return await cards_for(answer, everyone, user, now, follows, reminder_id, after, alone=True)


class Typed(BaseModel, extra="forbid"):
    said: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=elephant.LONGEST)
    ]


@router.post("/tell/typed", response_model=Cards, response_model_exclude_none=True)
async def type_to_the_elephant(
    typed: Typed,
    user: MyUser,
    timezone: TimeZone,
    after: BackgroundTasks,
    follows: talk.Follows | None = None,
    reminder_id: int | None = None,
) -> Card:
    """For whoever can't speak just now. The same card, and always with a press."""
    from .app import allow

    if not is_on():
        raise HTTPException(404, "Off")
    everyone = [person for person, _ in await store.people_of(user.id)]
    people = tell.who_may_be_meant(everyone)
    await allow(limits.Kind.TELL, user)
    now, usual = datetime.now(ZoneInfo(timezone)), Language(user.language)
    usage.doing(For.ELEPHANT)
    more = {"talks": True, "follows": follows} if talks() else {}
    answer = await listener.read(voice.client(), typed.said, people, now, usual, **more)
    return await cards_for(answer, everyone, user, now, follows, reminder_id, after, alone=False)


async def cards_for(
    answer: listener.Answer,
    everyone: list[Person],
    user: store.User,
    now: datetime,
    follows: talk.Follows | None,
    reminder_id: int | None,
    after: BackgroundTasks,
    *,
    alone: bool,
) -> Cards:
    """`alone`: whether he may do anything without a press."""
    if what := elephant.what_came(answer.found, checked=answer.checked):
        after.add_task(count, what, answer.language, answer.found.task)

    async def shown(one: listener.Answer) -> Card:
        if one.found.outcome is Outcome.CARD and one.found.task in (Task.MOVE, Task.DROP):
            return await about_a_reminder(
                one, everyone, user, now, follows, reminder_id, alone=alone
            )
        return card_for(one.found, one.said, checked=one.checked, at_once=one.at_once)

    card = Cards(**dict(await shown(answer)))
    if answer.then:
        card.then = await shown(answer.then)
    card.told = await told(answer, everyone, user)
    return card
