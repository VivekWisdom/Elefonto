"""When a space with an account is deleted because nobody opens it any more. No network here.

Three months without use, with a reminder 15 and 7 days before. The time begins when the app told them, never
before: until then "it stays until you delete it" holds. If the daily timer misses days, everything comes
later: nobody goes without both reminders and the full time after each.

Off without `UNUSED_SPACES=1`."""

import os
from datetime import date, timedelta
from enum import StrEnum

LASTS = 92  # days: as long as the longest three months
FIRST, SECOND = 15, 7  # days before the end. The texts of both name them


class Step(StrEnum):
    NOTHING = "nothing"
    FIRST = "first"
    SECOND = "second"
    DELETE = "delete"


def is_on() -> bool:
    return os.environ.get("UNUSED_SPACES") == "1"


def next_step(
    today: date,
    last_used: date | None,
    told: date | None,
    reminded: int,
    reminded_on: date | None,
) -> Step:
    """`reminded`: how many reminders went out. One from before they last came counts no more."""
    if last_used is None or told is None:
        return Step.NOTHING
    if today - max(last_used, told) < timedelta(days=LASTS - FIRST):
        return Step.NOTHING
    if not reminded or reminded_on is None or reminded_on <= last_used:
        return Step.FIRST
    since = (today - reminded_on).days
    if reminded == 1:
        return Step.SECOND if since >= FIRST - SECOND else Step.NOTHING
    return Step.DELETE if since >= SECOND else Step.NOTHING
