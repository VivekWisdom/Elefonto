"""A message in the user's own cloned voice: what may be sent, and that only approved words are
spoken. And a text, which nothing speaks and no AI reads. No network here.

The user hears the message before sending it. What they heard is tied to a key made from the text,
the language and the voice, so changing any of them means hearing it again.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import incoming
from .language import Language
from .lines import clean_name
from .words import CALL_WORDS

LONGEST = 300  # letters; about 25 seconds
LINK_LASTS = timedelta(days=7)
KEPT = timedelta(days=30)  # then the daily clean-up takes it, with its answer
APPROVAL_LASTS = timedelta(hours=1)
OPENS = 5  # each one is spoken anew, because the sound is never kept
TEXT_OPENS = 50  # showing a text costs nothing
ANSWERS = 3  # that were passed on
TRIES = 10  # with those that couldn't be checked or heard. It bounds what one link can cost
_MARKUP = str.maketrans("", "", "<>[]{}")  # a voice could take these as instructions


@dataclass(frozen=True)
class Message:
    """What the user typed, and what the voice says: the same, or its translation."""

    person_id: int
    wrote: str
    says: str
    language: Language  # of `says`
    voice_id: str | None  # None: a text

    @property
    def is_text(self) -> bool:
        return self.voice_id is None

    @property
    def opens(self) -> int:
        """How often its link shows or speaks it."""
        return TEXT_OPENS if self.is_text else OPENS


def clean(text: str) -> str:
    """One line. It happens before the user sees and hears it, so nothing changes afterwards."""
    return " ".join(text.translate(_MARKUP).split())


def exact(text: str) -> str:
    """A text stays as it was typed. The database can't hold the one letter that is refused."""
    if not text.strip() or "\0" in text:
        raise ValueError("nothing to send")
    return text


def language_typed(text: str, theirs: Language) -> Language:
    """In which language a typed answer is checked. Many type their own language in Latin letters.
    Then it is checked as that one, where less is needed to find a stop. The questions for English
    also ask about Hindi in Latin letters."""
    found = incoming.language_of(text, theirs)
    return theirs if found is Language.ENGLISH and theirs is not Language.HINDI else found


def before(user: str, language: Language) -> str:
    """What the AI says first: it is an AI, and this is a copy of the user's voice."""
    return CALL_WORDS[language].before_message.format(user=clean_name(user))


def fingerprint(message: Message) -> str:
    parts = (str(message.person_id), message.wrote, message.says, message.language)
    return hashlib.sha256("\n".join((*parts, message.voice_id)).encode()).hexdigest()


def _seal(secret: str, message: Message, until: int) -> str:
    signed = f"message:{until}:{fingerprint(message)}"
    return hmac.new(secret.encode(), signed.encode(), hashlib.sha256).hexdigest()


def heard(secret: str, message: Message, now: datetime) -> str:
    """Goes out with the sound. Only it lets this message be sent."""
    until = int((now + APPROVAL_LASTS).timestamp())
    return f"{until}.{_seal(secret, message, until)}"


def was_heard(secret: str, message: Message, approval: str, now: datetime) -> bool:
    until, _, seal = approval.partition(".")
    if not (until.isascii() and until.isdecimal()) or int(until) < now.timestamp():
        return False
    return hmac.compare_digest(seal.encode(), _seal(secret, message, int(until)).encode())
