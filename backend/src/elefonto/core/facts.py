"""Whether a translation still says the same facts: "not", who, when, how many, and what goes with what.

`numbers.py` compares the times, dates and amounts. This looks at what it can't see: a "not" that came
or went, a name or a relative who became another, tomorrow for the day after, hours for minutes, and
two doses that changed places. Plain code, no network. The words are in `fact_words.py`.

It can't read everything, so there are three answers. WRONG is a clear contradiction. UNSURE means that
something is there on one side only, or in another order: right translations do that too, so a reader
has to look at just that. A word that isn't known here never counts against a translation. Nothing
that was said stays in memory: only what is known of a language is cached.
"""

import re
import unicodedata
from bisect import bisect_right
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from itertools import pairwise, permutations

from . import names, numbers, said_numbers
from .decisions import TO_HINDI
from .fact_words import (
    AND_BUT,
    BEFORE_SOMEONE,
    FACT_WORDS,
    KIN,
    NAME_ENDINGS,
    NAMES,
    NAMES_ALSO,
    NO_PERSON,
    NOT_NAMES,
    TO_SOMEONE,
)
from .language import Language


class Verdict(StrEnum):
    RIGHT = "right"  # as far as this code can read
    UNSURE = "unsure"  # someone has to look at what `about` names
    WRONG = "wrong"


class About(StrEnum):
    NUMBER = "number"  # a time, a date, an amount
    UNIT = "unit"
    NOT = "not"
    DAY = "day"
    WHO = "who"
    ORDER = "order"  # what goes with what, or who does it to whom
    QUESTION = "question"


@dataclass(frozen=True)
class Checked:
    verdict: Verdict
    about: frozenset[About] = frozenset()


# --- the words of a text


def _plain(word: str) -> str:
    """One spelling: signs that nobody hears are left out, and so are the dots under letters."""
    word = unicodedata.normalize("NFD", word.casefold())
    word = "".join(
        char for char in word if char not in "\u200b\u200c\u200d\u093c\u09bc\u0a3c\u0b3c"
    )
    return unicodedata.normalize("NFC", word).replace("’", "'").replace("‘", "'")


_WORD = re.compile(
    r"\d+(?:[.:,]\d+)*"
    r"|(?:[^\W\d_]|[\u0300-\u036f\u0900-\u0963\u0970-\u0d7f\u200c\u200d'’])+"
    r"|[^\s\w]|[।॥]"
)
_BREAKS = set(".,;:!?।॥|–—…\n")


@dataclass(frozen=True)
class Found:
    """Something that both sides should have: where it stands, counted in words, and what it means."""

    kind: str
    means: Hashable
    first: int
    last: int
    may: bool = False  # it may also mean something else, so nobody misses it


class _Text:
    def __init__(self, text: str) -> None:
        self.words: list[str] = []
        self.starts: list[int] = []  # in the text
        self.written: list[str] = []
        for match in _WORD.finditer(text):
            word = _plain(match.group().strip("'’") or match.group())
            if word in "-\"“”()'":
                continue
            self.words.append(word)
            self.written.append(match.group())
            self.starts.append(match.start())
        self.line = " ".join(self.words)
        self._at, at = [], 0
        for word in self.words:
            self._at.append(at)
            at += len(word) + 1

    def place(self, start: int, end: int) -> tuple[int, int]:
        """The first and last word of a piece of the text."""
        return max(0, bisect_right(self.starts, start) - 1), max(
            0, bisect_right(self.starts, end - 1) - 1
        )

    def find(self, pattern: re.Pattern) -> Iterable[tuple[re.Match, int, int]]:
        for match in pattern.finditer(self.line):
            if match.group():
                first = bisect_right(self._at, match.start()) - 1
                yield match, first, bisect_right(self._at, match.end() - 1) - 1


def _terms(listed: str) -> tuple[list[str], list[str]]:
    """What counts, and what is only listed so that it doesn't."""
    counts, _, none = listed.partition("none:")
    return [one for one in counts.split("|") if one], [one for one in none.split("|") if one]


def _as_pattern(term: str, endings: str = "") -> str:
    term = term.removeprefix("?")
    begins, ends = term.endswith("*"), term.startswith("*")
    inner = term.strip("*")
    if "(?" not in inner:  # a few say what has to stand in front of their end
        inner = " ".join(re.escape(_plain(word)) for word in inner.replace("-", " ").split())
    return ("[^ ]*" if ends else "") + inner + ("[^ ]*" if begins else endings)


