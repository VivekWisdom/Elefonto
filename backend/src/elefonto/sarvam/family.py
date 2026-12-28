"""What one of a family says, in the languages of all the others. The checks are those of a translated
call between two (`translate.live`): a wrong time or amount is worse than no translation."""

import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from typing import NamedTuple

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from ..core import family, interpreter, numbers, translation
from ..core.language import Language
from . import prism, translate
from .recap import MODEL, fields_of

logger = logging.getLogger("elefonto.family")

ALL_SECONDS = 4  # for one request with up to ten languages, usually answered in 1.2
SECOND_SECONDS = 1.5  # for the other model, which does one language at a time
SECOND_AT_MOST = 4  # languages. If more failed, it is better to ask for the sentence again
CHECK_SECONDS = 1.0
FAILURES = (ApiError, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, IndexError)


class Told(NamedTuple):
    texts: dict[Language, str]  # only what passed every check
    answered: (
        bool  # whether a model answered at all. If none did, asking the speaker again won't help
    )


async def _all_at_once(
    sarvam: AsyncSarvamAI, source: Language, targets: Sequence[Language], said: str
) -> dict[Language, str]:
    names = [target.name.lower() for target in targets]
    response = await asyncio.wait_for(
        sarvam.chat.completions(
            model=MODEL,
            reasoning_effort=None,
            temperature=0.1,
            max_tokens=400 * len(targets),
            messages=[
                {"role": "system", "content": family.prompt(source, targets)},
                {"role": "user", "content": said},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "said",
                    "strict": True,
                    "schema": fields_of(**{name: {"type": "string"} for name in names}),
                },
            },
        ),
        ALL_SECONDS,
    )
    answer = json.loads(response.choices[0].message.content or "")
    return {
        target: " ".join(answer[name].split()) for target, name in zip(targets, names, strict=True)
    }


async def _one(
    sarvam: AsyncSarvamAI, source: Language, target: Language, said: str
) -> dict[Language, str]:
    try:
        work = translate._translator(sarvam, source, target, said)
        return {target: " ".join((await asyncio.wait_for(work, SECOND_SECONDS)).split())}
    except FAILURES as error:
        logger.warning("the second translator failed (%s)", type(error).__name__)
        return {}


async def _checked(
    sarvam: AsyncSarvamAI,
    source: Language,
    said: str,
    texts: dict[Language, str],
    may_ask: Callable[[], bool],
) -> dict[Language, str]:
    """Those that kept every number and day, and mean the same. As between two, a sentence goes through
    if Prism is slow: its numbers were checked already."""
    texts = {
        target: numbers.without_added_part(said, text, source, target)
        for target, text in texts.items()
    }
    usable = {
        target: text
        for target, text in texts.items()
        if interpreter.is_usable(said, text, source, target)
    }
    if not usable or not may_ask():
        return usable
    state: dict[str, str] = {}
    for n, text in enumerate(usable.values(), 1):
        state |= {f"original_{n}": said, f"translated_{n}": text}
    questions = translation.same_questions(len(usable))
    answers = await prism.ask_safely(CHECK_SECONDS, sarvam, questions, state)
    if answers is None:
        return usable
    return {
        target: text
        for n, (target, text) in enumerate(usable.items(), 1)
        if answers[f"line_{n}"]["noul"] >= translation.SAME_LIVE
    }


async def for_all(
    sarvam: AsyncSarvamAI,
    source: Language,
    targets: Sequence[Language],
    said: str,
    may_ask: Callable[[], bool] = lambda: True,
) -> Told:
    """`may_ask`: whether Prism has time for this, or only for what is urgent. Never raises."""
    said = numbers.in_digits(said, source)
    answered = False
    found: dict[Language, str] = {}
    try:
        written = await _all_at_once(sarvam, source, targets, said)
        answered = True
        found = await _checked(sarvam, source, said, written, may_ask)
    except FAILURES as error:
        logger.warning("translating for all failed (%s)", type(error).__name__)
    missing = [target for target in targets if target not in found]
    if not missing or len(missing) > SECOND_AT_MOST:
        return Told(found, answered)
    second: dict[Language, str] = {}
    for one in await asyncio.gather(*(_one(sarvam, source, target, said) for target in missing)):
        second |= one
    if second:
        found |= await _checked(sarvam, source, said, second, may_ask)
    if left := len(targets) - len(found):
        logger.warning("%d of %d languages failed a check", left, len(targets))
    return Told(found, answered or bool(second))
