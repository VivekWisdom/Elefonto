"""How somebody can be reached: which way is taken, and why another one isn't. No network here."""

from enum import StrEnum


class Way(StrEnum):
    APP = "app"  # both have an account: their phone rings in the app
    WHATSAPP = "whatsapp"  # their WhatsApp rings
    AGENT = "agent"  # their ordinary phone rings through Sarvam's agent, which puts them through
    LINE = "line"  # their ordinary phone rings through our own provider
    LINK = "link"  # nothing rings: the user sends a link
