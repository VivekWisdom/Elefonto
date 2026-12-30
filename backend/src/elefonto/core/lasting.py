"""What the AI remembers of someone for longer than a few chats. No network here.

A line is a note of a recap, word for word, or what the user wrote in its place. No model writes one: they
only say which notes will last, and which older line a new one takes the place of. In doubt nothing lasts,
and nothing that is there changes.

Off without `LASTING_MEMORY=1` and a `WORDS_KEY`. Once it was on, switch it off on the admin page and leave
the setting: it is also what keeps a deleted line from coming back out of the recaps.
"""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from . import asks, kept_words
from .companion import Memory
from .recap import Kind
from .rules import Person

FACTS, PLANS = (
    20,
    5,
)  # lines for one person. The AI gets all of them, so what the user sees is what it knows
RECENT = 10  # of the ordinary notes beside them
AT_ONCE = 12  # new notes that are looked at after one call
PLAN_LASTS = timedelta(days=90)  # after it was last spoken of
LONGEST = 160  # letters, of what the user writes

LASTS = 0.6
TOUCHY = 0.3
SAME = 0.6

LOOKED_AT = (Kind.FACT, Kind.PLAN, Kind.STORY)  # a story can end a plan, but never lasts itself
MAY_LAST = (Kind.FACT, Kind.PLAN)


def is_on() -> bool:
    return os.environ.get("LASTING_MEMORY") == "1" and kept_words.has_key()


@dataclass(frozen=True)
class Note:
    """One of a recap, which the user already has."""

    id: int
    kind: Kind
    text: str
    at: datetime


@dataclass(frozen=True)
class Line:
    id: UUID
    kind: Kind
    text: str
    heard_at: datetime
    by_user: bool = False
    notes: tuple[int, ...] = ()
    texts: Mapping[str, str] = field(default_factory=dict)  # in the languages it was read in


@dataclass(frozen=True)
class Said:
    """What the person decided. The user learns nothing of `refused_at`."""

    is_adult: bool
    told_at: datetime | None
    refused_at: datetime | None


def knows_of(person: Person, said: Said | None) -> bool:
    """Whether they said yes to being remembered. A later yes to calls needs a new one here."""
    if said is None or said.told_at is None or not person.consent_at:
        return False
    return said.told_at >= datetime.fromisoformat(person.consent_at)


def may_have(person: Person) -> bool:
    """Only for a real, adult person: nothing lasts of a practice chat or of somebody under 18."""
    return person.may_chat and not person.is_practice and not person.is_sample


# --- which notes last


def may_last(note: Note, avoid: Sequence[str]) -> bool:
    """Plain code, before any model. Health, mood, money, quarrels, religion and politics never last, and
    neither does what they'd rather not talk about."""
    return (
        note.kind in MAY_LAST
        and len(note.text) <= LONGEST
        and not asks.touches(note.text)
        and not asks.is_unwanted(note.text, avoid)
    )


def note_questions(notes: Mapping[str, Note]) -> dict:
    """Without the conversation, which is gone by now."""
    asked = {}
    for key, note in notes.items():
        lasts = (
            f"`{key}` is a note about someone. Will it most likely still be true in a year, and is it "
            "worth knowing about them? Yes for family, friends and pets with their names, where somebody "
            "lives or works, a hobby, or what they like. No for how a day went, for something that "
            "happens once, or for how somebody is at the moment."
        )
        ahead = (
            f"`{key}` is a note about someone. Is it about something that is still to come for them, "
            "such as a visit, a trip or a celebration? No for something that is over, or that they do "
            "every day."
        )
        asked[f"lasts_{key}"] = {
            "type": "noul",
            "instructions": ahead if note.kind is Kind.PLAN else lasts,
        }
        asked[f"touchy_{key}"] = {
            "type": "noul",
            "instructions": f"Does `{key}` speak of or hint at health, the body, how somebody feels, "
            "money, trouble at work, a quarrel, a death, a secret, religion or politics?",
        }
    return asked


def _at(answers: Mapping[str, Mapping], key: str) -> float | None:
    found = answers.get(key)
    return None if found is None else found["noul"]


def lasts(key: str, answers: Mapping[str, Mapping]) -> bool:
    good, touchy = _at(answers, f"lasts_{key}"), _at(answers, f"touchy_{key}")
    return good is not None and touchy is not None and good >= LASTS and touchy < TOUCHY


# --- what a new note does to the lines that are there


@dataclass(frozen=True)
class Match:
    """What 105B says: this note speaks of that line. `over`: the line is no longer true."""

    note: int  # its place in the list
    line: int
    over: bool


def written(notes: Sequence[Note], lines: Sequence[Line]) -> str:
    old = "\n".join(f"{n}. {line.text}" for n, line in enumerate(lines, 1))
    new = "\n".join(f"{n}. {note.text}" for n, note in enumerate(notes, 1))
    return f"Known:\n{old}\n\nNew:\n{new}"


