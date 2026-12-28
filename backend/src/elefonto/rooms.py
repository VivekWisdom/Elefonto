"""What the API and the worker agree on about a call's LiveKit room.

The room's metadata carries the call's live state. Only our servers can write it. The relative's
page can read it, so it never holds anything private from them. Results go to the database.
"""

import json
from dataclasses import asdict, dataclass, fields

RELATIVE = "relative"
HOST = "host"
ANSWER_TOPIC = "host-answer"
DECLINE = b"decline"
NO_TRANSLATION = b"no-translation"  # either of them can send this
WAITING = "waiting"  # the state before the AI is there. The flow knows the others
# What is sent along with the AI. A worker that doesn't know TRIAL takes the call like any other.
ACTOR = "actor"  # another AI plays the person who is called, which is always a call to try the app
TRIAL = "trial"  # a call to try the app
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
    trial: bool = False  # only to try the app, so it may take only some of the AI's places

    def dump(self) -> str:
        values = asdict(self)
        for late in ("acted", "trial"):  # a server from before these fields couldn't read them
            if not values[late]:
                del values[late]
        return json.dumps(values, ensure_ascii=False)

    @classmethod
    def load(cls, metadata: str) -> "CallStatus | None":
        if not metadata:
            return None
        known = {field.name for field in fields(cls)}  # a newer server may have written more
        return cls(**{name: value for name, value in json.loads(metadata).items() if name in known})
