"""Whether something they told the AI is still to come, or over. No network here.

The notes of a recap keep "tomorrow" and "at 10 PM" as they were said, and a model that reads them later
gets the time wrong: it asked "Did you call?" at half past five about a call at ten at night. So plain code
counts, on their clock. In doubt it is open, and then the AI is told neither.
"""

import re
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from .language import Language
from .numbers import in_digits


class When(StrEnum):
    AHEAD = "ahead"
    OPEN = "open"  # it may be either, or nothing says
    OVER = "over"


LASTS = timedelta(hours=1)  # after its time it may still go on

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = (
    *("january", "february", "march", "april", "may", "june", "july"),
    *("august", "september", "october", "november", "december"),
)
_COUNTS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}

_AGAIN = re.compile(
    rf"\b(?:every|each|daily|weekly|monthly|usually|always|often|{'|'.join(f'{day}s' for day in _WEEKDAYS)})\b"
)
_AFTER_NEXT = re.compile(r"\bday after tomorrow\b")
_TODAY = re.compile(r"\b(?:today|tonight|this (?:morning|afternoon|evening|night))\b")
_IN_DAYS = re.compile(rf"\b(?:in|after) (\d{{1,2}}|{'|'.join(_COUNTS)}) days\b")
_WEEKDAY = re.compile(rf"\b(next |last |this |coming )?({'|'.join(_WEEKDAYS)})\b")
_DATE = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({'|'.join(_MONTHS)})"
    rf"|({'|'.join(_MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)?)\b"
)
# "10 p.m.", "at 10", "22:00". A number alone may be anything, such as three cows.
_BEFORE = r"(?:(?P<how>at|by|before|until|till|after|from|around|about) )?(?:around |about )?"
_CLOCK = re.compile(
    rf"\b{_BEFORE}(?P<hour>\d{{1,2}})(?:[:.](?P<minute>[0-5]\d))?(?: ?(?P<half>[ap])\.?m\b| o'?clock)?"
    r"(?! ?(?:%|[a-z]*(?:days|weeks|months|years|people|hours|minutes|rupees)\b))"
)
_PARTS = {  # hours. The night goes on into the next day
    "morning": (4, 12),
    "afternoon": (12, 17),
    "evening": (16, 22),
    "tonight": (18, 28),
    "night": (18, 28),
}
_PART = re.compile(rf"\b({'|'.join(_PARTS)})\b")

Days = tuple[date, date]  # the first and the last that it can be


def _days(text: str, said: date) -> Days | None:
    """None: it names no day."""
    found: list[Days] = []

    def on(first: date, last: date | None = None) -> None:
        found.append((first, last or first))

    text, later = _AFTER_NEXT.subn("", text)
    if later:
        on(said + timedelta(days=2))
    if "tomorrow" in text:
        on(said + timedelta(days=1))
    if _TODAY.search(text):
        on(said)
    for count in _IN_DAYS.findall(text):
        on(said + timedelta(days=int(_COUNTS.get(count, count))))
    for which, name in _WEEKDAY.findall(text):
        ahead = (_WEEKDAYS.index(name) - said.weekday()) % 7
        first = said + timedelta(days=ahead)
        # "Next Sunday" may be the one after this, and a day's own name on that day too.
        on(first, first + timedelta(days=7 if which == "next " or ahead == 0 else 0))
    if "next week" in text:
        on(said + timedelta(days=1), said + timedelta(days=13 - said.weekday()))
    elif "weekend" in text:
        saturday = said + timedelta(days=(5 - said.weekday()) % 7)
        later = 8 if "next weekend" in text or said.weekday() >= 5 else 1
        on(min(saturday, said) if said.weekday() == 6 else saturday, saturday + timedelta(later))
    if "next month" in text:
        first = (said.replace(day=1) + timedelta(days=32)).replace(day=1)
        on(first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1))
    for day, month, other_month, other_day in _DATE.findall(text):
        try:
            named = date(said.year, _MONTHS.index(month or other_month) + 1, int(day or other_day))
            on(named if named >= said else named.replace(year=said.year + 1))
        except ValueError:  # there is no such day
            continue
    return (min(one for one, _ in found), max(one for _, one in found)) if found else None


def _hours(text: str) -> tuple[str, list[time]] | None:
    """How it is said ("by") and the times it can be. "10" alone is one of two."""
    part = _PART.search(text)
    for one in _CLOCK.finditer(text):
        hour, minute, half = int(one["hour"]), int(one["minute"] or 0), one["half"]
        exact = half or one["minute"] or "clock" in one[0]
        if hour > 23 or not (exact or one["how"] or part):
            continue
        if one["how"] is None and not exact:  # "3 cows in the evening"
            continue
        if half:
            hours = [hour % 12 + (12 if half == "p" else 0)]
        elif hour > 12 or hour == 0:
            hours = [hour]
        else:
            hours = [hour % 12, hour % 12 + 12]
            if part:
                first, last = _PARTS[part[1]]
                hours = [h for h in hours if first <= h < last or first <= h + 24 < last] or hours
        return one["how"] or "at", [time(h, minute) for h in hours]
    return None


def _span(text: str, said: datetime) -> tuple[datetime, datetime] | None:
    """From when to when it can be."""

    def at(day: date, hour: float) -> datetime:
        return datetime.combine(day, time(), said.tzinfo) + timedelta(hours=hour)

    days, clock, part = _days(text, said.date()), _hours(text), _PART.search(text)
    if clock:
        how, times = clock
        spots = []
        for one in times:
            hour = one.hour + one.minute / 60
            if days:
                late = 24 if part and part[1] in ("night", "tonight") and hour < 5 else 0
                spots += [at(days[0], hour + late), at(days[1], hour + late)]
            else:
                today = at(said.date(), hour)
                spots.append(today if today > said else today + timedelta(days=1))
        first, last = min(spots), max(spots)
        if how in ("by", "before", "until", "till"):
            return said, last
        if how in ("after", "from"):
            return first, first + timedelta(hours=24)
        return first, last + LASTS
    if part:
        begins, ends = _PARTS[part[1]]
        if days:
            return at(days[0], begins), at(days[1], ends)
        ahead = 0 if at(said.date(), ends) > said else 1
        day = said.date() + timedelta(days=ahead)
        return at(day, begins), at(day, ends)
    return (at(days[0], 0), at(days[1], 24)) if days else None


def when(text: str, said: datetime, now: datetime) -> When:
    """`said` is when they told it. Both on their own clock. The text is an English note."""
    plain = in_digits(text, Language.ENGLISH).lower()
    if _AGAIN.search(plain) or re.search(r"\blast (?:week|month|night)\b|\byesterday\b", plain):
        return When.OPEN
    span = _span(plain, said)
    if span is None:
        return When.OPEN
    first, last = span
    return When.AHEAD if now < first else When.OVER if now >= last else When.OPEN
