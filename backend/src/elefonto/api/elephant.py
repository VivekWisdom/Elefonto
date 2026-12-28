"""How the elephant on Today works, for the one who makes him: a bench, counts, and the sentences that
users chose to send.

The bench has the owner's own people and nobody else's, so it isn't under /api/admin, which shows nothing
from inside a space. It takes the same steps as `/api/tell`, and does, saves, counts and logs nothing.
Only what it used at Sarvam is noted. Everyone but the owner gets the answer of a missing page.
"""

import asyncio
import os
import time
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints
from starlette.background import BackgroundTasks

from .. import store, usage
from ..core import elephant, incoming, limits, tell, why
from ..core.decisions import EMERGENCY
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.rules import Person
from ..core.tell import Outcome, Task
from ..sarvam import tell as listener
from ..sarvam import voice
from ..stores import admin
from ..stores import elephant as kept
from . import tell as telling
from .access import TheOwner, sent_as
from .circles import TimeZone
from .who import MyUser

router = APIRouter(prefix="/api/tell")  # for whoever tells him something. Off with TELL
owners = APIRouter(prefix="/api/elephant")

SENTENCE = "sentence"  # in the log. Which one stays unsaid
Words = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=elephant.LONGEST)
]


# --- what the user did with the card


class Did(BaseModel, extra="forbid"):
    """Only fixed names fit in here."""

    what: elephant.What
    language: Language  # of the sentence
    task: Task | None = None


class ToSend(BaseModel, extra="forbid"):
    """Exactly what the screen showed before the yes, and the ticket that came with it."""

    said: Words
    language: Language
    outcome: Outcome
    task: Task | None = None
    ticket: Annotated[str, StringConstraints(max_length=200)]


def only_if_on() -> None:
    if not telling.is_on():
        raise HTTPException(404, "Off")


@router.post("/count", status_code=204)
async def count(user: MyUser, did: Did, after: BackgroundTasks) -> None:
    """Pressed, closed, or "That's wrong". The limit knows that this user's card came to an end, never
    how. The page doesn't wait for the answer."""
    from .app import allow

    only_if_on()
    if did.what not in elephant.BY_THE_USER:
        raise HTTPException(422, "The server counts that itself")
    await allow(limits.Kind.CARD, user)
    after.add_task(kept.count, did.what, did.language, did.task)


@router.post("/sentence", status_code=204)
async def send(user: MyUser, sent: ToSend) -> None:
    """The one place that keeps anything the user said to him, after a yes to this very text."""
    only_if_on()
    sentence = elephant.Sentence(sent.said, sent.language, sent.outcome, sent.task)
    secret = os.environ["SUPABASE_SECRET_KEY"]
    number = elephant.number_of(sent.ticket, sentence, user.id, datetime.now(UTC), secret)
    if number is None:
        raise HTTPException(409, "Not what was shown, or too long ago")
    await kept.keep(number, sentence)


# --- for the owner: how he does


class Day(BaseModel):
    day: date
    told: int  # sentences
    understood: int


Counted = dict[elephant.What, int]


class Counts(BaseModel):
    """Added up by the database. No language is ever shown together with a task, and one with fewer than
    five sentences is only in "other"."""

    since: date
    all: Counted
    days: list[Day]
    languages: dict[str, Counted]
    tasks: dict[str, Counted]


class HowHeDoes(BaseModel):
    counts: Counts | None  # None before the migration
    sentences: list[kept.Sent]


@owners.get("")
async def read(_owner: TheOwner) -> HowHeDoes:
    try:
        counts, sentences = await asyncio.gather(kept.read(), kept.sentences())
    except store.Missing:
        return HowHeDoes(counts=None, sentences=[])
    return HowHeDoes(counts=Counts(**counts), sentences=sentences)


@owners.delete("/sentences/{number}", status_code=204)
async def remove(owner: TheOwner, number: UUID) -> None:
    async with admin.written_down(owner.id, SENTENCE, None, "deleted"):
        if not await kept.remove(number):
            raise HTTPException(404, "unknown")


# --- for the owner: the bench


class Took(BaseModel):
    """Milliseconds."""

    write: int | None  # Dictate. None: a typed sentence
    check: int  # Prism, for danger
    decide: int  # our own code


