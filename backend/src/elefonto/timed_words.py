"""After a call at a set time: what was said is kept, without what they asked to keep private, and the AI
looks at the last few for what stands out. The recap is saved by then, and nothing here can harm it.

They were told all of this in the message that asked for their yes, and the call says that it writes."""

import asyncio
import logging
from uuid import UUID

from . import store, usage
from .core import noticed
from .core.kept_words import Chat, Private
from .core.language import Language
from .core.prices import Feature as For
from .core.recap import Kind
from .core.rules import Person
from .sarvam import noticed as noticing
from .sarvam import voice
from .sarvam import words as lines_of
from .sarvam.recap import Talk
from .stores import timed_words as kept
from .stores import words as choices

logger = logging.getLogger("elefonto.timed_words")

SECONDS = 60  # of the 120 that one request has. The recap took its part


async def keep(call_id: UUID, talk: Talk, private: Private, user: store.User, at, person: Person):
    """Never raises. What is logged is only the kind of trouble."""
    usage.count_for(user)
    usage.doing(For.RING_OUT)
    try:
        async with asyncio.timeout(SECONDS):
            await _keep(store.Call(call_id, at, person, user), talk, private)
    except lines_of.Refused:
        # For later calls too, as when they say it on any other call.
        try:
            await choices.refuse(person.id)
        except store.StoreError:
            logger.error("a no to writing couldn't be saved")
    except Exception as error:  # noqa: BLE001  its text could repeat what was said
        logger.warning("nothing was kept of a call (%s)", type(error).__name__)


async def _keep(call: store.Call, talk: Talk, private: Private) -> None:
    person, user = call.person, call.user
    no_mood = person.mood_refused_at is not None or not talk.mood
    known = await store.remembered(person.id)
    avoid = tuple(memory.text for memory in known if memory.kind == Kind.AVOID)
    private = Private(private.everything, private.asked, private.subjects, private.avoid + avoid)
    sarvam = voice.client()
    lines = await lines_of.may_write_down(sarvam, talk, private, no_mood=no_mood)
    if not lines or not await kept.save(call, Chat(talk.language, lines)):
        return
    calls = await kept.last_of(user.id, person.id)
    if len(calls) < noticed.FEWEST:
        return
    found = await noticing.notice(sarvam, user.name, person.name, calls, no_mood=no_mood)
    shown = await noticing.in_their_language(sarvam, found, Language(user.language))
    # Somebody may have deleted the words meanwhile.
    if await kept.may_keep(user.id, person.id, call.created_at):
        await kept.save_noticed(user.id, person.id, shown)
        if not await kept.are_there(user.id, person.id, calls):  # one was deleted, with its recap
            await kept.forget_noticed(person.id)
