"""The fixed lines of the commonest calls, spoken before anyone needs them.

A new visitor's names are made up and always the same, so most first calls need the same lines. On a
host the disk starts empty each time, so the first calls after that would all wait for them.
"""

import asyncio
import logging
import os
from collections.abc import Callable, Iterator

import httpx
from sarvamai.core.api_error import ApiError

from .. import usage
from ..core import lines, mammi
from ..core.language import MADE_UP_NAMES, Language
from ..core.prices import Feature
from ..sarvam import voice

logger = logging.getLogger("elefonto.warm")

# The others are spoken on their first call and then kept too. All eleven cost five times as much,
# after every start of the machine.
LANGUAGES = (Language.HINDI, Language.ENGLISH)
PAUSE = 1  # seconds after each line, so that a call never finds Sarvam's limit used up
WHILE_BUSY = 5  # seconds until we look again whether a call is still on
AFTER_TROUBLE = 30
GIVES_UP_AFTER = 3  # failures. Calls then make their lines themselves

_running: set[asyncio.Task[None]] = set()


def commonest() -> Iterator[tuple[str, Language]]:
    """A visitor's first call to the practice person, who has sample chats, in the usual style."""
    for language in LANGUAGES:
        user, person = MADE_UP_NAMES[language]
        yield lines.opening(user, person, language), language
        for text in lines.companion_lines(user, language, returning=True).values():
            yield text, language


def with_mammi() -> Iterator[tuple[str, Language]]:
    """What the AI says to the made-up Mammi: she has told it nothing before."""
    for language in LANGUAGES:
        user, _ = MADE_UP_NAMES[language]
        for text in lines.companion_lines(user, language, returning=False).values():
            yield text, language


def wanted() -> Iterator[tuple[str, Language, str | None]]:
    """Each with who says it: nobody given is the AI."""
    yield from ((text, language, None) for text, language in commonest())
    if mammi.is_on():
        yield from ((text, language, None) for text, language in with_mammi())
        for language in LANGUAGES:
            for text in mammi.every_line(language):
                yield text, language, voice.MAMMI_VOICE[language]


async def warm_up(on_a_call: Callable[[], bool]) -> None:
    """One line at a time, and none while there is a call. The cost belongs to nobody."""
    meter = usage.begin(Feature.CALL)
    try:
        await _speak_all(on_a_call)
    finally:
        await usage.save(meter)


async def _speak_all(on_a_call: Callable[[], bool]) -> None:
    sarvam = voice.client()
    failures = made = 0
    for text, language, speaker in wanted():
        while failures < GIVES_UP_AFTER:
            while on_a_call():
                await asyncio.sleep(WHILE_BUSY)
            try:
                clip = await voice.companion_clip(sarvam, text, language, speaker=speaker)
            except (ApiError, httpx.HTTPError, OSError, LookupError, ValueError) as error:
                failures += 1
                logger.warning("a line isn't ready yet (%s)", type(error).__name__)
                await asyncio.sleep(AFTER_TROUBLE)
                continue
            if clip.new:
                made += 1
                await asyncio.sleep(PAUSE)
            break
    logger.info("lines made before any call: %d", made)


def start(on_a_call: Callable[[], bool]) -> None:
    """In the background. Whatever goes wrong here, calls work without it."""
    if not os.environ.get("SARVAM_API_KEY"):
        return
    task = asyncio.create_task(warm_up(on_a_call))
    _running.add(task)
    task.add_done_callback(_running.discard)
