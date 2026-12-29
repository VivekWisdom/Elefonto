"""What has to be written for each language a call can be in. One file per language beside this."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from ..flow import Line


class Style(StrEnum):
    """In the order we try them when the chosen one has no voice."""

    WARM = "warm"
    NEUTRAL = "neutral"
    HAPPY = "happy"
    EXPRESSIVE = "expressive"
    SAD = "sad"


@dataclass(frozen=True)
class Opening:
    """How calls open. Wording avoids gendered verbs, because we don't know anyone's gender."""

    # The disclosure is the same in every style, and comes before anything else but the greeting.
    disclosure: str
    question: str
    greeting: str
    greetings: Mapping[Style, str]  # where a style has its own


@dataclass(frozen=True)
class Intro:
    """How she takes over when the user can't join."""

    start: str  # says that she is an AI
    tells: str  # that she passes on a message
    writes: str  # instead of that, when the user keeps the words of chats
    question: str


@dataclass(frozen=True)
class Chat:
    """What the companion's instructions say about one language. The rules are the same in all."""

    language: str
    style: str
    address: str
    herself: str
    thinks_back: str  # to someone making kheer, whose grandson comes on Sunday
    not_an_assistant: str  # her answer to someone hungry and making Maggi
    keeps_a_secret: str  # her answer about money trouble, when a sister is visiting


@dataclass(frozen=True)
class Notes:
    """What the recap's prompts say about the language of the talk. Notes are always in English."""

    translate: str
    days: str  # words that are easy to get wrong
    hours: str


@dataclass(frozen=True)
class Examples:
    """Words that help Prism."""

    breaking_off: str
    mood: str
    listening: str
    stop: str = ""  # Hindi needs none


class Answer(StrEnum):
    """What the AI says on Today, once it has been told something (`core/answers.py`)."""

    # What was done. The server looks first whether it is so.
    SAVED = "saved"  # a reminder
    PUT_ASIDE = "put_aside"  # not today
    TAKEN_BACK = "taken_back"  # what he had done, or a reminder
    DIDNT_SAVE = "didnt_save"
    # Questions. A press answers them, and a spoken yes only the one about a call.
    CALL = "call"
    TALKED = "talked"
    NOT_TODAY = "not_today"
    SUGGEST = "suggest"
    WHICH = "which"  # more than one has this name
    WHO = "who"
    IS_IT = "is_it"
    WHICH_DAY = "which_day"
    WHAT_TIME = "what_time"
    CHECK = "check"  # the form is filled in, but something in it isn't certain
    # The rest is on the screen.
    CANNOT_CALL = "cannot_call"
    ON_SCREEN = "on_screen"  # a recap too: it is never read aloud
    BY_HAND = "by_hand"
    NOT_HERE = "not_here"
    UNKNOWN = "unknown"
    ONE_THING = "one_thing"
    MISSED = "missed"
    NO_YES = "no_yes"
    DANGER = "danger"  # never says that help is coming


@dataclass(frozen=True)
class Answers:
    """Only a name, a day and a time are filled in. At most ten words apart from the name, and
    nothing that shows whether anyone is a man or a woman. `{person:-നെ|-യെ}` adds an ending that
    depends on how the name ends: after a consonant, and after a vowel."""

    lines: Mapping[Answer, str]
    today: str
    tomorrow: str  # with "{day}" where the word also means yesterday: "कल रविवार"
    days: str  # Monday to Sunday, as in "on Sunday, call Mammi"
    months: str
    date: str
    parts: Mapping[int, str]  # of the day, by the hour they begin at. Earlier is the last one
    hour: str  # "6 PM"
    minutes: str  # "6:30 PM"
    yes: str  # each of these is a clear yes by itself
    beside_yes: str  # may stand beside one: "yes, call her now". Alone it says nothing
    do_it: str  # a yes in other words, such as "okay" or "go ahead", with a comma between them
    one_o_clock: str = ""  # only if it isn't `hour`: "1 గంటకు" is one, "2 గంటలకు" are two


@dataclass(frozen=True)
class CallWords:
    companion: str  # her name
    before_message: str  # said by her before a message in the user's cloned voice; never skipped
    opening: Opening
    lines: Mapping[Line, str]  # spoken by the companion, never in the cloned voice
    intro: Intro
    chat: Chat
    notes: Notes
    examples: Examples
    answers: Answers
