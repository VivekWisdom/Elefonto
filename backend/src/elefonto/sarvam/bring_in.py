"""Prism reads what they just said on a call that brings the user in, while the agent waits. Nothing of it
is logged or kept."""

import asyncio
import logging

from sarvamai import AsyncSarvamAI

from ..core import bring_in, decisions, last_net
from ..core.bring_in import Heard
from ..core.flow import Event, State
from ..core.language import Language
from . import prism

logger = logging.getLogger("elefonto.bring_in")

# Each answer comes alone, so this is all that Prism hears of what was before it.
OTHER_BEFORE = "(Somebody else, or a child, had the phone until now: not the one who was called.)"


async def listen(
    sarvam: AsyncSarvamAI,
    said: str,
    asked: str,
    user: str,
    language: Language,
    seconds: float,
    *,
    first: bool = False,
    other: bool = False,
) -> Heard:
    """`asked`: what the agent said right before. `first`: it is their answer to the fixed question.
    `other`: with their last answer somebody else had the phone. Never raises for an answer of Prism's
    that is missing: then nobody is connected, and only the word lists look at what they said."""
    state = State.CHECKING_THEM if first else State.CHECKING_ME
    seen = prism.turn(said, language, asked)
    before = {"conversation": OTHER_BEFORE if other else ""}
    usual, about = await asyncio.gather(
        prism.ask_safely(seconds, sarvam, decisions.questions(state, language), seen, in_all=True),
        prism.ask_safely(seconds, sarvam, bring_in.questions(user, other=other), seen | before),
    )
    if usual is None:
        return _unread(said)
    try:
        event = decisions.read(state, usual, language, said)
        stop = decisions.asks_to_stop(state, usual, language, said)
        may_stop = decisions.may_want_to_stop(state, usual, language, said)
        if stop and not decisions.is_for_good(usual):
            stop, may_stop = False, True
        yes, someone = (
            (bring_in.said_yes(about), bring_in.is_other(about)) if about else (False, False)
        )
    except (KeyError, TypeError) as error:
        logger.warning("Prism's answer was no use (%s)", type(error).__name__)
        return _unread(said)
    if first:  # its own question for this one was measured, so it has to agree
        yes = yes and event is Event.THEY_ARE_FREE
        someone = someone or event is Event.WRONG_PERSON
    goes = event in (Event.WANTS_TO_GO, Event.THEY_ARE_BUSY)
    return Heard(
        read=about is not None,
        emergency=event is Event.EMERGENCY,
        stop=stop,
        may_stop=may_stop,
        yes=yes and not (someone or goes),
        goes=goes,
        other=someone,
    )


def _unread(said: str) -> Heard:
    """A false alarm costs less than a miss, so here the words alone are enough. A stop is final only if
    Prism says it, but nobody is connected after this one either."""
    return Heard(
        read=False,
        emergency=last_net.may_be_an_emergency(said),
        may_stop=last_net.may_be_a_stop(said),
    )
