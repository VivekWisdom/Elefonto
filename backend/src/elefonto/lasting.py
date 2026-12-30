"""What the AI gets of earlier calls, and what of a new recap it goes on remembering.

The second runs after everything else of a call: the recap is saved and the user has been told. Nothing
here can delay or harm either. What couldn't be looked at waits for the next call."""

import asyncio
import logging
from datetime import UTC, datetime

from sarvamai import AsyncSarvamAI

from . import store, switches
from .core import lasting
from .core.companion import Memory
from .core.kept_words import Unreadable
from .core.rules import Person
from .sarvam import lasting as models
from .stores import lasting as kept
from .switches import Feature

logger = logging.getLogger("elefonto.lasting")

SECONDS = 40


def may_use(user: store.User) -> bool:
    """Only for accounts: a visitor's space is gone after some days."""
    return (
        lasting.is_on()
        and user.auth_user_id is not None
        and switches.allows(Feature.LASTING_MEMORY)
    )


async def remembered(user: store.User, person: Person) -> list[Memory]:
    """For a call by the AI. Without this feature it is as it always was."""
    if not lasting.is_on() or not user.auth_user_id or not lasting.may_have(person):
        return await store.remembered(person.id)
    try:
        await switches.fresh()
        return await _remembered(user, person)
    except store.Missing:  # before the migration
        return await store.remembered(person.id)


async def _remembered(user: store.User, person: Person) -> list[Memory]:
    said, avoid = await asyncio.gather(kept.said_by(person.id), kept.avoided(person.id))
    if said is None or said.refused_at:
        # They had it forgotten. Then every chat begins anew, whatever is switched here.
        return avoid
    if not may_use(user) or not lasting.knows_of(person, said):
        most = store.MEMORIES_KEPT_IN_MIND  # as ever, but without what was deleted or put right
        told = await kept.told(person.id, int(most))
        return sorted(told + avoid, key=lambda one: one.created_at)
    told, lines = await asyncio.gather(
        kept.told(person.id, lasting.RECENT), kept.of(user.id, person.id)
    )
    return lasting.for_call(told, lines, avoid, datetime.now(UTC))


async def learn(sarvam: AsyncSarvamAI, user: store.User, person: Person) -> None:
    """Never raises. What is logged is only the kind of trouble."""
    if not lasting.is_on() or not lasting.may_have(person):
        return
    try:
        async with asyncio.timeout(SECONDS):
            if await switches.surely_allows(Feature.LASTING_MEMORY) and may_use(user):
                await _learn(sarvam, user, person)
    except (store.StoreError, Unreadable, TimeoutError) as error:
        logger.warning("nothing lasts of a call (%s)", type(error).__name__)
    except Exception as error:  # noqa: BLE001  its text could repeat a note
        logger.error("nothing lasts of a call (%s)", type(error).__name__)


async def _may_go_on(user: store.User, person: Person) -> datetime | None:
    """Since when notes may last. None: they don't know of it, had it forgotten, or are under 18."""
    now_there = await store.find_person(user.id, person.id)
    said = await kept.said_by(person.id)
    if now_there is None or now_there.stopped_at or now_there.stop_heard_at:
        return None
    if not said or not said.is_adult or said.refused_at or not lasting.knows_of(now_there, said):
        return None
    return said.told_at


async def _learn(sarvam: AsyncSarvamAI, user: store.User, person: Person) -> None:
    since = await _may_go_on(user, person)
    if since is None:
        return
    notes = await kept.new_notes(person.id, since)
    if not notes:
        return
    lines, avoid = await asyncio.gather(kept.of(user.id, person.id), store.unwanted(person.id))
    change = await models.learn(sarvam, notes, lines, avoid, datetime.now(UTC))
    if change is None or await _may_go_on(user, person) is None:
        return
    await kept.save(user.id, person.id, notes, lines, change)
    if await _may_go_on(user, person) is None:  # they decided otherwise in that very moment
        await kept.forget_all(person.id)
