"""One sentence for the elephant: written down, checked for danger, then read by plain code.

The recording goes to Sarvam and nowhere else, and the words are never logged.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sarvamai import AsyncSarvamAI

from ..core import incoming, tell
from ..core.language import Language
from ..core.rules import Person
from ..core.tell import Outcome, Understood
from . import dictate, prism

CHECK_SECONDS = 4  # the user waits, but danger must not be missed


@dataclass(frozen=True)
class Answer:
    said: str  # empty if nobody spoke
    found: Understood
    checked: bool  # whether we could tell if someone is in danger


async def listen(
    sarvam: AsyncSarvamAI, clip: bytes, people: Sequence[Person], now: datetime, usual: Language
) -> Answer:
    """`people` are from `who_may_be_meant`, `now` is the user's local time, and `usual` is the
    language of their screens. They may speak any other: Dictate finds out which."""
    offered = tell.offered(people)
    names = [person.name for person in offered]
    written = await dictate.write_down(clip, names, tell.form_rules(offered, now))
    if not written.text:
        return Answer("", Understood(Outcome.MISSED), checked=False)
    language = incoming.language_of(written.text, usual)
    state = prism.turn(written.text, language)
    answers = await prism.ask_safely(CHECK_SECONDS, sarvam, tell.DANGER, state)
    danger = tell.in_danger(answers, written.form)
    if danger:
        return Answer(written.text, Understood(Outcome.DANGER), checked=True)  # and nothing else
    found = tell.understand(written.form, written.text, written.heard, people, now)
    return Answer(written.text, found, checked=danger is not None)
