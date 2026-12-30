"""Notes, moods, what the user keeps, and what was made from them, locked with the user's own key. No
network here.

Off without `LOCK_NOTES=1` and a `WORDS_KEY`, for the API and the worker: then new rows are saved as
before. What is locked can be read either way, so both have to be online before it is switched on.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NamedTuple

from . import kept_words
from .kept_words import Locked


def is_on() -> bool:
    return os.environ.get("LOCK_NOTES") == "1" and kept_words.has_key()


class Owner(NamedTuple):
    id: int
    key: bytes


@dataclass(frozen=True)
class Part:
    """Some columns of a row that are locked together. `about` goes into the lock with the owner, so that
    one can't be read in the place of another."""

    name: str
    about: tuple[str, ...]
    nonce: str = "nonce"
    text: str = "ciphertext"

    @property
    def columns(self) -> str:
        return f"{self.nonce},{self.text}"

    def is_in(self, row: Mapping) -> bool:
        return row.get(self.text) is not None

    def _place(self, row: Mapping, owner: Owner) -> str:
        return ":".join((self.name, *(str(row[each]) for each in self.about), str(owner.id)))

    def lock(self, owner: Owner | None, row: Mapping, says: Mapping, empty: Mapping) -> dict:
        """What to save. Without an owner it stays readable. `empty` is then in the plain columns."""
        if owner is None:
            return dict(says) | {self.nonce: None, self.text: None}
        locked = kept_words.lock_texts(owner.key, says, self._place(row, owner))
        return dict(empty) | {self.nonce: locked.nonce, self.text: locked.text}

    def open(self, owner: Owner | None, row: Mapping) -> dict:
        """The row with its words in their plain columns. Raises `Unreadable`."""
        plain = dict(row)
        locked = Locked(plain.pop(self.nonce, None), plain.pop(self.text, None))
        if locked.text is None:
            return plain
        if owner is None:
            raise kept_words.Unreadable
        return plain | kept_words.open_texts(owner.key, locked, self._place(row, owner))


NOTE = Part("note", ("call_id", "kind"))
RECAP = Part("recap", ("id",), "recap_nonce", "recap_ciphertext")
TRANSLATIONS = Part("translations", ("id",), "translations_nonce", "translations_ciphertext")
MOMENT = Part("moment", ("person_id",))
FOR_JUMBO = Part("jumbo", ("person_id",), "jumbo_nonce", "jumbo_ciphertext")
ASK = Part("ask", ("call_id",))
MONTH = Part("month", ("person_id", "language"))
OTHER_CALL = Part("other", ("id",))
