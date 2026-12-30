"""Prism reads what they said so far on a call that brings the user in, while the agent waits. Nothing
of it is logged or kept."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from sarvamai import AsyncSarvamAI

from ..core import bring_in, decisions, last_net
from ..core.bring_in import Heard, Turn
from ..core.flow import Event, State
from ..core.language import Language
from . import prism

logger = logging.getLogger("elefonto.bring_in")

ALONE = 2  # so many of the newest answers are read one by one, and older ones together
BEFORE = 8  # lines of the talk that show who speaks


@dataclass(frozen=True)
class _Part:
    """Some words of theirs, and what was said before them."""

    said: str
    asked: str
    before: str
    is_first: bool  # the answer to the fixed question


@dataclass(frozen=True)
class _Read:
    event: Event | None = None
    stop: bool = False
    yes: bool = False
    other: bool = False
    whole: bool = True  # False: whether they are free, or who speaks, wasn't answered


def _parts(turns: Sequence[Turn], already: int) -> list[_Part]:
    """What wasn't read yet. Each answer by itself, or many old ones at once, so that a long silence of
    Prism's doesn't end in twenty requests."""
    where = [n for n, (theirs, _) in enumerate(turns) if theirs]
    new = where[already:]
    if len(new) > ALONE + 1:
        groups = [new[:-ALONE], *([n] for n in new[-ALONE:])]
    else:
        groups = [[n] for n in new]
    parts = []
    for group in groups:
        first = group[0]
        asked = turns[first - 1][1] if first and not turns[first - 1][0] else ""
        before = "\n".join(
            f"{'person' if theirs else 'AI'}: {text}"
            for theirs, text in turns[max(0, first - BEFORE) : first]
        )
        said = "\n".join(turns[n][1] for n in group)
        parts.append(_Part(said, asked, before, first == where[0] and len(group) == 1))
    return parts


async def _read(
    sarvam: AsyncSarvamAI, part: _Part, user: str, language: Language, seconds: float
) -> _Read | None:
    """None: Prism didn't answer about safety, or its answer makes no sense."""
    state = State.CHECKING_THEM if part.is_first else State.CHECKING_ME
    seen = prism.turn(part.said, language, part.asked)
    usual, about = await asyncio.gather(
        prism.ask_safely(seconds, sarvam, decisions.questions(state, language), seen),
        prism.ask_safely(
            seconds, sarvam, bring_in.questions(user), seen | {"conversation": part.before}
        ),
    )
    if usual is None:
        return None
    try:
        event = decisions.read(state, usual, language, part.said)
        stop = decisions.asks_to_stop(state, usual, language, part.said)
        yes, other = (
            (bring_in.said_yes(about), bring_in.is_other(about)) if about else (False, False)
        )
    except (KeyError, TypeError) as error:
        logger.warning("Prism's answer was no use (%s)", type(error).__name__)
        return None
    if part.is_first:  # its own question for this one was measured, so it has to agree
        yes = yes and event is Event.THEY_ARE_FREE
        other = other or event is Event.WRONG_PERSON
    return _Read(event, stop, yes and not other, other, whole=about is not None)


async def listen(
    sarvam: AsyncSarvamAI,
    turns: Sequence[Turn],
    already: int,
    user: str,
    language: Language,
    seconds: float,
) -> Heard:
    """`already`: so many of their answers were read before. Never raises for an answer that is missing:
    then nobody is connected, and the same words are read again with the next answer."""
    count = sum(theirs for theirs, _ in turns)
    parts = _parts(turns, already)
    if not parts:
        return Heard(turns=count)
    found = await asyncio.gather(*(_read(sarvam, part, user, language, seconds) for part in parts))
    read = [each for each in found if each]
    unread = [part.said for part, each in zip(parts, found, strict=True) if each is None]
    last = found[-1]
    return Heard(
        turns=count,
        read=not unread and all(each.whole for each in read),
        # A false alarm costs less than a miss, so for this the words alone are enough.
        emergency=any(each.event is Event.EMERGENCY for each in read)
        or any(map(last_net.may_be_an_emergency, unread)),
        stop=any(each.stop for each in read),
        yes=any(each.yes for each in read) and not (last and (last.other or _leaves(last))),
        goes=bool(last) and _leaves(last),
        other=bool(last) and last.other,
    )


def _leaves(last: _Read) -> bool:
    return last.event in (Event.WANTS_TO_GO, Event.THEY_ARE_BUSY)
