"""What the API and the worker agree on about a call's LiveKit room.

The room's metadata carries the call's live state. Only our servers can write it. The relative's
page can read it, so it never holds anything private from them. Results go to the database.
"""

import json
import time
from dataclasses import asdict, dataclass, fields
from enum import StrEnum

RELATIVE = "relative"
HOST = "host"
ANSWER_TOPIC = "host-answer"
DECLINE = b"decline"
NO_TRANSLATION = b"no-translation"  # either of them can send this
WATCHING = b"watching"  # the user has the page of this call in front of them right now
WAITING = "waiting"  # the state before the AI is there. The flow knows the others
# Only when their ordinary phone is rung, and before anyone has picked up.
READY = "ready"  # the AI is there with its first lines, so the phone may ring now
RINGING = "ringing"
# What is sent along with the AI. A worker that doesn't know TRIAL takes the call like any other.
ACTOR = "actor"  # another AI plays the person who is called, which is always a call to try the app
TRIAL = "trial"  # a call to try the app
CAPTION_TOPIC = "caption"  # from the interpreter, to one person: what the other one said

# A live talk with the elephant has a room of its own, for the user and the AI.
SPEAKER = "speaker"
WITH = "with"  # the prefix in the bridge's rule (scripts/phone_bridge.py)
ELEPHANT_TOPIC = "elephant"  # from him to the page: what he asks, did and opens


def elephants_room(talk_id: str) -> str:
    return f"elephant-{talk_id}"


def is_elephants(room: str) -> bool:
    return room.startswith("elephant-")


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
    trial: bool = False  # only to try the app, so it takes only some of the AI's places
    notice: bool = False  # the user was told outside the page of this call that they are free

    def dump(self) -> str:
        values = asdict(self)
        for late in (
            "acted",
            "trial",
            "notice",
        ):  # a server from before these fields couldn't read them
            if not values[late]:
                del values[late]
        return json.dumps(values, ensure_ascii=False)

    @classmethod
    def load(cls, metadata: str) -> "CallStatus | None":
        if not metadata:
            return None
        known = {field.name for field in fields(cls)}  # a newer server may have written more
        return cls(**{name: value for name, value in json.loads(metadata).items() if name in known})


def waiting_room(code: str) -> str:
    """Where the user waits for somebody who comes by phone. LiveKit's phone bridge finds it by itself:
    its rule puts whoever dials a code into the room with the prefix `with`, a line and that code."""
    return f"{WITH}_{code}"


def code_of(room: str) -> str | None:
    """None for the room of any other call."""
    return room.removeprefix(f"{WITH}_") if room.startswith(f"{WITH}_") else None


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
    # Who isn't translated right now, so everyone hears their own voice.
    direct: tuple[str, ...] = ()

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
