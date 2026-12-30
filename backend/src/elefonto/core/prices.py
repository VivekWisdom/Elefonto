"""What Sarvam bills us for, and what it costs: in rupees, before GST, pay as you go.

Only amounts are saved. The rupees are worked out when somebody looks, so a price that is corrected
here corrects the past too. All of it is our own estimate. Sarvam's bill is what counts.
"""

import os
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

# From Sarvam's public price pages (docs.sarvam.ai: pricing, and voice-agents/pricing).
READ_ON = date(2026, 12, 28)


class Service(StrEnum):
    LISTENING = "listening"  # speech to text, live in a call or of a clip
    DICTATE = "dictate"
    SPEECH = "speech"  # the companion's voice
    LATEST_SPEECH = "latest_speech"  # Sarvam's latest TTS model. Its name is confidential
    OWN_VOICE = "own_voice"  # spoken in a copied voice
    VOICE_COPY = "voice_copy"  # making the copy
    TRANSLATION = "translation"
    CHAT = "chat"  # Sarvam 105B
    PRISM = "prism"
    OPEN_MODEL = "open_model"  # for "This month"
    PAGES = "pages"  # Document AI
    PHONE_AGENT = "phone_agent"
    TELEPHONY = "telephony"
    PUT_THROUGH = "put_through"  # the part of a phone call after the agent has connected the two
    PLAN_AGENT = "plan_agent"
    LIVEKIT = "livekit"  # the only one that isn't Sarvam's
    UNKNOWN = "unknown"  # a model that nobody has given a price here


class Unit(StrEnum):
    SECONDS = "seconds"
    CHARACTERS = "characters"
    TOKENS_IN = "tokens_in"  # without the cached ones
    TOKENS_CACHED = "tokens_cached"
    TOKENS_OUT = "tokens_out"
    PAGES = "pages"
    VOICES = "voices"
    MINUTES = "minutes"  # of the agent: each one that was started
    PULSES = "pulses"  # 30 seconds on the phone: each one that was started


class Feature(StrEnum):
    """What it was for."""

    CALL = "call"
    RECAP = "recap"
    TRANSLATION = "translation"  # of recaps, for the screens
    VOICE = "voice"  # copying one, and hearing an opening
    ELEPHANT = "elephant"  # telling the elephant what to do, and his answers
    DICTATION = "dictation"  # a reminder or a note that was spoken
    LETTER = "letter"
    QUESTIONS = "questions"  # made from recaps
    MONTH = "month"
    MESSAGES = "messages"
    WEEK_PLAN = "week_plan"
    PHONE_LINE = "phone_line"
    RING_OUT = "ring_out"
    TOGETHER = "together"  # their ordinary phone rings, and the two talk
    FAMILY_CALL = "family_call"
    GUARD = "guard"  # an AI that answers strangers, and trying it
    OTHER = "other"


LATEST_PRICE = "LATEST_TTS_PRICE"  # the name of the setting: rupees for 1,000 characters

_MILLION, _THOUSAND, _MINUTE = Decimal(1_000_000), Decimal(1000), Decimal(60)

# Rupees for one unit. What isn't in here has no price, and the page says so.
_PRICES: dict[tuple[Service, Unit], Decimal] = {
    (Service.LISTENING, Unit.SECONDS): Decimal("0.49") / _MINUTE,
    (Service.DICTATE, Unit.SECONDS): Decimal("0.50") / _MINUTE,
    (Service.SPEECH, Unit.CHARACTERS): Decimal("2.00") / _THOUSAND,
    (Service.OWN_VOICE, Unit.CHARACTERS): Decimal("2.00") / _THOUSAND,
    (Service.TRANSLATION, Unit.CHARACTERS): Decimal("2.00") / _THOUSAND,
    # The prices of the two chat models are introductory ones, "through the end of 2026". Read them
    # again in January 2027.
    (Service.CHAT, Unit.TOKENS_IN): Decimal(10) / _MILLION,
    (Service.CHAT, Unit.TOKENS_CACHED): Decimal("0.25") / _MILLION,
    (Service.CHAT, Unit.TOKENS_OUT): Decimal(25) / _MILLION,
    (Service.OPEN_MODEL, Unit.TOKENS_IN): Decimal(14) / _MILLION,
    (Service.OPEN_MODEL, Unit.TOKENS_CACHED): Decimal("0.25") / _MILLION,
    (Service.OPEN_MODEL, Unit.TOKENS_OUT): Decimal(55) / _MILLION,
    (Service.PRISM, Unit.TOKENS_IN): Decimal(4) / _MILLION,
    (Service.PAGES, Unit.PAGES): Decimal("0.50"),
    (Service.PHONE_AGENT, Unit.MINUTES): Decimal("3.50"),
    (Service.TELEPHONY, Unit.PULSES): Decimal("0.20"),
    (Service.PUT_THROUGH, Unit.PULSES): Decimal("0.35"),  # to an address. To a phone it is 0.40
}


def latest_price() -> Decimal | None:
    """Of Sarvam's latest TTS model, from the server only. A value that is no price counts as none."""
    try:
        price = Decimal(os.environ.get(LATEST_PRICE) or "none")
    except InvalidOperation:
        return None
    return price / _THOUSAND if price.is_finite() and price >= 0 else None


def without_price() -> list[Service]:
    """What isn't in any sum of rupees today. A model that nobody knows has no name to show."""
    priced = {service for service, _ in prices()}
    return [each for each in Service if each not in priced and each is not Service.UNKNOWN]


def prices() -> Mapping[tuple[Service, Unit], Decimal]:
    latest = latest_price()
    if latest is None:
        return _PRICES
    return _PRICES | {(Service.LATEST_SPEECH, Unit.CHARACTERS): latest}
