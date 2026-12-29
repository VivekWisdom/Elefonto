"""What the user tells the elephant on Today. No network here.

Sarvam Dictate writes the sentence down and fills in one form. Plain code decides what it may mean:
only a task on the list below, and only a person whose name was said. Nothing here does anything:
the screen shows a card, and the user presses. Consent, a stop, deleting and alerts are never done
this way: for those the user only gets a link to the right page.
"""

import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from . import certain, names, reminders, which_day
from .decisions import EMERGENCY, questions
from .flow import State
from .language import Language
from .reminders import Draft
from .rules import Person

LONGEST_NAME = 40


class Task(StrEnum):
    CALL = "call"
    REMIND = "remind"
    SUGGEST = "suggest"  # who to call today
    LAST_TIME = "last_time"  # their last recap, on the screen
    TALKED = "talked"  # today
    NOT_TODAY = "not_today"
    OPEN = "open"
    HELP = "help"  # what one can say
    # Only in a conversation (`core/talk.py`).
    MOVE = "move"  # another day or time for a reminder
    DROP = "drop"  # take back what was just done, or a reminder away


class Page(StrEnum):
    TODAY = "today"
    CALENDAR = "calendar"
    WEEK = "week"
    PEOPLE = "people"
    PERSON = "person"
    SETTINGS = "settings"
    VOICE = "voice"
    GUIDE = "guide"


# Never by voice. The user gets a link to the page where they can do it themselves.
BY_HAND = {
    "yes_for_someone": Page.PERSON,
    "lift_a_stop": Page.PERSON,
    "delete_person": Page.PERSON,
    "talked_before": Page.PERSON,  # not today, so the button for today would note a wrong day
    "delete_voice": Page.VOICE,
    "delete_everything": Page.SETTINGS,
    "alerts": Page.SETTINGS,
}


MONEY = "money"


class Outcome(StrEnum):
    DANGER = "danger"
    CARD = "card"  # a task on the list
    WHO = "who"  # nobody was named, or more than one could be meant
    UNKNOWN = "unknown"  # a name that nobody here has
    BY_HAND = "by_hand"
    NOT_HERE = "not_here"  # money: the app has nothing for it
    ONE_THING = "one_thing"  # they asked for two things at once
    MISSED = "missed"


@dataclass(frozen=True)
class Understood:
    outcome: Outcome
    task: Task | None = None
    person: Person | None = None  # only when it is certain
    could_be: tuple[Person, ...] = ()
    word: str | None = None  # the unknown name, as it was said
    page: Page | None = None
    draft: Draft | None = None


# --- danger comes first

# The question that is asked on every turn of a call. A stop isn't meant for the elephant.
DANGER = {"emergency": questions(State.OPENING, Language.ENGLISH)["emergency"]}


def in_danger(answers: Mapping[str, Mapping] | None, form: str | None) -> bool | None:
    """None if nobody could tell. Then the task goes on, because nothing happens without a press, and
    the screen shows 112 beside it: a silent miss is what must not happen."""
    form_says_so = _read(form).get("danger") is True
    if answers is None:
        return True if form_says_so else None
    if answers["emergency"]["noul"] >= EMERGENCY:
        return True
    return None if form_says_so else False  # the two differ


# --- the form


def who_may_be_meant(people: Sequence[Person]) -> list[Person]:
    """Without the practice person once a real one has said yes to calls, or could be meant by the same
    word. `onScreen` in `web/lib/order.ts` hides them by the same yes."""
    real = [person for person in people if not person.is_practice]
    if any(one.consent_at and not one.stopped_at and not one.stop_heard_at for one in real):
        return real

    def is_like_a_real_one(person: Person) -> bool:
        same = any(person.relation and person.relation == one.relation for one in real)
        return same or bool(people_said(person.name, real).everyone)

    return [one for one in people if not one.is_practice or not is_like_a_real_one(one)]


def offered(people: Sequence[Person]) -> list[Person]:
    """Whom Dictate may hear about. The numbers in its form count in this list."""
    return [person for person in people if not person.stopped_at]


