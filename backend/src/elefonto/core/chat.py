"""One conversation with one person, made from what is kept already. No network here."""

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from . import kept_words

PAGE = 20  # how much of it is read at once
LONGEST = 1000  # letters of a text between two accounts
BROKEN = {"text": "", "broken": True}  # stands for one that can't be opened


def is_on() -> bool:
    """CHAT=1 and a key to lock it with. Its columns are there then: the migration comes first."""
    return os.environ.get("CHAT") == "1" and kept_words.has_key()


class Kind(StrEnum):
    MESSAGE = "message"  # from the user, as it was sent
    ANSWER = "answer"  # what they said back
    RECAP = "recap"  # written by the AI, for the user alone
    TALKED = "talked"  # the two of them, on that day
    TEXT = "text"  # between two accounts, from either of them


class Writing(StrEnum):
    """Between two connected accounts. Each says yes to it once."""

    ASK = "ask"  # the user hasn't yet
    WAIT = "wait"  # the other one hasn't yet
    ON = "on"


def writing(mine: bool, theirs: bool) -> Writing:
    if not mine:
        return Writing.ASK
    return Writing.ON if theirs else Writing.WAIT


@dataclass(frozen=True)
class Entry:
    kind: Kind
    at: datetime
    row: dict  # what the database has of it. Empty for a talk


def needs_help(asked_at: str | None, talked_at: str | None) -> bool:
    """They seemed to need it, and the two haven't talked since."""
    if not asked_at:
        return False
    return not talked_at or datetime.fromisoformat(talked_at) <= datetime.fromisoformat(asked_at)


def talks(found: Iterable[datetime], zone: ZoneInfo) -> list[Entry]:
    """One for each day on the user's clock, where the last talk of that day was."""
    last: dict[date, datetime] = {when.astimezone(zone).date(): when for when in sorted(found)}
    return [Entry(Kind.TALKED, when, {}) for when in last.values()]


def newest(entries: Sequence[Entry], most: int = PAGE) -> tuple[list[Entry], bool]:
    """The last ones, oldest first, and whether there is something before them. What happened at the
    same moment stays together, because the next part is asked for by its time."""
    found = sorted(entries, key=lambda one: one.at)
    if len(found) <= most:
        return found, False
    begins = found[-most].at
    shown = [one for one in found if one.at >= begins]
    return shown, len(shown) < len(found)
