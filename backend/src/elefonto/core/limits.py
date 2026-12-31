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
ACTIVE_CALLS = 4  # with the AI in them. LiveKit's free plan runs five at once, so one is to spare
OFFICE = 250  # people behind one address, such as an office or a college, who should all get in


class Kind(StrEnum):
    VISIT = "visit"  # opening a space
    CALL = "call"  # a call being answered, which is when the AI starts
    TRIAL_CALL = "trial_call"  # the same, to try the app. A part of them, see `counted_as`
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
    TIMED_MESSAGE = "timed_message"  # what the AI is to say on a call at a set time
    TOGETHER = "together"  # their ordinary phone rings, and the two talk
    WHATSAPP_ASK = "whatsapp_ask"  # WhatsApp asking them whether we may ring them there
    FEEDBACK = "feedback"  # what the user thinks of the app, written to its maker
    REPORT = "report"  # a text that another account wrote to them
    TELL = "tell"  # something said to the elephant on Today
    LIVE = "live"  # a live talk with him, of a few minutes at most
    SPEAK = "speak"  # one of his answers, spoken
    CARD = "card"  # what became of his card, for the counts. Never which
    GUARD = "guard"  # a call that the guard answers. The page to try it makes them
    GUARD_TURN = "guard_turn"  # one thing typed there, as a stranger would say it
    ASK = "ask"  # questions made from a recap, or put into another language
    FAMILY = "family"  # the AI coming into a family call, to translate for half an hour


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
        Kind.REPORT,  # nor this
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
    # A space is about ten rows and 3.4 KB, and stays up to four days: 340 MB of the free 500 at most.
    Kind.VISIT: (1, 25_000),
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
    Kind.TOGETHER: (
        10,
        100,
    ),  # `TOGETHER_A_DAY` sets the second. Each person has a limit of their own
    Kind.WHATSAPP_ASK: (10, 100),
    Kind.TIMED_MESSAGE: (20, 200),  # up to three requests each. The call itself is a RING_OUT
    Kind.FEEDBACK: (5, 100),
    Kind.REPORT: (20, 1_000),
    Kind.TELL: (30, 300),  # a few seconds of Dictate and one check, for accounts too
    Kind.LIVE: (10, 100),  # up to `live_tell.MINUTES` of hearing, thinking and speaking each
    Kind.SPEAK: (60, 600),  # two for each of those: at most ten words, for accounts too
    Kind.CARD: (60, 600),  # two for each sentence. Costs nothing, but nobody may make up the counts
    Kind.GUARD: (10, 100),
    Kind.GUARD_TURN: (100, 1000),  # two requests to Prism
    Kind.ASK: (5, 100),  # for accounts and the owner too. About six requests each
    # Estimate for half an hour of lively talk: ₹90 with four people in three languages, and ₹350 with
    # twelve in eleven, because each sentence is then spoken ten times.
    Kind.FAMILY: (2, 5),
}


# Of these, people who only try the app get a part of the day, so that they can't use up what signed-in
# families need. The rest are for accounts alone, or cost nothing that anyone could use up.
_APART = set(Kind) - {
    Kind.VISIT,
    Kind.INVITE,
    Kind.DIRECT,
    Kind.DIRECT_TEXT,
    Kind.REPORT,
    Kind.LINE,
    Kind.RING_OUT,
    Kind.TOGETHER,
    Kind.WHATSAPP_ASK,
    Kind.FAMILY,
    Kind.CARD,
}
_TRIAL = "trial_"
TRIAL_DAY, TRIAL_PLACES = 60, 50  # percent
MOST_FOR_TRIALS = 90  # percent, whatever the settings say


