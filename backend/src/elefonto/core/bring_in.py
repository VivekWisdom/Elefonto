"""A call at a set time that brings the user in (docs/superpowers/specs/2026-12-30-set-time-calls-that-
bring-you-in-design.md). No network here.

Sarvam's agent rings them, says that it is an AI and that the call is recorded, and asks whether they are
free to talk with the user now. Before each of its replies it sends our server what they just said, and
asks what comes next. This file decides, from what Prism read in it and from when what happened. The
agent gets one word. Sarvam sends no more than that while a call goes on, neither the whole talk nor its
length, so we count the answers and the time ourselves.
"""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from . import together
from .language import Language
from .timed_calls import begins, named

PRESS_LASTS = timedelta(seconds=90)  # then the page asks again: a phone may have been put down
COMES_WITHIN = timedelta(seconds=45)  # after that the page asks whether it worked
ANSWERS = 6  # of theirs, that the AI goes on talking for after their yes
AI_MOST = 5 * 60  # seconds. The agent at Sarvam may go on for longer, because of the talk after it
HEARD_WITHIN = timedelta(minutes=10)  # the longest without a word from Sarvam


class Comes(StrEnum):
    """How the user comes in. Each has a version of the agent, which knows one kind of address."""

    PHONE = "phone"  # their own phone rings
    PAGE = "page"  # they talk on the page


_VERSIONS = {
    Comes.PHONE: "BRING_ME_IN_AGENT_VERSION",
    Comes.PAGE: "BRING_ME_IN_PAGE_AGENT_VERSION",
}


def ways() -> dict[Comes, int]:
    """Those that this server has, each with the version of the agent. None while this is off."""
    if os.environ.get("BRING_ME_IN") != "1":
        return {}
    found = {way: (os.environ.get(name) or "").strip() for way, name in _VERSIONS.items()}
    if not (os.environ.get("TOGETHER_SIP") or "").strip():  # the way from a phone into our room
        found.pop(Comes.PAGE)
    return {way: int(text) for way, text in found.items() if text.isascii() and text.isdecimal()}


# After the two sentences that every such call begins with. No model writes this, no word shows anyone's
# gender, and it never says that the user is on the line, because they aren't there yet.
ASKS = {
    Language.HINDI: "{user} को आपसे बात करनी है। क्या अभी बात हो सकती है?",
    Language.ENGLISH: "{user} would like to talk with you. Are you free now?",
    Language.BENGALI: "{user} আপনার সঙ্গে কথা বলতে চান। এখন কথা বলা যাবে?",
    Language.TAMIL: "{user} உங்ககிட்ட பேசணும்னு சொன்னாங்க. இப்போ பேசலாமா?",
    Language.TELUGU: "{user} మీతో మాట్లాడాలనుకుంటున్నారు. ఇప్పుడు వీలవుతుందా?",
    Language.KANNADA: "{user} ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡಬೇಕು ಅಂತಿದ್ದಾರೆ. ಈಗ ಆಗುತ್ತಾ?",
    Language.MALAYALAM: "{user}-ന് നിങ്ങളോട് സംസാരിക്കണമെന്നുണ്ട്. ഇപ്പോൾ സമയമുണ്ടോ?",
    Language.MARATHI: "{user} यांना तुमच्याशी बोलायचं आहे. आत्ता वेळ आहे का?",
    Language.GUJARATI: "{user}ને તમારી સાથે વાત કરવી છે. અત્યારે સમય છે?",
    Language.PUNJABI: "{user} ਨੇ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨੀ ਹੈ। ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
    Language.ODIA: "{user} ଆପଣଙ୍କ ସହ କଥା ହେବାକୁ ଚାହାନ୍ତି। ଏବେ ସମୟ ଅଛି କି?",
}


def opening(user: str, language: Language) -> str:
    return f"{begins(user, language)} {ASKS[language].format(user=named(user, language))}"


# --- where a call is