_NOWHERE = re.compile(r"(?!)")


def _any_of(terms: Iterable[str], endings: str = "") -> re.Pattern:
    listed = sorted({_as_pattern(term, endings) for term in terms}, key=len, reverse=True)
    if not listed:
        return _NOWHERE
    return re.compile(rf"(?<![^ ])(?:{'|'.join(listed)})(?![^ ])")


@dataclass(frozen=True)
class _Lexicon:
    no: re.Pattern
    no_whole: re.Pattern
    no_none: re.Pattern
    nearly_no: re.Pattern
    kin: tuple[re.Pattern, tuple[tuple[frozenset[str], bool], ...]]
    kin_alone: re.Pattern
    elder: re.Pattern
    younger: re.Pattern
    days: tuple[re.Pattern, tuple[frozenset[int], ...]]
    will: re.Pattern
    was: re.Pattern
    units: tuple[re.Pattern, tuple[str, ...]]
    before: re.Pattern
    after: re.Pattern
    next: re.Pattern
    last: re.Pattern
    asks: re.Pattern
    half: re.Pattern
    and_but: re.Pattern
    to_someone: re.Pattern


def _each(listed: Sequence[tuple[str, Hashable, str]]) -> tuple[re.Pattern, tuple]:
    """One pattern with a group for each term, the longest first, and what each of them means."""
    found = {}
    for term, means, endings in listed:
        found.setdefault(_as_pattern(term, endings), means)
    ordered = sorted(found, key=len, reverse=True)
    if not ordered:
        return _NOWHERE, ()
    pattern = "|".join(f"({one})" for one in ordered)
    return re.compile(rf"(?<![^ ])(?:{pattern})(?![^ ])"), tuple(found[one] for one in ordered)


@cache
def _lexicon(language: Language) -> _Lexicon:
    words = FACT_WORDS[language]
    english = FACT_WORDS[Language.ENGLISH]
    no, none = _terms(words.no)
    # People mix English words in, and Saaras writes those in English letters.
    kin: dict[str, set[str]] = {}
    ends = {}
    for of in (words, english):
        for relation, names_ in of.kin.items():
            for term in _terms(names_)[0]:
                if of is words or term not in ends:
                    kin.setdefault(term, set()).update(KIN[relation].split())
                    ends[term] = of.kin_endings
    days, units = [], []
    for of in {language: words, Language.ENGLISH: english}.values():
        for ways, terms in of.days.items():
            days += [(term, frozenset(map(int, ways.split())), "") for term in _terms(terms)[0]]
        for unit, terms in of.units.items():
            units += [(term, unit, "") for term in _terms(terms)[0]]
    return _Lexicon(
        no=_any_of(no),
        no_whole=_any_of(one for one in no if not one.startswith("*")),
        no_none=_any_of(none),
        nearly_no=_any_of(_terms(words.nearly_no)[0]),
        kin=_each(
            [
                (term, (frozenset(who), term.startswith("?")), ends[term])
                for term, who in kin.items()
            ]
        ),
        kin_alone=_any_of(term for term in kin if not term.endswith("*")),
        elder=_any_of(_terms(words.elder)[0]),
        younger=_any_of(_terms(words.younger)[0]),
        days=_each(days),
        will=_any_of(_terms(words.will)[0]),
        was=_any_of(_terms(words.was)[0]),
        units=_each(units),
        before=_any_of(_terms(words.before)[0]),
        after=_any_of(_terms(words.after)[0]),
        next=_any_of(_terms(words.next)[0]),
        last=_any_of(_terms(words.last)[0]),
        asks=_any_of(_terms(words.asks)[0]),
        half=_any_of(_terms(words.half)[0]),
        and_but=_any_of(_terms(AND_BUT[language])[0]),
        to_someone=_any_of(_terms(TO_SOMEONE[language])[0]),
    )


def prepare(language: Language) -> None:
    """Puts its word lists together, which takes a tenth of a second. Else the first sentence would pay
    for it, and everyone's sound with it."""
    _lexicon(language)
    _name_endings(language)
    _latin_names()
    _known_names(language)
    said_numbers.read("", language)


# --- one side


