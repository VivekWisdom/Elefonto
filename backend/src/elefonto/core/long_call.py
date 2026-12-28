"""When someone's family hears that they are on a long call with a number they haven't saved. No
network here. The phone notices it (`mobile/modules/long-calls`), and this decides who is told what.

What the family learns is that it is a long call with someone who isn't saved, and how long. Never
who, a number, which app or a word, because the phone tells us none of it.
"""

import os
from datetime import datetime, timedelta
from enum import StrEnum

# Few calls with a stranger last so long, such as a courier's or a bank's, and those that do harm go
# on for hours. A guess: how often it is wrong was never measured with families. The phone has the
# same three in `Rule.kt`, and a test compares them.
FIRST = timedelta(minutes=20)
AGAIN = timedelta(minutes=45)  # once more, for someone who missed the first
THEN = timedelta(minutes=30)  # the phone says that it goes on. Nobody is told

# The phone counts from its own clock, so a word can come a little early.
EARLY = timedelta(minutes=1)
# Without a word for longer than this, we don't know whether the call goes on.
SILENT = THEN + timedelta(minutes=10)
KEPT = timedelta(days=1)
MOST_A_DAY = 6  # alerts from one phone, also a broken one. For the owner too
MOST_PEOPLE = 5  # who are told


class State(StrEnum):
    """What someone who was told sees."""

    ON = "on"
    UNKNOWN = "unknown"  # nothing more came from their phone
    OVER = "over"
    FINE = "fine"  # they pressed "I'm fine"


def is_on() -> bool:
    return os.environ.get("LONG_CALLS") == "1"


def state_of(
    now: datetime, *, heard_at: datetime, ended_at: datetime | None, fine_at: datetime | None
) -> State:
    if fine_at:
        return State.FINE
    if ended_at:
        return State.OVER
    return State.UNKNOWN if now - heard_at > SILENT else State.ON


def lasted(
    now: datetime,
    *,
    started_at: datetime,
    heard_at: datetime,
    ended_at: datetime | None,
    fine_at: datetime | None,
) -> timedelta:
    """As far as we know: a call whose phone went silent is counted only to its last word. After "I'm
    fine" the phone says no more."""
    until = ended_at or fine_at or (heard_at if now - heard_at > SILENT else now)
    return max(until - started_at, timedelta())
