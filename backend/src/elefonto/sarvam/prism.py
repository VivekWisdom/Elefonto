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

logger = logging.getLogger("elefonto.prism")

MODEL = "sarvam-prism"
TIMEOUT_SECONDS = 1.5
SECOND_LOOK_SECONDS = 1.5  # beside that, and only when it sounded like a stop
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
    may_stop: bool = False  # Prism doubts that it is a stop, but our word lists hear one
    ask_them: bool = False  # it is a stop, but only the user can make it one for good


def joined(whole: Reading, alone: Reading) -> Reading:
    """What `whole` says, and a stop or an emergency also when only its last part shows it."""
    event, stops = whole.event, whole.stops or alone.stops
    if Event.EMERGENCY in (whole.event, alone.event):
        event = Event.EMERGENCY
    elif stops:
        event = Event.STOP
    may_stop = (whole.may_stop or alone.may_stop) and not stops
    sure = any(one.stops and not one.ask_them for one in (whole, alone))
    ask_them = (whole.ask_them or alone.ask_them) and not sure
    return whole._replace(event=event, stops=stops, may_stop=may_stop, ask_them=ask_them)


async def ask(sarvam: AsyncSarvamAI, questions: dict, state: dict[str, str]) -> dict:
    response = await sarvam.decisions.create(model=MODEL, state=state, questions=questions)
    return {key: answer.model_dump() for key, answer in response.answers.items()}


def turn(said: str, language: Language, asked: str = "") -> dict[str, str]:
    return {"assistant_said": asked} | decisions.replied(said, language)


async def ask_safely(
    timeout: float,
    sarvam: AsyncSarvamAI,
    questions: dict,
    state: dict[str, str],
    *,
    in_all: bool = False,
) -> dict | None:
    """The answers, or None if Prism didn't give them in time. Where it sounded like "stop calling me",
    Prism looks at it a second time, wherever that is asked. `in_all`: `timeout` is for both looks."""
    began = asyncio.get_running_loop().time()
    found = await _ask_safely(timeout, sarvam, questions, state)
    said = state.get("person_replied", "")
    if found is None or not decisions.needs_a_second_look(found, said):
        return found
    left = timeout - (asyncio.get_running_loop().time() - began if in_all else 0)
    again = await _ask_safely(min(left, SECOND_LOOK_SECONDS), sarvam, decisions.SECOND_LOOK, state)
    return found | (again or {decisions.UNCONFIRMED: {"type": "noul", "noul": 1}})


async def _ask_safely(
    timeout: float, sarvam: AsyncSarvamAI, questions: dict, state: dict[str, str]
) -> dict | None:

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
    """Never raises. An answer that makes no sense counts as none."""
    questions = decisions.questions(state, language, written=written, quick=quick)
    try:
        found = await ask_safely(seconds, sarvam, questions, turn(said, language, asked))
        stops = decisions.asks_to_stop(state, found, language, said)
        return Reading(
            decisions.read(state, found, language, said),
            decisions.is_unfinished(found),
            decisions.refuses_mood(found),
            stops,
            kept_words.refuses_words(found),
            found is None,
            decisions.score(found, "unfinished"),
            decisions.score(found, "more"),
            decisions.may_want_to_stop(state, found, language, said),
            stops and not decisions.is_for_good(found),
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