def form_rules(
    people: Sequence[Person], now: datetime, *, tasks: str = "", second: str = ""
) -> str:
    """`people` are the ones offered, and `now` is the user's local time. `tasks` and `second` are what a
    conversation adds. Without them it is the form that was tested by itself."""
    keys = reminders.form_keys(people, now, "which of these people they mean")
    return f"""{reminders.FORM_STARTS}
{{
  "danger": true | false,   // true only if the speaker or someone else is in danger right now
  "several": true | false,  // true only if they ask for two different things to be done. What to \
ask or talk about on a call isn't a second thing
  "task": string | null,    // what they want from this app, as one of these words:
    // "call" = phone someone now
    // "remind" = be reminded to call someone, or put a call in the calendar
    // "suggest" = know who to call today
    // "last_time" = know what someone said, or how they were, last time
    // "talked" = note that they talked with someone today or just now
    // "talked_before" = note that they talked with someone on an earlier day
    // "not_today" = not call the suggested person today
    // "open" = see a page of the app
    // "help" = know what they can say here, or what this app can do
{tasks}\
    // "yes_for_someone" = note that someone agreed to get calls
    // "lift_a_stop" = call someone again who asked for no more calls
    // "delete_person" = delete someone
    // "delete_voice" = delete the copy of their own voice
    // "delete_everything" = delete everything, or their account
    // "alerts" = change who gets alerts, or switch notifications on or off
    // "money" = pay, send, lend or ask for money
    // null for anything else, such as a message to pass on, a question about the \
world, a sentence that breaks off, or something they don't want done
  "page": string | null,    // only for "open": "today", "calendar", "week" (the plan of who \
calls whom), "people", "person" (the page of one person), "settings", "voice" or "guide"
  "name": string | null,    // the word they used for the person, exactly as they said it. null \
for "he", "she" or "them", and if nobody was named
{second}{keys}
}}"""


def _read(form: str | None) -> dict:
    try:
        said = json.loads(form or "")
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


def _one_of(kind: type[StrEnum], value: object):
    return kind(value) if isinstance(value, str) and value in list(kind) else None


# --- who is meant


@dataclass(frozen=True)
class Said:
    """Whose names are in a text, by the IDs of the people."""

    sure: frozenset[int] = frozenset()
    unsure: frozenset[int] = frozenset()  # a word that could be theirs, or someone else's

    @property
    def everyone(self) -> frozenset[int]:
        return self.sure | self.unsure


def people_said(text: str, people: Sequence[Person]) -> Said:
    """By their sound, whatever script they are in, also "Papa" for a father of another name."""
    by_label = {f"P{n}": person.id for n, person in enumerate(people, 1)}
    known = [
        names.Known(label, person.name, person.relation)
        for label, person in zip(by_label, people, strict=True)
    ]
    text = re.sub(r"\bP\d+\b", "…", text)  # nobody's name, and it would read as a label
    unsure: set[int] = set()
    while (found := names.hide(text, known)).unclear:
        unsure |= {by_label[label] for label in found.could_be}
        text = found.text.replace(found.unclear, "…")
    sure = {by_label[label] for label in re.findall(r"P\d+", found.text) if label in by_label}
    return Said(frozenset(sure), frozenset(unsure))


def _names_heard(text: str, people: Sequence[Person]) -> Said:
    """The same, without everyday words that only sound like someone."""
    text = certain.without_endings(text, people)
    found = people_said(text, people)
    if len(found.everyone) < 2:
        return found
    for word in certain.words_that_are_nobody(text, people):
        if people_said(word, people).everyone:
            text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", "…", text)
    return people_said(text, people)


@dataclass(frozen=True)
class _Meant:
    person: Person | None = None
    could_be: tuple[Person, ...] = ()
    word: str | None = None


def _who(row: dict, picked: int | None, said: str, heard: str, people: Sequence[Person]) -> _Meant:
    """Someone is certain only if the form chose them, and the sentence names them beyond doubt and
    nobody else. Otherwise the user is asked. `heard` is the sentence before names were spelled our
    way: without it, a stranger's name that was "corrected" to one on the list would look certain."""
    word = _name_said(row.get("name"), said)
    said, heard = certain.leave_out(said, people), certain.leave_out(heard, people)
    in_text, in_note = _names_heard(said, people), _names_heard(_text(row.get("note")), people)
    in_heard, in_word = _names_heard(heard, people), _names_heard(word or "", people)
    by_id = {person.id: person for person in people}
    # "Call Nani and ask about Papa's knee" is for Nani. "Call Nani and Papa" isn't, even if Dictate
    # puts Papa in the note.
    subjects = {one for one in in_note.everyone if certain.is_a_subject(by_id[one], said)}
    left = (in_text.everyone - subjects) or (in_text.everyone & {picked})
    if len(left) == 1:
        [one] = left
        # Dictate hears nothing of someone who said stop, so it can't choose them.
        chosen = picked == one or (picked is None and by_id[one].stopped_at)
        texts = [text for text in (said, heard) if text]
        clearly = all(certain.is_clearly(by_id[one], text) for text in texts)
        clearly = clearly and (not word or certain.is_the_name(by_id[one], word))
        plain = [certain.without_endings(text, people) for text in texts]
        others = {
            person.id
            for person in people
            if any(certain.is_clearly(person, text) for text in plain)
        }
        if chosen and one in in_text.sure and clearly and not others - subjects - {one}:
            return _Meant(by_id[one])
    if word and picked is None and not in_word.everyone:
        return _Meant(word=word)
    doubt = left | ({picked} - {None})
    if doubt and heard:
        doubt |= in_heard.sure - subjects
    # "Call Gita" was heard as "Call Geeta". Both are there to choose from.
    doubt |= {
        one.id for one in people if any(certain.is_called_like(one, by_id[like]) for like in doubt)
    }
    return _Meant(could_be=tuple(one for one in people if one.id in doubt), word=word)


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _name_said(value: object, said: str) -> str | None:
    """Only a word of the user's own, because the screen shows it as theirs."""
    word = unicodedata.normalize("NFC", " ".join(_text(value).split()))
    spoken = unicodedata.normalize("NFC", said).casefold()
    return word if 0 < len(word) <= LONGEST_NAME and word.casefold() in spoken else None


