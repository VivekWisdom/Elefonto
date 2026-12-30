"""The AI ringing an ordinary phone, when the user presses for it. No network here.

India's rules on automated calls, and why the owner decided to go ahead: docs/phone-line.md.
"""

from collections.abc import Collection
from dataclasses import replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from .incoming import first_name
from .language import Language, in_language
from .rules import Person, Refusal, why_not_call
from .words import CALL_WORDS


class NoRing(StrEnum):
    """Reasons that only this kind of call has."""

    ADULTS_ONLY = "adults_only"
    OTHER_LANGUAGE = "other_language"
    NO_NUMBER = "no_number"  # the user must save it first, so that a wrong one is noticed
    NOT_TOLD = "not_told"  # their yes was to a message that spoke only of a link
    # Nobody knows whether they asked us to stop on the last one. It says nothing about them, so it
    # is no `MAY_HAVE_STOPPED`, and only these calls wait until the user has asked them.
    NOT_CHECKED = "not_checked"


# Said by the agent as its first words: what it is, for whom, that the call is recorded, and why it calls.
# The user decided on no more than that; a stop said at any moment counts all the same. It names nobody but the user, because anyone may pick up. No model writes it. That the user gets a
# summary is said before, in the message that asks for their yes (`RINGS_PHONE` in web/lib/to-them.ts).
# The agent at Sarvam says the same name for the rest of the call (voice-agents/ring-out.md), so when the
# name changes, that agent has to change too.
OPENING = {
    Language.HINDI: (
        "नमस्ते! मैं {ai} हूँ, एक AI। यह फ़ोन {user} की तरफ़ से है, और रिकॉर्ड होगा। {user} से बात कब ठीक रहेगी?"
    ),
    Language.ENGLISH: (
        "Hello! I'm {ai}, an AI, calling for {user}. This call is recorded. When would a talk with "
        "{user} suit you?"
    ),
}


def its_name(language: Language) -> str:
    """The user wants it said with "AI" on these calls."""
    return f"{CALL_WORDS[language].companion} AI"


def opening(user: str, language: Language) -> str:
    return OPENING[language].format(
        ai=its_name(language), user=first_name(in_language(user, language))
    )


def is_offered(person: Person, languages: Collection[Language] = OPENING) -> bool:
    """Whether the message that asks for their yes speaks of these calls too. Only where they could
    happen, so that nobody is asked for something that isn't there."""
    return person.linked_user_id is None and can_be_asked(person, languages)


def can_be_asked(person: Person, languages: Collection[Language] = OPENING) -> bool:
    return person.may_chat and person.language in languages


HEARD_WITHIN = timedelta(minutes=10)  # the longest call, and the time Sarvam takes to tell us


def is_unclear(
    state: str,
    checked_at: datetime | None,
    rang_at: datetime,
    now: datetime,
    *,
    within: timedelta = HEARD_WITHIN,
) -> bool:
    """We don't know how it went, or what was said couldn't be checked. They may have said "stop"."""
    open_still = state == "ringing" or (state == "connected" and checked_at is None)
    return open_still and now - rang_at > within


def why_not_ring(
    person: Person,
    now: datetime,
    *,
    told_at: datetime | None,
    unclear_at: datetime | None = None,
    languages: Collection[Language] = OPENING,
) -> Refusal | NoRing | None:
    """`why_not_call` comes first and always counts, also for the practice person: a real phone would
    ring. So without their recorded yes, or after a stop, there is no call.

    `told_at`: when they said yes to a message that spoke of these calls. It counts only if no other
    yes came later. `unclear_at`: when their phone rang last, if we don't know how that went. A yes
    from after it ends the pause. `languages`: a call at a set time (`core/timed_calls.py`) has more.

    Someone with an account agreed to calls in the app, so they too are asked about these first. The
    hours they chose there count, and are never shown to the user: OUTSIDE_HOURS comes last, only for
    them, and may be told only after a press."""
    reason = why_not_call(replace(person, is_practice=False), now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        return reason
    if not person.may_chat:
        return NoRing.ADULTS_ONLY
    if person.language not in languages:
        return NoRing.OTHER_LANGUAGE
    said_yes = datetime.fromisoformat(person.consent_at)
    if unclear_at and max(said_yes, told_at or said_yes) <= unclear_at:
        return NoRing.NOT_CHECKED
    if not person.phone_ending:
        return NoRing.NO_NUMBER
    if told_at is None or told_at < said_yes:
        return NoRing.NOT_TOLD
    return reason


def knows_of(person: Person, told_at: datetime | None) -> bool:
    """Whether they said yes to a message that spoke of this, and to no other one since."""
    since = datetime.fromisoformat(person.consent_at) if person.consent_at else None
    return bool(told_at and since and told_at >= since)


# So that two tries never fall on either side of midnight.
APART = timedelta(hours=12)


def used_today(person: Person, last: datetime, now: datetime) -> bool:
    """Whether the day's one try is gone. The user can change the time zone of a person, and with it
    the date there, so the hours since the last try count too."""
    return day_of(person, last) == day_of(person, now) or now - last < APART


def day_of(person: Person, now: datetime) -> date:
    return now.astimezone(ZoneInfo(person.timezone)).date()
