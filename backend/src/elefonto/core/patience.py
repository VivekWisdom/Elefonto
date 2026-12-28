"""How long the AI stays quiet after someone stops speaking. No network here.

One silence for everything is either slow for those who have finished, or too short for those who are
looking for a word. With `QUICK_REPLIES=1` Saaras hands over the words after a short silence, a reply
is prepared, and how long it is held back depends on what was said. If they go on meanwhile, nobody
hears that reply, and what they say next is part of the same turn.

Whoever needs patience keeps the old waits: `core/age.py`.
"""

import os

from . import decisions
from .age import AgeGroup
from .flow import Event, State
from .rules import Person

SHORT_MS = 250  # of silence, until Saaras hands over the words

# Seconds since their voice was last heard, until the turn is over. They hear the reply about a quarter
# of a second later. It is prepared meanwhile, which takes about 0.9 s. With the old waits it was heard
# after 1.4 s, or 2.7 s if they had stopped in the middle of a sentence.
SAFETY = (
    0.5  # as long as the old silence, so that half a sentence is no more often taken for a stop
)
BEFORE_A_LINE = 0.75  # fixed lines are ready at once, so this is how long they took before
CLEAR = 0.9  # they have finished
UNSURE = 1.15
TELLING = 1.5  # there is probably more to come
BROKEN_OFF = 2.45

# Prism's answers (core/decisions.py). Set from Hindi, English and Bengali in evals/pauses.json.
WHOLE = 0.3  # up to here nothing speaks for more to come
MORE = 0.45

# Someone who goes on this soon after a quick reply was let go hadn't finished.
WENT_ON_WITHIN = 1.0
MISJUDGED = 2  # so often, and this call has no quick replies any more
FORGIVEN = 0.1  # of one such mistake, by every quick reply that came at the right time


def is_on() -> bool:
    return os.environ.get("QUICK_REPLIES") == "1"


def may_be_quick(person: Person) -> bool:
    """Not for those who asked for more time, nor for older people: they pause more."""
    slow = person.wait_longer or person.speak_slower
    return is_on() and not slow and person.age_group not in (AgeGroup.OLDER, AgeGroup.OLDEST)


def quiet_for(
    state: State,
    said: str,
    event: Event | None,
    unfinished: float | None,
    more: float | None,
    *,
    hurried: bool = True,
) -> float:
    """Seconds of silence that this turn needs. None: Prism didn't say, so it is never a short one.
    `hurried`: False for someone who went on too often after we thought that they had finished."""
    if event in (Event.STOP, Event.EMERGENCY) or state is State.ENDED:
        return SAFETY
    if state is not State.COMPANION or event is Event.WANTS_TO_GO:
        return BEFORE_A_LINE
    if unfinished is None or more is None:
        return UNSURE
    if unfinished >= decisions.UNFINISHED:
        return BROKEN_OFF
    if more >= MORE:
        return TELLING
    # "Yes" or "no" alone is often followed by the rest.
    whole = len(said.split()) > 1 and max(unfinished, more) < WHOLE
    return CLEAR if whole and hurried else UNSURE
