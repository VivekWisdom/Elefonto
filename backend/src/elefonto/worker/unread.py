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
AT_ONCE = 3  # once it answers again
LOOK_SECONDS = 15  # after the call


@dataclass(eq=False)
class Turn:
    state: State  # where the call was, which decides what else Prism is asked
    said: str
    asked: str
    in_chat: bool = False
    written: bool = False  # the chat may be written down, so they may say no to that
    language: Language | None = None  # if not everyone on the call speaks the same
    who: object = None  # and who said it
    at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tries: int = 0  # by Prism in the background
    looks: int = 0  # by 105B
    found: safety.Found | None = None  # by 105B, or by the words alone
    looking: asyncio.Task | None = None

    @property
    def is_known(self) -> bool:
        """A model has read it for a stop and an emergency, though it wasn't Prism."""
        return self.found is not None and self.found.read

    @property
    def leaves_doubt(self) -> bool:
        return self.found is None or safety.leaves_doubt(self.found, self.said)


def _wait(refused: int) -> float:
    return WAITS[min(refused, len(WAITS)) - 1] * random.uniform(0.8, 1.2)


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
        turn.looks += 1
        found = await safety.without_prism(
            self._sarvam, turn.said, turn.asked, turn.language or self._language, seconds
        )
        words_again = turn.found is not None and not found.read
        if turn in self.turns and not words_again:  # Prism may have been faster
            turn.found = found
            self._looked(turn, found)

    async def _ask_again(self) -> None:
        refused = 1
        while self.turns:
            if refused:
                try:
                    await asyncio.wait_for(self._answers.wait(), _wait(refused))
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
            turn.language or self._language,
            turn.written,
            seconds=ASK_SECONDS,
        )
        if reading.failed:
            return False
        self.turns.remove(turn)
        self._read(turn, reading)
        return True

    async def read_the_rest(self, seconds: float, longest: float) -> None:
        """After the call. Prism gets so many seconds, and longer only while no model at all has read
        some turn, because it may be an emergency. What is still in `turns` then, Prism never read."""
        reading = [
            asyncio.create_task(self._look_again()),
            *([self._asking] if self._asking else []),
        ]
        try:
            await asyncio.wait(reading, timeout=seconds)
            if any(turn.leaves_doubt for turn in self.turns):
                # 105B may answer first, which ends the doubt, or Prism.
                await asyncio.wait(
                    reading, timeout=longest - seconds, return_when=asyncio.FIRST_COMPLETED
                )
        finally:
            for task in reading:
                task.cancel()
            await asyncio.gather(*reading, return_exceptions=True)

    async def _look_again(self) -> None:
        """Until 105B has read what Prism hasn't. Like Prism, it gets one at a time while it refuses."""
        refused = 1
        await asyncio.gather(*(turn.looking for turn in self.turns if turn.looking))
        while unknown := [turn for turn in self.turns if not turn.is_known]:
            if refused:
                await asyncio.sleep(_wait(refused))
            batch = sorted(unknown, key=lambda turn: turn.looks)[: 1 if refused else AT_ONCE]
            await asyncio.gather(*(self._look(turn, LOOK_SECONDS) for turn in batch))
            silent = any(not turn.is_known for turn in batch if turn in self.turns)
            refused = refused + 1 if silent else 0
