"""One sentence for the elephant: written down, checked for danger, then read by plain code.

The recording goes to Sarvam and nowhere else, and the words are never logged.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sarvamai import AsyncSarvamAI

from ..core import answers, at_once, incoming, tell
from ..core.language import Language
from ..core.reminders import FORM_STARTS
from ..core.rules import Person
from ..core.tell import Outcome, Understood
from ..core.words.shape import Answer as Line
from . import dictate, prism

CHECK_SECONDS = 4  # the user waits, but danger must not be missed


@dataclass(frozen=True)
class Answer:
    said: str  # empty if nobody spoke
    found: Understood
    checked: bool  # whether we could tell if someone is in danger
    at_once: bool = False  # nothing in it is left to choose, and it can be undone
    language: Language | None = None  # that they spoke, as far as the letters tell


async def write(clip: bytes, people: Sequence[Person], now: datetime) -> dictate.Written:
    offered = tell.offered(people)
    names = [person.name for person in offered]
    return await dictate.write_down(clip, names, tell.form_rules(offered, now))


async def check(sarvam: AsyncSarvamAI, said: str, language: Language) -> dict | None:
    """What Prism says about danger. None if it didn't answer in time."""
    state = prism.turn(said, language)
    return await prism.ask_safely(CHECK_SECONDS, sarvam, tell.DANGER, state)


def decide(
    written: dictate.Written,
    answers: dict | None,
    people: Sequence[Person],
    now: datetime,
    language: Language,
    *,
    alone: bool,
) -> Answer:
    """No network from here on. After danger nothing else is looked at."""
    form, said, heard = written.form, written.text, written.heard
    danger = tell.in_danger(answers, form)
    if danger:
        return Answer(said, Understood(Outcome.DANGER), checked=True, language=language)
    found = tell.understand(form, said, heard, people, now)
    checked = danger is not None
    plain = alone and checked and at_once.may_do(found, form, said, heard, now)
    return Answer(said, found, checked=checked, at_once=plain, language=language)


async def listen(
    sarvam: AsyncSarvamAI,
    clip: bytes,
    people: Sequence[Person],
    now: datetime,
    usual: Language,
    *,
    alone: bool = False,
) -> Answer:
    """`people` are from `who_may_be_meant`, `now` is the user's local time, and `usual` is the
    language of their screens. They may speak any other: Dictate finds out which. `alone` is whether
    he may do anything without a press. The bench of the admin page takes the same steps."""
    written = await write(clip, people, now)
    if not written.text:
        return Answer("", Understood(Outcome.MISSED), checked=False)
    language = incoming.language_of(written.text, usual)
    answers = await check(sarvam, written.text, language)
    return decide(written, answers, people, now, language, alone=alone)


# Danger is asked for in both ways here too. Whether it is a yes, plain code decides.
YES_FORM = f"""{FORM_STARTS}
{{
  "danger": true | false    // true only if the speaker or someone else is in danger right now
}}"""


@dataclass(frozen=True)
class Reply:
    """What they said after "Call Mammi now?"."""

    said: bool  # false if nobody spoke
    yes: bool = False
    danger: bool | None = None  # None if nobody could tell. Then it is no yes either


async def hear_yes(sarvam: AsyncSarvamAI, clip: bytes, person: Person, usual: Language) -> Reply:
    """Only a clear yes is one. The words go no further than this."""
    written = await dictate.write_down(clip, [person.name], YES_FORM)
    if not written.text:
        return Reply(said=False)
    language = incoming.language_of(written.text, usual)
    state = prism.turn(written.text, language, answers.text(Line.CALL, usual, person))
    found = await prism.ask_safely(CHECK_SECONDS, sarvam, tell.DANGER, state)
    danger = tell.in_danger(found, written.form)
    yes = danger is False and answers.is_yes([written.text, written.heard], person, language)
    return Reply(said=True, yes=yes, danger=danger)
