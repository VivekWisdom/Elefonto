"""Ask Prism the questions for this point in the call."""

import asyncio
import logging
from collections.abc import Sequence
from typing import NamedTuple

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError
from sarvamai.errors import TooManyRequestsError

from ..core import companion, decisions, kept_words
from ..core.flow import Event, State
from ..core.language import Language
from . import safety

logger = logging.getLogger("elefonto.prism")

MODEL = "sarvam-prism"
TIMEOUT_SECONDS = 1.5
TOLD_SECONDS = 8  # after the call
RETRY_SECONDS = 0.5  # after a rate limit, then twice as long each time, or we would keep it up
OVERLAP_TIMEOUT_SECONDS = 0.5  # the companion is still talking over them while we wait


class Reading(NamedTuple):
    event: Event | None
    unfinished: bool = False  # they paused in the middle of a sentence
    refuses_mood: bool = False  # they don't want the user told about their mood
    stops: bool = False  # also when the event is an emergency, which comes first
    no_words: bool = False  # they don't want the chat written down
    failed: bool = False  # Prism didn't answer, so none of this is known
    # How sure Prism is, from 0 to 1. None: it wasn't asked.
    breaks_off: float | None = None
    more: float | None = None  # they will go on by themselves


def joined(whole: Reading, alone: Reading) -> Reading:
    """What `whole` says, and a stop or an emergency also when only its last part shows it."""
    event, stops = whole.event, whole.stops or alone.stops
    if Event.EMERGENCY in (whole.event, alone.event):
        event = Event.EMERGENCY
    elif stops:
        event = Event.STOP
    return whole._replace(event=event, stops=stops)


async def ask(sarvam: AsyncSarvamAI, questions: dict, state: dict[str, str]) -> dict:
    response = await sarvam.decisions.create(model=MODEL, state=state, questions=questions)
    return {key: answer.model_dump() for key, answer in response.answers.items()}


def turn(said: str, language: Language, asked: str = "") -> dict[str, str]:
    return {"assistant_said": asked} | decisions.replied(said, language)


async def ask_safely(
    timeout: float, sarvam: AsyncSarvamAI, questions: dict, state: dict[str, str]
) -> dict | None:
    """The answers, or None if Prism didn't give them in time."""

    async def until_it_answers() -> dict:
        wait = RETRY_SECONDS
        while True:
            try:
                return await ask(sarvam, questions, state)
            except TooManyRequestsError:
                await asyncio.sleep(wait)
                wait *= 2

    try:
        return await asyncio.wait_for(until_it_answers(), timeout)
    except (ApiError, httpx.HTTPError, TimeoutError) as error:
        logger.warning("Prism check failed (%s)", type(error).__name__)
        return None


async def understand(
    sarvam: AsyncSarvamAI,
    state: State,
    said: str,
    asked: str,
    language: Language,
    written: bool = False,
    *,
    quick: bool = False,
    seconds: float = TIMEOUT_SECONDS,
) -> Reading:
    """Never raises. An answer that makes no sense counts as none. Where the words sound like danger and
    Prism sees none, Sarvam 105B decides."""
    reading, danger = await safety.with_second_look(
        _understand(sarvam, state, said, asked, language, written, quick=quick, seconds=seconds),
        lambda found: found.failed or found.event is Event.EMERGENCY,
        sarvam,
        said,
        asked,
        language,
    )
    return reading._replace(event=Event.EMERGENCY) if danger else reading


async def _understand(
    sarvam: AsyncSarvamAI,
    state: State,
    said: str,
    asked: str,
    language: Language,
    written: bool,
    *,
    quick: bool,
    seconds: float,
) -> Reading:
    questions = decisions.questions(state, language, written=written, quick=quick)
    try:
        found = await ask_safely(seconds, sarvam, questions, turn(said, language, asked))
        return Reading(
            decisions.read(state, found, language, said),
            decisions.is_unfinished(found),
            decisions.refuses_mood(found),
            decisions.asks_to_stop(state, found, language, said),
            kept_words.refuses_words(found),
            found is None,
            decisions.score(found, "unfinished"),
            decisions.score(found, "more"),
        )
    except Exception as error:  # noqa: BLE001  whatever it was, the turn must be read again
        logger.warning("Prism's answer was no use (%s)", type(error).__name__)
        return Reading(decisions.read(state, None, language, said), failed=True)


async def knows_user(
    sarvam: AsyncSarvamAI, said: str, asked: str, user: str, language: Language
) -> bool:
    questions = decisions.stranger_question(user)
    found = await ask_safely(TIMEOUT_SECONDS, sarvam, questions, turn(said, language, asked))
    return decisions.knows_user(found)


async def which_were_told(
    sarvam: AsyncSarvamAI, notes: Sequence[str], said: Sequence[str]
) -> list[int]:
    """Nobody is waiting on the line by now."""
    seen = {f"note_{n}": note for n, note in enumerate(notes, 1)}
    questions = companion.told_questions(len(notes))
    found = await ask_safely(
        TOLD_SECONDS, sarvam, questions, seen | {"assistant_said": "\n".join(said)}
    )
    return companion.were_told(len(notes), found)


async def is_only_listening(sarvam: AsyncSarvamAI, said: str, language: Language) -> bool:
    questions = decisions.overlap_questions(language)
    found = await ask_safely(OVERLAP_TIMEOUT_SECONDS, sarvam, questions, turn(said, language))
    return decisions.is_only_listening(found, language, said)