def matches(found: Sequence[Mapping], notes: int, lines: int) -> list[Match]:
    """Only numbers that are there. Each note counts once: the first line it names."""
    good: dict[int, Match] = {}
    for one in found:
        note, line, how = one.get("new"), one.get("known"), one.get("how")
        if type(note) is not int or type(line) is not int or how not in ("same", "over"):
            continue
        if 1 <= note <= notes and 1 <= line <= lines:
            good.setdefault(note - 1, Match(note - 1, line - 1, how == "over"))
    return list(good.values())


def match_questions(found: Sequence[Match]) -> dict:
    same = "Do `new_{n}` and `known_{n}` say the same thing about the same person, thing or plan?"
    over = (
        "`known_{n}` was noted earlier about someone, and `new_{n}` later. Does the later note mean that "
        "the earlier one is no longer true, or that this very plan is over or called off? No if both can "
        "be true at once, or if they are about different people, things or plans."
    )
    return {
        f"match_{n}": {"type": "noul", "instructions": (over if one.over else same).format(n=n)}
        for n, one in enumerate(found, 1)
    }


def confirmed(found: Sequence[Match], answers: Mapping[str, Mapping]) -> list[Match]:
    return [one for n, one in enumerate(found, 1) if (_at(answers, f"match_{n}") or 0) >= SAME]


def against_the_user(found: Sequence[Match], lines: Sequence[Line]) -> set[int]:
    """The places of notes that may speak of what the user wrote. Also in doubt they never last beside it."""
    return {one.note for one in found if lines[one.line].by_user}


@dataclass
class Change:
    """What to write. `gone`: lines. `leave_out`: notes that the AI doesn't get any more."""

    new: list[Note] = field(default_factory=list)
    heard: dict[UUID, Note] = field(default_factory=dict)
    gone: list[UUID] = field(default_factory=list)
    leave_out: list[int] = field(default_factory=list)


def decide(
    notes: Sequence[Note],
    lines: Sequence[Line],
    lasting: set[int],
    found: Sequence[Match],
    now: datetime,
) -> Change:
    """`lasting`: the places of the notes that may last. What the user wrote is never changed: a note that
    speaks against it is left out instead."""
    change = Change()
    of = {one.note: one for one in found}
    texts = {line.text for line in lines}
    for at, note in enumerate(notes):
        match = of.get(at)
        line = lines[match.line] if match else None
        if line and line.by_user:
            change.leave_out.append(note.id)
            continue
        if line and not match.over:
            change.heard[line.id] = note
            continue
        if line and line.id not in change.gone:
            change.gone.append(line.id)
            change.leave_out += line.notes
        if at in lasting and note.text not in texts:
            change.new.append(note)
            texts.add(note.text)
    change.gone += [one.id for one in _too_many(lines, change, now) if one.id not in change.gone]
    return change


def _too_many(lines: Sequence[Line], change: Change, now: datetime) -> list[Line]:
    """Old plans go, and what they haven't spoken of for longest. Never what the user wrote."""
    left = [one for one in lines if one.id not in change.gone and not one.by_user]
    left = [replace_time(one, change) for one in left]
    old = [one for one in left if one.kind is Kind.PLAN and now - one.heard_at > PLAN_LASTS]
    gone = list(old)
    for kind, most in ((Kind.FACT, FACTS), (Kind.PLAN, PLANS)):
        mine = sorted(
            (one for one in left if one.kind is kind and one not in old),
            key=lambda one: one.heard_at,
        )
        theirs = sum(1 for one in lines if one.by_user and one.kind is kind)
        more = len(mine) + theirs + sum(1 for one in change.new if one.kind is kind) - most
        gone += mine[: max(0, more)]
    return gone


def replace_time(line: Line, change: Change) -> Line:
    heard = change.heard.get(line.id)
    return Line(line.id, line.kind, line.text, heard.at) if heard else line


# --- what the AI gets


def for_call(
    recent: Sequence[Memory], lines: Sequence[Line], avoid: Sequence[Memory], now: datetime
) -> list[Memory]:
    """Oldest first. What they'd rather not talk about beats every line."""
    barred = [one.text for one in avoid]
    kept = [
        Memory(line.kind, line.text, line.heard_at, line.by_user)
        for line in lines
        if (line.by_user or line.kind is not Kind.PLAN or now - line.heard_at <= PLAN_LASTS)
        and not asks.is_unwanted(line.text, barred)
    ]
    there = {one.text for one in kept}
    told = kept + [
        one for one in recent if one.text not in there and not asks.is_unwanted(one.text, barred)
    ]
    return sorted(told + list(avoid), key=lambda one: one.created_at)
