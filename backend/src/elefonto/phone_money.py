"""What a call to a phone costs the user. Every way that rings a phone goes through these four.

Without PHONE_MONEY=1 they do nothing: no plan, no account of it, no limit by money.

`why_not` and `hold` raise `store.StoreError` when the database doesn't answer, also before its
migration: then nothing rings (the API answers 503), because a call must never be free by mistake.
`release` and `settle` never raise, so nothing here can hold up a stop, an emergency or the end of a
call. What a call took is added up in the database (`stores/phone_money.py`), once, however often and in
whatever order it is told.
"""

import contextlib
import logging
from uuid import UUID

from . import faults, phones, store
from .core import phone_money as rules
from .core.phone_money import No
from .core.rules import Person
from .core.ways import Way
from .stores import phone_money as kept

logger = logging.getLogger("elefonto.phone_money")


def _counts(way: Way) -> bool:
    return phones.costs_money() and way in rules.COSTS_MINUTES


async def why_not(user: store.User, person: Person, way: Way) -> str | None:
    """Before anything rings: "no_minutes", or "too_many_calls" if it looks like misuse. None: go on."""
    if not _counts(way) or user.is_owner:
        return None
    return await _judged(user, person)


async def _judged(user: store.User, person: Person, call_id: UUID | None = None) -> No | None:
    facts = await kept.facts(user.id, person.id, call_id)
    if rules.is_full(facts):
        await _tell_owner()
    return rules.why_not(facts)


async def _tell_owner() -> None:
    try:
        first = await kept.is_first_today()
    except store.StoreError:
        return  # the next call that is refused tells it
    if first:
        await faults.note(faults.Fault.PHONE_DAY_FULL)


async def hold(user: store.User, person: Person, call_id: UUID, way: Way) -> str | None:
    """Sets aside what this call may cost at most, right before it rings. A reason if that isn't there.

    The rules are asked once more: some time may lie between `why_not` and this."""
    if not _counts(way):
        return None
    if not user.is_owner and await _judged(user, person, call_id) is No.TOO_MANY:
        return No.TOO_MANY
    try:
        answer = await kept.hold(user.id, person.id, call_id, way)
    except store.StoreError:
        # It may have been done, and only the answer was lost. Nothing rings, so it is given back.
        await release(call_id)
        raise
    if answer == "held":
        return None
    return No.NO_MINUTES if answer == "no_minutes" else No.TOO_MANY


async def release(call_id: UUID) -> None:
    """Nothing rang, or nobody picked up: all of it is free again. Never raises."""
    if not phones.costs_money():
        return
    try:
        await store.twice(lambda: kept.release(call_id))
    except Exception as error:  # noqa: BLE001
        # It frees itself after a while, so there is nothing to count.
        logger.warning("minutes weren't given back (%s)", type(error).__name__)


async def settle(call_id: UUID, *, agent_seconds: float = 0, talk_seconds: float = 0) -> bool:
    """The call is over: only what it took is used up, however often this is told. Never raises.
    `agent_seconds`: with the AI on the line. `talk_seconds`: the two alone.

    Of each part the longest report counts. So the two can be told apart from each other, late or twice.
    False: it couldn't be saved. A route that was told of it then answers with an error, once all else is
    done, so that the news comes again."""
    if not phones.costs_money():
        return True
    agent, talk = rules.whole_seconds(agent_seconds), rules.whole_seconds(talk_seconds)
    try:
        if agent is None or talk is None:
            logger.error("a call had a length that is none")
            await faults.note(faults.Fault.COSTS)
        parts = rules.with_agent(agent or 0), rules.the_two(talk or 0)
        if await store.twice(lambda: kept.settle(call_id, *parts)) == "unknown":
            # Switched on while it went on, or whoever rang forgot `hold`.
            logger.warning("a call ended that nothing was set aside for")
    except Exception as error:  # noqa: BLE001
        logger.error("what a call took wasn't saved (%s)", type(error).__name__)
        with contextlib.suppress(Exception):
            await faults.note(faults.Fault.COSTS)
        return False
    return True


# --- for whoever connects the two, and for the screens


async def may_talk(user: store.User, call_id: UUID, *, agent_seconds: float = 0) -> int | None:
    """Seconds that the two may talk with what was set aside, after so long with the AI. Whoever
    connected them ends the call then: what goes on longer costs us, not the user. None: no limit."""
    if not phones.costs_money() or user.is_owner:
        return None
    if (held := await kept.held(call_id)) is None:
        return None
    return rules.may_talk(held, rules.whole_seconds(agent_seconds) or 0)


async def minutes_left(user: store.User) -> int | None:
    """Whole ones. None: calls to phones cost this user none."""
    if not phones.costs_money():
        return None
    try:
        return (await kept.read(user.id))["left"] // 60
    except store.Missing:
        return None