class Steps(BaseModel):
    typed: bool  # then Dictate was left out, because it only takes sound
    said: str  # as tidied
    heard: str  # before names were spelled our way
    rough: bool  # it couldn't be tidied
    language: Language
    form: str | None  # as Dictate filled it in
    form_people: list[str]  # in the order that the form's number counts
    matches: list[why.Match]
    danger: float | None  # how sure Prism is. None: no answer in time
    danger_from: float
    found: Literal["danger", "no_danger", "unsure"]
    at_once: bool  # he would do it by himself
    speaks: bool  # he does so for users. Else he asks them, whatever `at_once` is
    why_not: why.WhyNot | None
    fits: list[why.Fit]
    took: Took
    card: telling.Card | None


class Typed(BaseModel, extra="forbid"):
    said: Words


def _since(began: float) -> int:
    return round((time.perf_counter() - began) * 1000)


async def _mine(owner: store.User) -> list[Person]:
    everyone = await store.people_of(owner.id)
    usage.count_for(owner)
    return tell.who_may_be_meant([person for person, _ in everyone])


def _how_sure(answers: dict | None) -> float | None:
    return answers and answers["emergency"]["noul"]


@owners.post("/hear")
async def hear(owner: TheOwner, request: Request, timezone: TimeZone, language: Language) -> Steps:
    """`language` is that of the screens. What they speak, the letters tell, as for everyone."""
    from .app import spoken

    clip, people = await spoken(request), await _mine(owner)
    now, sarvam = datetime.now(ZoneInfo(timezone)), voice.client()
    usage.doing(For.ELEPHANT)

    began = time.perf_counter()
    written = await listener.write(clip, people, now)
    write = _since(began)
    if not written.text:
        raise voice.BadRecording(voice.Problem.SILENT, "We couldn't hear anything. Try again.")
    said, heard, form = written.text, written.heard, written.form

    spoke = incoming.language_of(said, language)
    began = time.perf_counter()
    answers = await listener.check(sarvam, said, spoke)
    check = _since(began)

    began = time.perf_counter()
    answer = listener.decide(written, answers, people, now, spoke, alone=True)
    decide = _since(began)

    found, danger = answer.found, answer.found.outcome is Outcome.DANGER
    why_not, fits = (None, []) if danger else why.alone(found, form, said, heard, now)
    return Steps(
        typed=False,
        said=said,
        heard=heard,
        rough=written.rough,
        language=spoke,
        form=form,
        form_people=[person.name for person in tell.offered(people)],
        # After danger he looks at nothing else.
        matches=[] if danger else why.matches(form, said, heard, people),
        danger=_how_sure(answers),
        danger_from=EMERGENCY,
        found="danger" if danger else "no_danger" if answer.checked else "unsure",
        at_once=answer.at_once,
        speaks=telling.speaks(),
        why_not=why_not if answer.checked and not danger else why.WhyNot.DANGER,
        fits=fits,
        took=Took(write=write, check=check, decide=decide),
        card=telling.card_for(found, said, checked=answer.checked, at_once=answer.at_once),
    )


@owners.post("/read")
async def read_typed(
    owner: TheOwner, request: Request, timezone: TimeZone, language: Language
) -> Steps:
    """Dictate only takes sound, so there is no form, and without one no task and no card. What is left
    is real: the check for danger, whose names are in the text, and whether it has the shape of a
    sentence that he may act on."""
    said = (await sent_as(Typed, request)).said
    people, now = await _mine(owner), datetime.now(ZoneInfo(timezone))
    usage.doing(For.ELEPHANT)

    spoke = incoming.language_of(said, language)
    began = time.perf_counter()
    answers = await listener.check(voice.client(), said, spoke)
    check = _since(began)

    began = time.perf_counter()
    danger = tell.in_danger(answers, None)
    matches, fits = why.matches(None, said, "", people), why.words_alone(said, people, now)
    return Steps(
        typed=True,
        said=said,
        heard="",
        rough=False,
        language=spoke,
        form=None,
        form_people=[],
        matches=[] if danger else matches,
        danger=_how_sure(answers),
        danger_from=EMERGENCY,
        found="danger" if danger else "unsure" if danger is None else "no_danger",
        at_once=False,
        speaks=telling.speaks(),
        why_not=why.WhyNot.DANGER if danger is not False else fits[0].why_not,
        fits=[] if danger else fits,
        took=Took(write=None, check=check, decide=_since(began)),
        card=None,
    )


@owners.api_route(
    "{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
)
async def nothing_else(rest: str) -> None:
    """The last one here. "Method not allowed" would tell that there is something."""
    raise HTTPException(404, "Not Found")
