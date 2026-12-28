"""The elephant on Today answers aloud. Off unless TELL=1 and TELL_SPEAKS=1.

The browser says which line, and about whom. It never sends words to be spoken: the sentence is made
here from fixed lines, and only if it is true and about someone of this user. Sound with a name in it
is made in memory and goes straight to the browser. Nothing here saves, calls or logs.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import store, usage
from ..core import answers, limits, today
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.rules import Person, why_not_call
from ..core.words.shape import Answer
from ..sarvam import tell as listener
from ..sarvam import voice
from . import tell
from .who import MyPerson, MyUser


def only_if_on() -> None:
    if not tell.speaks():
        raise HTTPException(404, "Off")


router = APIRouter(prefix="/api/tell", dependencies=[Depends(only_if_on)])


class ToSay(BaseModel, extra="forbid"):
    line: Answer
    person_id: int | None = None
    reminder_id: int | None = None


class Said(BaseModel):
    text: str


class Heard(BaseModel):
    """What came after "Call Mammi now?". Never the words."""

    answer: Literal["yes", "danger", "silent", "unclear"]
    checked: bool  # whether we could tell if someone is in danger. If not, 112 is shown too


def _is_true(line: Answer, person: Person, now: datetime) -> bool:
    """He never says that something was done, or can't be, when it isn't so."""
    from .app import hides_hours

    if line is Answer.PUT_ASIDE:
        return today.is_put_aside(person, now)
    if line is Answer.CANNOT_CALL:
        reason = why_not_call(person, now)
        return reason is not None and not hides_hours(person, reason)
    return True


async def sentence(user: MyUser, wanted: ToSay) -> str:
    line, language, now = wanted.line, Language(user.language), datetime.now(UTC)
    needs = (line in answers.ABOUT_SOMEONE, line in answers.ABOUT_A_REMINDER)
    if needs != (wanted.person_id is not None, wanted.reminder_id is not None):
        raise HTTPException(422, "Not what this line is about")
    if wanted.reminder_id is not None:
        found = await store.reminders_of(user.id, wanted.reminder_id)
        person = found and await store.find_person(user.id, found[0].person_id)
        if not person:
            raise HTTPException(404, "No such reminder")
        [mine] = found
        if mine.at_time is None or mine.repeat:
            raise HTTPException(409, "He only says those with one day and a time")
        when = datetime.combine(mine.on_date, mine.at_time)
        this_day = now.astimezone(ZoneInfo(mine.timezone)).date()
        return answers.text(line, language, person, when, this_day)
    if wanted.person_id is None:
        return answers.text(line, language)
    person = await store.find_person(user.id, wanted.person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    if not _is_true(line, person, now):
        raise HTTPException(409, "That isn't so")
    return answers.text(line, language, person)


Sentence = Annotated[str, Depends(sentence)]


@router.post("/line")
async def write(says: Sentence) -> Said:
    """The same words for the screen, which also has them when there is no sound."""
    return Said(text=says)


@router.post("/speak")
async def speak(user: MyUser, wanted: ToSay, says: Sentence) -> Response:
    from .app import allow

    usage.doing(For.ELEPHANT)
    language, sarvam = Language(user.language), voice.client()
    if wanted.line is not Answer.DANGER:  # made once and then kept, so it costs next to nothing
        await allow(limits.Kind.SPEAK, user)
    if wanted.person_id is None and wanted.reminder_id is None:
        clip = (await voice.companion_clip(sarvam, says, language)).path.read_bytes()
    else:
        clip = await voice.companion_says(sarvam, says, language)
    return Response(clip, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/yes")
async def hear_yes(request: Request, user: MyUser, person: MyPerson) -> Heard:
    """Only listens. A yes opens the ordinary page for a call, as the press does."""
    from .app import allow, spoken

    clip = await spoken(request)
    # It answers his question, and somebody spoke: they may have called for help.
    await allow(limits.Kind.TELL, user, goes_on=True)
    usage.doing(For.ELEPHANT)
    heard = await listener.hear_yes(voice.client(), clip, person, Language(user.language))
    if not heard.said:
        # The browser sends nothing unless something was loud, so somebody may have called for help.
        return Heard(answer="silent", checked=False)
    if heard.danger:
        return Heard(answer="danger", checked=True)
    return Heard(answer="yes" if heard.yes else "unclear", checked=heard.danger is not None)