class _Side:
    """What one of the two says."""

    def __init__(self, said: str, language: Language) -> None:
        self.language, self.words = language, _lexicon(language)
        said, self.reading = numbers.as_read(said, language)
        said = said_numbers.plain(said)
        self.text = text = _Text(said)
        self.numbers = [
            Found("number", (fact.value, fact.minute), *text.place(fact.start, fact.end))
            for fact in self.reading.facts
        ]
        self.parts = [
            Found("part", part, *text.place(start, end))
            for start, end, part in said_numbers.parts_at(said, language)
        ]
        self.weekdays = [
            Found("weekday", day, *text.place(start, end))
            for start, end, day in numbers.days_at(said, language)
        ]
        self.days = [
            Found("day", self._which(means, first), first, last)
            for means, first, last in self._named(self.words.days)
        ]
        self.units = [
            Found("unit", means, first, last)
            for means, first, last in self._named(self.words.units)
        ]
        self.kin = self._kin()
        self.no, self.nearly_no = self._no()
        self.names = _named(self)
        self.asks = "?" in text.words or bool(self.words.asks.search(text.line))
        self.has_mark = "?" in text.words

    def _named(self, words: tuple[re.Pattern, tuple]) -> Iterable[tuple]:
        pattern, means = words
        for match, first, last in self.text.find(pattern):
            yield means[match.lastindex - 1], first, last

    def _kin(self) -> list[Found]:
        found = []
        words = [".", *self.text.words, "."]
        for (means, may), first, last in self._named(self.words.kin):
            if not means:
                continue
            beside = words[first]
            # "Come home, Mum!" Who is spoken to is often left out.
            may |= beside in _BREAKS and words[last + 2] in _BREAKS
            siblings = means & {"eB", "yB", "eZ", "yZ"}
            if siblings and means == siblings:
                for which, letter in ((self.words.elder, "e"), (self.words.younger, "y")):
                    if which.fullmatch(beside):
                        means = frozenset(one for one in means if one[0] == letter) or means
            found.append(Found("kin", means, first, last, may))
        return found

    def _which(self, ways: frozenset[int], at: int) -> frozenset[int]:
        """Tomorrow or yesterday, where one word is both: the end of the sentence tells."""
        if len(ways) < 2:
            return ways
        end = next(
            (n for n in range(at, len(self.text.words)) if self.text.words[n] in _BREAKS),
            len(self.text.words),
        )
        after = self.text.words[at + 1 : end][-2:]
        will = any(self.words.will.fullmatch(word) for word in after)
        was = any(self.words.was.fullmatch(word) for word in after)
        if will is was:
            return ways
        return frozenset(way for way in ways if (way > 0) is will)

    def _no(self) -> tuple[list[int], bool]:
        """Where a "not" stands, and whether something nearly says one."""
        text, softly = self.text, set()
        for _, first, last in text.find(self.words.nearly_no):
            softly.update(range(first, last + 1))
        plainly = []
        for _, first, last in text.find(self.words.no):
            words = text.words[first : last + 1]
            said = " ".join(words)
            if self.words.no_none.fullmatch(said) and not self.words.no_whole.fullmatch(said):
                continue
            if first in softly and last in softly:
                continue  # "or not?", "no problem"
            after = text.words[last + 1] if last + 1 < len(text.words) else "."
            if words[-1] in _ONLY_ASKING and (after in _BREAKS or after == '"'):
                softly.add(first)  # आओ ना!
                continue
            plainly.append(first)
        return plainly, bool(softly)

    def pieces(self) -> list[int]:
        """Which part of the sentence each word is in. "Two, not three" has two."""
        words, piece, found = self.text.words, 0, []
        anchors = {n for one in self.anchors for n in range(one.first, one.last + 1)}
        parts = {first for _, first, _ in self.text.find(self.words.and_but)}
        cut = set()
        for at in self.no:
            if self.language is Language.ENGLISH:
                ahead = [at + n for n in range(1, 4) if at + n < len(words)]
                small = ("the", "a", "an", "on", "at", "in", "to", "for", "with", "my", "your")
                for n in ahead:
                    if n in anchors:
                        cut.add(at)
                    if words[n] not in small:
                        break
            elif at in anchors or at - 1 in anchors or (at - 2 in anchors and at - 1 in self.with_):
                # "तीन नहीं": what stands right before the "not" is what isn't so.
                near = at if at in anchors else at - 1 if at - 1 in anchors else at - 2
                whole = next(one for one in self.anchors if one.first <= near <= one.last)
                cut.update((whole.first, at + 1))
        for at, word in enumerate(words):
            if word in _BREAKS or at in parts or at in cut:
                piece += 1
            found.append(piece)
        return found

    @property
    def with_(self) -> set[int]:
        """Units, which stand between a number and its "not"."""
        return {n for one in self.units for n in range(one.first, one.last + 1)}

    @property
    def anchors(self) -> list[Found]:
        found = [*self.numbers, *self.parts, *self.weekdays, *self.days, *self.kin]
        return sorted(found, key=lambda one: one.first)

    def denied(self) -> tuple[set[tuple], set[tuple]]:
        """What isn't so, and what is, of all that both sides can have."""
        pieces = self.pieces()
        no = {pieces[at] for at in self.no}
        denied, stands = set(), set()
        for one in self.anchors:
            if one.kind != "kin":
                (denied if pieces[one.first] in no else stands).add((one.kind, one.means))
        return denied, stands


