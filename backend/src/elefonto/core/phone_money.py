"""What calls to ordinary phones cost: the plans, how a call is counted, and the rules against misuse.
No network here. Whole seconds and whole paise only, never fractions, so that every sum is exact.

A minute with the AI and a minute of the two alone count the same for the user. How the prices come
about: docs/phone-money.md. **They are a proposal, for the owner to change.**
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .prices import Service, Unit, prices
from .ways import Way

# The app and a link ring no phone that costs something by the minute.
COSTS_MINUTES = frozenset({Way.AGENT, Way.LINE, Way.WHATSAPP})

# --- plans


@dataclass(frozen=True)
class Plan:
    key: str
    minutes: int
    paise: int  # with GST, as it stands on the button
    days: int  # until its minutes end

    @property
    def seconds(self) -> int:
        return self.minutes * 60


PLANS = (
    Plan("small", minutes=30, paise=199_00, days=30),
    Plan("family", minutes=100, paise=599_00, days=60),
    Plan("large", minutes=300, paise=1699_00, days=90),
)
FREE_MINUTES = 10  # each month of the calendar in India, for every account that may use this
CURRENCY = "INR"


def plan(key: str) -> Plan | None:
    return next((each for each in PLANS if each.key == key), None)


# --- one call

AGENT_STEP = 60  # Sarvam bills each minute of the agent that was started
PULSE = 30  # and each half minute on the phone
AGENT_MOST = 5 * 60  # "Max call length" of the agent at Sarvam
TALK_MOST = 55 * 60  # the two alone. Whoever connects them ends it then: see `may_talk`
MOST = AGENT_MOST + TALK_MOST
# So that the AI's part can never be more than what is there. With less than that no call begins.
LEAST = AGENT_MOST
SPARE = 10 * 60  # for ringing, and for the news of the end. Then what was set aside is free again
A_DAY = (
    24 * 60 * 60
)  # no report is believed that says more, so that one mistake can't fill the account


def whole_seconds(reported: object) -> int | None:
    """Every second that was started. None for what is no length: reports come from outside."""
    if isinstance(reported, bool) or not isinstance(reported, int | float):
        return None
    if not math.isfinite(reported) or not 0 <= reported <= A_DAY:
        return None
    return math.ceil(reported)


def _steps(seconds: int, step: int) -> int:
    return -(-seconds // step)


def _paise(service: Service, unit: Unit) -> int:
    paise = prices()[service, unit] * 100
    if paise != int(paise):
        raise ValueError(f"{service} has a price that isn't whole paise")
    return int(paise)


@dataclass(frozen=True)
class Part:
    """Of a call: with the AI on the line, or the two alone."""

    seconds: int  # how long it was
    counts: int  # seconds that it takes from the user's minutes, as they are billed to us
    paise: int  # what it costs us, before GST


def with_agent(seconds: int) -> Part:
    minutes, pulses = _steps(seconds, AGENT_STEP), _steps(seconds, PULSE)
    paise = minutes * _paise(Service.PHONE_AGENT, Unit.MINUTES)
    paise += pulses * _paise(Service.TELEPHONY, Unit.PULSES)
    return Part(seconds, minutes * AGENT_STEP, paise)


def the_two(seconds: int) -> Part:
    pulses = _steps(seconds, PULSE)
    each = _paise(Service.PUT_THROUGH, Unit.PULSES) + _paise(Service.TELEPHONY, Unit.PULSES)
    return Part(seconds, pulses * PULSE, pulses * each)


def may_talk(held: int, agent_seconds: int) -> int:
    """How long the two may talk with what was set aside, after so long with the AI."""
    return min(TALK_MOST, max(0, held - with_agent(agent_seconds).counts))


# --- whether a plan pays for itself

GST = 18  # percent. On what we buy, and in what we sell
RAZORPAY_FEE = 2  # percent of what is paid, and GST on it


def kept_of(paise: int) -> int:
    """What is left of a payment, after GST and Razorpay's fee. Rounded down."""
    without_gst = paise * 100 // (100 + GST)
    fee = _steps(paise * RAZORPAY_FEE * (100 + GST), 100 * 100)
    return without_gst - fee


def costs_at_most(minutes: int) -> int:
    """If every minute is one with the AI, which is the dearest, and we get no GST back."""
    dearest = max(with_agent(60).paise, the_two(60).paise)
    return _steps(minutes * dearest * (100 + GST), 100)


# --- misuse

# None of them is said to the user: every one answers the same. The owner is held up by none.
PEOPLE_AN_HOUR = 6  # different people, with the one who is to be rung now
SHORT = 15  # seconds. Somebody picked up, and that was all
SHORT_AN_HOUR = 5
FIRST_DAY = (
    60 * 60
)  # seconds in the 24 hours after the first payment: a stolen card is used up fast
EVERYONE_A_DAY = 5_000_00  # paise that all accounts together may cost us in a day in India
OPEN_CALL = with_agent(AGENT_MOST).paise  # what a call counts there until we know what it took


class No(StrEnum):
    NO_MINUTES = "no_minutes"
    TOO_MANY = "too_many_calls"


@dataclass(frozen=True)
class Facts:
    """From the database, as `phone_money_facts` counts them."""

    left: int  # seconds that nothing has set aside
    open: int  # other calls of this account that go on
    people: int  # others whose phone it rang in the last hour
    short: int  # short calls in the last hour
    first_day: int  # seconds used, if they paid for the first time less than a day ago
    everyone: int  # paise that all accounts together cost us today

    @classmethod
    def read(cls, row: Mapping[str, object]) -> "Facts":
        return cls(**{name: int(row[name]) for name in cls.__dataclass_fields__})


def is_full(facts: Facts) -> bool:
    """All accounts together have reached their day. The owner is told of this one."""
    return facts.everyone >= EVERYONE_A_DAY


def why_not(facts: Facts) -> No | None:
    if (
        facts.open
        or facts.people >= PEOPLE_AN_HOUR
        or facts.short >= SHORT_AN_HOUR
        or facts.first_day >= FIRST_DAY
        or is_full(facts)
    ):
        return No.TOO_MANY
    return No.NO_MINUTES if facts.left < LEAST else None


class Trouble(StrEnum):
    """Counted with `faults.note`, which tells the owner."""

    FULL = "phone_day_full"  # `EVERYONE_A_DAY` was reached. Once a day
    PAYMENT = "payment"  # money came that couldn't be added: see `phone_payments.problem`
