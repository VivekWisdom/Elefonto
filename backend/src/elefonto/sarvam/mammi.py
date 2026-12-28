"""What the made-up Mammi hears and says when a visitor talks with her. Nothing here is kept."""

import asyncio
import logging
from collections.abc import Sequence

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from ..core import mammi
from ..core.language import Language
from ..core.mammi import Heard
from . import prism, safety
from .recap import MODEL

logger = logging.getLogger("elefonto.mammi")

WRITE_SECONDS = 5  # the visitor is waiting for her to answer
CHECK_SECONDS = 2


async def understand(sarvam: AsyncSarvamAI, said: str, asked: str, language: Language) -> Heard:
    questions = mammi.questions(language)
    state = prism.turn(said, language, asked)
    found, danger = await safety.with_second_look(
        prism.ask_safely(CHECK_SECONDS, sarvam, questions, state),
        lambda one: one is None or mammi.understood(one, language, said) is Heard.EMERGENCY,
        sarvam,
        said,
        asked,
        language,
        CHECK_SECONDS,
    )
    if danger:
        return Heard.EMERGENCY
    heard = mammi.understood(found, language, said)
    if found is None:  # Prism's silence is never a no
        unsure = await safety.without_prism(sarvam, said, asked, language, CHECK_SECONDS)
        if unsure.emergency:
            return Heard.EMERGENCY
        if unsure.stop and heard is Heard.NOT_CHECKED:
            return Heard.GOODBYE
    return heard


async def write(
    sarvam: AsyncSarvamAI, language: Language, talk: Sequence[tuple[bool, str]]
) -> str | None:
    """Her next words, or None."""
    try:
        response = await asyncio.wait_for(
            sarvam.chat.completions(
                model=MODEL,
                reasoning_effort=None,
                temperature=0.7,
                max_tokens=150,
                messages=mammi.messages(language, talk),
            ),
            WRITE_SECONDS,
        )
        written = response.choices[0].message.content or ""
    except (ApiError, httpx.HTTPError, TimeoutError, IndexError) as error:
        logger.warning("no reply (%s)", type(error).__name__)
        return None
    return mammi.usable(written, language)


async def check(sarvam: AsyncSarvamAI, reply: str) -> Heard:
    """Whether a voice may say what the model wrote."""
    found = await prism.ask_safely(CHECK_SECONDS, sarvam, mammi.CHECKS, {"reply": reply})
    return mammi.verdict(found)