_ONLY_ASKING = {"ना", "न", "ਨਾ", "ନା"}  # at the end of a sentence: "won't you?"


# --- comparing


def _match(ones: Sequence[Found], twos: Sequence[Found], same: Callable) -> tuple[list, list]:
    """What has no partner on the other side. One may be the partner of several: "Mum, Mum!"."""
    return (
        [one for one in ones if not any(same(one, two) for two in twos)],
        [two for two in twos if not any(same(one, two) for one in ones)],
    )


# The mother's sister said as two words, in any language.
_STEPS = {
    ("M", "Z"): "MyZ MeZ",
    ("F", "Z"): "FZ",
    ("M", "B"): "MB",
    ("F", "B"): "FyB FeB",
    ("M", "M"): "MM",
    ("M", "F"): "MF",
    ("F", "M"): "FM",
    ("F", "F"): "FF",
    ("B", "W"): "eBW yBW",
    ("Z", "H"): "eZH yZH",
    ("H", "M"): "SpM",
    ("W", "M"): "SpM",
    ("H", "F"): "SpF",
    ("W", "F"): "SpF",
    ("H", "Z"): "HZ",
    ("W", "Z"): "WZ",
    ("H", "B"): "HyB HeB",
    ("W", "B"): "WB",
    ("S", "W"): "SW",
    ("D", "H"): "DH",
    ("S", "S"): "SS",
    ("D", "S"): "DS",
    ("S", "D"): "SD",
    ("D", "D"): "DD",
    ("B", "S"): "BS",
    ("Z", "S"): "ZS",
    ("B", "D"): "BD",
    ("Z", "D"): "ZD",
    ("MB", "W"): "MBW",
    ("FB", "W"): "FyBW FeBW",
    ("FZ", "H"): "FZH",
    ("MZ", "H"): "MyZH MeZH",
}
_NO_AGE = re.compile("[ey]")


def _together(kin: Sequence[Found]) -> list[list[Found]]:
    """The relatives as they were said, and again with "my mother's sister" as one person."""
    ways = [list(kin)]
    for at, (one, two) in enumerate(pairwise(kin)):
        if two.first - one.last > 2 or not two.first > one.last:
            continue
        steps = {
            step
            for a in one.means
            for b in two.means
            for step in _STEPS.get((_NO_AGE.sub("", a), _NO_AGE.sub("", b)), "").split()
            if not (b[0] in "ey" and step[1:2] in "ey" and step[1:2] and b[0] != step[1])
        }
        if steps:
            whole = Found("kin", frozenset(steps), one.first, two.last, one.may or two.may)
            ways.append([*kin[:at], whole, *kin[at + 2 :]])
    return ways


def _kin(ones: Sequence[Found], twos: Sequence[Found]) -> tuple[list[Found], list[Found]]:
    def same(one: Found, two: Found) -> bool:
        return bool(one.means & two.means)

    ways = [_match(one, two, same) for one in _together(ones) for two in _together(twos)]
    return min(ways, key=lambda way: sum(not one.may for side in way for one in side))


# --- names


# Each letter of our alphabets as one sign, by its place in the block, which is the same in all.
_CONSONANTS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनऩपफबभमयरऱलळऴवशषसह",
        "kKgGncCjJnTQDXntzdZnnpPbBmyrrlllvsssh",
        strict=True,
    )
)
_INITIALS = dict(zip("अआइईउऊऋएऐऍऎओऔऑऒ", "aAiiuuReEeeoOoo", strict=True))
_SIGNS = dict(zip("ािीुूृेैॅॆोौॉॊ", "AiiuuReEeeoOoo", strict=True))
# Tamil has one letter for each of these rows, and Bengali and Odia none of their own for V.
_ROWS = {
    Language.TAMIL: str.maketrans("KgGhCjJsQDXzdZPbBR", "kkkkcccc" + "TTTtttpppi"),
    Language.BENGALI: str.maketrans("vz", "bz"),
    Language.ODIA: str.maketrans("v", "b"),
    Language.PUNJABI: str.maketrans("", "", "a"),  # it often leaves out that there is no A
}


