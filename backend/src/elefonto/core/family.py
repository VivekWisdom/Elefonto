"""One call for a whole family, each in their own language. No network here.

Up to twelve people come in through one link, which the host sends. An AI hears everyone and says to
each what the others said, as soon as two languages are spoken. People with the same language hear
each other directly.
"""

import hashlib
import hmac
import os
from base64 import urlsafe_b64encode
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from .language import Language

LARGEST = 12  # people in one call
LINK_LASTS = timedelta(days=1)
LINKS_AT_ONCE = 5  # of one host

HOST = "host"  # who the host is in the room. Everyone else gets a name of chance


def is_on() -> bool:
    """The API and the worker each need the switch."""
    return os.environ.get("FAMILY_CALL") == "1"


def needs_ai(languages: Iterable[Language]) -> bool:
    return len(set(languages)) > 1


# --- what proves who someone is. Nothing of this is stored but the keyed hash of a link's code


def _signed(secret: str, *parts: object) -> str:
    text = ":".join(["family", *map(str, parts)])
    made = hmac.new(secret.encode(), text.encode(), hashlib.sha256).digest()
    return urlsafe_b64encode(made).rstrip(b"=").decode()


def code(secret: str, call: UUID, links: int) -> str:
    """What stands behind the `#` of the link. `links` counts the ones this call has had: whenever
    someone is taken out there is a new one."""
    return _signed(secret, "code", call, links)


def code_key(secret: str, code: str) -> str:
    """All that the database gets."""
    return _signed(secret, "key", code)


def host_key(secret: str, call: UUID) -> str:
    return _signed(secret, "host", call)


def is_host(secret: str, call: UUID, key: str) -> bool:
    return hmac.compare_digest(host_key(secret, call).encode(), key.encode())


def seat(secret: str, call: UUID, identity: str) -> str:
    """Lets someone who was in the call come back as the same person."""
    return f"{call}.{identity}.{_signed(secret, 'seat', call, identity)}"


def read_seat(secret: str, given: str) -> tuple[UUID, str] | None:
    """Which call, and who. None if we never gave it out."""
    call, _, rest = given.partition(".")
    try:
        found = UUID(call)
    except ValueError:
        return None
    identity = rest.partition(".")[0]
    same = hmac.compare_digest(seat(secret, found, identity).encode(), given.encode())
    return (found, identity) if same else None


def is_over(created_at: datetime, now: datetime) -> bool:
    return now - created_at >= LINK_LASTS
