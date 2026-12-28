"""Ringing somebody's phone for a call through the app, in place of a link. No network here.

**It reaches only pretend phones.** Automated calls in India have to be cleared first, see "Law first" in
docs/phone-line.md. So the only numbers it accepts begin with 999, which no country has: with a real
provider behind it, no real phone could ring either. Clearing it means changing `may_reach` here.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from enum import StrEnum

from .rules import Person, Refusal, why_not_call

PRETEND = "+999"
RINGS_FOR = timedelta(seconds=45)  # about as long as a phone rings by itself
LONGEST = timedelta(hours=1)  # so that a line left open can't cost for ever
A_DAY = 3  # times that one person's phone may ring for this. Nobody is rung again by itself


class NoDial(StrEnum):
    NO_NUMBER = "no_number"
    HAS_ACCOUNT = "has_account"  # they are rung in the app, as they agreed to there
    ENOUGH_TODAY = "rang_enough"
    NOT_CLEARED = "not_cleared"  # a number of a real phone


def may_reach(number: str) -> bool:
    return number.startswith(PRETEND)


def why_not_dial(person: Person, now: datetime) -> Refusal | NoDial | None:
    """`why_not_call` counts for everyone, also for the practice person, because a phone would ring."""
    reason = why_not_call(replace(person, is_practice=False), now)
    if person.linked_user_id is not None and reason in (None, Refusal.OUTSIDE_HOURS):
        return NoDial.HAS_ACCOUNT  # and nothing about the hours they chose
    if reason:
        return reason
    return None if person.phone_ending else NoDial.NO_NUMBER


class Unreached(StrEnum):
    """How it ended when nobody picked up. Nothing of it is saved."""

    BUSY = "line_busy"
    NOT_PICKED_UP = "not_picked_up"
    NOT_REACHABLE = "not_reachable"  # switched off, or no signal
    HUNG_UP = "hung_up"  # at once, before the AI had said anything
    NOT_PLACED = "not_placed"  # our side failed, so nothing rang
