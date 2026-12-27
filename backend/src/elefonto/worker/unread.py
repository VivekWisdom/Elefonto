"""What they said while Prism didn't answer. None of it may be forgotten.

Sarvam 105B or the word lists look at each turn at once (`sarvam/safety.py`), and Prism is asked again
in the background until it answers. Whatever turns up goes to the call (`Call.read_late`). With Prism
well, nothing here runs and nothing more is asked.
"""

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from ..core import last_net
from ..core.flow import State
from ..core.language import Language
from ..sarvam import prism, safety

ASK_SECONDS = 6  # nobody waits for the answer, so Prism may be slow
WAITS = (1, 2, 4, 8)  # seconds between tries: asking faster would keep a refusal going
AT_ONCE = 3  # once Prism answers again
LOOKS_AT_ONCE = 3  # after the call
LOOK_SECONDS = 15  # after the call


@dataclass(eq=False)
class Turn:
    state: State  # where the call was, which decides what else Prism is asked
    said: str
    asked: str
    in_chat: bool = False
    written: bool = False  # the chat may be written down, so they may say no to that
    at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tries: int = 0
    found: safety.Found | None = None  # by 105B, or by the words alone
    looking: asyncio.Task | None = None

    @property
    def is_known(self) -> bool:
        """A model has read it for a stop and an emergency, though it wasn't Prism."""
        return self.found is not None and self.found.read

    @property
    def leaves_doubt(self) -> bool:
        return self.found is None or safety.leaves_doubt(self.found, self.said)


class Unread:
    def __init__(
        self,
        sarvam,
        language: Language,
        looked: Callable[[Turn, safety.Found], None],
        read: Callable[[Turn, prism.Reading], None],
    ) -> None:
        self._sarvam, self._language = sarvam, language
        self._looked, self._read = looked, read
        self.turns: list[Turn] = []  # Prism hasn't read these
        self._asking: asyncio.Task | None = None
        self._answers = asyncio.Event()  # Prism has just answered something else

    def add(self, turn: Turn) -> Turn:
        self.turns.append(turn)
        turn.looking = asyncio.create_task(self._look(turn, safety.SECONDS))
        if self._asking is None or self._asking.done():
            self._answers.clear()
            self._asking = asyncio.create_task(self._ask_again())
        return turn

    async def look_first(self, turn: Turn) -> None:
        """If its words are alarming, the chat waits for a second reader instead of going on."""
        if last_net.may_be_a_stop(turn.said) or last_net.may_be_an_emergency(turn.said):
            await asyncio.wait({turn.looking})

    def prism_answers(self) -> None:
        self._answers.set()

    async def _look(self, turn: Turn, seconds: float) -> None:
        found = await safety.without_prism(
            self._sarvam, turn.said, turn.asked, self._language, seconds
        )
        words_again = turn.found is not None and not found.read
        if turn in self.turns and not words_again:  # Prism may have been faster
            turn.found = found
            self._looked(turn, found)

    async def _ask_again(self) -> None:
        refused = 1
        while self.turns:
            if refused:
                wait = WAITS[min(refused, len(WAITS)) - 1] * random.uniform(0.8, 1.2)
                try:
                    await asyncio.wait_for(self._answers.wait(), wait)
                except TimeoutError:
                    pass
                self._answers.clear()
            # One is enough to see if Prism is back. One that it never reads must not hold up others.
            batch = sorted(self.turns, key=lambda turn: turn.tries)[: 1 if refused else AT_ONCE]
            answered = await asyncio.gather(*map(self._ask, batch))
            refused = 0 if all(answered) else refused + 1

    async def _ask(self, turn: Turn) -> bool:
        turn.tries += 1
        reading = await prism.understand(
            self._sarvam,
            turn.state,
            turn.said,
            turn.asked,
            self._language,
            turn.written,
            seconds=ASK_SECONDS,
        )
        if reading.failed:
            return False
        self.turns.remove(turn)
        self._read(turn, reading)
        return True

    async def read_the_rest(self, seconds: float) -> None:
        """After the call. What is still in `turns` then, Prism never read."""
        gate = asyncio.Semaphore(LOOKS_AT_ONCE)

        async def look_until_read(turn: Turn) -> None:
            await asyncio.wait({turn.looking})
            for wait in WAITS:
                if turn.is_known or turn not in self.turns:
                    return
                await asyncio.sleep(wait)
                async with gate:
                    await self._look(turn, LOOK_SECONDS)

        looks = [asyncio.create_task(look_until_read(turn)) for turn in self.turns]
        waiting = {*looks, *([self._asking] if self._asking else [])}
        if waiting:
            _, late = await asyncio.wait(waiting, timeout=seconds)
            for task in late:
                task.cancel()
            await asyncio.gather(*late, return_exceptions=True)
