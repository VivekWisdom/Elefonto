"""How somebody can be reached: which way is taken, and why another one isn't. No network here."""

from collections.abc import Mapping
from enum import StrEnum


class Way(StrEnum):
    APP = "app"  # both have an account: their phone rings in the app
    WHATSAPP = "whatsapp"  # their WhatsApp rings
    AGENT = "agent"  # their ordinary phone rings through Sarvam's agent, which puts them through
    LINE = "line"  # their ordinary phone rings through our own provider
    LINK = "link"  # nothing rings: the user sends a link


# The best comes first. On WhatsApp and on our own line the AI is ours and stays if nobody joins, and
# WhatsApp costs the least. Sarvam's agent reaches every phone in India.
RINGS = (Way.WHATSAPP, Way.AGENT, Way.LINE)


def choose(why_not: Mapping[Way, str | None]) -> tuple[Way, tuple[Way, ...], str | None]:
    """The way to take, the others that would work too, and the reason if none rings. `why_not` has only
    the ways that this server has for this user, each with None if it works now."""
    good = [way for way in RINGS if way in why_not and why_not[way] is None]
    if good:
        return good[0], tuple(good[1:]), None
    # Of several reasons, the one of the way that reaches most people.
    order = (Way.AGENT, Way.LINE, Way.WHATSAPP)
    reasons = [why_not[way] for way in order if why_not.get(way)]
    return Way.LINK, (), reasons[0] if reasons else None
