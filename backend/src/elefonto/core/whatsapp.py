"""Ringing somebody on WhatsApp: they have to allow it there first. No network here.

Meta's own limits, read in search results on 30 December 2026: we may ask once in 24 hours and twice in
seven days. We keep to them ourselves, so that nobody is asked more often because a page was pressed
again. Whoever says no isn't asked again: only they can allow it later, in WhatsApp.
"""

import hashlib
import hmac
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .language import Language


class State(StrEnum):
    NOT_ASKED = "not_asked"
    ASKED = "asked"
    ALLOWED = "allowed"
    REFUSED = "refused"
    OVER = "over"  # they had allowed it, for a time that has passed


class NoWhatsApp(StrEnum):
    ASKED_LATELY = "asked_lately"
    REFUSED = "refused"
    NOT_ALLOWED = "not_allowed"  # not yet, or not any more


ONCE_IN = timedelta(hours=24)
TWICE_IN = timedelta(days=7)
# How long a yes lasts if Meta doesn't say. Its "for a time" was seven days when we read it.
LASTS = timedelta(days=7)


@dataclass(frozen=True)
class Permission:
    state: State
    asked_at: datetime
    asked_before_at: datetime | None = None
    until: datetime | None = None  # None: for ever

    def now(self, now: datetime) -> State:
        ended = self.state is State.ALLOWED and self.until is not None and self.until <= now
        return State.OVER if ended else self.state

    @property
    def asks(self) -> list[datetime]:
        return [at for at in (self.asked_at, self.asked_before_at) if at]


def why_not_ring(mine: Permission | None, now: datetime) -> NoWhatsApp | None:
    state = mine.now(now) if mine else State.NOT_ASKED
    if state is State.REFUSED:
        return NoWhatsApp.REFUSED
    return None if state is State.ALLOWED else NoWhatsApp.NOT_ALLOWED


def why_not_ask(of_number: Iterable[Permission], now: datetime) -> NoWhatsApp | None:
    """`of_number`: what every space here has for this number. Meta sees only one sender, ours, so its
    limits and their no count for all of them together."""
    of_number = list(of_number)
    if any(one.state is State.REFUSED for one in of_number):
        return NoWhatsApp.REFUSED
    asks = [at for one in of_number for at in one.asks]
    lately = [at for at in asks if now - at < TWICE_IN]
    if len(lately) >= 2 or any(now - at < ONCE_IN for at in asks):
        return NoWhatsApp.ASKED_LATELY
    return None


def key_of(their_id: str, secret: str) -> str:
    """WhatsApp's IDs of messages and calls have the number of the person inside them. So they are kept
    like numbers: as a keyed hash."""
    return hmac.new(secret.encode(), f"whatsapp:{their_id}".encode(), hashlib.sha256).hexdigest()


# As Meta writes them. Odia wasn't on its list when we read it, so there the message is in English.
_LANGUAGES = {language: str(language) for language in Language if language != "od"}
OTHERWISE = str(Language.ENGLISH)


def template_language(language: Language) -> str:
    return _LANGUAGES.get(language, OTHERWISE)
