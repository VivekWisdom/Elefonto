"""Press Call, their ordinary phone rings, and the two talk. No network here.

Sarvam's agent rings them, says that it is an AI and that the call is recorded, and asks whether they can
talk now. Only after their yes, and only while the user is still there, it puts them through. Once the
two talk no AI is on the call.
"""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .language import Language
from .rules import Person
from .timed_calls import begins, named

A_DAY = 3  # times that one person's phone may ring for this. Nobody is rung again by itself
RINGS_WITHIN = timedelta(minutes=2)  # after the page is there. Then a new press is needed
HEARD_WITHIN = timedelta(
    minutes=10
)  # the longest the agent may talk, and the time until we are told
COMES_WITHIN = timedelta(seconds=60)  # from their yes until the two are together
HANDS_OVER = timedelta(seconds=15)  # so long the agent may still speak after it was told
AWAY_FOR = timedelta(seconds=45)  # without a word from the page, the user has gone
LONGEST = timedelta(hours=1)  # so that a line left open can't cost for ever
_DIGITS = 15  # as many as a phone number may have, so that no provider on the way refuses it


class NoTogether(StrEnum):
    """Reasons that only this kind of call has."""

    HAS_ACCOUNT = "has_account"  # they are rung in the app, as they agreed to there
    ENOUGH_TODAY = "rang_enough"
    STILL_RINGING = "still_ringing"
    OTHER_COUNTRY = "other_country"


class State(StrEnum):
    WAITING = "waiting"
    RINGING = "ringing"
    ASKING = "asking"  # they picked up, and the AI speaks with them
    COMING = "coming"  # they said yes, and are being put through
    TALKING = "talking"
    ENDED = "ended"


class Outcome(StrEnum):
    TALKED = "talked"
    MESSAGE = "message"  # they couldn't talk, and said something for the user
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    FAILED = "failed"
    NO_TALK = "no_talk"  # they picked up, and it came to nothing
    # They were put through to the user's own phone, where nobody but the two can know whether they
    # talked. In the database the outcome stays empty, until the user has said it.
    UNKNOWN = "unknown"


# After the two sentences that every such call begins with (`timed_calls.OPENING`): what it is, whom it
# calls for, and that it is recorded. No model writes this, and no word shows anyone's gender.
ASKS = {
    Language.HINDI: "{user} लाइन पर हैं। क्या अभी बात हो सकती है?",
    Language.ENGLISH: "{user} is on the line. Can you talk now?",
    Language.BENGALI: "{user} লাইনে আছেন। এখন কথা বলা যাবে?",
    Language.TAMIL: "{user} லைன்ல இருக்காங்க. இப்போ பேசலாமா?",
    Language.TELUGU: "{user} లైన్‌లో ఉన్నారు. ఇప్పుడు మాట్లాడవచ్చా?",
    Language.KANNADA: "{user} ಲೈನ್‌ನಲ್ಲಿದ್ದಾರೆ. ಈಗ ಮಾತಾಡಬಹುದಾ?",
    Language.MALAYALAM: "{user} ലൈനിലുണ്ട്. ഇപ്പോൾ സംസാരിക്കാമോ?",
    Language.MARATHI: "{user} लाइनवर आहेत. आत्ता बोलता येईल का?",
    Language.GUJARATI: "{user} લાઇન પર છે. અત્યારે વાત થઈ શકશે?",
    Language.PUNJABI: "{user} ਲਾਈਨ 'ਤੇ ਹਨ। ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
    Language.ODIA: "{user} ଲାଇନରେ ଅଛନ୍ତି। ଏବେ କଥା ହୋଇପାରିବ କି?",
}


def opening(user: str, language: Language) -> str:
    return f"{begins(user, language)} {ASKS[language].format(user=named(user, language))}"


def new_code() -> str:
    """Names the room, and is dialled like a number. Nobody can guess it while a call goes on."""
    return str(secrets.randbelow(9 * 10 ** (_DIGITS - 1)) + 10 ** (_DIGITS - 1))


def address(code: str, bridge: str) -> str:
    return f"sip:{code}@{bridge}"