def _letters(word: str) -> str:
    """A word in signs that are the same for every one of our alphabets: रमेश, రమేశ్ and ரமேஷ் are
    "rames". Long and short I and U count as one, and a silent A at the end is left out."""
    word = unicodedata.normalize("NFC", word.translate(said_numbers._CHILLU)).translate(TO_HINDI)
    signs, found = [char for char in word if char not in "\u093c\u200c\u200d\u0a71"], []
    for at, char in enumerate(signs):
        after = signs[at + 1] if at + 1 < len(signs) else ""
        if char in _CONSONANTS:
            found.append(_CONSONANTS[char])
            if after not in _SIGNS and after != "\u094d":
                found.append("a")
        elif char in _INITIALS or char in _SIGNS:
            found.append((_INITIALS | _SIGNS)[char])
        elif char in "\u0901\u0902\u0a70":
            found.append("n")
    heard = re.sub(r"(.)\1", r"\1", "".join(found))
    heard = re.sub(r"[nm](?=[kKgGcCjJTQDXtzdZpPbB])", "n", heard)
    return heard.replace("R", "ri")


@cache
def _known_names(language: Language) -> dict[str, tuple[frozenset[int], bool]]:
    """Who each spelling is, and whether it is a word too. In the south an A at the end may be short."""
    rows, found, order = _ROWS.get(language, {}), {}, {}
    for listed in (NAMES, NAMES_ALSO):
        for pair in listed.replace("\n", " ").split(","):
            latin, written = pair.split()
            who = order.setdefault(latin, len(order))
            key = _letters(written.lstrip("~")).translate(rows).rstrip(_last_a(language))
            others, may = found.get(key, (frozenset(), False))
            found[key] = others | {who}, may or "~" in written
    return found


def _last_a(language: Language) -> str:
    return "a" if language in said_numbers._INDIAN_NORTH else "aA"


@cache
def _latin_names() -> dict[str, list[tuple[str, int]]]:
    found: dict[str, list[tuple[str, int]]] = {}
    for who, pair in enumerate(NAMES.replace("\n", " ").split(",")):
        heard = names._heard(pair.split()[0]).translate(_ONE_LETTER)
        found.setdefault(_bones(heard), []).append((heard, who))
    return found


@cache
def _name_endings(language: Language) -> re.Pattern:
    return re.compile(re.sub(r"([A-Za-z])\1", r"\1", NAME_ENDINGS[language]))


# Tamil writes one letter for two of these, and "Suresh" with the one for "ch". Bengali has no V.
_ONE_LETTER = str.maketrans("gdbvc", "ktpps")
_VOWELS = str.maketrans("", "", "aeiouyh")


def _bones(heard: str) -> str:
    return heard.translate(_VOWELS)


def _same_name(one: str, other: str) -> bool:
    """Whether two words sound like one name, whatever letters they are in. Only the vowels may differ
    a little: Rajesh is not Rakesh."""
    if not one or not other or one[0] != other[0] or _bones(one) != _bones(other):
        return False
    most = 0.25 if len(one) < 5 else 0.36 if len(one) == 5 else 0.6
    return names._far(one, other) <= most


@dataclass(frozen=True)
class _Name:
    at: int
    who: frozenset[int]  # of the names we know. None: another one
    heard: str
    may: bool = False  # it may be a word
    is_bare: bool = True  # nothing is glued to it


_SAME_LATIN = 0.25  # Geeta and Gita, but not "start" and Sarita
_SHORTEST_NAME = 3  # signs. Shorter ones are the beginning of too many words


@cache
def _not_names() -> tuple[str, ...]:
    return tuple(unicodedata.normalize("NFC", word) for word in NOT_NAMES.split())


