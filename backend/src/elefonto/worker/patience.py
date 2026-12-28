"""Stands between Saaras and LiveKit, and decides when someone's turn is over.

Saaras hands over the words after a short silence. LiveKit gets them at once to prepare a reply, but
not as a finished turn: that follows after as much silence as `core/patience.py` wants for these
words. If they go on before, the prepared reply is thrown away and the turn goes on.
"""

import asyncio
import time
from collections.abc import AsyncIterable, AsyncIterator, Awaitable, Callable
from dataclasses import replace

from livekit.agents import stt

from ..core import patience

SHORT = patience.SHORT_MS / 1000

_START, _END = stt.SpeechEventType.START_OF_SPEECH, stt.SpeechEventType.END_OF_SPEECH
_INTERIM, _FINAL = stt.SpeechEventType.INTERIM_TRANSCRIPT, stt.SpeechEventType.FINAL_TRANSCRIPT
_PREPARE = stt.SpeechEventType.PREFLIGHT_TRANSCRIPT


def _text(events: list[stt.SpeechEvent]) -> str:
    return " ".join(event.alternatives[0].text.strip() for event in events)


class Patience:
    def __init__(
        self,
        quiet_for: Callable[[str, str | None], Awaitable[float]],
        may_prepare: Callable[[], bool],
    ) -> None:
        """`quiet_for` gets all they have said in this turn. If they went on after a silence that
        used to end a turn, it also gets what they have said since then, on its own."""
        self._quiet_for, self._may_prepare = quiet_for, may_prepare
        self._misjudged = 0.0  # how often they went on after we thought that they had finished
        self._let_go = asyncio.Event()
        self._quick_until = 0.0

    @property
    def hurried(self) -> bool:
        return self._misjudged < patience.MISJUDGED

    def let_go(self) -> None:
        """The call moves on, so what is held back can't wait."""
        self._let_go.set()

    async def hold(self, events: AsyncIterable[stt.SpeechEvent]) -> AsyncIterator[stt.SpeechEvent]:
        coming: asyncio.Queue[stt.SpeechEvent | None] = asyncio.Queue()

        async def pump() -> None:
            try:
                async for event in events:
                    coming.put_nowait(event)
            finally:
                coming.put_nowait(None)

        end: stt.SpeechEvent | None = None  # held back, with the words that came after it
        words: list[stt.SpeechEvent] = []
        earlier: list[str] = []  # of this turn, and already with LiveKit
        since_a_pause: list[str] = []  # the last of them
        quiet_since = until = 0.0
        quick = False
        reading: asyncio.Task[float] | None = None
        pumping = asyncio.create_task(pump())
        getting = asyncio.create_task(coming.get())
        letting_go = asyncio.create_task(self._let_go.wait())
        try:
            while True:
                waiting: set[asyncio.Task] = {getting}
                if end:
                    waiting |= {letting_go, reading} if reading else {letting_go}
                left = max(until - time.monotonic(), 0) if end else None
                await asyncio.wait(waiting, timeout=left, return_when=asyncio.FIRST_COMPLETED)
                if reading and reading.done():
                    needs, reading = reading.result(), None
                    until, quick = quiet_since + needs, needs == patience.CLEAR

                if getting.done():
                    event = getting.result()
                    if event is None:
                        for held in (*words, *([end] if end else [])):
                            yield held
                        await pumping  # raises what went wrong there
                        return
                    getting = asyncio.create_task(coming.get())
                    paused = time.monotonic() - quiet_since
                    if event.type is _START and reading and paused >= patience.SAFETY:
                        # Prism hasn't read what may be a stop. So it stays a turn of its own, as it
                        # was with the old waits.
                        reading.cancel()
                        done, last, reading = words, end, None
                        end, words, earlier, since_a_pause = None, [], [], []
                        for held in (*done, last, event):
                            yield held
                    elif event.type is _START and end:  # they go on
                        self._misjudged += quick
                        for held in words:
                            earlier.append(_text([held]))
                            since_a_pause.append(_text([held]))
                            yield held
                        if paused >= patience.SAFETY:
                            since_a_pause = []
                        end, words, quick = None, [], False
                        if reading:
                            reading.cancel()
                            reading = None
                    elif event.type is _END:
                        self._let_go.clear()
                        if letting_go.done():
                            letting_go = asyncio.create_task(self._let_go.wait())
                        quiet_since = time.monotonic() - SHORT
                        # When their voice stopped, so that the log tells the true delay.
                        end = replace(event, speech_end_time=time.time() - SHORT)
                        until, quick = quiet_since + patience.BEFORE_A_LINE, False
                    elif event.type is _FINAL and end:
                        words.append(event)
                        if self._may_prepare():
                            said = replace(event.alternatives[0], text=_text(words))
                            yield replace(event, type=_PREPARE, alternatives=[said])
                        whole = " ".join((*earlier, _text(words)))
                        alone = " ".join((*since_a_pause, _text(words)))
                        if reading:
                            reading.cancel()
                        reading = asyncio.ensure_future(
                            self._quiet_for(whole, None if alone == whole else alone)
                        )
                        until, quick = quiet_since + patience.UNSURE, False
                    elif not (event.type is _INTERIM and end):  # a late one says nothing new
                        if event.type is _START and time.monotonic() < self._quick_until:
                            self._misjudged += 1 + patience.FORGIVEN
                            self._quick_until = 0.0
                        yield event
                    continue

                if end and (letting_go.done() or time.monotonic() >= until):
                    if quick:
                        self._misjudged = max(self._misjudged - patience.FORGIVEN, 0)
                        self._quick_until = time.monotonic() + patience.WENT_ON_WITHIN
                    # The words first: the end makes LiveKit answer what it has by then.
                    done, last = words, end
                    end, words, earlier, since_a_pause = None, [], [], []
                    if reading:
                        reading.cancel()
                        reading = None
                    for held in done:
                        yield held
                    yield last
        finally:
            for task in (pumping, getting, letting_go, reading):
                if task:
                    task.cancel()