@dataclass(frozen=True)
class Times:
    """When what happened."""

    created_at: datetime
    rang_at: datetime | None = None
    answered_at: datetime | None = None
    told_agent_at: datetime | None = None
    talked_at: datetime | None = None
    seen_at: datetime | None = None
    ended_at: datetime | None = None
    to_phone: bool = False  # the user's own, so neither of them ever comes into the room


def is_handed_over(at: Times) -> bool:
    """To the user's own phone. From then on nobody tells us anything but Sarvam, once it is over."""
    return at.to_phone and at.told_agent_at is not None


def asks_the_user(at: Times, talked: datetime | None, now: datetime) -> bool:
    """Whether to ask "Did you two talk?". `talked`: when they last did, as far as we know."""
    if not is_handed_over(at) or now - at.told_agent_at <= COMES_WITHIN:
        return False
    return talked is None or talked < at.told_agent_at


def state_of(at: Times) -> State:
    if at.ended_at:
        return State.ENDED
    if at.talked_at:
        return State.TALKING
    if at.told_agent_at:
        return State.COMING
    if at.answered_at:
        return State.ASKING
    return State.RINGING if at.rang_at else State.WAITING


def overdue(at: Times, now: datetime) -> Outcome | None:
    """How a call ended that nobody told us the end of. None: it may still go on."""
    state = state_of(at)
    if state is State.ENDED:
        return None
    if state is State.TALKING:
        gone = now - max(at.seen_at or at.talked_at, at.talked_at) > AWAY_FOR
        return Outcome.TALKED if gone or now - at.talked_at > LONGEST else None
    if state is State.COMING:
        nothing = Outcome.UNKNOWN if at.to_phone else Outcome.NO_TALK
        return nothing if now - at.told_agent_at > COMES_WITHIN else None
    if state is State.WAITING:
        return Outcome.FAILED if now - at.created_at > RINGS_WITHIN else None
    return Outcome.FAILED if now - at.rang_at > HEARD_WITHIN else None


def is_unclear(at: Times, checked_at: datetime | None, now: datetime) -> bool:
    """Somebody may have picked up, and nobody knows whether they asked us to stop."""
    return bool(at.rang_at) and checked_at is None and now - at.rang_at > HEARD_WITHIN


def seconds(at: Times, told: float | None) -> tuple[float, float]:
    """How long the AI was on the line, and how long the two talked. `told` is Sarvam's length of the
    call, and whether that includes the talk isn't known, so it counts only when there was none, or
    on the user's own phone, where it is all that anybody knows."""
    if not at.told_agent_at:
        return max(told or 0, 0), 0
    if at.to_phone:
        return _on_their_own_phones(at, told)
    began = at.answered_at or at.rang_at or at.told_agent_at
    talk = (at.ended_at - at.talked_at).total_seconds() if at.talked_at and at.ended_at else 0
    return max((at.told_agent_at - began).total_seconds(), 0), max(talk, 0)


def _on_their_own_phones(at: Times, told: float | None) -> tuple[float, float]:
    """Never a guess: without a length from Sarvam only the AI's part counts, as far as we saw it."""
    if told is None:
        if not at.answered_at:
            return 0, 0
        return max((at.told_agent_at - at.answered_at).total_seconds(), 0), 0
    began = at.answered_at or at.rang_at or at.told_agent_at
    agent = max((at.told_agent_at - began).total_seconds(), 0)
    talk = told - agent
    return (agent, talk) if talk > HANDS_OVER.total_seconds() else (max(told, 0), 0)


def why_not_again(
    person: Person, rung: int, last: Times | None, now: datetime
) -> NoTogether | None:
    """`rung`: how often their phone rang for this since yesterday."""
    if person.linked_user_id is not None:
        return NoTogether.HAS_ACCOUNT
    going = last and last.rang_at and state_of(last) is not State.ENDED
    if going and not overdue(last, now):
        return NoTogether.STILL_RINGING
    return NoTogether.ENOUGH_TODAY if rung >= A_DAY else None