def _name_of(word: str, language: Language) -> tuple[frozenset[int], bool, bool] | None:
    """Which name a word in our letters is, with its ending or without: who, whether it may be a word,
    and whether it stands alone."""
    if any(word.startswith(one) for one in _not_names()):
        return None
    known, rows = _known_names(language), _ROWS.get(language, {})
    letters = _letters(word).translate(rows)
    ends = _name_endings(language)
    for at in range(len(letters), _SHORTEST_NAME - 1, -1):
        if found := known.get(letters[:at]):
            rest = letters[at:]
            short = rest[1:] if rest[:1] in ("a", "A") else rest
            if not short:
                return (*found, True) if not rest or rest in _last_a(language) else None
            # A letter that is there twice counts once: தீபக் and கிட்ட share their K.
            ways = (rest, short, letters[at - 1] + rest)
            if any(ends.fullmatch(way) or ends.fullmatch(way.rstrip("a")) for way in ways):
                return (*found, False)
    return None


def _named(side: _Side) -> list[_Name]:
    """The people named in a text: common names, and in English letters what has a capital."""
    taken = {n for one in side.anchors for n in range(one.first, one.last + 1)}
    found = []
    for at, word in enumerate(side.text.words):
        written = side.text.written[at].strip("'’")
        if at in taken or len(word) < 2 or not word[0].isalpha():
            continue
        if not word.isascii():
            if name := _name_of(written, side.language):
                heard = names._heard(word).translate(_ONE_LETTER)
                found.append(_Name(at, name[0], heard, name[1], name[2]))
            continue
        word = word.removesuffix("'s")
        if not written[0].isupper() or (written.isupper() and len(written) < 5) or len(word) < 3:
            continue
        heard = names._heard(word).translate(_ONE_LETTER)
        alike = _latin_names().get(_bones(heard), ())
        same = frozenset(who for one, who in alike if names._far(one, heard) <= _SAME_LATIN)
        begins = at == 0 or side.text.words[at - 1] in _BREAKS
        if word in NO_PERSON:
            continue
        if same:
            found.append(_Name(at, same, heard))
        elif side.language is not Language.ENGLISH:
            continue
        elif not begins and word not in names._EVERYDAY:
            found.append(_Name(at, same, heard))
    return found


def _is_said(name: _Name, side: _Side) -> int | None:
    """Where the other text has this name, whatever its letters."""
    for other in side.names:
        if name.who & other.who:
            return other.at
    if name.may:
        return None
    for at, word in enumerate(side.text.words):
        if len(word) < 2 or not word[0].isalpha():
            continue
        for heard, _, _ in names._stems(word):
            if _same_name(name.heard, heard.translate(_ONE_LETTER)):
                return at
    return None


# --- what goes with what


def _pairs(ones: Sequence[Found], twos: Sequence[Found]) -> list[tuple] | None:
    """Each with the one beside it, as in "two in the morning and one at night". None if it isn't
    clear which belong together."""
    row = sorted([*ones, *twos], key=lambda one: one.first)
    if len(ones) != len(twos) or len(ones) < 2:
        return None
    found = []
    for one, two in zip(row[::2], row[1::2], strict=True):
        if one.kind == two.kind:
            return None
        found.append((one, two) if one in ones else (two, one))
    return found


def _once(found: Iterable[Found]) -> list[Found]:
    kept: list[Found] = []
    for one in found:
        if not any(one.means == other.means for other in kept):
            kept.append(one)
    return kept


# --- all of it


def check(original: str, text: str, source: Language, target: Language) -> Checked:
    """Whether the translation says the same, as far as plain code can tell."""
    if not numbers.survive(original, text, source, target):
        return Checked(Verdict.WRONG, frozenset({About.NUMBER}))
    one, two = _Side(original, source), _Side(text, target)
    wrong: set[About] = set()
    unsure: set[About] = set()
    for look in (_look_at_no, _look_at_days, _look_at_units, _look_at_people, _look_at_order):
        look(one, two, wrong, unsure)
    if one.has_mark is not two.has_mark and one.asks is not two.asks:
        unsure.add(About.QUESTION)
    if wrong:
        return Checked(Verdict.WRONG, frozenset(wrong))
    return Checked(Verdict.UNSURE if unsure else Verdict.RIGHT, frozenset(unsure))


# What a reader is asked where `check` isn't sure.
_LOOK_AT = {
    About.NUMBER: "the times, dates and amounts",
    About.UNIT: "the units, such as hours, days or tablets",
    About.NOT: "whether something is so or is not so, and whether it should or should not be done",
    About.DAY: "the days, such as today, tomorrow, the day after, this week or next week",
    About.WHO: "who is spoken of: every name, and how each one is related",
    About.ORDER: "who does what to whom, what comes before or after what, and which belongs to which",
    About.QUESTION: "whether it is asked or told",
}


