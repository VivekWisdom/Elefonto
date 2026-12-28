"""What is counted of the elephant on Today, and the one sentence a user may send to his maker.

A count is a day, a fixed name and a number: never a user, a person, a word or a recording. Nothing is
counted where someone may be in danger. A sentence is sent only after "That's wrong" and a yes to the
very text that is saved, without the names we know. No network here.
"""

import hashlib
import hmac
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from . import certain, names
from .language import Language
from .rules import Person
from .tell import Outcome, Task, Understood

LONGEST = 500  # letters of a sentence
TICKET_LASTS = timedelta(hours=1)
SENTENCES_KEPT = timedelta(days=30)
COUNTS_KEPT = timedelta(days=90)
LEFT_OUT = "…"


class What(StrEnum):
    """The first five are what came of a sentence, the rest what the user did with the card."""

    UNDERSTOOD = "understood"
    WHO = "who"  # he didn't know who was meant
    AGAIN = "again"  # he needs it said otherwise, or one thing at a time
    CANNOT = "cannot"  # not here, or only by hand
    SILENT = "silent"  # nobody was heard
    PRESSED = "pressed"
    CLOSED = "closed"
    WRONG = "wrong"  # "That's wrong"


BY_THE_USER = {What.PRESSED, What.CLOSED, What.WRONG}

_WHAT = {
    Outcome.WHO: What.WHO,
    Outcome.UNKNOWN: What.WHO,
    Outcome.ONE_THING: What.AGAIN,
    Outcome.MISSED: What.AGAIN,
    Outcome.BY_HAND: What.CANNOT,
    Outcome.NOT_HERE: What.CANNOT,
}


def what_came(found: Understood, *, checked: bool) -> What | None:
    """None: someone may be in danger, and that is never counted here."""
    if found.outcome is Outcome.DANGER or not checked:
        return None
    if found.outcome is Outcome.CARD:
        nobody = found.task is Task.REMIND and found.person is None
        return What.WHO if nobody else What.UNDERSTOOD
    return _WHAT[found.outcome]


# --- a sentence for the maker


def without_names(said: str, people: Sequence[Person], me: str, word: str | None = None) -> str:
    """The sentence with a gap for everyone we know, the user too, and for `word`, the name of someone
    who isn't here. A word that could be a name goes as well. Any other name stays: the user sees the
    text before it is sent."""
    known = [names.Known(f"P{n}", one.name, one.relation or "") for n, one in enumerate(people, 1)]
    known.append(names.Known(f"P{len(known) + 1}", me))
    text = re.sub(r"P\d+", LEFT_OUT, said)  # it would read as one of our labels
    text, everyday = _set_aside(text, people, me)
    while (found := names.hide(text, known)).unclear:
        text = found.text.replace(found.unclear, LEFT_OUT)
    text = re.sub(r"P\d+", LEFT_OUT, found.text)
    more = {one for one in certain.tokens(text) if not certain.others(one, people)}
    for one in filter(None, (*more, word)):
        text = re.sub(rf"(?<!\w){re.escape(one)}", LEFT_OUT, text, flags=re.IGNORECASE)
    text = re.sub(f"[{_FIRST}-{_LAST}]", lambda mark: everyday[ord(mark[0]) - ord(_FIRST)], text)
    return " ".join(text.split())


_FIRST, _LAST = "\ue000", "\uf8ff"  # signs that no text has, and that are no letters


def _set_aside(text: str, people: Sequence[Person], me: str) -> tuple[str, list[str]]:
    """A sign for each everyday word that sounds like a name, as "மணிக்கு" does, so that it isn't left
    out. Not if somebody has that name: `certain.leave_out` knows which those are."""
    text = re.sub(f"[{_FIRST}-{_LAST}]", "", unicodedata.normalize("NFC", text))
    kept: list[str] = []

    def mark(word: re.Match) -> str:
        before = text[: word.start()][-2:]
        alone = f"{before if before[:1].isdigit() else ''}{word[0]}"
        mine = names.hide(word[0], [names.Known("P1", me)])
        is_name = mine.unclear or mine.text != word[0]
        if is_name or word[0] in certain.leave_out(alone, people) or len(kept) > 999:
            return word[0]
        kept.append(word[0])
        return chr(ord(_FIRST) + len(kept) - 1)

    return re.sub(r"[^\W\d_][\w\u0900-\u0d7f\u200c\u200d]*", mark, text), kept


@dataclass(frozen=True)
class Sentence:
    """All that is ever saved of it, beside the day. Nothing in here says who sent it."""

    said: str
    language: Language
    outcome: Outcome
    task: Task | None = None


def _seal(secret: str, user_id: int, sentence: Sentence, number: UUID, until: int) -> str:
    parts = (sentence.language, sentence.outcome, sentence.task or "", sentence.said)
    signed = "\n".join(("elephant", str(user_id), str(number), str(until), *parts))
    return hmac.new(secret.encode(), signed.encode(), hashlib.sha256).hexdigest()


def ticket_for(sentence: Sentence, user_id: int, now: datetime, secret: str) -> str | None:
    """It fits only this text and this user, so nothing has to be stored before a yes, and nothing
    can be sent that wasn't said to him. Its number is random, and says nothing about anyone."""
    if not 0 < len(sentence.said) <= LONGEST or sentence.outcome is Outcome.DANGER:
        return None
    number, until = uuid4(), int((now + TICKET_LASTS).timestamp())
    return f"{number}.{until}.{_seal(secret, user_id, sentence, number, until)}"


def number_of(
    ticket: str, sentence: Sentence, user_id: int, now: datetime, secret: str
) -> UUID | None:
    """The number it is saved under, so that the same one sent twice is there once."""
    try:
        first, second, seal = ticket.split(".")
        number, until = UUID(first), int(second)
    except ValueError:
        return None
    right = _seal(secret, user_id, sentence, number, until)
    if not hmac.compare_digest(seal.encode(), right.encode()) or now.timestamp() > until:
        return None
    return number