def _for_trials(setting: str, usual: int, of: int) -> int:
    """Their part of so many. At least one, or a small total would mean that nobody can try the app at
    all. Only a setting of 0 says so."""
    try:
        percent = int(os.environ.get(setting) or usual)
    except ValueError:
        percent = usual
    percent = min(max(percent, 0), MOST_FOR_TRIALS)
    return min(of, max(1, of * percent // 100)) if percent else 0


def counted_as(kind: Kind, kept: bool) -> tuple[Kind, bool]:
    """Whose limits count, and whether this is only to try the app. `kept`: they have an account, or it
    is the owner. A practice call is always one to try it, whoever makes it."""
    if kind is Kind.TRIAL_CALL:
        return Kind.CALL, True
    return kind, kind in _APART and not kept


def is_apart(kind: Kind) -> bool:
    return kind in _APART


def written_as(kind: Kind, trial: bool) -> str:
    """How a use is saved, so that the two are counted apart."""
    return f"{_TRIAL}{kind}" if trial else str(kind)


def people(signed_in: bool) -> int:
    return PEOPLE_OF_AN_ACCOUNT if signed_in else PEOPLE


# These can be changed without a code change: they decide the cost, and how full the database gets.
_SETTINGS = {
    Kind.CALL: "VISITOR_CALLS_A_DAY",
    Kind.VISIT: "VISITORS_A_DAY",
    Kind.FAMILY: "FAMILY_CALLS_A_DAY",
    Kind.TOGETHER: "TOGETHER_A_DAY",
}


def a_day(kind: Kind) -> tuple[int, int]:
    kind, _ = counted_as(kind, kept=True)
    each, everyone = _A_DAY[kind]
    if setting := _SETTINGS.get(kind):
        everyone = int(os.environ.get(setting) or everyone)
    return each, everyone


_DAY = timedelta(days=1)
# A call at a set time may go out some minutes late (`timed_calls.LATE`), and the next day's in time.
# Without this, two calls each day at the same times would stop each other now and then.
_SHORTER = {Kind.RING_OUT: timedelta(minutes=10)}


def looks_back(kind: Kind) -> timedelta:
    """A day's worth is that of the last 24 hours, wherever anyone lives."""
    return _DAY - _SHORTER.get(kind, timedelta())


def ai_places() -> int:
    """How many calls may have the AI in them at once. More need a larger plan at LiveKit."""
    return int(os.environ.get("AI_CALLS_AT_ONCE") or ACTIVE_CALLS)


def trial_places() -> int:
    """How many of them calls that only try the app may hold. Families may use all that is free."""
    return _for_trials("TRIAL_PERCENT_OF_PLACES", TRIAL_PLACES, ai_places())


def for_trials(kind: Kind) -> int:
    """How many of a day's uses people who only try the app may have."""
    everyone = a_day(kind)[1]
    return _for_trials("TRIAL_PERCENT_OF_DAY", TRIAL_DAY, everyone) if is_apart(kind) else everyone


def for_a_network(kind: Kind) -> int:
    """A quarter of what all share, so that nobody uses up everyone's day by opening one space after
    another. Never less than one visitor may use.

    Opening spaces is free, so there it is far less than a quarter: with the usual limit it takes 25
    separate connections to use up the day. But a whole office still gets in."""
    each, everyone = a_day(kind)
    if kind is Kind.VISIT:
        return max(each, min(everyone // 4, max(OFFICE, everyone // 25)))
    return max(each, everyone // 4)


ONE_LINE = 64  # the part of an IPv6 address that one home or phone has
ONE_CUSTOMER = 48  # what anyone can get for free, with 65,536 such lines in it


def network_of(address: str, secret: str, bits: int = ONE_LINE) -> str | None:
    """A fingerprint of an internet connection. Without the secret nobody can find the address.

    None for one that isn't on the internet, such as this computer. An IPv6 connection has a whole
    range of addresses, which count as one. `bits` says how large a range.
    """
    try:
        found = ip_address(address)
    except ValueError:
        return None
    found = getattr(found, "ipv4_mapped", None) or found
    if not found.is_global:
        return None
    if found.version == 6:
        found = ip_network((found, bits), strict=False).network_address
    return hmac.new(secret.encode(), f"network:{found}".encode(), hashlib.sha256).hexdigest()


def too_many(
    kind: Kind,
    mine: int,
    everyones: int,
    networks: int = 0,
    *,
    trials: int = 0,
    trial: bool = False,
    times: int = 1,
) -> TooMany | None:
    """What is already used today: by this visitor, by all, and from this internet connection.

    `trials` are the uses only to try the app, which `everyones` leaves out. In a burst there can be
    more of them than their part for a moment, until the last ones are refused. They never count for
    more than that part. `times` is how much more than a visitor this user may have."""
    each, everyone = a_day(kind)
    if mine >= each * times:
        return TooMany.YOURS
    if networks >= for_a_network(kind):
        return TooMany.NETWORK
    part = for_trials(kind)
    if trial and trials >= part:
        return TooMany.EVERYONE
    return TooMany.EVERYONE if everyones + min(trials, part) >= everyone else None