def closer_question(about: Iterable[About], original: str, translated: str) -> dict:
    """For Prism, about nothing but this. `original` and `translated` say where the two stand."""
    those = "; ".join(_LOOK_AT[one] for one in sorted(about))
    return {
        "type": "noul",
        "instructions": f"`{translated}` is a translation of `{original}`. Look only at this: "
        f"{those}. Is it the same in both? A word may be left out or be another one if what is meant "
        "stays the same. No if anything of this is different, missing or added.",
    }


def _look_at_no(one: _Side, two: _Side, wrong: set[About], unsure: set[About]) -> None:
    if bool(one.no) is not bool(two.no):
        # "He's ill" is "his health isn't good".
        softly = two.nearly_no if one.no else one.nearly_no
        if not softly:
            unsure.add(About.NOT)
        return
    if not one.no:
        return
    (no, yes), (no_there, yes_there) = one.denied(), two.denied()
    turned = (no - yes) & (yes_there - no_there)
    back = (yes - no) & (no_there - yes_there)
    # With more of them on one side, a "not" there may be a word that we don't know.
    if turned and back and len(one.no) == len(two.no):
        wrong.add(About.NOT)
    elif turned or back:
        unsure.add(About.NOT)


def _look_at_days(one: _Side, two: _Side, wrong: set[About], unsure: set[About]) -> None:
    lost, added = _match(one.days, two.days, lambda a, b: bool(a.means & b.means))
    if lost and added:
        # Which of the two "कल" means was only guessed from the end of the sentence.
        guessed = any(
            _opposite(a.means) == b.means for a in lost for b in added
        ) and not _says_it_plainly(one, two)
        (unsure if guessed else wrong).add(About.DAY)
    elif lost or added:
        unsure.add(About.DAY)
    for this, that in (("next", "last"), ("last", "next")):
        if (
            getattr(one.words, this).search(one.text.line)
            and not getattr(one.words, that).search(one.text.line)
            and getattr(two.words, that).search(two.text.line)
            and not getattr(two.words, this).search(two.text.line)
        ):
            unsure.add(About.DAY)
    for this, that in (("before", "after"), ("after", "before")):
        if (
            getattr(one.words, this).search(one.text.line)
            and not getattr(one.words, that).search(one.text.line)
            and getattr(two.words, that).search(two.text.line)
            and not getattr(two.words, this).search(two.text.line)
        ):
            unsure.add(About.ORDER)


def _opposite(days: frozenset[int]) -> frozenset[int]:
    return frozenset(-day for day in days)


def _says_it_plainly(one: _Side, two: _Side) -> bool:
    """Whether both languages have a word of its own for each."""
    return all(all(len(ways) == 1 for ways in side.words.days[1]) for side in (one, two))


# "Half an hour" is thirty minutes, and a week is seven days. So only the same number counts.
_OF_TIME = ("second", "minute", "hour", "day", "week", "month", "year")
_MEASURES = (_OF_TIME, ("gram", "kilo", "milligram", "litre", "millilitre"), ("metre", "kilometre"))


def _look_at_units(one: _Side, two: _Side, wrong: set[About], unsure: set[About]) -> None:
    # "Half a tablet". Half an hour may also be thirty minutes.
    if bool(one.words.half.search(one.text.line)) is not bool(two.words.half.search(two.text.line)):
        whole = (30, None)
        if not any(number.means == whole for side in (one, two) for number in side.numbers):
            unsure.add(About.NUMBER)
    mine, theirs = _measured(one), _measured(two)
    for number in mine.keys() & theirs.keys():
        for group in _MEASURES:
            a, b = mine[number] & set(group), theirs[number] & set(group)
            if a and b and not a & b:
                wrong.add(About.UNIT)


def _measured(side: _Side) -> dict[Hashable, set[str]]:
    """Which units stand right behind, or before, which number."""
    found: dict[Hashable, set[str]] = {}
    for number in side.numbers:
        if number.means[1] is not None:
            continue
        behind = [unit for unit in side.units if unit.first == number.last + 1]
        for unit in behind or [unit for unit in side.units if unit.last == number.first - 1]:
            found.setdefault(number.means, set()).add(unit.means)
    return found


