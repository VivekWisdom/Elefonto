"""Ringing somebody's phone for a call through the app, in place of a link. No network here.

**Without `DIAL_CLEARED=1` it reaches only pretend phones.** Automated calls in India have to be declared
first, see "Law first" in docs/phone-line.md. Until then the only numbers it accepts begin with 999,
which no country has: with a real provider behind it, no real phone could ring either. With it, numbers
in India can be rung too, and no other country's ever.
"""

import re
from datetime import datetime, timedelta
from enum import StrEnum

from .language import OFFERED
from .ring_out import NoRing, why_not_ring
from .rules import Person, Refusal

PRETEND = "+999"
_IN_INDIA = re.compile(r"\+91[2-9]\d{9}")
COUNTRY = "in"  # as LiveKit writes it: its calls to numbers in India have to begin there
RINGS_FOR = timedelta(seconds=45)  # about as long as a phone rings by itself
LONGEST = timedelta(hours=1)  # so that a line left open can't cost for ever
A_DAY = 3  # times that one person's phone may ring for this. Nobody is rung again by itself


class NoDial(StrEnum):
    ENOUGH_TODAY = "rang_enough"
    NOT_CLEARED = "not_cleared"  # a number in India, while such calls aren't declared
    OTHER_COUNTRY = "other_country"


def is_pretend(number: str) -> bool:
    return number.startswith(PRETEND)


def is_in_india(number: str) -> bool:
    return _IN_INDIA.fullmatch(number) is not None


def why_not_reach(number: str, *, cleared: bool) -> NoDial | None:
    """The last word on which phones can ring. `cleared`: `DIAL_CLEARED=1`."""
    if is_pretend(number):
        return None
    if not is_in_india(number):
        return NoDial.OTHER_COUNTRY
    return None if cleared else NoDial.NOT_CLEARED


def why_not_dial(
    person: Person, now: datetime, *, told_at: datetime | None, unclear_at: datetime | None
) -> Refusal | NoRing | None:
    """The same rules as for a call that Sarvam's agent places: adults only, and only after a yes to
    the message that speaks of such calls. The AI speaks every language here that calls are offered in."""
    return why_not_ring(person, now, told_at=told_at, unclear_at=unclear_at, languages=OFFERED)


class Unreached(StrEnum):
    """How it ended when nobody picked up. Nothing of it is saved."""

    BUSY = "line_busy"
    NOT_PICKED_UP = "not_picked_up"
    NOT_REACHABLE = "not_reachable"  # switched off, or no signal
    HUNG_UP = "hung_up"  # at once, before the AI had said anything
    NOT_PLACED = "not_placed"  # our side failed, so nothing rang


class Step(StrEnum):
    """How far a call by WhatsApp got, as Meta told us."""

    WAITING = "waiting"  # the AI makes its first lines
    CALLING = "calling"
    RINGING = "ringing"
    PICKED_UP = "picked_up"
    REFUSED = "refused"
    OVER = "over"
    FAILED = "failed"


# What may come before each. Meta's messages can arrive in another order, or twice, and a late "it
# rings" must not undo that somebody picked up.
BEFORE = {
    Step.CALLING: (Step.WAITING,),
    Step.RINGING: (Step.WAITING, Step.CALLING),
    Step.PICKED_UP: (Step.WAITING, Step.CALLING, Step.RINGING),
    Step.REFUSED: (Step.WAITING, Step.CALLING, Step.RINGING),
    Step.FAILED: (Step.WAITING, Step.CALLING, Step.RINGING),
    Step.OVER: (Step.WAITING, Step.CALLING, Step.RINGING, Step.PICKED_UP),
}


def lengths(picked_up: datetime, ai_left: datetime | None, over: datetime) -> tuple[float, float]:
    """Seconds with the AI on the line, and of the two alone. If they hung up first, the AI was there
    until then."""
    until = min(ai_left or over, over)
    with_ai = max(0.0, (until - picked_up).total_seconds())
    return with_ai, max(0.0, (over - max(until, picked_up)).total_seconds())
