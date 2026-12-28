"""Ask Prism about one turn of somebody who rings a stranger's home. What it means is up to core/guard.py."""

import asyncio
from collections.abc import Sequence

from sarvamai import AsyncSarvamAI

from ..core import guard
from ..core.guard import Heard
from ..core.language import Language
from ..core.words.guard import danger_words
from . import prism

# The caller waits. With the pause that ends a turn, they hear something about two seconds after they
# stopped speaking, also when Prism doesn't answer.
SECONDS = 1.2
EARLIER = 300  # letters of what they said before


async def hear(
    sarvam: AsyncSarvamAI,
    said: str,
    language: Language,
    *,
    asked: str = "",
    before: str = "",
    asked_to_check: bool = False,
    seconds: float = SECONDS,
) -> Heard:
    """One turn, checked. Both requests go out together, and one that fails doesn't take the other's
    answer along. If either is missing, `Heard.checked` is False, and nobody is put through."""
    turn = prism.turn(said, language, asked)
    safety, found = await asyncio.gather(
        prism.ask_safely(seconds, sarvam, guard.safety_questions(language), turn),
        prism.ask_safely(
            seconds,
            sarvam,
            guard.questions(asked_to_check=asked_to_check),
            turn | {"person_said_before": before[-EARLIER:]},
        ),
    )
    return guard.read(said, language, safety, found, danger_words(said))


AT_ONCE = 4
AFTER_SECONDS = 20  # nobody waits on the line any more


async def look_back(
    sarvam: AsyncSarvamAI, turns: Sequence[tuple[bool, str]], language: Language
) -> guard.Caution | None:
    """After a stranger's call to the phone line: whether whoever reads the message has to be warned.
    `turns` say whether the caller said it. A turn that Prism didn't read is no "all right"."""
    gate = asyncio.Semaphore(AT_ONCE)
    questions = guard.questions()

    async def check(at: int, said: str) -> dict | None:
        by_us = at > 0 and not turns[at - 1][0]
        turn = prism.turn(said, language, turns[at - 1][1] if by_us else "")
        async with gate:
            return await prism.ask_safely(AFTER_SECONDS, sarvam, questions, turn)

    said = [(at, text) for at, (by_caller, text) in enumerate(turns) if by_caller and text.strip()]
    answers = await asyncio.gather(*(check(at, text) for at, text in said))
    words = frozenset().union(*(danger_words(text) for _, text in said))
    return guard.caution(answers, words)