def _look_at_people(one: _Side, two: _Side, wrong: set[About], unsure: set[About]) -> None:
    lost, added = _kin(one.kin, two.kin)
    sure_lost, sure_added = ([a for a in side if not a.may] for side in (lost, added))
    if sure_lost and sure_added:
        wrong.add(About.WHO)
    elif sure_lost or sure_added:
        unsure.add(About.WHO)
    gone = [name for name in one.names if not name.may and _is_said(name, two) is None]
    new = [name for name in two.names if not name.may and _is_said(name, one) is None]
    if any(a.who for a in gone) and any(b.who for b in new):
        wrong.add(About.WHO)
    elif gone or new:
        unsure.add(About.WHO)


def _people(side: _Side, other: _Side) -> list[tuple[int, int]]:
    """Everyone who is in both, and where. A capital in one of them is enough to know a name."""
    found = {}
    for name in side.names:
        if (there := _is_said(name, other)) is not None:
            found.setdefault(name.at, there)
    for name in other.names:
        if (here := _is_said(name, side)) is not None:
            found.setdefault(here, name.at)
    return sorted(found.items())


def _look_at_order(one: _Side, two: _Side, wrong: set[About], unsure: set[About]) -> None:
    kinds = {
        "number": (one.numbers, two.numbers),
        "part": (one.parts, two.parts),
        "weekday": (one.weekdays, two.weekdays),
        "day": (one.days, two.days),
        "kin": (one.kin, two.kin),
        "unit": (one.units, two.units),
    }
    people = _people(one, two)
    kinds["name"] = (
        [Found("name", at, at, at) for at, _ in people],
        [Found("name", at, there, there) for at, there in people],
    )
    for first, second in permutations(kinds, 2):
        if first > second:
            continue
        mine = _pairs(_once(kinds[first][0]), _once(kinds[second][0]))
        theirs = _pairs(_once(kinds[first][1]), _once(kinds[second][1]))
        if mine is None or theirs is None or len(mine) != len(theirs):
            continue
        if _changed_places(mine, theirs):
            wrong.add(About.ORDER)
    _look_at_who_does_it(one, two, unsure, kinds)


def _same(one: Found, two: Found) -> bool:
    if isinstance(one.means, frozenset):
        return bool(one.means & two.means)
    if one.kind == "part":
        return two.means in said_numbers._NEAR[one.means]
    return one.means == two.means


def _changed_places(mine: Sequence[tuple], theirs: Sequence[tuple]) -> bool:
    """Whether each of both kinds is there, but beside another one."""
    kept = 0
    for a, b in mine:
        beside = [y for x, y in theirs if _same(a, x)]
        if not beside or not any(_same(b, y) for _, y in theirs):
            return False  # it isn't clear who is who
        kept += any(_same(b, y) for y in beside)
    return kept < len(mine)


def _is_bare(side: _Side, found: Found) -> bool:
    """Whether someone is named without any ending. मीना ends like "to" in Marathi, but is only Meena."""
    if found.kind == "kin":
        return bool(side.words.kin_alone.fullmatch(side.text.words[found.last]))
    return any(name.at == found.first and name.is_bare for name in side.names)


def _look_at_who_does_it(one: _Side, two: _Side, unsure: set[About], kinds: dict) -> None:
    """ "Ramesh told Suresh", and "Suresh told Ramesh". The order may change in a right translation too,
    so it only asks for a look."""
    rows = []
    for side, which in ((one, 0), (two, 1)):
        row = [*kinds["name"][which], *(kin for kin in kinds["kin"][which] if not kin.may)]
        row.sort(key=lambda found: found.first)
        to = {n for _, first, last in side.text.find(side.words.to_someone) for n in (first, last)}
        words = side.text.words
        if side.language is Language.ENGLISH:
            before = BEFORE_SOMEONE.split("|")
            to = {n for n in range(1, len(words)) if words[n - 1] in before}
            given = [found for found in row if found.first in to]
        else:
            given = [
                found
                for found in row
                if (found.last in to and not _is_bare(side, found))
                or (found.last + 1 in to and len(words[found.last + 1]) <= 4)
            ]
        rows.append([found for found in row if found not in given] + given)
    if len(rows[0]) != len(rows[1]) or len(rows[0]) < 2:
        return
    if not all(a.kind == b.kind and _same(a, b) for a, b in zip(*rows, strict=True)):
        unsure.add(About.ORDER)
