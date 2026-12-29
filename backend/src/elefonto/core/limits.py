"""How much visitors may use, so that a public link can't run up the bill. No network here."""

import hashlib
import hmac
import os
from datetime import timedelta
from enum import StrEnum
from ipaddress import ip_address, ip_network

SPACE_LASTS = timedelta(days=3)
CHAT_MINUTES = 5  # a visitor's chat with the companion; the owner gets the full ten
PEOPLE = 20  # in one space
PEOPLE_OF_AN_ACCOUNT = 100  # they can add many at once, to invite them
REMINDERS = 50  # in one space
MOMENTS = 100  # about one person
ANSWERS = 3  # to one link, in case the microphone was blocked or the line dropped
JUDGES_GET = 3  # times as much a day as one visitor
# Stands in place of a connection beside what judges and test users use. All of them together have a
# day's worth of their own, as large as the visitors', so that neither side can use up the other's.
JUDGES = "judges"
ACTIVE_CALLS = 4  # LiveKit's free plan runs five at once


class Kind(StrEnum):
    VISIT = "visit"  # opening a space
    CALL = "call"  # a call being answered, which is when the AI starts
    CLONE = "clone"
    LISTEN = "listen"  # checking the consent sentence, or making an opening to hear
    TRANSLATE = "translate"  # new lines put into the user's language, once each
    DICTATE = "dictate"  # a reminder or a moment said aloud
    MONTH = "month"  # an open model choosing the moments for one person
    LETTER = "letter"  # a photographed page being read
    NOTE = "note"  # a short note about a letter, drafted for the AI
    INVITE = "invite"  # a link that connects two accounts
    DIRECT = "direct"  # ringing another account. No AI, but their phone rings
    MESSAGE = "message"  # a message spoken in the user's voice, for them to hear and approve
    HEARD = "heard"  # that message played to the person who got it, or their answer checked
    TEXT = "text"  # a link to something the user wrote. No AI reads it
    DIRECT_TEXT = "direct_text"  # a text from one account to another. Their phone may show it
    PLAN = "plan"  # a week shared out between callers
    CHANGE = "change"  # a change to that week in the user's own words. The agent costs credits
    LINE = "line"  # a call to the shared phone number
    RING_OUT = "ring_out"  # The AI ringing an ordinary phone
    TIMED_MESSAGE = (
        "timed_message"  # what the AI is to say on a call at a set time, written and checked
    )
    FEEDBACK = "feedback"  # what the user thinks of the app, written to its maker
    TELL = "tell"  # something said to the elephant on Today
    LIVE = "live"  # a live talk with him, of a few minutes at most
    SPEAK = "speak"  # one of his answers, spoken
    CARD = "card"  # what became of his card, for the counts. Never which
    ASK = "ask"  # questions made from a recap, or put into another language


# What goes on when the day's money is used up (`budget.py`). Everything else is new and costs
# something, so it waits until midnight in India.
GOES_ON = frozenset(
    {
        Kind.VISIT,  # and signing in. It costs nothing
        Kind.INVITE,  # nor does this
        Kind.DIRECT,  # nor this: two people, and no AI
        Kind.TEXT,  # nor this
        Kind.DIRECT_TEXT,  # nor this
        Kind.FEEDBACK,  # nor this
        Kind.PLAN,  # made by plain code
        Kind.CARD,  # one number more in a count
        # What was sent is there already, and an answer may be a stop or a call for help.
        Kind.HEARD,
    }
)


class TooMany(StrEnum):
    YOURS = "visitor_limit"
    NETWORK = "network_limit"
    EVERYONE = "everyone_limit"
    BUSY = "busy"
    TODAY = "day_limit"  # the day's money, of everyone or of this account. Never says which


# A day's worth: for one visitor, and for all of them together.
_A_DAY = {
    Kind.VISIT: (1, 200),
    Kind.CALL: (10, 100),  # enough to try a few languages
    Kind.CLONE: (5, 20),
    Kind.LISTEN: (20, 200),
    Kind.TRANSLATE: (40, 1000),
    Kind.DICTATE: (20, 300),
    Kind.MONTH: (30, 500),
    Kind.LETTER: (10, 100),  # a page costs ₹0.50, also when it is refused
    Kind.NOTE: (20, 200),
    Kind.INVITE: (50, 1000),  # costs us nothing, and one is needed for each person
    Kind.DIRECT: (40, 1000),
    Kind.MESSAGE: (10, 100),
    Kind.HEARD: (30, 300),
    Kind.TEXT: (50, 1000),  # costs us nothing. What comes back is checked, and counts as heard
    # They cost us nothing. Nobody may flood somebody's phone, and a few may not use up everyone's.
    Kind.DIRECT_TEXT: (200, 50_000),
    Kind.PLAN: (20, 300),
    Kind.CHANGE: (5, 20),
    Kind.LINE: (10, 50),  # ₹3.70 or more for each
    Kind.RING_OUT: (2, 10),  # for the owner too: India's rules count these as automated calls
    Kind.TIMED_MESSAGE: (20, 200),  # up to three requests each. The call itself is a RING_OUT
    Kind.FEEDBACK: (5, 100),
    Kind.TELL: (30, 300),  # a few seconds of Dictate and one check, for accounts too
    Kind.LIVE: (10, 100),  # up to `live_tell.MINUTES` of hearing, thinking and speaking each
    Kind.SPEAK: (60, 600),  # two for each of those: at most ten words, for accounts too
    Kind.CARD: (60, 600),  # two for each sentence. Costs nothing, but nobody may make up the counts
    Kind.ASK: (5, 100),  # for accounts and the owner too. About six requests each
}


def people(signed_in: bool) -> int:
    return PEOPLE_OF_AN_ACCOUNT if signed_in else PEOPLE


def a_day(kind: Kind) -> tuple[int, int]:
    """The shared call limit can be changed without a code change, as it decides the cost."""
    each, everyone = _A_DAY[kind]
    if kind is Kind.CALL:
        everyone = int(os.environ.get("VISITOR_CALLS_A_DAY") or everyone)
    return each, everyone


def for_a_network(kind: Kind) -> int:
    """A quarter of what all share, so that nobody uses up everyone's day by opening one space after
    another. Never less than one visitor may use."""
    each, everyone = a_day(kind)
    return max(each, everyone // 4)


def network_of(address: str, secret: str) -> str | None:
    """A fingerprint of an internet connection. Without the secret nobody can find the address.

    None for one that isn't on the internet, such as this computer. An IPv6 connection has a whole
    range of addresses, which count as one.
    """
    try:
        found = ip_address(address)
    except ValueError:
        return None
    found = getattr(found, "ipv4_mapped", None) or found
    if not found.is_global:
        return None
    if found.version == 6:
        found = ip_network((found, 64), strict=False).network_address
    return hmac.new(secret.encode(), f"network:{found}".encode(), hashlib.sha256).hexdigest()


def too_many(
    kind: Kind, mine: int, everyones: int, networks: int = 0, *, times: int = 1
) -> TooMany | None:
    """What is already used today: by this visitor, by all, and from this internet connection."""
    each, everyone = a_day(kind)
    if mine >= each * times:
        return TooMany.YOURS
    if networks >= for_a_network(kind):
        return TooMany.NETWORK
    return TooMany.EVERYONE if everyones >= everyone else None
