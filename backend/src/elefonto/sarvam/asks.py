"""Sarvam 105B writes a question to ask from notes the user may see, and Prism checks each one."""

import asyncio
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from ..core import asks, names
from ..core.asks import Dropped, Material
from ..core.language import Language
from . import prism
from .recap import MODEL, fields_of

logger = logging.getLogger("elefonto.asks")

SECONDS = 15  # for each request. Nobody waits for it
CHECK_SECONDS = 5
TRIES = (3, 0)  # seconds before the next one: a rate limit usually clears soon
TEMPERATURES = (0.2, 0.7)  # as for a recap: the second try has to come up with something else


@dataclass(frozen=True)
class Tried:
    text: str
    dropped: Dropped | None  # None: it may be used


async def _ask_105b(sarvam: AsyncSarvamAI, name: str, schema: dict, **request) -> dict:
    response = await asyncio.wait_for(
        sarvam.chat.completions(
            model=MODEL,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
            **request,
        ),
        SECONDS,
    )
    return json.loads(response.choices[0].message.content or "")


FAILED = (ApiError, httpx.HTTPError, TimeoutError, ValueError, LookupError, AttributeError)


async def _written(sarvam: AsyncSarvamAI, relation: str, lines: Sequence[str]) -> list[str] | None:
    for wait in TRIES:
        try:
            answer = await _ask_105b(
                sarvam,
                "questions",
                asks.SCHEMA,
                messages=asks.messages(relation, lines),
                reasoning_effort=None,  # off. This service refuses "none"
                temperature=0.4,
                max_tokens=300,
            )
            return asks.read(answer)
        except FAILED as error:  # never its own words: they could repeat a note
            logger.warning("no questions were written (%s)", type(error).__name__)
            await asyncio.sleep(wait)
    return None


async def write(
    sarvam: AsyncSarvamAI,
    relation: str,
    about: Material,
    who: Sequence[names.Known],
    asked: Sequence[str] = (),
) -> list[Tried] | None:
    """What it wrote, and what is wrong with each. One request at a time. None if it gave no answer.

    `asked` has the questions the user has already been given about this person."""
    written = await _written(sarvam, relation, about.lines)
    if written is None:
        return None
    found: list[Tried] = []
    for text in written:
        used = [one.text for one in found if one.dropped is None]
        found.append(Tried(text, asks.why_not(text, about.lines, who, [*asked, *used])))
    good = [one.text for one in found if one.dropped is None]
    if not good:
        return found
    # The names come out here too.
    before = [line for one in asked if (line := asks.without_names(one, who))]
    state = {f"question_{n}": text for n, text in enumerate(good, 1)}
    listed = {"notes": "\n".join(f"- {line}" for line in about.lines)}
    if before:
        listed["asked"] = "\n".join(f"- {line}" for line in before)
    count, again = len(good), bool(before)
    answers = {}
    for questions, seen in (
        (asks.alone_questions(count), state),
        (asks.notes_questions(count, asked=again), state | listed),
    ):
        answers |= await prism.ask_safely(CHECK_SECONDS, sarvam, questions, seen) or {}
    reasons = {text: asks.judged(n, answers, asked=again) for n, text in enumerate(good, 1)}
    return [Tried(one.text, one.dropped or reasons[one.text]) for one in found]


async def into(
    sarvam: AsyncSarvamAI, language: Language, relation: str, lines: Sequence[str]
) -> dict[str, str]:
    """Each question in the language of the user's screens. Empty: it failed a check. Missing: nobody
    could make or check it now, so it may be tried again."""
    done: dict[str, str] = {}
    for temperature in TEMPERATURES:
        left = [line for line in lines if not done.get(line)]
        if not left:
            break
        keys = [f"line_{n}" for n in range(1, len(left) + 1)]
        try:
            answer = await _ask_105b(
                sarvam,
                "lines",
                fields_of(**{key: {"type": "string"} for key in keys}),
                messages=[
                    {"role": "system", "content": asks.translator_prompt(language, relation)},
                    {"role": "user", "content": json.dumps(dict(zip(keys, left, strict=True)))},
                ],
                reasoning_effort=None,  # as for the recaps
                temperature=temperature,
                max_tokens=600,
            )
            written = [" ".join(answer[key].split()) for key in keys]
        except (*FAILED, TypeError) as error:
            logger.warning("translating a question failed (%s)", type(error).__name__)
            done = {line: text for line, text in done.items() if text}
            continue
        state: dict[str, str] = {}
        for n, (line, text) in enumerate(zip(left, written, strict=True), 1):
            state |= {f"original_{n}": line, f"translated_{n}": text}
        questions = asks.translated_questions(len(left))
        answers = await prism.ask_safely(CHECK_SECONDS, sarvam, questions, state) or {}
        for n, (line, text) in enumerate(zip(left, written, strict=True), 1):
            done.pop(line, None)
            if all(f"{check}_{n}" in answers for check in ("line", "gender")):
                good = asks.is_good(line, text, language, answers, n)
                done[line] = text if good else ""
    return done
