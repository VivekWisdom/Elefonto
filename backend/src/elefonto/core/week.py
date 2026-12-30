"""A plan for one week that shares a family's, some friends' or a club's calls out. No network here.

Code always makes the plan. `why_not` is the only judge of a line, whoever suggested it: the code
below, or a plan made yesterday. The agent at Sarvam only turns the user's words into changes.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from enum import StrEnum
from typing import Annotated, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator

from . import availability
from .availability import Slot, Weekday
from .family import GUESTS
from .hours import DAYS as WEEKDAYS
from .hours import RingHours
from .rules import Person, Refusal, why_not_reach
from .today import days_since

DAYS = 7
MOST_CALLS = 7
MOST_CALLERS = 5  # besides the user
MOST_PEOPLE = (
    GUESTS  # besides the user, so that a whole circle fits into one call. Older ones may have more
)
MOST_BUSY = 10  # training and match times of a club
# The usual length of a call: a time that both have must be as long to be worth planning, two calls of
# one caller are as far apart, and as much is left before a club's own time.
SHORTEST = timedelta(minutes=30)
YOU = "you"  # the user among the callers

# The questions themselves are in `web/lib/words`. A model never writes or picks one.
FAMILY_ASKS = ("play", "song", "lunch", "festival", "nickname", "film", "mischief", "smell")
FRIENDS_ASKS = ("first", "stuck", "eaten", "again", "ten", "badAt", "quote", "tomorrow")


class Kind(StrEnum):
    FAMILY = "family"
    FRIENDS = "friends"
    CLUB = "club"


_CLOCK = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class Free(BaseModel, extra="forbid", frozen=True):
    """When a caller is usually free, on their own clock. Any hour, also past midnight."""

    days: Annotated[list[Weekday], Field(min_length=1, max_length=7)]
    start: Annotated[str, Field(alias="from", pattern=_CLOCK)]
    end: Annotated[str, Field(alias="to", pattern=_CLOCK)]

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.end == self.start:
            raise ValueError("it must end at another time than it starts")
        return self


class Busy(BaseModel, extra="forbid", frozen=True):
    """A club's training or match, every week on the user's clock. Nobody gets a call then. One that
    ends at or before the hour it starts goes on past midnight, and belongs to the day it starts."""

    days: Annotated[list[Weekday], Field(min_length=1, max_length=7)]
    start: Annotated[str, Field(alias="from", pattern=_CLOCK)]
    end: Annotated[str, Field(alias="to", pattern=_CLOCK)]

    @model_validator(mode="after")
    def _takes_time(self) -> Self:
        if self.end == self.start:
            raise ValueError("it must end at another time than it starts")
        return self


@dataclass(frozen=True)
class OwnTime:
    """One of the user's own hours from Settings, on the clock they chose them for. As there, one that
    ends at or before the hour it starts goes on into the next day."""

    days: tuple[int, ...]
    start: str
    end: str
    timezone: str


def own_times(chosen: RingHours | None, timezone: str) -> tuple[OwnTime, ...]:
    """When the user is free. Hours never chosen aren't known: never "any time"."""
    if chosen is None:
        return ()
    spans = [(day, getattr(chosen, name)) for day, name in enumerate(WEEKDAYS)]
    # A day without calls has a line too, or a week without any would look like one not chosen.
    return tuple(
        OwnTime((day,), span.start, span.end, timezone)
        if span
        else OwnTime((), "00:00", "00:00", timezone)
        for day, span in spans
    )


@dataclass(frozen=True)
class Caller:
    key: str  # "you", or one we made up. It means nothing outside this circle
    name: str
    timezone: str
    free: tuple[Free | OwnTime, ...] = ()  # empty: the user hasn't said, never "any time"
    person_id: int | None = None  # on the user's list. None: the user, or a name typed long ago