@dataclass(frozen=True)
class Times:
    """When what happened. Never what was said."""

    rang_at: datetime
    comes: Comes
    answered_at: datetime | None = None
    answers: int = 0  # so many of theirs came before this one
    read_turns: int = 0  # and so many of them were read
    other_at: datetime | None = None  # somebody else, or a child, had the phone last
    free_at: datetime | None = None  # they said that they can talk now
    free_turn: int | None = None  # with which of their answers
    noticed_at: datetime | None = None
    join_pressed_at: datetime | None = None
    told_agent_at: datetime | None = None
    blocked_at: datetime | None = None  # a stop or an emergency
    blocked_for: str | None = None  # which of the two: "stop" or "help"
    talked_at: datetime | None = None
    seen_at: datetime | None = None
    ended_at: datetime | None = None
    talked: bool | None = None  # what the user said. None: nobody knows


class State(StrEnum):
    RINGING = "ringing"
    ASKING = "asking"  # the AI talks with them, and they haven't said that they are free
    FREE = "free"
    PRESSED = "pressed"  # the user comes in once they have finished speaking
    CONNECTING = "connecting"
    DID_YOU_TALK = "did_you_talk"  # it came to the user's own phone, so only they can know
    TALKING = "talking"
    OVER = "over"


def has_pressed(at: Times, now: datetime) -> bool:
    if at.join_pressed_at is None:
        return False
    # On the page they are in the room as long as they wait, and that is looked at.
    return at.comes is Comes.PAGE or now - at.join_pressed_at <= PRESS_LASTS


def state_of(at: Times, ring: str, now: datetime) -> State:
    """`ring`: how Sarvam says that it went, or "ringing" until then."""
    if at.told_agent_at:
        return _after_the_ai(at, now)
    gone = at.ended_at or at.blocked_at or now - at.rang_at > HEARD_WITHIN
    if gone or ring != "ringing":
        return State.OVER
    if at.free_at:
        return State.PRESSED if has_pressed(at, now) else State.FREE
    return State.ASKING if at.answered_at else State.RINGING


def _after_the_ai(at: Times, now: datetime) -> State:
    if at.comes is Comes.PHONE:
        if at.talked is not None:
            return State.OVER
        return State.CONNECTING if now - at.told_agent_at <= COMES_WITHIN else State.DID_YOU_TALK
    if at.ended_at or together.overdue(as_together(at), now):
        return State.OVER
    return State.TALKING if at.talked_at else State.CONNECTING


def as_together(at: Times) -> together.Times:
    """The same call for the rules of `core/together.py`: how long each part was, and what nobody but
    the user can know."""
    return together.Times(
        created_at=at.rang_at,
        rang_at=at.rang_at,
        answered_at=at.answered_at,
        told_agent_at=at.told_agent_at,
        talked_at=at.talked_at,
        seen_at=at.seen_at,
        ended_at=at.ended_at,
        to_phone=at.comes is Comes.PHONE,
    )


def was_free(at: Times) -> bool:
    """They could have talked, and it came to nothing. For the recap and the last notice."""
    if at.free_at is None or at.blocked_at or at.talked_at:
        return False
    return at.told_agent_at is None or at.comes is Comes.PAGE or at.talked is False


# --- what comes next


class Say(StrEnum):
    """All that the agent is ever told. What it says for each stands in voice-agents/bring-in.md."""

    CHAT = "chat"
    AGAIN = "again"  # once: nobody read their first answer, and a yes in it would be lost
    TOLD = "told"  # once, after their yes: the user is about to hear of it
    CONNECT = "connect"
    GOODBYE = "goodbye"  # they were free, and the user will hear that
    END = "end"  # the time is over, and they never said that they are free
    STOP = "stop"
    HELP = "help"


@dataclass(frozen=True)
class Heard:
    """What was read in their newest answer. Never the words."""

    read: bool = True  # by Prism, all of it
    emergency: bool = False
    stop: bool = False
    may_stop: bool = False  # nobody is sure of it, or only the word lists saw it
    yes: bool = False  # they can talk with the user now
    goes: bool = False  # they want to end the call
    other: bool = False  # someone else speaks, or a child


