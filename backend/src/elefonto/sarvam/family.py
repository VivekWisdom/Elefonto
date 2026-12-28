"""What one of a family says, in the languages of all the others. It goes through more checks than a
translated call between two (`translate.live`): plain code also compares names, relatives, "not", and
what goes with what (`core/facts.py`). A wrong fact is worse than no translation."""

import asyncio
import json
import logging
from collections.abc import Callable, Coroutine, Sequence
from typing import NamedTuple

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from ..config import app_name
from ..core import decisions, facts, family, interpreter, numbers, translation
from ..core.flow import Event, State
from ..core.language import Language
from . import prism, translate
from .recap import MODEL, fields_of

logger = logging.getLogger("elefonto.family")

ALL_SECONDS = (
    5  # for one request with up to ten languages, usually answered in 1.2, with both tries
)
AGAIN_AFTER = (
    2.0  # seconds without an answer. Then it is asked once more, and the first answer counts
)
SECOND_SECONDS = 1.5  # for the other model, which does one language at a time
SECOND_AT_MOST = 4  # languages. If more failed, it is better to ask for the sentence again
CHECK_SECONDS = (
    1.5  # the voice is made meanwhile, which takes about as long. 0.8 was too short for ten
)
FACTS_SAME = 0.5  # of Prism, where our own code isn't sure. Not scored with the real one yet
FAILURES = (ApiError, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, IndexError)


class Heard(NamedTuple):
    emergency: bool = False
    stop: bool = False  # the AI should go
    failed: bool = False  # Prism didn't answer, so none of this is known


async def understand(sarvam: AsyncSarvamAI, said: str, language: Language) -> Heard:
    """Whether someone needs help, or wants the AI to go. Never raises."""
    questions = decisions.questions(State.TRANSLATING, language)
    questions |= family.sends_away_question(app_name())
    try:
        found = await prism.ask_safely(
            prism.TIMEOUT_SECONDS, sarvam, questions, prism.turn(said, language)
        )
        if found is None:
            return Heard(failed=True)
        event = decisions.read(State.TRANSLATING, found, language, said)
        stop = decisions.asks_to_stop(State.TRANSLATING, found, language, said)
        return Heard(event is Event.EMERGENCY, stop or family.sends_away(found))
    except Exception as error:  # noqa: BLE001  whatever it was, the sentence must be read again
        logger.warning("Prism's answer was no use (%s)", type(error).__name__)
        return Heard(failed=True)


class Told(NamedTuple):
    texts: dict[Language, str]  # only what passed every check
    answered: (
        bool  # whether a model answered at all. If none did, asking the speaker again won't help
    )


async def _all_at_once(
    sarvam: AsyncSarvamAI, source: Language, targets: Sequence[Language], said: str
) -> dict[Language, str]:
    names = [target.name.lower() for target in targets]
    response = await sarvam.chat.completions(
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
    )
    answer = json.loads(response.choices[0].message.content or "")
    return {
        target: " ".join(answer[name].split()) for target, name in zip(targets, names, strict=True)
    }


async def _first_answer(
    ask: Callable[[], Coroutine[None, None, dict[Language, str]]], again: Callable[[], bool]
) -> dict[Language, str]:
    """One slow answer would lose the sentence for everyone, so another is asked for beside it, if there
    is a request to spare. The same after a refusal or an answer that made no sense."""
    async with asyncio.timeout(ALL_SECONDS):
        tries = {asyncio.create_task(ask())}
        try:
            done, _ = await asyncio.wait(tries, timeout=AGAIN_AFTER)
            if not any(one.exception() is None for one in done) and again():
                tries.add(asyncio.create_task(ask()))
            waiting = set(tries)
            while True:
                done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
                for one in done:
                    if one.exception() is None:
                        return one.result()
                if not waiting:
                    return done.pop().result()  # raises its error
        finally:
            for one in tries:
                one.cancel()
            await asyncio.gather(*tries, return_exceptions=True)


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
    begin: Callable[[dict[Language, str]], None],
) -> dict[Language, str]:
    """Those that kept every fact and mean the same. As between two, a sentence goes through if Prism is
    slow, because plain code has compared its facts. But where that code isn't sure of one, it needs
    Prism's yes to just that: a word that was heard can't be taken back."""
    usable: dict[Language, str] = {}
    unsure: dict[Language, frozenset[facts.About]] = {}
    for target, text in texts.items():
        text = numbers.without_added_part(said, text, source, target)
        if not interpreter.is_well_formed(said, text, target):
            continue
        found = facts.check(said, text, source, target)
        await asyncio.sleep(0)  # eleven of these would hold up everyone's sound
        if found.verdict is facts.Verdict.WRONG:
            logger.warning("a translation changed a fact (%s)", ", ".join(sorted(found.about)))
            continue
        usable[target] = text
        if found.verdict is facts.Verdict.UNSURE:
            unsure[target] = found.about
    if not usable:
        return {}
    begin(usable)
    sure = {target: text for target, text in usable.items() if target not in unsure}
    if not may_ask():
        return sure
    state: dict[str, str] = {}
    questions = translation.same_questions(len(usable))
    for n, (target, text) in enumerate(usable.items(), 1):
        state |= {f"original_{n}": said, f"translated_{n}": text}
        if about := unsure.get(target):
            closer = facts.closer_question(about, f"original_{n}", f"translated_{n}")
            questions[f"facts_{n}"] = closer
    answers = await prism.ask_safely(CHECK_SECONDS, sarvam, questions, state)
    if answers is None:
        return sure
    return {
        target: text
        for n, (target, text) in enumerate(usable.items(), 1)
        if answers[f"line_{n}"]["noul"] >= translation.SAME_LIVE
        and (target not in unsure or answers[f"facts_{n}"]["noul"] >= FACTS_SAME)
    }


async def for_all(
    sarvam: AsyncSarvamAI,
    source: Language,
    targets: Sequence[Language],
    said: str,
    may_ask: Callable[[], bool] = lambda: True,
    begin: Callable[[dict[Language, str]], None] = lambda _texts: None,
    again: Callable[[], bool] = lambda: True,
) -> Told:
    """`may_ask`: whether Prism has time for this, or only for what is urgent. `begin` gets what has
    only its meaning left to check, so that its voice can be made meanwhile. `again`: whether 105B may be
    asked a second time. Never raises."""
    said = numbers.in_digits(said, source)
    answered = False
    found: dict[Language, str] = {}
    try:
        written = await _first_answer(lambda: _all_at_once(sarvam, source, targets, said), again)
        answered = True
        found = await _checked(sarvam, source, said, written, may_ask, begin)
    except FAILURES as error:
        logger.warning("translating for all failed (%s)", type(error).__name__)
    missing = [target for target in targets if target not in found]
    if not missing or len(missing) > SECOND_AT_MOST:
        return Told(found, answered)
    second: dict[Language, str] = {}
    for one in await asyncio.gather(*(_one(sarvam, source, target, said) for target in missing)):
        second |= one
    if second:
        found |= await _checked(sarvam, source, said, second, may_ask, begin)
    if left := len(targets) - len(found):
        logger.warning("%d of %d languages failed a check", left, len(targets))
    return Told(found, answered or bool(second))
