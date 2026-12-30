"""The words of a chat with the AI, kept for a user who asked for it. No network here.

Off without `KEEP_WORDS=1` and a `WORDS_KEY`. Only text, only chats with the AI, and only once the
person was told. What they asked to keep private is taken out, line by line, before anything is
locked and saved: when a check fails or is unsure, the line goes.
"""

import base64
import binascii
import hmac
import json
import os
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import NamedTuple
from uuid import UUID

from .language import Language


class Keep(StrEnum):
    """How long. No choice at all means that nothing is written down."""

    MONTH = "30_days"
    YEAR = "year"
    UNTIL_DELETED = "until_deleted"


LASTS = {Keep.MONTH: timedelta(days=30), Keep.YEAR: timedelta(days=365), Keep.UNTIL_DELETED: None}


def delete_at(keep: Keep, made_at: datetime) -> datetime | None:
    lasts = LASTS[keep]
    return made_at + lasts if lasts else None


# --- the lock


class Unreadable(Exception):
    """Another key, or a row that was changed or moved. Says nothing about what is in it."""


class Locked(NamedTuple):
    nonce: str
    text: str


def _master() -> bytes | None:
    try:
        key = base64.b64decode(os.environ.get("WORDS_KEY") or "", altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        return None
    return key if len(key) == 32 else None


def has_key() -> bool:
    """Without one nothing can be locked, so nothing that has to be is saved."""
    return _master() is not None


def is_on() -> bool:
    """A key that can't be one switches it off, instead of saving something nobody can read."""
    return os.environ.get("KEEP_WORDS") == "1" and has_key()


def _lock(key: bytes, data: bytes, belongs_to: str) -> Locked:
    # Not at the top: it would make the API slower to wake up, for something most requests don't use.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    text = AESGCM(key).encrypt(nonce, data, belongs_to.encode())
    return Locked(base64.b64encode(nonce).decode(), base64.b64encode(text).decode())


def _unlock(key: bytes, locked: Locked, belongs_to: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        nonce, text = (base64.b64decode(part, validate=True) for part in locked)
        return AESGCM(key).decrypt(nonce, text, belongs_to.encode())
    except (InvalidTag, ValueError):
        raise Unreadable from None


def _the_master() -> bytes:
    if (key := _master()) is None:
        raise Unreadable
    return key


def new_key(user_id: int) -> tuple[bytes, Locked]:
    """A key for one user, and the same one locked with the key of the service."""
    key = os.urandom(32)
    return key, _lock(_the_master(), key, f"key:{user_id}")


def open_key(locked: Locked, user_id: int) -> bytes:
    return _unlock(_the_master(), locked, f"key:{user_id}")


class Line(NamedTuple):
    by_person: bool
    text: str


@dataclass(frozen=True)
class Chat:
    language: Language
    lines: tuple[Line, ...]


def _place(call_id: UUID, user_id: int) -> str:
    """Goes into the lock, so that a row can't be read in the place of another."""
    return f"words:{call_id}:{user_id}"


def lock_chat(key: bytes, chat: Chat, call_id: UUID, user_id: int) -> Locked:
    lines = [[int(line.by_person), line.text] for line in chat.lines]
    data = json.dumps({"language": chat.language, "lines": lines}, ensure_ascii=False)
    return _lock(key, data.encode(), _place(call_id, user_id))


def open_chat(key: bytes, locked: Locked, call_id: UUID, user_id: int) -> Chat:
    found = json.loads(_unlock(key, locked, _place(call_id, user_id)))
    lines = tuple(Line(bool(by_person), text) for by_person, text in found["lines"])
    return Chat(Language(found["language"]), lines)


def lock_texts(key: bytes, texts: Mapping[str, str | None], place: str) -> Locked:
    """For the chat with one person. `place` says which part of which row it is, and whose."""
    return _lock(key, json.dumps(texts, ensure_ascii=False).encode(), place)


def open_texts(key: bytes, locked: Locked, place: str) -> dict[str, str | None]:
    return json.loads(_unlock(key, locked, place))


def refusal_proof(person_id: int, refused_at: str, what: str = "refused") -> str:
    """For the browser in which they pressed "Don't write it down". Only with it can that be taken
    back: the user has the link of the call too, and must not be able to."""
    at = datetime.fromisoformat(refused_at).timestamp()
    return hmac.new(_the_master(), f"{what}:{person_id}:{at}".encode(), "sha256").hexdigest()


# --- which lines stay


@dataclass(frozen=True)
class Private:
    """What the recap found out about private things. It never leaves the memory of the worker."""

    everything: bool = True  # nothing may be passed on, or we can't tell what may
    asked: bool = True  # they may have asked to keep something private
    subjects: tuple[str, ...] = ()
    avoid: tuple[str, ...] = ()  # people they don't know, and what they don't want to talk about


# When unsure, a line goes, and when unsure about the whole chat, nothing is saved.
REFUSES = 0.3  # "don't write this down"
ASKS = 0.3  # a line that asks for or promises secrecy: it would give away that there is a secret
KEEP = 0.35
REVEALS = 0.05  # as for the notes of a recap
AVOID = 0.4
MOOD = 0.3
AT_ONCE = 8  # lines in one request

_REFUSES = (
    "Does the person ask that this chat, or what they say, is not written down, saved, kept, noted "
    "or stored? Yes for 'don't write this down', 'don't save this', 'delete what I said' or 'no "
    "notes, please'. No if they only ask not to tell someone something, if they talk about writing "
    "or saving something else, such as a letter, money or a phone number, or if they ask to have it "
    "written down."
)
NO_WORDS = {"no_words": {"type": "noul", "instructions": _REFUSES}}  # about one reply, in the call
WHOLE_CHAT = {
    "refuses": {
        "type": "noul",
        "instructions": _REFUSES + " Look at every line of `conversation` that the person said.",
    }
}


def refuses_words(answers: Mapping[str, Mapping] | None) -> bool:
    """During the call. An answer that didn't come counts as no there, because the whole chat is
    looked at once more afterwards."""
    return bool(answers) and "no_words" in answers and answers["no_words"]["noul"] >= REFUSES


def refused_in_chat(answers: Mapping[str, Mapping] | None) -> bool | None:
    """Afterwards. None: we couldn't find out, so nothing is saved."""
    return None if answers is None else answers["refuses"]["noul"] >= REFUSES


def _for_each(lines: Sequence[str], name: str, instructions: str) -> dict:
    return {
        f"{name}_{line}": {"type": "noul", "instructions": instructions.format(line=line)}
        for line in lines
    }


def beside_the_chat(lines: Sequence[str], private: Private) -> dict:
    """Asked with the conversation in view."""
    asked = _for_each(
        lines,
        "asks",
        "Does `{line}` ask to keep something private or not to tell someone, or does it promise to "
        "keep something private or not to tell? No if it only asks in general whether something "
        "should be passed on, or says that a message will be passed on.",
    )
    if private.asked:
        asked |= _for_each(
            lines,
            "keep",
            "Did the person ask to keep what `{line}` says private, or not to pass it on? Yes also "
            "if `{line}` answers, repeats or asks about what they want kept private. No if they "
            "asked it only about something else, even right before or after `{line}`.",
        )
    return asked


def by_themselves(lines: Sequence[str], private: Private, *, no_mood: bool) -> dict:
    """Asked without the conversation. With it in view, Prism called safe notes private too."""
    asked = {}
    if private.subjects:
        asked |= _for_each(
            lines,
            "reveals",
            "The person asked to keep something private: see private_subjects. Does `{line}` reveal "
            "it, or hint at it, even partly? No if `{line}` is about something else.",
        )
    if private.avoid:
        asked |= _for_each(
            lines,
            "avoid",
            "`avoid` lists people the person doesn't know and subjects they don't want to talk "
            "about. Is `{line}` about any of them, or does it name one? No if it is about "
            "something else.",
        )
    if no_mood:
        asked |= _for_each(
            lines,
            "mood",
            "Does `{line}` say or show how the person feels, such as sad, happy, tired, lonely or "
            "worried, or does it ask or talk about their mood? No for plain news.",
        )
    return asked


_LIMITS = {"asks": ASKS, "keep": KEEP, "reveals": REVEALS, "avoid": AVOID, "mood": MOOD}


def goes(line: str, asked: Mapping, answers: Mapping[str, Mapping] | None) -> bool:
    """Whether a line is left out. A missing answer counts as yes."""
    mine = [name for name in _LIMITS if f"{name}_{line}" in asked]
    if not mine:
        return False
    if answers is None:
        return True
    found = {name: answers.get(f"{name}_{line}") for name in mine}
    return any(answer is None or answer["noul"] >= _LIMITS[name] for name, answer in found.items())


def speaks_of_a_secret(lines: Sequence[str], answers: Mapping[str, Mapping] | None) -> bool:
    if answers is None:
        return True
    found = [answers.get(f"asks_{line}") for line in lines]
    return any(answer is None or answer["noul"] >= ASKS for answer in found)


def without(lines: Sequence[Line], gone: set[int]) -> tuple[Line, ...]:
    """With each line of theirs that goes, what the AI said right before and after it goes too: it
    asked for it, or answered it. So nothing is left hanging that shows a gap. Empty when nothing
    of theirs is left."""
    beside = {
        near
        for at in gone
        if lines[at].by_person
        for near in (at - 1, at + 1)
        if 0 <= near < len(lines) and not lines[near].by_person
    }
    left = [line for at, line in enumerate(lines) if at not in gone | beside]
    return tuple(left) if any(line.by_person for line in left) else ()


# --- searching


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).casefold().strip()


def find_in(chat: Chat, wanted: str) -> list[Line]:
    looked_for = _plain(wanted)
    return [line for line in chat.lines if looked_for in _plain(line.text)] if looked_for else []
