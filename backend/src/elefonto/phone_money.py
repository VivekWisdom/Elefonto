"""What a call to a phone costs the user. Every way that rings a phone goes through these four.

Without PHONE_MONEY=1 they do nothing: no plan, no account of it, no limit by money.
"""

from uuid import UUID

from . import store
from .core.rules import Person
from .core.ways import Way


async def why_not(user: store.User, person: Person, way: Way) -> str | None:
    """Before anything rings: "no_minutes", or "too_many_calls" if it looks like misuse. None: go on."""
    return None


async def hold(user: store.User, person: Person, call_id: UUID, way: Way) -> str | None:
    """Sets aside what this call may cost at most, right before it rings. A reason if that isn't there."""
    return None


async def release(call_id: UUID) -> None:
    """Nothing rang, or nobody picked up: all of it is free again. Never raises."""


async def settle(call_id: UUID, *, agent_seconds: float = 0, talk_seconds: float = 0) -> None:
    """The call is over: only what it took is used up, however often this is told. Never raises.
    `agent_seconds`: with the AI on the line. `talk_seconds`: the two alone."""
