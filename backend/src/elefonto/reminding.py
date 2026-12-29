"""Saving a reminder: the same rules for the app's form (`api/app.py`) and for the elephant in a live
talk (`worker/elephant.py`), so that neither can do what the other may not."""

from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from . import store
from .core import limits, reminders
from .core.reminders import Reminder, Repeat


class Why(StrEnum):
    NOBODY = "nobody"  # not one of this user's people
    STOPPED = "stopped"
    DAY = "day"  # over, or more than a year away
    FULL = "full"


class NotKept(Exception):
    def __init__(self, why: Why) -> None:
        super().__init__(why)
        self.why = why


async def values_for(
    user_id: int,
    person_id: int,
    day: date,
    at: time | None,
    zone: str,
    *,
    note: str | None = None,
    repeat: Repeat | None = None,
) -> dict:
    """Database values. The day and the time are on the user's own clock."""
    person = await store.find_person(user_id, person_id)
    if person is None:
        raise NotKept(Why.NOBODY)
    if person.stopped_at:
        raise NotKept(Why.STOPPED)
    today_there = datetime.now(ZoneInfo(zone)).date()
    if not today_there <= day <= today_there + timedelta(days=reminders.LAST_DAY):
        raise NotKept(Why.DAY)
    return {
        "person_id": person.id,
        "on_date": day.isoformat(),
        "at_time": at and f"{at:%H:%M}",
        "timezone": zone,
        "note": reminders.clean_note(note),
        "repeat": repeat,
    }


async def add(user_id: int, values: dict) -> Reminder:
    """Also clears away those that a talk has settled."""
    people = {person.id: person for person, _ in await store.people_of(user_id)}
    now, left = datetime.now(UTC), 0
    for one in await store.reminders_of(user_id):
        if reminders.next_day(one, people[one.person_id], now) is None:
            await store.forget_reminder(one.id)  # they have talked, so it never shows again
        else:
            left += 1
    if left >= limits.REMINDERS:
        raise NotKept(Why.FULL)
    return await store.add_reminder(**values)


def values_of(one: Reminder) -> dict:
    """What it holds now, to put it back."""
    return {
        "person_id": one.person_id,
        "on_date": one.on_date.isoformat(),
        "at_time": one.at_time and f"{one.at_time:%H:%M}",
        "timezone": one.timezone,
        "note": one.note,
        "repeat": one.repeat,
    }


def holds(one: Reminder, values: dict) -> bool:
    """Whether the database has just what was meant to be saved."""
    return values_of(one) == values
