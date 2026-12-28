"""What the API and the worker agree on about a call's LiveKit room.

The room's metadata carries the call's live state. Only our servers can write it. The relative's
page can read it, so it never holds anything private from them. Results go to the database.
"""

import json
import time
from dataclasses import asdict, dataclass
from enum import StrEnum

RELATIVE = "relative"
HOST = "host"
ANSWER_TOPIC = "host-answer"
DECLINE = b"decline"
NO_TRANSLATION = b"no-translation"  # either of them can send this
WAITING = "waiting"  # the state before the AI is there. The flow knows the others
ACTOR = "actor"  # sent along with the AI when another one plays the person who is called
CAPTION_TOPIC = "caption"  # from the interpreter, to one person: what the other one said


def room_name(call_id: str) -> str:
    return f"call-{call_id}"


def call_id(room: str) -> str:
    return room.removeprefix("call-")


@dataclass(frozen=True)
class CallStatus:
    state: str
    outcome: str | None = None
    note: str | None = None  # when they asked to be called back, in their own words
    join_by: float | None = None  # Unix time the join prompt closes
    acted: bool = False  # the AI plays the person who was called too, so it stays with the user

    def dump(self) -> str:
        values = asdict(self)
        if not self.acted:  # a server that doesn't know this field yet couldn't read it
            del values["acted"]
        return json.dumps(values, ensure_ascii=False)

    @classmethod
    def load(cls, metadata: str) -> "CallStatus | None":
        return cls(**json.loads(metadata)) if metadata else None


# --- a family call: up to twelve people, each in their own language

FAMILY_TOPIC = "family"  # what the AI tells the pages there, and the pages the AI
_FAMILY = "family-"


def family_room(call_id: object) -> str:
    return f"{_FAMILY}{call_id}"


def family_call_id(room: str) -> str | None:
    """None for the room of any other call."""
    return room.removeprefix(_FAMILY) if room.startswith(_FAMILY) else None


def language_track(language: str) -> str:
    """What the others say, in this language, and the AI's lines for everyone who speaks it. One for
    each pair of people would be 120 for twelve: LiveKit's library took more than ten seconds for
    them, and half of them failed."""
    return f"t:{language}"


def greeting_track(identity: str) -> str:
    """Only while the AI greets one person who came in later."""
    return f"a:{identity}"


class FamilyState(StrEnum):
    TALKING = "talking"  # the AI translates
    TOGETHER_ONLY = "together_only"  # everybody hears everybody's own voice


class FamilyNote(StrEnum):
    """Why nobody translates, or not everything."""

    NO_PLACE = "no_place"  # for the AI, or it was used too often today
    STOPPED = "stopped"  # someone sent it away
    REST = "rest"  # its time is used up
    FAILED = "failed"
    ONE_LANGUAGE = "one_language"  # everyone speaks the same
    EMPTY = "empty"  # everyone had gone
    BREAK = "break"  # it can't keep up, and comes back by itself
    CAPTIONS = "captions"  # some of it is only written


@dataclass(frozen=True)
class FamilyStatus:
    """The metadata of its room. Everyone in it can read this."""

    state: FamilyState = FamilyState.TOGETHER_ONLY
    ai: bool = False
    note: FamilyNote | None = None
    help: str | None = None  # who may need it
    until: float = 0  # Unix time. If the AI breaks down, its place is free again then
    direct: tuple[
        str, ...
    ] = ()  # who isn't translated right now, so everyone hears their own voice

    @property
    def has_ai(self) -> bool:
        return self.ai and self.until > time.time()

    def dump(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def load(cls, metadata: str) -> "FamilyStatus":
        if not metadata:
            return cls()
        values = json.loads(metadata)
        return cls(**values | {"direct": tuple(values.get("direct", ()))})