class Part(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"


# Where a plan looks first, on the clock of the person who is called, and what it takes a day without
# a time to be. Never a limit: someone may work at night.
BY_DAY = (9, 20)
# Between two calls to one person: a night that goes on past midnight is one night.
APART = timedelta(hours=12)

# On the clock of the person who is called.
PART_HOURS = {
    Part.MORNING: (5, 12),
    Part.AFTERNOON: (12, 17),
    Part.EVENING: (17, 22),
}


@dataclass(frozen=True)
class Change:
    """What is different this week, on some days or until a day. One of:
    - someone has no time: a person or a caller
    - a person would rather talk at a `part` of the day. A wish, which never widens what is allowed
    - a caller hands their calls `to` another one
    """

    until: date | None = None  # that day too
    person_id: int | None = None
    caller: str | None = None
    days: tuple[date, ...] = ()
    part: Part | None = None
    to: str | None = None

    @property
    def about(self) -> tuple:
        """A newer change about the same thing takes the place of the older one."""
        return self.person_id, self.caller, self.part is not None, self.to is not None

    def covers(self, day: date) -> bool:
        return day in self.days or (self.until is not None and day <= self.until)

    def is_over(self, today: date) -> bool:
        return max([*self.days, *([self.until] if self.until else [])], default=today) < today


@dataclass(frozen=True)
class Line:
    person_id: int
    caller: str
    day: date  # where the person lives
    at: datetime | None  # None: ask them what time suits
    ask: str = ""


@dataclass(frozen=True)
class Plan:
    lines: tuple[Line, ...]
    left_out: tuple[int, ...] = ()  # due this week, but nobody can call them
    unmet: tuple[int, ...] = ()  # which changes couldn't be followed everywhere, by number


class Problem(StrEnum):
    UNKNOWN = "unknown_person_or_caller"
    THEMSELVES = "nobody_calls_themselves"
    NOT_ALLOWED = "must_not_be_called"
    WRONG_DAY = "not_in_this_week"
    AVOIDED = "they_are_away"
    TWICE = "second_call_that_day"
    CALLER_AWAY = "caller_is_away"
    NOT_FREE = "caller_is_not_free"
    NOT_THEIR_TIME = "not_a_time_that_suits_them"
    TIME_MADE_UP = "their_times_are_not_known"
    TOO_MANY = "too_many_calls"


@dataclass(frozen=True)
class Week:
    """Everything a plan depends on."""

    kind: Kind
    starts: date
    now: datetime
    people: tuple[Person, ...]
    callers: tuple[Caller, ...]
    changes: tuple[Change, ...] = ()
    taken: frozenset[tuple[int, date]] = field(default_factory=frozenset)  # by another circle
    taken_at: frozenset[tuple[int, datetime]] = field(default_factory=frozenset)  # the same calls
    last_pairs: frozenset[tuple[int, str]] = field(default_factory=frozenset)
    busy: tuple[Busy, ...] = ()  # only for a club

    def person(self, person_id: int) -> Person | None:
        return next((one for one in self.people if one.id == person_id), None)

    def caller(self, key: str) -> Caller | None:
        return next((one for one in self.callers if one.key == key), None)

    def days(self) -> list[date]:
        return [self.starts + timedelta(days=n) for n in range(DAYS)]


def may_plan(person: Person, now: datetime) -> bool:
    """Adults who said yes to calls, and the made-up ones of a judge's space, whom nobody can call.
    The practice person is played by the user."""
    may = why_not_reach(person, now) in (None, Refusal.SAMPLE)
    return person.is_adult and not person.is_practice and may


def _callable(day: date, person: Person) -> Slot:
    """Their whole day, also for someone who chose hours in their own account. The user may never see
    those, and a plan built from them would show them."""
    zone = ZoneInfo(person.timezone)
    return Slot(*(datetime.combine(on, clock(), zone) for on in (day, day + timedelta(days=1))))


def _by_day(day: date, person: Person) -> Slot:
    zone = ZoneInfo(person.timezone)
    return Slot(*(datetime.combine(day, clock(hour), zone) for hour in BY_DAY))


def _both(some: Iterable[Slot], others: Iterable[Slot]) -> list[Slot]:
    others = list(others)
    found = [Slot(max(a.start, b.start), min(a.end, b.end)) for a in some for b in others]
    return [slot for slot in found if slot.end - slot.start >= SHORTEST]


def _away(week: Week, day: date, *, person_id: int | None = None, caller: str | None = None):
    """Handing calls over takes them away from that caller too."""
    return any(
        change.covers(day)
        and change.part is None
        and (change.person_id, change.caller) == (person_id, caller)
        and (person_id or caller)
        for change in week.changes
    )


def suits(person: Person, day: date, now: datetime) -> list[Slot] | None:
    """Their good times that day. None: the user hasn't said. Empty: that day doesn't suit them."""
    slots = availability.good_times_on(person, day, now)
    return None if slots is None else [one for one in slots if one.end - one.start >= SHORTEST]


def _slot(day: date, start: str, end: str, zone: ZoneInfo) -> Slot:
    """If it ends at or before it starts, it goes on into the next day."""
    ends = day if end > start else day + timedelta(days=1)
    times = ((day, start), (ends, end))
    return Slot(
        *(datetime.combine(on, clock.fromisoformat(at), zone).astimezone(UTC) for on, at in times)
    )


def _joined(slots: Iterable[Slot]) -> list[Slot]:
    """Two that touch are one: free until midnight, and from midnight on."""
    found: list[Slot] = []
    for slot in sorted(slots, key=lambda one: one.start):
        if found and slot.start <= found[-1].end:
            found[-1] = Slot(found[-1].start, max(found[-1].end, slot.end))
        else:
            found.append(slot)
    return found


def free(caller: Caller, inside: Slot) -> list[Slot]:
    """When the caller is free during that time, whatever their own clock says then."""
    found = []
    for one in caller.free:
        zone = ZoneInfo(one.timezone if isinstance(one, OwnTime) else caller.timezone)
        # One from the evening before may still go on.
        day = inside.start.astimezone(zone).date() - timedelta(days=1)
        while day <= inside.end.astimezone(zone).date():
            if day.weekday() in one.days:
                found.append(_slot(day, one.start, one.end, zone))
            day += timedelta(days=1)
    return _both(_joined(found), [inside])


def _matches(week: Week, during: Slot) -> list[Slot]:
    """The club's own times around these hours. The one of the evening before may still go on."""
    if not week.busy:
        return []
    zone, found = ZoneInfo(week.caller(YOU).timezone), []
    day = during.start.astimezone(zone).date() - timedelta(days=1)
    while day <= during.end.astimezone(zone).date():
        for one in week.busy:
            if day.weekday() in one.days:
                found.append(_slot(day, one.start, one.end, zone))
        day += timedelta(days=1)
    return found


def _open(week: Week, slots: Iterable[Slot]) -> list[Slot]:
    """What is left of these times beside the club's own."""
    left = list(slots)
    for busy in [match for slot in left for match in _matches(week, slot)]:
        left = [
            part
            for slot in left
            for part in (
                Slot(slot.start, min(slot.end, busy.start)),
                Slot(max(slot.start, busy.end), slot.end),
            )
            if part.end > part.start
        ]
    return [slot for slot in left if slot.end - slot.start >= SHORTEST]


def _hits_a_match(week: Week, at: datetime) -> bool:
    """Whether a call from then on would go on into one of the club's own times."""
    ends = at + SHORTEST
    return any(one.start < ends and at < one.end for one in _matches(week, Slot(at, ends)))


def together(week: Week, person: Person, caller: Caller, day: date) -> list[Slot] | None:
    """Times that suit both, beside the club's own. None: there may be one, but the user hasn't told
    us enough. Empty: there is none that day."""
    hours, theirs = _callable(day, person), suits(person, day, week.now)
    if theirs is None:
        if not _open(week, [_by_day(day, person)]):
            return []
        return None if not caller.free or _open(week, free(caller, hours)) else []
    if not (theirs := _open(week, theirs)):
        return []
    if not caller.free:
        return None
    # A time that goes on past midnight counts whole, but the call has to begin on this day.
    until = max(hours.end, *(one.end for one in theirs))
    both = _both(theirs, _open(week, free(caller, Slot(hours.start, until))))
    return [Slot(one.start, min(one.end, hours.end)) for one in both if one.start < hours.end]


def _callers_days(week: Week, line: Line) -> set[date]:
    """Which days it can be for the caller. Without a time it may be two."""
    person, zone = week.person(line.person_id), ZoneInfo(week.caller(line.caller).timezone)
    if line.at:
        return {line.at.astimezone(zone).date()}
    hours = _by_day(line.day, person)
    return {at.astimezone(zone).date() for at in (hours.start, hours.end)}


def why_not(week: Week, line: Line, before: Sequence[Line] = ()) -> Problem | None:
    """The reason this line can't be in the plan, beside the ones before it."""
    person, caller = week.person(line.person_id), week.caller(line.caller)
    if person is None or caller is None:
        return Problem.UNKNOWN
    if caller.person_id == person.id:
        return Problem.THEMSELVES
    if not may_plan(person, week.now):
        return Problem.NOT_ALLOWED
    if line.day not in week.days():
        return Problem.WRONG_DAY
    if len(before) >= MOST_CALLS:
        return Problem.TOO_MANY
    if availability.avoids(person, line.day) or _away(week, line.day, person_id=person.id):
        return Problem.AVOIDED
    planned = {(one.person_id, one.day) for one in before} | week.taken
    if (person.id, line.day) in planned:
        return Problem.TWICE
    others = {(one.person_id, one.at) for one in before if one.at} | week.taken_at
    if line.at and any(who == person.id and abs(at - line.at) < APART for who, at in others):
        return Problem.TWICE
    if any(_away(week, day, caller=caller.key) for day in _callers_days(week, line)):
        return Problem.CALLER_AWAY
    both = together(week, person, caller, line.day)
    if line.at is None:
        return Problem.NOT_FREE if both == [] else None
    if both is None:
        return Problem.TIME_MADE_UP
    if suits(person, line.day, week.now) == []:
        return Problem.NOT_THEIR_TIME
    if line.at <= week.now or not any(slot.start <= line.at < slot.end for slot in both):
        return Problem.NOT_FREE
    if _hits_a_match(week, line.at):
        return Problem.NOT_FREE
    return None


def _quarter(at: datetime) -> datetime:
    """The next quarter of an hour."""
    late = timedelta(minutes=at.minute % 15, seconds=at.second, microseconds=at.microsecond)
    return at + (timedelta(minutes=15) - late if late else timedelta(0))


def _wanted(week: Week) -> list[tuple[int, int, Person]]:
    """Which calls are due, as (their first, second... call, day of the week, who)."""
    found = []
    for person in week.people:
        if not may_plan(person, week.now):
            continue
        since = days_since(person, week.now)
        due = 0 if since is None else max(0, person.every_days - since - 1)
        elsewhere = sum(who == person.id and day in week.days() for who, day in week.taken)
        for turn, day in enumerate(range(due, DAYS, person.every_days)):
            if turn >= elsewhere:
                found.append((turn, day, person))
    return sorted(found, key=lambda one: (one[0], one[1], one[2].id))


def _wish(week: Week, person_id: int, day: date) -> Part | None:
    """The newest one counts."""
    for change in reversed(week.changes):
        if change.part and change.person_id == person_id and change.covers(day):
            return change.part
    return None


def _part_of(day: date, person: Person, part: Part) -> Slot:
    zone = ZoneInfo(person.timezone)
    return Slot(*(datetime.combine(day, clock(hour), zone) for hour in PART_HOURS[part]))


def _misses_wish(week: Week, line: Line) -> bool:
    """Whether this call is at another part of the day than they would like. One without a time
    does only if the caller is never free then, or the club never is."""
    person = week.person(line.person_id)
    if not (part := _wish(week, person.id, line.day)):
        return False
    wanted = _part_of(line.day, person, part)
    if line.at:
        return not wanted.start <= line.at < wanted.end
    caller = week.caller(line.caller)
    return not _open(week, free(caller, wanted) if caller.free else [wanted])


def _first(
    week: Week,
    both: Sequence[Slot],
    busy: Sequence[datetime],
    by_day: Slot,
    not_near: Iterable[datetime],
) -> datetime:
    """The first time that isn't beside another call of the same caller, by day or as near to it as can
    be, and well apart from the other calls to this person."""
    not_near, found = list(not_near), []
    for slot in both:
        at = _quarter(slot.start)
        while at < slot.end:
            if not _hits_a_match(week, at):
                near = any(abs(at - other) < APART for other in not_near)
                beside = any(abs(at - other) < SHORTEST for other in busy)
                from_day = max(by_day.start - at, at - by_day.end, timedelta(0))
                found.append((near, beside, from_day, at))
            at += timedelta(minutes=15)
    return min(found)[-1] if found else _quarter(both[0].start)


def _line(week: Week, person: Person, caller: Caller, day: date, lines: Sequence[Line]) -> Line:
    """The first time that suits both, at the part of the day they would like if there is one."""
    both = together(week, person, caller, day)
    if both and (part := _wish(week, person.id, day)):
        both = _both(both, [_part_of(day, person, part)]) or both
    busy = [one.at for one in lines if one.caller == caller.key and one.at]
    others = {(one.person_id, one.at) for one in lines if one.at} | week.taken_at
    not_near = [at for who, at in others if who == person.id]
    at = both and _first(week, both, busy, _by_day(day, person), not_near).astimezone(UTC)
    return Line(person.id, caller.key, day, at or None)


def _best(
    week: Week, person: Person, wanted: int, lines: Sequence[Line], callers: Iterable[Caller]
) -> Line | None:
    """The best call for them near the day it is due, beside those that are planned."""
    best: tuple[tuple, Line] | None = None
    callers = list(callers)
    for ahead, day in enumerate(week.days()):
        for order, caller in enumerate(callers):
            line = _line(week, person, caller, day, lines)
            if why_not(week, line, lines):
                continue
            again = (person.id, caller.key) in week.last_pairs
            cost = (
                2 * abs(ahead - wanted)  # near the day it is due
                + 3 * sum(one.caller == caller.key for one in lines)  # shared out
                + sum(one.day == day for one in lines)  # not all on one day
                + again * (12 if week.kind is Kind.FRIENDS else 2)  # new pairs for friends
                + 8 * _misses_wish(week, line)
                + 3 * _past_midnight(person, line)  # rather the evening before
            )
            if best is None or (cost, ahead, order) < best[0]:
                best = ((cost, ahead, order), line)
    return best and best[1]


def _past_midnight(person: Person, line: Line) -> bool:
    first, _ = PART_HOURS[Part.MORNING]
    return bool(line.at) and line.at.astimezone(ZoneInfo(person.timezone)).hour < first


def _ahead(week: Week, line: Line) -> int:
    return (line.day - week.starts).days


def _hand_over(week: Week, line: Line) -> int | None:
    """Which change gives this call to another caller."""
    if week.person(line.person_id) is None or week.caller(line.caller) is None:
        return None
    for number, change in enumerate(week.changes):
        days = _callers_days(week, line)
        if change.to and change.caller == line.caller and any(map(change.covers, days)):
            return number
    return None


def _keep(week: Week, before: Sequence[Line]) -> tuple[list[Line], set[int]]:
    """What stays of an earlier plan. Only the calls that a change is about move, so that the
    others are still where the user saw them. Also says which handovers didn't work out."""
    kept: list[Line] = []
    moved: list[tuple[int | None, Line]] = []
    for line in before:
        number = _hand_over(week, line)
        if number is None and why_not(week, line, kept) is None and not _misses_wish(week, line):
            kept.append(line)
        elif line.day in week.days() and week.person(line.person_id):
            moved.append((number, line))
    unmet = set()
    for number, line in moved:
        person = week.person(line.person_id)
        if number is not None:
            takes = [one for one in week.callers if one.key == week.changes[number].to]
            if found := _best(week, person, _ahead(week, line), kept, takes):
                kept.append(replace(found, ask=line.ask))
            else:
                unmet.add(number)
        elif why_not(week, line, kept) is None:  # only a wish is missed
            found = _best(week, person, _ahead(week, line), kept, week.callers)
            better = found and not _misses_wish(week, found)
            kept.append(replace(found, ask=line.ask) if better else line)
    return kept, unmet


def make(week: Week, before: Sequence[Line] = ()) -> Plan:
    """`before` is the plan that the user is changing."""
    lines, unmet = _keep(week, before)
    due = _wanted(week)
    # Each call that stayed is one of those due: the nearest one.
    for line in list(lines):
        theirs = [one for one in due if one[2].id == line.person_id]
        if not theirs:
            continue
        due.remove(min(theirs, key=lambda one: abs(one[1] - _ahead(week, line))))
    left_out: list[int] = []
    for _, wanted, person in due:
        if len(lines) >= MOST_CALLS:
            break
        if found := _best(week, person, wanted, lines, week.callers):
            lines.append(found)
        elif not any(one.person_id == person.id for one in lines):
            left_out.append(person.id)
    for number, change in enumerate(week.changes):
        theirs = [one for one in lines if one.person_id == change.person_id]
        if change.part and any(_misses_wish(week, one) for one in theirs):
            unmet.add(number)
    return Plan(in_order(week, lines), tuple(dict.fromkeys(left_out)), tuple(sorted(unmet)))


def in_order(week: Week, lines: Iterable[Line]) -> tuple[Line, ...]:
    """By day, each with its question. A call that stayed keeps the one it had."""
    found = sorted(lines, key=lambda one: (one.day, one.at is None, one.at or week.now))
    asked = []
    for number, line in enumerate(found):
        person = week.person(line.person_id)
        asks = FRIENDS_ASKS if person and person.relation == "friend" else FAMILY_ASKS
        at = (week.starts.toordinal() // DAYS + line.person_id + number) % len(asks)
        asked.append(replace(line, ask=line.ask or asks[at]))
    return tuple(asked)
