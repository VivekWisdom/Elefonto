"""Why the elephant took a sentence as he did, for the bench on the admin page. No network here.

It decides nothing. `core/tell.py` and `core/at_once.py` do that. This goes the same way beside them and
says where it ended, and a test compares the two on every sentence we have.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum
from typing import Literal

from . import at_once, certain, incoming, reminders, tell
from .language import Language
from .rules import Person
from .tell import Outcome, Task, Understood

# --- who was meant

Named = Literal["sure", "maybe", "no"]  # by the sound


@dataclass(frozen=True)
class Match:
    """What speaks for one person."""

    name: str
    is_practice: bool
    chosen: bool  # by the form
    said: Named  # in the tidied sentence
    heard: Named  # in what was heard, before names were spelled our way
    clear: bool  # beyond doubt, in every text there is


def matches(form: str | None, said: str, heard: str, people: Sequence[Person]) -> list[Match]:
    """Everyone for whom anything speaks. `people` are from `who_may_be_meant`."""
    offered = tell.offered(people)
    number = tell._read(form).get("person")
    is_number = type(number) is int and 1 <= number <= len(offered)
    chosen = offered[number - 1].id if is_number else None
    said, heard = certain.leave_out(said, people), certain.leave_out(heard, people)
    in_said, in_heard = tell._names_heard(said, people), tell._names_heard(heard, people)
    texts = [text for text in (said, heard) if text]

    def named(one: Person, found: tell.Said) -> Named:
        return "sure" if one.id in found.sure else "maybe" if one.id in found.unsure else "no"

    every = [
        Match(
            one.name,
            one.is_practice,
            one.id == chosen,
            named(one, in_said),
            named(one, in_heard),
            bool(texts) and all(certain.is_clearly(one, text) for text in texts),
        )
        for one in people
    ]
    return [one for one in every if one.chosen or one.clear or {one.said, one.heard} != {"no"}]


# --- whether he does it by himself


class WhyNot(StrEnum):
    DANGER = "danger"  # it was found, or nobody could tell
    NO_CARD = "no_card"  # he asks, or can't do it
    TASK = "task"  # it can't be undone, or is only a page to open
    PRACTICE = "practice"  # the practice person can't be put aside
    NO_PERSON = "no_person"
    REPEAT = "repeat"
    NOTE = "note"  # what to talk about can be anything
    NO_DAY = "no_day"  # nobody said one, or the form has none
    NO_TIME = "no_time"
    NIGHT = "night"  # it is for the hours after midnight, or was said then
    PAST = "past"
    UNCLEAR = "unclear"  # a question, a sentence that breaks off, or a sign such as "6-7"
    NO_PATTERN = "no_pattern"
    OTHER_TIME = "other_time"  # the words can mean another day or time than the form


class Pattern(StrEnum):
    TIME_FIRST = "time_first"  # a reminder: the day and time, then the name
    NAME_FIRST = "name_first"
    NOT_TODAY = "not_today"
    NOT_THEM_TODAY = "not_them_today"


@dataclass(frozen=True)
class Fit:
    """One text beside the sentences that he may act on."""

    text: Literal["said", "heard"]
    read_as: str | None  # as the patterns see it, with @ for the name. None if it is unclear
    pattern: Pattern | None  # the one that fits
    why_not: WhyNot | None


def _languages(text: str) -> list[Language]:
    """Hindi and Marathi have the same letters, so both are tried, as `core/at_once.py` does."""
    found = incoming.language_of(text, Language.HINDI)
    return [found, Language.MARATHI] if found is Language.HINDI else [found]


def _reminder(text: str, person: Person, at: datetime | None, now: datetime) -> tuple:
    """Without `at` only whether a pattern fits: there was no form to compare the time with."""
    read_as, best = None, WhyNot.UNCLEAR
    for language in _languages(text):
        plain = at_once._plain(text, person, language)
        if not plain:
            continue
        read_as = read_as or plain
        found = at_once._sentences(language)[0].fullmatch(plain)
        if not found or bool(found["first"]) == bool(found["then"]):
            best = WhyNot.NO_PATTERN if best is WhyNot.UNCLEAR else best
            continue
        pattern = Pattern.TIME_FIRST if found["first"] else Pattern.NAME_FIRST
        if at is None or at_once._is_when(found["first"] or found["then"], at, now):
            return plain, pattern, None
        best = WhyNot.OTHER_TIME
    return read_as, None, best


def _not_today(text: str, person: Person | None) -> tuple:
    read_as = None
    for language in _languages(text):
        plain = at_once._plain(text, person, language)
        if plain is None:
            continue
        read_as = read_as or plain
        named = at_once._THEM in plain
        if at_once._sentences(language)[1].fullmatch(plain) and named is (person is not None):
            return plain, Pattern.NOT_THEM_TODAY if person else Pattern.NOT_TODAY, None
    return read_as, None, WhyNot.UNCLEAR if read_as is None else WhyNot.NO_PATTERN


def _each(said: str, heard: str) -> list[tuple[Literal["said", "heard"], str]]:
    return [(which, text) for which, text in (("said", said), ("heard", heard)) if text]


def _before_the_words(found: Understood, form: str | None, now: datetime) -> WhyNot | None:
    """What rules it out whatever the sentence is, in the order of `at_once.may_do`."""
    if found.outcome is not Outcome.CARD:
        return WhyNot.NO_CARD
    person, draft = found.person, found.draft
    if found.task is Task.NOT_TODAY:
        return WhyNot.PRACTICE if person and person.is_practice else None
    if found.task is not Task.REMIND:
        return WhyNot.TASK
    if not person or not draft:
        return WhyNot.NO_PERSON
    if draft.repeat or draft.note:
        return WhyNot.REPEAT if draft.repeat else WhyNot.NOTE
    row = tell._read(form)
    if not draft.on_date or not isinstance(row.get("date"), str):
        return WhyNot.NO_DAY
    if not draft.at_time or not isinstance(row.get("time"), str):
        return WhyNot.NO_TIME
    if min(draft.at_time.hour, now.hour) < at_once.FIRST_HOUR:
        return WhyNot.NIGHT
    return WhyNot.PAST if _when(draft, now) <= now + timedelta(minutes=1) else None


def _when(draft: reminders.Draft, now: datetime) -> datetime:
    at = time(draft.at_time.hour, draft.at_time.minute)
    return datetime.combine(draft.on_date, at, now.tzinfo)


def alone(
    found: Understood, form: str | None, said: str, heard: str, now: datetime
) -> tuple[WhyNot | None, list[Fit]]:
    """None: he may do it by himself, as long as danger was ruled out."""
    if why := _before_the_words(found, form, now):
        return why, []
    if found.task is Task.NOT_TODAY:
        fits = [Fit(which, *_not_today(text, found.person)) for which, text in _each(said, heard)]
    else:
        at = _when(found.draft, now)
        fits = [
            Fit(which, *_reminder(text, found.person, at, now))
            for which, text in _each(said, heard)
        ]
    return next((one.why_not for one in fits if one.why_not), None), fits


def words_alone(said: str, people: Sequence[Person], now: datetime) -> list[Fit]:
    """For a typed sentence, which has no form: whether it has the shape of one that he may act on.
    Its day and time are compared with nothing."""
    clear = [one for one in people if certain.is_clearly(one, said)]
    person = clear[0] if len(clear) == 1 else None
    ways = [_not_today(said, person)]
    if person:
        ways.insert(0, _reminder(said, person, None, now))
    return [Fit("said", *next((one for one in ways if one[1]), ways[0]))]
