"""One sentence for the elephant: written down, checked for danger, then read by plain code.

The recording goes to Sarvam and nowhere else, and the words are never logged.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from sarvamai import AsyncSarvamAI

from ..core import answers, at_once, incoming, talk, tell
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
    form: str | None = None
    texts: tuple[str, ...] = ()  # the words it is judged by: tidied, and as heard
    then: "Answer | None" = None  # the second thing they asked for. Only in a conversation


async def write(
    clip: bytes, people: Sequence[Person], now: datetime, *, talks: bool = False
) -> dictate.Written:
    offered = tell.offered(people)
    names = [person.name for person in offered]
    more = {"tasks": talk.TASKS, "second": talk.SECOND} if talks else {}
    return await dictate.write_down(clip, names, tell.form_rules(offered, now, **more))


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
    talks: bool = False,
    follows: talk.Follows | None = None,
) -> Answer:
    """No network from here on. After danger nothing else is looked at."""
    form, said, heard = written.form, written.text, written.heard
    danger = tell.in_danger(answers, form)
    if danger:
        return Answer(said, Understood(Outcome.DANGER), checked=True, language=language)
    checked = danger is not None

    def judge(form: str | None, said: str, heard: str) -> Answer:
        answers_him = follows is talk.Follows.FORM
        found = tell.understand(form, said, heard, people, now, talks=talks, answers=answers_him)
        if talks:
            found = talk.is_about_the_last(found, follows)
        plain = alone and checked and at_once.may_do(found, form, said, heard, now)
        return Answer(
            said,
            found,
            checked=checked,
            at_once=plain,
            language=language,
            form=form,
            texts=(said, heard),
        )

    parts = talk.two_parts(form, said, heard) if talks else None
    if not parts:
        return judge(form, said, heard)
    found = [judge(one.form, one.said, one.heard) for one in parts]
    halves = [one.found for one in found]
    if talk.belong_together(*halves):  # then all of it is looked at as one
        return judge(talk.as_one(form), said, heard)
    if not talk.are_two(*halves):
        return judge(form, said, heard)
    first, second = talk.in_order(found)
    return replace(first, said=said, then=second)


async def listen(
    sarvam: AsyncSarvamAI,
    clip: bytes,
    people: Sequence[Person],
    now: datetime,
    usual: Language,
    *,
    alone: bool = False,
    talks: bool = False,
    follows: talk.Follows | None = None,
) -> Answer:
    """`people` are from `who_may_be_meant`, `now` is the user's local time, and `usual` is the
    language of their screens. They may speak any other: Dictate finds out which. `alone` is whether
    he may do anything without a press. In a conversation, `follows` is what came before. The bench
    of the admin page takes the same steps."""
    written = await write(clip, people, now, talks=talks)
    if not written.text:
        return Answer("", Understood(Outcome.MISSED), checked=False)
    language = incoming.language_of(written.text, usual)
    answers = await check(sarvam, written.text, language)
    return decide(
        written, answers, people, now, language, alone=alone, talks=talks, follows=follows
    )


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
