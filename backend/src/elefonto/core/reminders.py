"""The days ahead: who to call, and when. No network here.

A reminder never calls anyone. It only shows, and `rules` still decides who may be called.
"""

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from . import details
from .availability import is_away, nearest_usual
from .rules import Person, in_calling_hours
from .today import PastCall, Reason, days_until, talked_at, why_call

DAYS_AHEAD = 14  # for what the app works out. The user's own reminders always show
LAST_DAY = 366  # the furthest a reminder can be, in days
NOTE_LENGTH = 200
PARTS = {"morning": time(10), "afternoon": time(15), "evening": time(18), "night": time(20)}


class Repeat(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"


@dataclass(frozen=True)
class Reminder:
    id: int
    person_id: int
    on_date: date  # on the user's calendar; the first day, when it repeats
    at_time: time | None  # None: any time that day
    timezone: str  # the user's
    note: str | None
    repeat: Repeat | None
    set_at: datetime  # made, or last changed. Only a later talk settles it


class Kind(StrEnum):
    REMINDER = "reminder"  # the user made it
    ASKED = "asked"  # they gave this time on a call
    SUGGESTED = "suggested"  # worked out from how often the user wants to talk


@dataclass(frozen=True)
class Entry:
    person: Person
    kind: Kind
    day: date
    at: time | None = None
    reminder: Reminder | None = None
    outside_hours: bool = False  # the app can't ring them then. The user still can


def next_day(reminder: Reminder, person: Person, now: datetime) -> date | None:
    """The day it shows on, or None once the two have talked. One that was missed moves to today."""
    zone = ZoneInfo(reminder.timezone)
    today, first = now.astimezone(zone).date(), reminder.on_date
    talked = talked_at(person)
    settled = None  # the last day that a talk took care of
    if talked and talked >= reminder.set_at:
        settled = talked.astimezone(zone).date()
    if reminder.repeat is None:
        return None if settled and settled >= first else max(first, today)
    earliest = max(first, today)
    if settled and settled >= earliest:
        earliest = settled + timedelta(days=1)
    if reminder.repeat is Repeat.DAILY:
        return earliest
    return earliest + timedelta(days=(first - earliest).days % 7)


def outside_hours(person: Person, day: date, at: time | None, zone: ZoneInfo) -> bool:
    # Someone with an account chose their own hours. Answering for any day and time would show them.
    if at is None or person.is_practice or person.linked_user_id:
        return False
    return not in_calling_hours(person, datetime.combine(day, at, zone))


# --- the same time every week

JUST_TALKED = timedelta(hours=4)
WEEKS_AWAY = 8  # how long someone may be away before we stop looking for a first day


@dataclass(frozen=True)
class SameTime:
    """What to offer after a talk. The day and the time are on the user's clock."""

    day: date
    at: time
    moved: bool  # that time doesn't suit them, so this is the nearest one that does


def same_time_next_week(
    person: Person, mine: Sequence[Reminder], now: datetime, zone: ZoneInfo
) -> SameTime | None:
    """None for the practice person, after a stop, or when the user is reminded of them already."""
    planned = any(one.person_id == person.id and one.repeat for one in mine)
    if person.is_practice or person.stopped_at or planned:
        return None
    talked = talked_at(person)
    began = talked if talked and now - JUST_TALKED <= talked <= now else now
    local = began.astimezone(zone)
    local = local.replace(minute=local.minute // 15 * 15, second=0, microsecond=0)
    wanted = local + timedelta(days=7)  # the same time on the clock, even if the clocks change
    found = nearest_usual(person, wanted).astimezone(zone)
    for week in range(WEEKS_AWAY):
        first = found + timedelta(weeks=week)
        if not is_away(person, first):
            return SameTime(first.date(), first.time(), moved=found != wanted)
    return None


def _worked_out(
    person: Person, calls: Sequence[PastCall], now: datetime, zone: ZoneInfo
) -> Entry | None:
    """When to call them next, from what they said or how often the user wants to talk."""
    today, talked = now.astimezone(zone).date(), talked_at(person)
    last = calls[0] if calls else None
    waiting = last and last.better_time and last.suggested_at and last.suggested_at > now
    if waiting and (not talked or last.created_at > talked):
        when = last.suggested_at.astimezone(zone)
        return Entry(person, Kind.ASKED, when.date(), when.time())
    due = why_call(person, calls, now)
    wait = 0 if due else days_until(person, now)
    if wait is None or wait > DAYS_AHEAD:
        return None
    kind = Kind.ASKED if due and due.reason is Reason.ASKED else Kind.SUGGESTED
    return Entry(person, kind, today + timedelta(days=wait))


def coming(
    people: Sequence[tuple[Person, Sequence[PastCall]]],
    reminders: Sequence[Reminder],
    now: datetime,
    zone: ZoneInfo,
) -> list[Entry]:
    """Everything ahead, soonest first. Nobody who asked for calls to stop is in it."""
    entries = []
    # The practice person is only there to try things with, until a real one is added.
    has_real = any(not person.is_practice for person, _ in people)
    for person, calls in people:
        if person.stopped_at:
            continue
        mine = []
        for reminder in reminders:
            if reminder.person_id == person.id and (day := next_day(reminder, person, now)):
                there = ZoneInfo(reminder.timezone)
                outside = outside_hours(person, day, reminder.at_time, there)
                mine.append(Entry(person, Kind.REMINDER, day, reminder.at_time, reminder, outside))
        practice = person.is_practice and has_real
        found = None if practice else _worked_out(person, calls, now, zone)
        # A guess is of no use once the user has planned a call. A time they asked for is.
        if found and any(
            one.day == found.day or (found.kind is Kind.SUGGESTED and one.day < found.day)
            for one in mine
        ):
            found = None
        entries += [*mine, found] if found else mine
    return sorted(entries, key=lambda one: (one.day, one.at or time.max, one.person.id))


def due_today(entries: Sequence[Entry], now: datetime) -> list[Entry]:
    """The user's own, for today."""
    return [
        one
        for one in entries
        if one.reminder and one.day == now.astimezone(ZoneInfo(one.reminder.timezone)).date()
    ]


def clean_note(text: str | None) -> str | None:
    note = " ".join((text or "").split())
    return note[:NOTE_LENGTH].strip() or None


# --- said aloud


@dataclass(frozen=True)
class Draft:
    """What we understood, for the form. None wherever the user has to choose."""

    person_id: int | None = None
    on_date: date | None = None
    at_time: time | None = None
    repeat: Repeat | None = None
    note: str | None = None


def form_keys(people: Sequence[Person], now: datetime, which: str) -> str:
    """The lines about the person, the time and the note. `which` says who the person is in it."""
    listed = "; ".join(
        f"{n} = {p.name} ({details.relation_told(p)})" for n, p in enumerate(people, 1)
    )
    days = []
    for ahead in range(8):
        day = now.date() + timedelta(days=ahead)
        name = {0: " (today)", 1: " (tomorrow)"}.get(ahead, "")
        days.append(f"{day:%A} = {day}{name}")
    return f"""\
  "person": number | null,  // {which}: {listed}. null if it is someone \
else or unclear
  "date": string | null,    // YYYY-MM-DD, from this list: {"; ".join(days)}. For another date, \
work it out from today
  "time": string | null,    // HH:MM on a 24-hour clock. null if no time was said
  "part_of_day": "morning" | "afternoon" | "evening" | "night" | null, // only if it was said
  "repeat": "daily" | "weekly" | null,  // only if they said every day or every week
  "note": string | null     // only what to ask or talk about, in the speaker's language and \
script. null if they only said to call or to remind them"""


FORM_STARTS = """Return only one JSON object with exactly these keys, and no other text. \
Use null for a value that was not said. Never guess."""


def form_rules(people: Sequence[Person], now: datetime) -> str:
    """What Dictate should pick out. `now` is the user's local time."""
    keys = form_keys(people, now, "which of these people to call")
    return f"{FORM_STARTS}\n{{\n{keys}\n}}"


def am_or_pm(texts: Sequence[str]) -> set[str]:
    """ "7 AM", "7am" and "7 a.m.", and not "I am"."""
    found = (re.findall(r"(?<!i )(?<![^\W\d_])([ap])\.? ?m\b", one.casefold()) for one in texts)
    return {f"{half}m" for each in found for half in each}


def _clock(said: object, part: object, texts: Sequence[str] = ()) -> time | None:
    """The time they said, or a usual one for "in the evening"."""
    usual = PARTS.get(part) if isinstance(part, str) else None
    if not isinstance(said, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", said):
        return usual
    at = time.fromisoformat(said)
    # "Six in the evening" is never 6 AM, and nobody plans a call for seven in the morning, unless
    # they say so.
    in_the_morning = part == "morning" or (part == "night" and at.hour < 5)
    if at.hour < 12 and part in ("afternoon", "evening", "night") and not in_the_morning:
        return at.replace(hour=at.hour + 12)
    if part is None and 1 <= at.hour < 8 and "am" not in am_or_pm(texts):
        return at.replace(hour=at.hour + 12)
    return at


# "कल" and "কাল" are yesterday and tomorrow alike, and one word is the day before yesterday or the day
# after tomorrow. Dictate often takes the day that is over, and nobody plans a call for that.
_EITHER_WAY = {
    1: "कल kal কাল কালকে ਕੱਲ ਕੱਲ੍ਹ કાલે કાલ କାଲି",
    2: "परसों parso parson परवा পরশু ਪਰਸੋਂ પરમદિવસે ପଅରଦିନ",
}

TOMORROW = """
tomorrow कल उद्या उद्याच কাল কালকে কালই আগামীকাল நாளை நாளைக்கு நாளைக்கே రేపు రేపే ನಾಳೆ ನಾಳೆಯೇ
നാളെ કાલે કાલ ਕੱਲ ਕੱਲ੍ਹ ਭਲਕੇ କାଲି ଆସନ୍ତାକାଲି
"""
_TODAY = "today tonight आज aaj আজ আজকে ਅੱਜ આજે આજ ଆଜି"


def _words(text: str) -> set[str]:
    return set(re.split(r"[\s.,!?।]+", unicodedata.normalize("NFC", text).casefold()))


def _to_come(day: date, today: date, texts: Sequence[str]) -> date | None:
    """The day that they meant, if the form has one that is over."""
    # Towards the end of a year Dictate wrote 2007 for 2027.
    for one in (today + timedelta(days=ahead) for ahead in range(8)):
        if (one.month, one.day) == (day.month, day.day):
            return one
    ago = (today - day).days
    return today + timedelta(days=ago) if ago in _either_way(texts) else None


def _either_way(texts: Sequence[str]) -> set[int]:
    said = set().union(*map(_words, texts))
    return {days for days, words in _EITHER_WAY.items() if said & _words(words)}


def read_form(
    text: str | None, people: Sequence[Person], now: datetime, texts: Sequence[str] = ()
) -> Draft:
    """Only what plain code can confirm. `now` is the user's local time, and `texts` the sentence, as it
    was tidied and as it was heard. A day that was said is never taken for today instead."""
    try:
        said = json.loads(text or "")
    except ValueError:
        return Draft()
    if not isinstance(said, dict):
        return Draft()
    number, person = said.get("person"), None
    if type(number) is int and 1 <= number <= len(people):
        person = people[number - 1]
        if sum(one.name.casefold() == person.name.casefold() for one in people) > 1:
            person = None  # two people have this name, so the user has to say which
    today = now.date()
    at = _clock(said.get("time"), said.get("part_of_day"), texts)
    repeat = said.get("repeat")
    repeat = Repeat(repeat) if repeat in list(Repeat) else None
    said_day = said.get("date")
    try:
        day = date.fromisoformat(said_day)
    except (TypeError, ValueError):
        day = None
    # "At six" alone is the next six o'clock. Beside a day that we couldn't read it isn't.
    named = isinstance(said_day, str) or bool(_either_way(texts))
    named = named or any(_words(TOMORROW) & _words(text) - {""} for text in texts)
    if day and day < today:
        day = _to_come(day, today, texts)
    elif day == today and _either_way(texts) and not any(_words(_TODAY) & _words(t) for t in texts):
        day = None  # once it took "कल शाम छह बजे" for today
    if day and day > today + timedelta(days=LAST_DAY):
        day = None
    if day is None and at and repeat is not Repeat.WEEKLY and not named:
        day = today if at > now.time() else today + timedelta(days=1)  # the next time it is
    elif day is None and repeat is Repeat.DAILY and not named:
        day = today
    note = said.get("note")
    return Draft(
        person and person.id, day, at, repeat, clean_note(note if isinstance(note, str) else None)
    )


# --- for the phone's own calendar


def _escaped(text: str) -> str:
    return re.sub(r"([\\;,])", r"\\\1", text).replace("\n", "\\n")


def _folded(line: str) -> str:
    """A calendar file allows 75 bytes in a line. The rest goes on the next, after a space."""
    parts, now = [], ""
    for char in line:
        if len((now + char).encode()) > 73:
            parts.append(now)
            now = ""
        now += char
    return "\r\n ".join([*parts, now])


def calendar_file(reminder: Reminder, person: Person, app: str, link: str) -> str:
    """One event that rings. Its time has no zone, so it follows the clock of the phone. `link`
    opens the app. It is in the text too, because some calendars don't show an event's address."""
    first = f"{reminder.on_date:%Y%m%d}"
    if reminder.at_time:
        when, ring = [f"DTSTART:{first}T{reminder.at_time:%H%M}00", "DURATION:PT15M"], "PT0M"
    else:
        when, ring = [f"DTSTART;VALUE=DATE:{first}"], "PT10H"  # ten in the morning
    title = f"📞 {_escaped(person.name)}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{app}//Reminders//EN",
        "BEGIN:VEVENT",
        f"UID:reminder-{reminder.id}@{app.lower()}",
        f"DTSTAMP:{reminder.set_at.astimezone(UTC):%Y%m%dT%H%M%SZ}",
        *when,
        f"SUMMARY:{title}",
        f"DESCRIPTION:{_escaped(chr(10).join(filter(None, [reminder.note, link])))}",
        f"URL:{link}",
        *([f"RRULE:FREQ={reminder.repeat.upper()}"] if reminder.repeat else []),
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{title}",
        f"TRIGGER:{ring}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_folded(line)}\r\n" for line in lines)
