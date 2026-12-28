"""The question before a call, made from what the user may already see. Off without OWN_QUESTIONS.

A page gets one that is ready, or nothing and shows a fixed one. New ones are made after the answer,
and whatever goes wrong there is only logged.
"""

import asyncio
import logging
import os
from collections.abc import Sequence
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from .. import budget, store, switches, usage
from ..core import asks, limits
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.recap import Kind
from ..core.rules import Person
from ..sarvam import asks as writer
from ..sarvam import voice
from ..stores import asks as kept
from ..stores.asks import Ask
from ..switches import Feature
from .who import MyPerson, MyUser

logger = logging.getLogger("elefonto.asks")
router = APIRouter(prefix="/api/people")


class AskView(BaseModel):
    id: int
    question: str  # in the language of the user's screens


def is_on() -> bool:
    return os.environ.get("OWN_QUESTIONS") == "1"


@router.get("/{person_id}/ask")
async def read_ask(
    user: MyUser, person: MyPerson, tasks: BackgroundTasks, just_look: bool = False
) -> AskView | None:
    """`just_look` makes none. The week's plan has many people, and would use up the day's limit."""
    now = datetime.now(UTC)
    on = is_on() and switches.allows(Feature.QUESTIONS)
    if not on or not asks.may_ask(person, now):
        return None
    language = Language(user.language)
    saved, avoid = await asyncio.gather(kept.of(person.id), unwanted(person))
    # On a later call they may have said that they'd rather not talk about it.
    ready = [
        one
        for one in saved
        if not one.used
        and now - one.created_at < asks.LASTS
        and not asks.is_unwanted(one.english, avoid)
    ]
    for one in ready:
        if text := one.text_in(language):
            return AskView(id=one.id, question=text)
    if not just_look:
        tasks.add_task(prepare, user, person, language, saved, ready)
    return None


@router.post("/{person_id}/ask/{ask_id}/used", status_code=204)
async def ask_is_used(person: MyPerson, ask_id: int) -> None:
    """They are talking, and the user has this question in front of them."""
    if not await kept.use(person.id, ask_id):
        raise HTTPException(404, "No such question")


async def prepare(
    user: store.User, person: Person, language: Language, saved: Sequence[Ask], ready: Sequence[Ask]
) -> None:
    """After the answer, for the next visit."""
    try:
        if new := [
            one for one in ready if language is not Language.ENGLISH and language not in one.texts
        ]:
            await translate(user, person, language, new)
        elif not any(one.text_in(language) for one in ready):
            await make(user, person, language, saved)
    except Exception as error:  # noqa: BLE001  its text could repeat a note
        logger.warning("no question was made (%s)", type(error).__name__)


async def over_the_limit(user: store.User) -> bool:
    """For everyone: `allow` would let accounts through."""
    return await budget.use(limits.Kind.ASK, user) is not None


async def translate(
    user: store.User, person: Person, language: Language, new: Sequence[Ask]
) -> None:
    """The user has changed the language of their screens since."""
    mine = [one for one in new if await kept.claim_text(one.id, language)]
    if not mine:  # another open page is doing it
        return
    found: dict[str, str] = {}
    try:
        if not await over_the_limit(user):
            lines = [one.english for one in mine]
            usage.doing(For.QUESTIONS)
            found = await writer.into(voice.client(), language, person.relation, lines)
    finally:
        for one in mine:  # what nobody could translate now may be tried again
            await kept.set_text(one.id, language, found.get(one.english))


async def unwanted(person: Person) -> list[str]:
    """What only the companion knows. It never leaves this server: it only keeps questions back."""
    return [one.text for one in await store.remembered(person.id) if one.kind is Kind.AVOID]


async def learned(user: store.User, person: Person) -> tuple[list[dict], asks.Material | None]:
    """The recaps, and what a model may know of them and of what the user kept."""
    rows, allowed, avoid = await asyncio.gather(
        store.past_recaps(person.id), store.for_jumbo(person.id), unwanted(person)
    )
    who = asks.known(user.name, person.name)
    return rows, asks.material(rows, [one.text for one in allowed], who, avoid)


async def make(user: store.User, person: Person, language: Language, saved: Sequence[Ask]) -> None:
    """Once for each call that has something new to ask about. An outage doesn't count."""
    rows, about = await learned(user, person)
    if about is None or any(one.call_id == about.call_id for one in saved):
        return
    mark = await kept.claim(person.id, about.call_id)
    if mark is None:
        return
    done = False
    try:
        if not await over_the_limit(user):
            asked = asks.asked_before(rows)
            asked += [one.english for one in saved if not one.is_mark]
            done = await write(user, person, language, about, asked)
    finally:
        if not done:
            await kept.give_back(mark)


async def write(
    user: store.User,
    person: Person,
    language: Language,
    about: asks.Material,
    asked: Sequence[str],
) -> bool:
    """False if this call may be tried again."""
    usage.doing(For.QUESTIONS)
    who, sarvam = asks.known(user.name, person.name), voice.client()
    tried = await writer.write(sarvam, person.relation, about, who, asked)
    if tried is None:
        return False
    good = [one.text for one in tried if one.dropped is None]
    if not good:
        return not any(one.dropped is asks.Dropped.UNCHECKED for one in tried)
    texts: dict[str, dict] = {line: {} for line in good}
    if language is not Language.ENGLISH:
        found = await writer.into(sarvam, language, person.relation, good)
        texts = {line: {language: found[line]} if line in found else {} for line in good}

    # This took a while. The user may have taken back what it was made from, and that clean-up came
    # too early for these. Looked at on both sides of saving, so nothing slips in between.
    async def is_the_same() -> bool:
        return (await learned(user, person))[1] == about

    if not await is_the_same():
        return False
    await kept.save(person.id, about.call_id, list(texts.items()))
    if not await is_the_same():
        await store.forget_asks(person.id)
        return False
    logger.info("made %d questions of %d", len(good), len(tried))
    return True
