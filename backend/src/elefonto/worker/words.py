"""Writing a chat down, seen from the call. `Call.words` is None unless the user keeps the words of
chats and this one may be written down: then the AI says so, and listens for a no."""

import asyncio
import logging

from sarvamai import AsyncSarvamAI

from .. import store
from ..core.flow import Event
from ..core.kept_words import Chat, Private
from ..core.recap import Kind
from ..core.rules import Person
from ..sarvam import prism
from ..sarvam import words as lines_of
from ..sarvam.recap import Talk
from ..store import StoreError
from ..stores import words as saved

logger = logging.getLogger("elefonto.words")

SECONDS = 60  # LiveKit gives everything after a call five minutes, and the recap needs most of it
SAVE_TRIES = 3


async def for_call(call: store.Call, person: Person, memories: list) -> "Words | None":
    """`person` is who is on the line. Trouble here means that nothing is written down."""
    try:
        if await saved.may_write(call, person) is None:
            return None
    except StoreError as error:
        logger.warning("nothing is written down (%s)", error)
        return None
    avoid = tuple(memory.text for memory in memories if memory.kind == Kind.AVOID)
    return Words(call, avoid, no_mood=person.mood_refused_at is not None)


class Words:
    def __init__(self, call: store.Call, avoid: tuple[str, ...], *, no_mood: bool) -> None:
        self.call = call
        self.avoid = avoid  # from earlier calls
        self.no_mood = no_mood
        self.refused = False
        self.never = False  # a stop or an emergency was heard, whatever the call ends with

    def heard(self, reading: prism.Reading) -> bool:
        """True the first time they say that nothing may be written down."""
        self.no_mood = self.no_mood or reading.refuses_mood
        self.never |= reading.stops or reading.event in (Event.STOP, Event.EMERGENCY)
        first = reading.no_words and not self.refused
        self.refused |= reading.no_words
        return first

    async def keep(self, sarvam: AsyncSarvamAI, talk: Talk, private: Private) -> None:
        """Never raises: the recap comes first. What is logged is only the kind of trouble."""
        if self.refused or self.never:
            return
        try:
            async with asyncio.timeout(SECONDS):
                await self._keep(sarvam, talk, private)
        except lines_of.Refused:
            self.refused = True
            await self._try(lambda: saved.refuse(self.call.person.id))
        except Exception as error:  # noqa: BLE001  its text could repeat what was said
            logger.warning("nothing was written down (%s)", type(error).__name__)
            await self.forget()  # it may have got there although the answer didn't

    async def _keep(self, sarvam: AsyncSarvamAI, talk: Talk, private: Private) -> None:
        private = Private(
            private.everything, private.asked, private.subjects, private.avoid + self.avoid
        )
        lines = await lines_of.may_write_down(sarvam, talk, private, no_mood=self.no_mood)
        if lines:
            await saved.save(self.call, Chat(talk.language, lines))

    async def forget(self) -> None:
        await self._try(lambda: saved.forget_call(self.call.id))

    async def _try(self, write) -> None:
        for attempt in range(SAVE_TRIES):
            try:
                await write()
                return
            except StoreError as error:
                logger.warning("attempt %d hit the database (%s)", attempt + 1, error)
                await asyncio.sleep(2**attempt / 2)
