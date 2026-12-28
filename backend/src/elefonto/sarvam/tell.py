"""One sentence for the elephant: written down, checked for danger, then read by plain code.

The recording goes to Sarvam and nowhere else, and the words are never logged. Dictate only takes
sound, so for a typed sentence Sarvam 105B fills in the same form, and the same code reads it.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from ..core import answers, at_once, incoming, talk, tell
from ..core.language import Language
from ..core.reminders import FORM_STARTS
from ..core.rules import Person
from ..core.tell import Outcome, Understood
from ..core.words.shape import Answer as Line
from . import dictate, prism
from .recap import MODEL, fields_of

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


_YES_NO, _WORDS = {"type": "boolean"}, {"type": ["string", "null"]}
# The keys of `tell.form_rules`. What may stand in each, plain code decides.
FORM = fields_of(
    danger=_YES_NO,
    several=_YES_NO,
    task=_WORDS,
    page=_WORDS,
    name=_WORDS,
    person={"type": ["integer", "null"]},
    date=_WORDS,
    time=_WORDS,
    part_of_day=_WORDS,
    repeat=_WORDS,
    note=_WORDS,
)
FORM_SECONDS = 8  # the user waits


async def fill_in(sarvam: AsyncSarvamAI, said: str, rules: str) -> str | None:
    """None if there is no form. Then he didn't understand, and danger is still checked."""
    try:
        async with asyncio.timeout(FORM_SECONDS):
            for last in (False, True):
                try:
                    return await _form(sarvam, said, rules)
                except ApiError as error:
                    if last or error.status_code not in dictate.BUSY:
                        return None
                await asyncio.sleep(dictate.RETRY_AFTER)
    except (httpx.HTTPError, TimeoutError, LookupError, AttributeError):
        return None


async def _form(sarvam: AsyncSarvamAI, said: str, rules: str) -> str | None:
    response = await sarvam.chat.completions(
        model=MODEL,
        messages=[{"role": "system", "content": rules}, {"role": "user", "content": said}],
        reasoning_effort=None,  # off. This service refuses "none"
        temperature=0.0,
        max_tokens=400,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "form", "strict": True, "schema": FORM},
        },
    )
    return response.choices[0].message.content


async def read(
    sarvam: AsyncSarvamAI,
    said: str,
    people: Sequence[Person],
    now: datetime,
    usual: Language,
    *,
    talks: bool = False,
    follows: talk.Follows | None = None,
) -> Answer:
    """The same as `listen` for a typed sentence, except that he never does anything by himself. Of two
    things at once he asks for one."""
    language = incoming.language_of(said, usual)
    rules = tell.form_rules(tell.offered(people), now, tasks=talk.TASKS if talks else "")
    form, answers = await asyncio.gather(
        fill_in(sarvam, said, rules), check(sarvam, said, language)
    )
    written = dictate.Written(text=said, rough=False, form=form, heard=said)
    return decide(
        written, answers, people, now, language, alone=False, talks=talks, follows=follows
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
