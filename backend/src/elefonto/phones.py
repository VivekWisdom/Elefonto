"""Which ways to ordinary phones this server has, from its settings alone. Every one is off by default.

`api/phones.py` says which of them this user has for this person."""

import os

from . import phone_line
from .core import kept_words
from .sarvam import ring_out

SHORTEST = 24  # characters of a secret that stands in an address


def _all_set(*names: str) -> bool:
    return all((os.environ.get(name) or "").strip() for name in names)


def puts_through() -> bool:
    """Sarvam's agent rings them and puts them through to the user."""
    version = os.environ.get("TOGETHER_AGENT_VERSION") or ""
    return (
        os.environ.get("TOGETHER") == "1"
        and version.isdecimal()
        and _all_set("TOGETHER_SIP")
        and ring_out.settings() is not None
        and phone_line.settings() is not None
        and kept_words.has_key()  # their number is kept locked with it
    )


def whatsapp() -> bool:
    wanted = ("NUMBER_ID", "TOKEN", "APP_SECRET", "VERIFY", "TEMPLATE")
    return (
        os.environ.get("WHATSAPP") == "1"
        and _all_set(*(f"WHATSAPP_{name}" for name in wanted))
        and phone_line.settings() is not None
        and kept_words.has_key()
    )


def takes_missed_calls() -> bool:
    return (
        os.environ.get("MISSED_CALLS") == "1"
        and _all_set("MISSED_NUMBER")
        and len((os.environ.get("MISSED_SECRET") or "").strip()) >= SHORTEST
        and phone_line.settings() is not None
    )


def costs_money() -> bool:
    return os.environ.get("PHONE_MONEY") == "1"


def can_be_paid() -> bool:
    names = ("KEY_ID", "KEY_SECRET", "WEBHOOK_SECRET")
    return costs_money() and _all_set(*(f"RAZORPAY_{name}" for name in names))