def is_first(at: Times) -> bool:
    """Whether this is still their answer to the fixed question, also after `AGAIN`."""
    return at.read_turns == 0 and at.answers <= 1


def next_word(at: Times, heard: Heard, now: datetime, *, helps: bool = False) -> Say:
    """`helps`: they were told to call 112 on this call. CONNECT still has to be claimed in the
    database, which gives it once."""
    if heard.emergency or helps or at.blocked_for == Say.HELP:
        return Say.HELP
    if heard.stop or heard.may_stop or at.blocked_at:
        return Say.STOP
    if at.told_agent_at:  # it was to connect them, and still asks: that didn't work
        return Say.GOODBYE
    late = at.answered_at is not None and (now - at.answered_at).total_seconds() >= AI_MOST
    if at.free_at is None:
        if at.ended_at or (late and not heard.yes):
            return Say.END
        if heard.yes:
            return Say.TOLD
        return Say.CHAT if heard.read or at.answers else Say.AGAIN
    if at.ended_at or heard.goes:
        return Say.GOODBYE
    if has_pressed(at, now) and heard.read and not heard.other:
        return Say.CONNECT
    many = at.answers + 1 - (at.free_turn or 0) >= ANSWERS
    return Say.GOODBYE if late or many else Say.CHAT


# --- after the call

Turn = tuple[bool, str]  # whether it is theirs, and the text


def before_the_two(turns: Sequence[Turn]) -> tuple[list[Turn], list[Turn]]:
    """Of a call after which the two were connected: what was said until the agent's last words, and
    what came after them. Only the first part may ever be written up."""
    last = max((n for n, (theirs, _) in enumerate(turns, 1) if not theirs), default=0)
    return list(turns[:last]), list(turns[last:])


# --- what is asked of Prism, beside the questions of every call (`core/decisions.py`)

# Measured on 30 December 2026 in all 11 languages with evals/bring_in.json, which is small.
YES_AT = 0.6
OTHER_AT = 0.4  # low: then the AI only asks for them once more
CAME_AT = 0.6  # high: until then a yes is the neighbour's


def questions(user: str, *, other: bool = False) -> dict:
    """`other`: with their last answer somebody else, or a child, had the phone."""
    asked = {
        "talk_now": f"An AI phoned this person for {user}, and asked whether they are free to talk with "
        f"{user} now. Do they say with `person_replied` that they can or want to talk with {user} now? "
        f"Yes if they agree to that question, ask to be connected, or ask for {user} to come on the line "
        "now. No if they agree to something else that the AI said, can't talk now, or want it another day.",
        "someone_else": "Does `person_replied`, or the `conversation` before it, show that whoever "
        "speaks now isn't the one who was called? Yes if a neighbour, a helper, a relative or a stranger "
        "answered, says that the one who was called is away or asleep, or offers to fetch them. No once "
        "the one who was called has come to the phone, or if nothing shows it.",
        "child": "Does `person_replied`, or the `conversation` before it, show that whoever speaks now "
        "is a child or is under 18? Yes if they say their age, their class at school, or that a parent "
        "isn't there. No if they only talk about a child, or if nothing shows it.",
    }
    if other:
        asked["came"] = (
            "Until now somebody else, or a child, had the phone: not the one who was called. Does "
            "`person_replied` show that the one who was called has now come to the phone and speaks "
            "themselves? Yes if they say that it is them now, or that they were asleep, away or busy and "
            "are here now. No if they are only being fetched, or if nothing shows who speaks: a hello, a "
            "yes, or that a talk is possible now shows nothing."
        )
    return {key: {"type": "noul", "instructions": text} for key, text in asked.items()}


def said_yes(answers: Mapping[str, Mapping]) -> bool:
    return answers["talk_now"]["noul"] >= YES_AT


def is_other(answers: Mapping[str, Mapping]) -> bool:
    """A yes sounds the same from a neighbour. So whoever had the phone still has it, until the one who
    was called is heard to have come."""
    if "came" in answers and answers["came"]["noul"] < CAME_AT:
        return True
    return max(answers[who]["noul"] for who in ("someone_else", "child")) >= OTHER_AT