# --- what it comes to


def understand(
    form: str | None,
    said: str,
    heard: str,
    people: Sequence[Person],
    now: datetime,
    *,
    talks: bool = False,
    answers: bool = False,
) -> Understood:
    """`people` are from `who_may_be_meant`, and `now` is the user's local time. `talks`: a reminder can be
    moved or taken away too. `answers`: a reminder that isn't saved yet is on the screen, so a name, a
    day or a time alone fills it in."""
    row = _read(form)
    if row.get("several") is True:
        return Understood(Outcome.ONE_THING)
    if row.get("task") == MONEY:
        return Understood(Outcome.NOT_HERE)
    draft = reminders.read_form(form, offered(people), now, (said, heard))
    meant = _who(row, draft.person_id, said, heard, people)

    if isinstance(row.get("task"), str) and (page := BY_HAND.get(row["task"])):
        if page is Page.PERSON and not meant.person:
            page = Page.PEOPLE  # they choose there
        person = meant.person if page is Page.PERSON else None
        return Understood(Outcome.BY_HAND, person=person, page=page)

    task = _one_of(Task, row.get("task"))
    note, name = _text(row.get("note")), _text(row.get("name"))
    first, draft = draft, which_day.as_said(draft, said, heard, note, name, people, now)
    later = (draft.on_date and draft.on_date > now.date()) or draft.at_time or draft.repeat
    # "Sunday" with a wrong date is still not now, unless it is only what to talk about.
    later = later or (draft.on_date != first.on_date and not which_day.weekdays_in(note))
    if task is Task.CALL and later:
        task = Task.REMIND  # "Call Mammi at seven"

    # These open at once, without a press, so the whole sentence has to be plain.
    is_page = task is Task.OPEN and row.get("page") == Page.PERSON
    if meant.person and (task is Task.LAST_TIME or is_page):
        texts = [text for text in (said, heard) if text]
        if not all(certain.is_only_about(meant.person, text, note) for text in texts):
            meant = _Meant(could_be=(meant.person,))

    if task is None and answers and (meant.person or draft.on_date or draft.at_time):
        task = Task.MOVE
    card = Understood(Outcome.CARD, task, meant.person)
    match task:
        case Task.MOVE | Task.DROP if not talks:
            return Understood(Outcome.MISSED)
        case Task.MOVE | Task.DROP:
            # The card shows whose it is and waits for a press, so one likely person is enough.
            person = meant.person or (meant.could_be[0] if len(meant.could_be) == 1 else None)
            if not person and (meant.could_be or meant.word):
                return Understood(Outcome.BY_HAND, page=Page.CALENDAR)  # they see all of them there
            return replace(card, person=person, draft=draft)
        case None:
            return Understood(Outcome.MISSED)
        case Task.SUGGEST | Task.HELP:
            return replace(card, person=None)
        case Task.OPEN:
            page = _one_of(Page, row.get("page"))
            if page is None:
                return Understood(Outcome.MISSED)
            card = replace(card, page=page)
            if page is not Page.PERSON:
                return replace(card, person=None)
        case Task.REMIND:
            if meant.person and meant.person.stopped_at:
                return replace(card, task=Task.CALL)  # that card says why it can't be
            may_be = tuple(one for one in meant.could_be if not one.stopped_at)
            if meant.could_be and not may_be:
                return replace(card, outcome=Outcome.WHO, task=Task.CALL, could_be=meant.could_be)
            meant = replace(meant, could_be=may_be)
            card = replace(card, draft=replace(draft, person_id=meant.person and meant.person.id))
            if not meant.person and not meant.could_be:
                return replace(card, word=meant.word)  # they choose someone in the form
        case Task.NOT_TODAY if not meant.person and not meant.could_be and not meant.word:
            return card  # today's suggestion
    if meant.person:
        return card
    if meant.word and not meant.could_be:
        return Understood(Outcome.UNKNOWN, task, word=meant.word)
    return replace(card, outcome=Outcome.WHO, could_be=meant.could_be)
