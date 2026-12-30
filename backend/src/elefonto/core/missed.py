"""One missed call to our own number: what its provider sends us and gets back, and how often we look
someone up. No network here.

What depends on the provider (Vobiz, whose requests look like Plivo's) is only in the first part. What
its pages say, and what nobody has confirmed yet, is in docs/missed-calls.md.
"""

import json
import re
from collections import deque
from datetime import timedelta
from urllib.parse import parse_qsl

from .incoming import clean_phone

# --- the provider

# Before the call is answered, because it comes first and there is nothing beside it. So nobody picks up,
# and the caller hears a busy line.
REFUSED = '<?xml version="1.0" encoding="UTF-8"?>\n<Response><Hangup reason="busy"/></Response>'
MEDIA = "application/xml"
CALLER = "From"
LARGEST = 10_000  # bytes. What it sends is a few hundred


def phone_in(body: bytes) -> str:
    """Who rings, from a form or from JSON. ValueError: nobody we could know, such as a hidden number."""
    text = body.decode()
    sent = json.loads(text) if text.lstrip().startswith("{") else dict(parse_qsl(text))
    phone = str(sent.get(CALLER) or "").strip()
    # Its examples show numbers with a country both with the plus and without.
    if re.fullmatch(r"[1-9]\d{10,14}", phone):
        phone = f"+{phone}"
    return clean_phone(phone)


# --- how it is kept, and how often anyone is told

KEPT = timedelta(days=2)  # like a call that the AI answered, on Today
TOLD_AGAIN_AFTER = timedelta(minutes=10)

AGAIN_AFTER = 10  # seconds, for one number
A_MINUTE = 60  # different calls that one server looks up


class Gate:
    """So that a flood costs next to nothing: whoever is stopped here never reaches the database. It is
    only in the memory of one server, holds scrambled numbers, and each for a minute at most."""

    def __init__(self) -> None:
        self._lately: deque[tuple[float, str]] = deque()

    def lets_in(self, key: str, now: float) -> bool:
        """`now` in seconds, by a clock that only goes on."""
        while self._lately and now - self._lately[0][0] >= 60:
            self._lately.popleft()
        if len(self._lately) >= A_MINUTE:
            return False
        if any(key == other and now - at < AGAIN_AFTER for at, other in self._lately):
            return False
        self._lately.append((now, key))
        return True
