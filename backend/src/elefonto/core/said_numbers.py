"""Reads the clock times, dates and amounts of a sentence, in digits or in words. No network here.

A translation may say "3:26", "three twenty six" or "तीन बजकर छब्बीस मिनट", so comparing digits
refuses right ones. `read` turns each side into facts, and `differ` compares those. The words are in
`number_words.py`. What it can't read it leaves out, so a small number written as a word never counts
against a translation by itself: "a couple" and "both" are fine for two.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import cache
from itertools import combinations, pairwise

from .language import Language
from .number_words import AM, EVENING, MORNING, NIGHT, NOON, PM, SPOKEN, Spoken

LARGE = 13  # from here on a number in words has to be there on both sides

_MARKS = {
    *(
        "at",
        "hour",
        "past",
        "to",
        "less",
        "minute",
        "at_minute",
        "date",
        "money",
        "from_",
        "fill",
        "on",
        "near",
        "day",
    ),
}
_INDIAN_NORTH = {
    *(Language.HINDI, Language.MARATHI, Language.GUJARATI, Language.PUNJABI),
    *(Language.BENGALI, Language.ODIA),
}


@dataclass(frozen=True)
class Fact:
    start: int
    end: int
    value: float  # an amount, or the hour from 1 to 12 of a clock time
    minute: int | None = None  # None: not a clock time
    half: str | None = None  # "am" or "pm", if it was said
    part: str | None = None  # the part of the day beside a number that is no clock time
    role: str | None = None  # "date" or "money"
    in_digits: bool = False
    firm: bool = False  # must be on the other side too
    pieces: tuple[float, float] | None = None  # the two numbers of a time that has no colon
    until: int = 0  # where the number ends and "o'clock" begins
    next: bool = False  # another number follows at once
    doubtful: bool = False  # a word that also means something else
    how: str = ""  # what `in_digits` has to know to write it as "3:26"


@dataclass(frozen=True)
class Token:
    start: int
    end: int
    items: tuple[tuple[str, object], ...]


# --- the words


def plain(text: str) -> str:
    """The same text with 0 to 9 for every script's digits. Each sign keeps its place."""
    text = unicodedata.normalize("NFC", text)
    return "".join(str(unicodedata.digit(char)) if char.isdecimal() else char for char in text)


_CHILLU = str.maketrans({"ൺ": "ണ്", "ൻ": "ന്", "ർ": "ര്", "ൽ": "ല്", "ൾ": "ള്"})
_NASAL = str.maketrans(dict.fromkeys("ँंંઁਂੰੱ" + "ঁংଁଂ" + "़়਼઼଼" + "\u200c\u200d", ""))
_SHORT = str.maketrans("ीूईऊીૂઈઊੀੂਈਊীূঈঊୀୂଈଊ", "िुइउિુઇઉਿੁਇਉিুইউିୁଇଉ")
_VIRAMA = "्્੍্୍்్್്"
_TWICE = re.compile(
    # न्न, ट्ट, and ट्ठ: said twice or once, they are the same word
    rf"([क-हક-હਕ-ਹক-হକ-ହ])[{_VIRAMA}]\1"
)
_ASPIRATED = re.compile(
    "|".join(
        f"{first}[{_VIRAMA}](?={second})"
        for script in ("कखगघचछजझटठडढतथदधपफबभ", "કખગઘચછજઝટઠડઢતથદધપફબભ", "ਕਖਗਘਚਛਜਝਟਠਡਢਤਥਦਧਪਫਬਭ")
        + ("কখগঘচছজঝটঠডঢতথদধপফবভ", "କଖଗଘଚଛଜଝଟଠଡଢତଥଦଧପଫବଭ")
        for first, second in zip(script[::2], script[1::2], strict=True)
    )
)
_BEFORE_ITS_OWN = re.compile(rf"[ङञणनमણનમਣਨਮণনমଣନମଞঞ][{_VIRAMA}](?=[क-भક-ભਕ-ਭক-ভକ-ଭ])")


def _key(word: str, language: Language) -> str:
    """One spelling for all of a word: छब्बीस, छब्बिस and छबीस."""
    word = word.casefold().replace("’", "'")
    if language not in _INDIAN_NORTH:
        return re.sub("[\u200c\u200d]", "", word.translate(_CHILLU))
    word = word.translate(_NASAL).translate(_SHORT)
    word = _ASPIRATED.sub("", _TWICE.sub(r"\1", word))
    return _BEFORE_ITS_OWN.sub("", word)


_SIGNS = {
    Language.TAMIL: dict(zip("அஆஇஈஉஎஏஐஒஓ", ["", *"ாிீுெேைொோ"], strict=True)),
    Language.TELUGU: dict(zip("అఆఇఈఉఎఏఐఒఓ", ["", *"ాిీుెేైొో"], strict=True)),
    Language.KANNADA: dict(zip("ಅಆಇಈಉಎಏಐಒಓ", ["", *"ಾಿೀುೆೇೈೊೋ"], strict=True)),
    Language.MALAYALAM: dict(zip("അആഇഈഉഎഏഐഒഓ", ["", *"ാിീുെേൈൊോ"], strict=True)),
}
_GLIDE = {Language.TAMIL: "ய", Language.MALAYALAM: "യ", Language.KANNADA: "ಯ", Language.TELUGU: "య"}


def _split(words: str) -> list[str]:
    return [word for word in words.split("|") if word]


def _glued(beginning: str, digit: str, language: Language) -> Iterable[str]:
    """இருபத்த and ஆறு make இருபத்தாறு."""
    yield beginning + digit
    sign = _SIGNS.get(language, {}).get(digit[0])
    if sign is not None:
        yield beginning + sign + digit[1:]
        yield beginning + _GLIDE[language] + sign + digit[1:]


def _each_number(spoken: Spoken, language: Language) -> dict[str, float]:
    """Every number below a thousand that is one word."""
    words: dict[str, float] = {}
    small = [_split(names) for names in spoken.numbers.split()]
    for value, names in enumerate(small):
        words |= dict.fromkeys(names, value)
    for ten, names in enumerate(spoken.fused.split(), 2):
        for beginning in _split(names):
            for value, digits in enumerate(small[1:10], 1):
                for digit in digits:
                    for word in _glued(beginning, digit, language):
                        words.setdefault(word, ten * 10 + value)
    for hundred, names in enumerate(spoken.hundreds.split(), 1):
        words |= dict.fromkeys(_split(names), hundred * 100)
    for unit in [word for word, size in spoken.units.items() if size == 100]:
        for value, names in enumerate(small[1:100], 1):
            for name in names:
                words.setdefault(name + unit, value * 100)
        words |= {name + unit: value * 100 for name, value in spoken.whole.items() if value < 100}
    return words


Items = tuple[tuple[str, object], ...]


@dataclass(frozen=True)
class Lexicon:
    words: dict[str, Items]
    stems: dict[str, Items]  # numbers, also without their last sign, before an ending
    endings: dict[str, Items]
    half_stems: dict[str, Items]
    half_endings: dict[str, Items]
    thousands: tuple[str, ...]  # what is glued to a number: ಎರಡುಸಾವಿರ, பன்னிரண்டாயிரம்

    def find(self, key: str) -> Items | None:
        if key in self.words:
            return self.words[key]
        for ending in self.thousands:
            begins = key.removesuffix(ending)
            if begins != key and (items := self.words.get(begins) or self.stems.get(begins)):
                value = dict(items).get("number")
                if value in range(1, 100):
                    return (("number", value * 1000),)
        for at in range(len(key) - 1, 0, -1):
            begins, ends = key[:at], key[at:]
            if begins in self.half_stems and ends in self.half_endings:
                return self.half_stems[begins] + self.half_endings[ends]
            if begins in self.stems and ends in self.endings:
                return self.stems[begins] + self.endings[ends]
        return None


@cache
def _lexicon(language: Language) -> Lexicon:
    """What each word means, by its key."""
    spoken = SPOKEN[language]
    found: dict[str, Items] = {}
    stems: dict[str, Items] = {}
    half_stems: dict[str, Items] = {}

    def add(word: str, *items: tuple[str, object], into: dict[str, Items] = found) -> None:
        into.setdefault(_key(word, language), items)

    def bare(word: str) -> str:
        word = _key(word, language)
        return word[:-1] if len(word) > 1 and word[-1] in spoken.drops else word

    def ends(words: str) -> dict[str, Items]:
        # The last sign of the word itself is no case: അഞ്ചു is five, as അഞ്ച് is.
        of = {
            _key(word, language): () if word in _ONLY_SOUND else (("ending", None),)
            for word in _split(words)
        }
        for mark, names in (("hour", spoken.hour), ("at", spoken.at)):
            of |= {_key(word, language): ((mark, None),) for word in _split(names)}
        return of

    for word, size in spoken.units.items():
        add(word, ("unit", size))
    for word, value in spoken.whole.items():
        add(word, ("number", value))
        add(word, ("number", value), ("half", None), into=half_stems)
    for word, step in spoken.before.items():
        add(word, ("before", step))
    numbers = _each_number(spoken, language)
    for word, value in numbers.items():
        add(word, ("number", value))
        for one in (word, bare(word)):
            add(one, ("number", value), into=stems)
    for ten, names in enumerate(spoken.tens.split(), 2):
        for word in _split(names):
            add(word, ("ten", ten * 10))
            for one in (word, bare(word)):
                add(one, ("number", ten * 10), into=stems)
            for value, digits in enumerate(spoken.numbers.split()[1:10], 1):
                for digit in _split(digits):
                    add(word + digit, ("number", ten * 10 + value))
                    add(bare(word + digit), ("number", ten * 10 + value), into=stems)
    halves = {}
    for word, value in ((word, value) for word, value in numbers.items() if 1 <= value <= 12):
        for ending, step in spoken.after.items():
            halves |= {word + ending: value + step, bare(word) + ending: value + step}
        halves |= {before + word: value + step for before, step in spoken.before.items()}
    for unit in [word for word, size in spoken.units.items() if size == 100]:
        for word, value in halves.items():
            add(word + unit, ("number", round(value * 100)))
    for word, value in halves.items():
        add(word, ("number", value), ("half", None))
        for one in (word, bare(word)):
            add(one, ("number", value), ("half", None), into=half_stems)
    for word, step in spoken.apart.items():
        add(word, ("apart", step))
        for one in (word, bare(word)):
            add(one, ("apart", step), into=half_stems)
    for word in _split(spoken.quarter):
        key = _key(word, language)
        found[key] = (*found.get(key, ()), ("quarter", 15))
    for mark in _MARKS:
        for word in _split(getattr(spoken, mark)):
            key = _key(word, language)
            old = found.get(key, ())
            if not any(kind in ("number", "unit") for kind, _ in old):
                found[key] = (*old, (mark, None))
    for word, value in spoken.first.items():
        key = _key(word, language)
        found[key] = (*found.get(key, ()), ("first", value))
    for value, names in enumerate(spoken.english.split(), 1):
        for word in _split(names):
            add(word, ("number", value) if value < 20 else ("ten", (value - 18) * 10))
            add(word, ("number", value if value < 20 else (value - 18) * 10), into=stems)
    if language is not Language.ENGLISH:
        found = _lexicon(Language.ENGLISH).words | found
    return Lexicon(
        *(found, stems, ends(spoken.endings), half_stems, ends(spoken.half_endings)),
        thousands=_thousands(spoken, language),
    )


def _thousands(spoken: Spoken, language: Language) -> tuple[str, ...]:
    found = set()
    for unit in [word for word, size in spoken.units.items() if size == 1000]:
        found.add(unit)
        if sign := _SIGNS.get(language, {}).get(unit[0]):  # "ஆ" becomes a sign of the letter before
            found |= {sign + unit[1:], _GLIDE[language] + sign + unit[1:]}
            found.add("ിന" + sign + unit[1:])  # അമ്പതിനായിരം. No other language writes that
    return tuple(sorted({_key(one, language) for one in found}, key=len, reverse=True))


@cache
def _parts(language: Language) -> tuple[tuple[str, str], ...]:
    """The beginnings of words for a part of the day, the longest first."""
    pairs = [
        (_key(word, one), part)
        for one in {language, Language.ENGLISH}
        for part, words in SPOKEN[one].parts.items()
        for word in _split(words)
    ]
    return tuple(sorted(pairs, key=lambda pair: -len(pair[0])))


# --- the tokens

_TOKEN = re.compile(
    r"(?P<half>(?<![^\W\d])(?P<which>[ap])(?:\.m\.|\.?m\b))"
    r"|(?P<prefix>\+91[ -]?(?=\d))"
    r"|(?P<digits>\d+(?:,\d{2,3}(?!\d))*(?:[:.]\d+)*)(?P<th>(?:st|nd|rd|th)\b)?"
    r"|(?P<word>o['’]clock|(?:[^\W\d_]|[\u0900-\u0963\u0971-\u0dff])[A-Za-z'’\u00c0-\u024f\u0900-\u0963\u0971-\u0dff\u200c\u200d]*)"
    r"|(?P<money>₹)|(?P<sign>[^\s\w])",
    re.IGNORECASE,
)


_ONLY_SOUND = set("ுുುు்്్ൂೂూேേ")  # signs that only end a word
_LONGEST = 300  # digits of one number, which is far more than anyone says
_ONE_NUMBER = re.compile(r"\d+(?:\.\d+)?|(?:[01]?\d|2[0-4]):[0-5]\d")


def _tokens(text: str, language: Language) -> list[Token]:
    lexicon, parts = _lexicon(language), _parts(language)
    never, doubtful = (
        set(_split(words)) for words in (SPOKEN[language].never, SPOKEN[language].doubtful)
    )
    together = [unicodedata.normalize("NFC", words) for words in never if " " in words]
    none = {one.start() for words in together for one in re.finditer(re.escape(words), text)}
    tokens: list[Token] = []
    for match in _TOKEN.finditer(text):
        start, end = match.span()
        if match["prefix"]:  # of a phone number
            continue
        if match["half"]:
            # "I am" is no time, "8 am" and "eight am" are.
            before = {kind for kind, _ in tokens[-1].items} if tokens else set()
            on_clock = bool(before & {"digits", "number", "ten", "at"})
            items = (("part", AM if match["which"] in "aA" else PM),) if on_clock else ()
        elif match["digits"]:
            digits = match["digits"].replace(",", "")[:_LONGEST]
            if not _ONE_NUMBER.fullmatch(digits):  # "14.5.2026"
                tokens += [
                    Token(start + one.start(), start + one.end(), (("digits", one.group()),))
                    for one in re.finditer(r"\d+", match["digits"])
                ]
                continue
            items = (("digits", digits),)
            if match["th"]:
                items += (("date", None),)
        elif match["word"]:
            key = _key(match["word"], language)
            items = None if match["word"] in never or start in none else lexicon.find(key)
            if items and match["word"] in doubtful:
                items += (("doubtful", None),)
            if items is None:
                part = next((part for begins, part in parts if key.startswith(begins)), None)
                items = (("part", part),) if part else ()
                if key in ("noon", "midday", "midnight"):  # they are times by themselves
                    items += (("midnight" if key == "midnight" else "noon", None),)
        elif match["money"]:
            items = (("rupees", None),)  # in front of its amount, never behind it
        elif match["sign"] in "-–'’\"()" and not re.match(r"\s*\d", text[end:]):
            continue  # "8:45-ന്"
        else:
            items = (("break", None),)
        tokens.append(Token(start, end, items or (("other", None),)))
    return tokens


def parts_at(text: str, language: Language) -> list[tuple[int, int, str]]:
    """Each part of the day, and where it stands."""
    tokens = _tokens(plain(text), language)
    return [(one.start, one.end, part) for one in tokens if (part := dict(one.items).get("part"))]


_PHONE = 10  # digits of a number in India


def _with_phones(tokens: list[Token], text: str) -> list[Token]:
    """ "55 50 01 23 45" and "55500-12345" as one number, whatever groups it is written in."""
    joined: list[Token] = []
    run: list[Token] = []

    def close() -> None:
        # A time beside it may be written without a colon: "3 26 55500 12345".
        for at, end in combinations(range(len(run) + 1), 2):
            digits = "".join(str(dict(one.items)["digits"]) for one in run[at:end])
            if len(digits) == _PHONE and end > at + 1:
                items = (("digits", digits), *run[end - 1].items[1:])
                phone = Token(run[at].start, run[end - 1].end, items)
                joined.extend([*run[:at], phone, *run[end:]])
                break
        else:
            joined.extend(run)
        run.clear()

    for token in tokens:
        items = dict(token.items)
        if "digits" not in items and run and text[run[-1].end : token.end].strip() == "-":
            continue
        apart = run and text[run[-1].end : token.start].strip(" -")
        if "digits" not in items or apart or not str(items["digits"]).isdecimal():
            close()
        if "digits" in items and str(items["digits"]).isdecimal():
            run.append(token)
        else:
            joined.append(token)
    close()
    return joined


@dataclass(frozen=True)
class Piece:
    """A number with everything that belongs to it, or any other token."""

    start: int
    end: int
    marks: frozenset[str]
    value: float | None = None
    digits: str = ""  # as written, if it was written in digits
    bare: bool = False  # "lakh" alone, which often only means "many"
    first: int | None = None
    apart: float | None = None
    part: str | None = None


def _pieces(tokens: list[Token], language: Language) -> list[Piece]:
    pieces: list[Piece] = []
    at = 0
    while at < len(tokens):
        piece, at = _amount(tokens, at) or (_other(tokens[at]), at + 1)
        pieces.append(piece)
    return pieces


def _other(token: Token) -> Piece:
    items = dict(token.items)
    return Piece(
        token.start,
        token.end,
        frozenset(items) - {"other"},
        first=items.get("first"),
        apart=items.get("apart"),
        part=items.get("part"),
    )


def _is_o_clock(tokens: list[Token], at: int) -> bool:
    if at >= len(tokens):
        return False
    return bool({"at", "past", "to"} & {kind for kind, _ in tokens[at].items})


def _amount(tokens: list[Token], at: int) -> tuple[Piece, int] | None:
    """The number that begins here: "two lakh fifty thousand", "ढाई सौ", "இருபத்தி ஆறு"."""
    begin, total, part, size = at, 0, 0, 0
    digits, bare, open_, marks = "", True, True, set()
    while at < len(tokens) and open_:
        items = dict(tokens[at].items)
        after = dict(tokens[at + 1].items) if at + 1 < len(tokens) else {}
        value, step, used = None, items.get("before"), 1
        if step is not None:
            if "number" in after or "digits" in after:
                value = _as_number(after)
                items, used = after, 2
            elif "unit" in after:
                value, items = 1.0, {}
            if value is None:
                break
            # साडेतीनशे is 350: the half is of a hundred there.
            value += step * 100 if value >= 100 and not value % 100 else step
        elif "digits" in items:
            if at > begin and "unit" not in after and not size:
                break
            value = _as_number(items)
            if at == begin and "unit" not in after:
                digits = items["digits"]
        elif "ten" in items:
            value = items["ten"]
            following = after.get("number")
            if following in range(1, 10) and "half" not in after:
                value, items, used = value + following, after, 2
        elif "number" in items:
            value = items["number"]
            if value == 100 and not total and part in range(11, 100) and not digits:
                part, size, at = part * 100, 100, at + 1  # "fifteen hundred", with a word for 100
                continue
        elif "unit" in items:
            if "ending" in marks:  # "at 9:44, a thousand": நாப்பத்தி நாலுக்கு ஆயிரத்து
                break
            if items["unit"] == 100:
                part, size = (part or 1) * 100, 100
            else:
                total, part, size = total + (part or 1) * items["unit"], 0, items["unit"]
            at += 1
            continue
        if value is None:
            break
        if at > begin:
            # "Five hundred twenty" is one number. "Five hundred, at three" is two.
            fits = size and value < size and not part % size if part else size and value < size
            if not fits or (value <= 12 and _is_o_clock(tokens, at + used)) or "at" in items:
                break
        bare, at = False, at + used
        if value >= 1000 and "digits" not in items and not value % 1000:
            total, part, size = total + part + value, 0, 1000
        else:
            part += value
            size = 100 if value >= 100 and "digits" not in items and not value % 100 else 0
        marks |= set(items) - {"digits", "number", "ten", "before"}
        open_ = not {"at", "date"} & marks
    if at == begin:
        return None
    end = tokens[at - 1].end
    return Piece(tokens[begin].start, end, frozenset(marks), total + part, digits, bare), at


def _as_number(items: dict) -> float:
    if "digits" not in items:
        return items["number"]
    whole, *rest = re.split(r"[:.]", items["digits"])
    if rest and "." in items["digits"]:
        return float(items["digits"])
    return int(whole)


# --- the facts

_COLON = re.compile(r"(\d{1,2})[:.](\d\d)")


def _is_hour(piece: Piece | None) -> bool:
    if piece is None or piece.value is None or "half" in piece.marks or "money" in piece.marks:
        return False
    # Saaras also writes "4:00" for the hour in "twenty minutes to four".
    return piece.value in range(1, 13) and not _COLON.fullmatch(piece.digits.removesuffix(":00"))


def _is_minute(piece: Piece | None) -> bool:
    if piece is None or "half" in piece.marks or _COLON.fullmatch(piece.digits):
        return False
    return "quarter" in piece.marks or (piece.value is not None and piece.value in range(60))


def _minutes(piece: Piece) -> float:
    return 15 if piece.value is None else piece.value


def _clock(hour: float, minute: float) -> tuple[int, int, str | None]:
    """Hour, minute and the half of the day, which only a time after 13:00 shows by itself."""
    hour, minute = int(hour), int(minute)
    half = "pm" if hour > 12 else "am" if hour == 0 else None
    return hour % 12 or 12, minute, half


class _Row:
    """The pieces of a sentence, and the clock times found in them."""

    def __init__(self, pieces: list[Piece]) -> None:
        self.pieces = pieces

    def get(self, at: int) -> Piece | None:
        return self.pieces[at] if 0 <= at < len(self.pieces) else None

    def skip(self, at: int, *kinds: str) -> int:
        """Past small words such as में, and marks of these kinds."""
        while (piece := self.get(at)) and piece.value is None and piece.marks & {"fill", *kinds}:
            at += 1
        return at

    def has(self, at: int, *kinds: str) -> bool:
        piece = self.get(at)
        return piece is not None and piece.value is None and bool(piece.marks & set(kinds))

    def _end(self, at: int, *kinds: str) -> int:
        """Where a time ends whose last number is at `at`: its "minutes" and "o'clock" belong to it."""
        at += 1
        while self.has(at, *kinds):
            at += 1
        return at

    def to(self, at: int) -> tuple[int, Fact] | None:
        """ "Twenty minutes to four", the hour first or the minutes first."""
        first = self.get(at)
        if _is_hour(first):
            told = "to" in first.marks
            then = self.skip(at + 1, "to", "at", "hour", "from_", "ending")
            told |= any("to" in piece.marks for piece in self.pieces[at + 1 : then])
            minutes = self.get(then)
            beside = then > at + 1 or first.marks & {"at", "hour", "ending", "from_", "to"}
            if beside and _is_minute(minutes) and minutes.value != 0:
                end = self._end(then, "minute")
                end = after if self.has(after := self.skip(end), "less") else end
                is_minutes = self.has(then + 1, "minute") or "quarter" in minutes.marks
                last = self._end(end, "less") if self.has(end, "less") else end
                less = last > end
                sure = is_minutes or less or _minutes(minutes) >= LARGE
                if (told and sure) or (less and is_minutes):
                    return last, self._before(first, minutes, at, last)
        if _is_minute(first) and first.value != 0:
            then = self._end(at, "minute")
            if self.has(then, "less") and _is_hour(self.get(then + 1)):
                end = self._end(then + 1, "at", "hour")
                return end, self._before(self.get(then + 1), first, at, end)
        return None

    def _before(self, hour: Piece, minutes: Piece, at: int, end: int) -> Fact:
        value, minute, half = _clock(hour.value - 1 or 12, 60 - _minutes(minutes))
        return Fact(
            *(self.pieces[at].start, self.pieces[end - 1].end, value, minute, half),
            firm=True,
            pieces=(hour.value, _minutes(minutes)),
            how="to",
        )

    def past(self, at: int) -> tuple[int, Fact] | None:
        """ "तीन बजकर छब्बीस मिनट", "மூணு மணி இருபத்தாறு நிமிஷம்", "तीन छब्बीस"."""
        hour = self.get(at)
        if not _is_hour(hour):
            return None
        then = self.skip(at + 1, "past", "hour", *(["at"] if self.has(at + 2, "past") else []))
        told = "past" in hour.marks or any(
            "past" in piece.marks for piece in self.pieces[at + 1 : then]
        )
        with_hour = "hour" in hour.marks or self.has(at + 1, "hour")
        minutes = self.get(then)
        if "at" in hour.marks and not told or not _is_minute(minutes) or minutes.value is None:
            return None
        if self.has(then + 1, "unit", "money", "less"):
            return None
        end = self._end(then, "minute", "at", "hour", "fill")
        is_minutes = self.has(then + 1, "minute")
        on_clock = "at" in minutes.marks or any(
            "at" in piece.marks for piece in self.pieces[then + 1 : end]
        )
        on_clock |= "ending" in minutes.marks or self.has(then + 1, "on")
        two_digits = minutes.value >= 10 or re.fullmatch(r"0\d", minutes.digits)
        sure = told or (with_hour and (is_minutes or two_digits)) or (on_clock and two_digits)
        if not sure or (is_minutes and not (told or with_hour)):
            return None
        value, minute, half = _clock(hour.value, minutes.value)
        written = then == at + 1 and hour.digits and minutes.digits
        return end, Fact(
            *(hour.start, self.pieces[end - 1].end, value, minute, half),
            firm=True,
            pieces=(hour.value, minutes.value),
            until=minutes.end,
            how="pair" if written else "at" if self.has(then + 1, "at_minute") else "",
        )

    def half(self, at: int) -> tuple[int, Fact] | None:
        """ "साढ़े तीन बजे", "மூன்றே முக்கால்". Without "o'clock" it may be an amount."""
        hour, more = self.get(at), self.get(at + 1)
        value, end = None, at + 1
        if hour.value is not None and "half" in hour.marks:
            value = hour.value
        elif _is_hour(hour) and more and more.apart and not hour.digits:
            value, end = hour.value + more.apart, at + 2
        elif hour.value is not None and hour.value % 1 and not hour.digits:
            value = hour.value
        if value is None:
            return None
        quarter = value % 1 * 60
        if self.has(end, "unit", "money") or value > 13 or quarter not in (15, 30, 45):
            return None
        on_clock = {"at", "ending"} & hour.marks or self.has(end, "at", "hour")
        on_clock = on_clock or (end == at + 2 and "ending" in more.marks)
        if not on_clock:
            return end, Fact(hour.start, self.pieces[end - 1].end, value, how="part")
        until = self.pieces[end - 1].end
        end = self._end(end - 1, "at", "hour")
        value, minute, half = _clock(value // 1 or 12, quarter)
        return end, Fact(
            *(hour.start, self.pieces[end - 1].end, value, minute, half),
            firm=True,
            until=until,
            how="part",
        )

    def written(self, at: int) -> tuple[int, Fact] | None:
        """ "3:26", and "3.26" where it can only be a time."""
        piece = self.get(at)
        found = _COLON.fullmatch(piece.digits)
        end = self._end(at, "at")
        if not found or int(found[1]) > 24 or int(found[2]) > 59 or "money" in piece.marks:
            return None
        dotted = ":" not in piece.digits
        if dotted and not (end > at + 1 or "at" in piece.marks or self.has(end, "part")):
            return None
        value, minute, half = _clock(int(found[1]), int(found[2]))
        return end, Fact(
            *(piece.start, self.pieces[end - 1].end, value, minute, half), in_digits=True, firm=True
        )

    def sharp(self, at: int) -> tuple[int, Fact] | None:
        """ "At three o'clock"."""
        hour = self.get(at)
        if hour.value not in range(1, 25) or "half" in hour.marks:
            return None
        # "At 2 in the morning" has no "o'clock".
        near = self.has(at - 1, "near") and self.has(self.skip(at + 1), "part")
        if not (near or "at" in hour.marks or self.has(at + 1, "at")):
            return None
        end = self._end(at, "at")
        value, minute, half = _clock(hour.value, 0)
        written = bool(hour.digits)
        return end, Fact(
            *(hour.start, self.pieces[end - 1].end, value, minute, half),
            in_digits=written,
            firm=True,
        )

    def number(self, at: int) -> tuple[int, Fact]:
        piece = self.get(at)
        money = self.has(at - 1, "rupees") or self.has(at + 1, "money") or "money" in piece.marks
        dated = "date" in piece.marks or self.has(at + 1, "date")
        # "The 14th of March": its month belongs to it. "At 3, March 14" is written the other way.
        dated |= self.has(at + 1, "fill") and self.has(at + 2, "date")
        # "Two dates" isn't the second of the month.
        counted = {"ending", "hour"} & piece.marks
        # Whatever is 13 or more is there on both sides, but "lakhs of times" is only a word.
        large = piece.value >= LARGE and not piece.bare and "doubtful" not in piece.marks
        return at + 1, Fact(
            piece.start,
            piece.end,
            piece.value,
            role="money" if money else "date" if dated and piece.value <= 31 else None,
            in_digits=bool(piece.digits),
            doubtful="doubtful" in piece.marks,
            next=bool((after := self.get(at + 1)) and after.value is not None),
            firm=money
            or (dated and not counted)
            or large
            or bool(piece.digits and (piece.value != 1 or self.has(at - 1, "near"))),
        )


def _rows_of_digits(facts: list[Fact], text: str) -> list[Fact]:
    """A phone number said one digit at a time, or written in groups, is one number."""
    joined: list[Fact] = []
    run: list[Fact] = []

    def close() -> None:
        digits = "".join(f"{int(fact.value)}" for fact in run)
        if len(run) >= 4 and len(digits) >= 4:
            joined.append(Fact(run[0].start, run[-1].end, int(digits), in_digits=True, firm=True))
        else:
            joined.extend(run)
        run.clear()

    for fact in facts:
        single = fact.minute is None and not fact.role and fact.value in range(10)
        if run and (not single or text[run[-1].end : fact.start].strip(" -")):
            close()
        if single:
            run.append(fact)
        else:
            joined.append(fact)
    close()
    return joined


def _is_twelve(row: _Row, at: int) -> bool:
    """ "12 noon" is one time, and so is "midnight, at 12"."""
    near = (row.get(one) for one in range(at - 3, at + 4))
    return any(piece is not None and piece.value == 12 for piece in near)


def _facts(pieces: list[Piece]) -> list[Fact]:
    row, facts, at = _Row(pieces), [], 0
    while at < len(pieces):
        piece = pieces[at]
        found = None
        if piece.value is not None:
            ways = (row.to, row.half, row.past, row.written, row.sharp)
            found = next((one for way in ways if (one := way(at))), None) or row.number(at)
        elif "quarter" in piece.marks:
            found = row.to(at)
        elif piece.part and piece.marks & {"noon", "midnight"} and not _is_twelve(row, at):
            half = "pm" if "noon" in piece.marks else "am"
            found = at + 1, Fact(piece.start, piece.end, 12, 0, half)
        elif piece.first and (row.has(at + 1, "date") or row.has(at + 2, "date")):
            fact = Fact(piece.start, piece.end, piece.first, role="date")
            found = at + 1, fact
        if found:
            at, fact = found
            facts.append(fact)
        else:
            at += 1
    return facts


# --- the part of the day


def _half_of(part: str, hour: float) -> str | None:
    """AM or PM. "रात" is both, and "2 in the morning" is रात 2 बजे. None where it isn't sure."""
    if part in (AM, PM):
        return part
    if part == MORNING:
        return "am"
    if part == NOON:
        return "pm" if hour == 12 or hour <= 6 else None
    if part == EVENING:
        return "pm" if 2 <= hour <= 11 else None
    if 6 <= hour <= 11:
        return "pm"
    return "am"  # nobody calls four in the afternoon night


_NEAR = {
    MORNING: {MORNING, AM},
    NOON: {NOON, EVENING, PM},
    EVENING: {NOON, EVENING, NIGHT, PM},
    NIGHT: {EVENING, NIGHT, AM, PM},
    AM: {MORNING, NIGHT, AM},
    PM: {NOON, EVENING, NIGHT, PM},
}


def _with_parts(facts: list[Fact], parts: list[str], beside: list[tuple]) -> list[Fact]:
    """Each time with its part of the day: the one that stands next to it. Else it is only sure if
    there are as many of one as of the other, because then they come in the same order."""
    if not parts:
        return facts
    clocks = [fact.start for fact in facts if fact.minute is not None]
    told = {fact: part for _, _, part, fact in beside if fact in clocks}
    if len(told) < len(clocks) == len(parts):
        told = dict(zip(clocks, parts, strict=True))
    if told:
        return [
            replace(fact, half=fact.half or _half_of(told[fact.start], fact.value))
            if fact.start in told
            else fact
            for fact in facts
        ]
    if not clocks and len(facts) == len(parts) > 1:
        return [replace(fact, part=part) for fact, part in zip(facts, parts, strict=True)]
    return facts


# --- comparing


@dataclass(frozen=True)
class Reading:
    facts: tuple[Fact, ...]
    parts: tuple[str, ...]
    ranges: frozenset[tuple[tuple, tuple]] = frozenset()
    beside: tuple[tuple[int, int], ...] = ()  # each part of the day next to a time, to take it out


def _name(fact: Fact) -> tuple:
    return fact.value, fact.minute or 0


def read(text: str, language: Language) -> Reading:
    """The facts of a sentence. Never cached: nothing that is said may stay in memory."""
    text = plain(text)
    tokens = _tokens(text, language)
    pieces = _pieces(_with_phones(tokens, text), language)
    facts = _rows_of_digits(_facts(pieces), text)
    clocks = {fact.start for fact in facts if fact.minute is not None}
    row = _Row(pieces)
    pieces = [
        replace(piece, part=NOON)
        if "day" in piece.marks and (time := row.get(row.skip(at + 1))) and time.start in clocks
        else piece
        for at, piece in enumerate(pieces)
    ]
    parts = [piece for piece in pieces if piece.part]
    beside = list(_beside(pieces, facts))
    facts = _with_parts(facts, [piece.part for piece in parts], beside)
    turns = [token for token in tokens if any(kind == "from_" for kind, _ in token.items)]
    ranges = {
        (_name(one), _name(two))
        for one, two in pairwise(facts)
        if any(one.start <= turn.start < two.start for turn in turns)
        and len(text[one.end : two.start].split()) <= 2
    }
    return Reading(
        tuple(facts),
        tuple(piece.part for piece in parts),
        frozenset(ranges),
        tuple((start, end) for start, end, _, _ in beside),
    )


def _beside(pieces: list[Piece], facts: list[Fact]) -> Iterable[tuple[int, int, str, int]]:
    """सुबह and रात को in front of a time, शाम को and PM behind it. Not रात का in front of dinner.

    Where it starts and ends, which part it is, and where its time starts.
    """
    row, starts = _Row(pieces), {fact.start for fact in facts}
    ends = {fact.end: fact.start for fact in facts}
    for at, piece in enumerate(pieces):
        if not piece.part:
            continue
        then, before = row.skip(at + 1), at - 1
        while row.has(before, "fill"):  # "in the" evening
            before -= 1
        time = ends.get(pieces[before].end) if before >= 0 else None
        ahead = pieces[then].start if then < len(pieces) else None
        if time is not None and piece.part in (AM, PM):
            yield pieces[before].end, piece.end, piece.part, time
        elif ahead in starts:
            yield piece.start, ahead, piece.part, ahead
        elif time is not None and (ahead is None or row.has(then, "break")):
            yield pieces[before].end, pieces[then - 1].end, piece.part, time


def _same(one: Fact, two: Fact) -> bool:
    if one.minute is None and two.minute is not None:
        one, two = two, one
    if one.minute is None:
        roles = {one.role, two.role} - {None}
        apart = one.part and two.part and two.part not in _NEAR[one.part]
        return one.value == two.value and len(roles) < 2 and not apart
    if two.minute is not None:
        halves = {one.half, two.half} - {None}
        return (one.value, one.minute) == (two.value, two.minute) and len(halves) < 2
    if two.role:
        return False
    if two.value == one.value + one.minute / 60:  # "three", or "three and a half"
        return True
    # "326" and "3.26", and 15 for three in the afternoon
    digits = {one.value * 100 + one.minute, round(one.value + one.minute / 100, 2)}
    if one.minute and two.value in digits:
        return True
    later = {one.value % 12 + 12} | ({24} if one.value == 12 else set())
    return one.minute == 0 and two.value in later and one.half != "am"


def _in_pieces(clock: Fact, others: tuple[Fact, ...]) -> set[int]:
    """Where the hour and the minutes of a time stand as two numbers: "3 26", "20 minutes at 3".

    A time with a colon needs them side by side.
    """
    if not clock.minute:
        return set()
    plain_ = [(at, fact) for at, fact in enumerate(others) if not fact.minute and fact.role is None]
    for at, one in plain_:
        for behind, two in plain_:
            values = one.value, two.value
            if behind == at + 1 and values == (clock.value, clock.minute):
                return {at, behind}
            if behind != at and values == clock.pieces:
                return {at, behind}
    return set()


def _in_two(number: Fact, others: tuple[Fact, ...]) -> set[int]:
    """350 as "3 50", which `in_digits` leaves open between a time and a price."""
    for at, (one, two) in enumerate(pairwise(others)):
        whole = one.minute is None and two.minute is None and number.minute is None
        hundreds = one.value in range(1, 13) and two.value in range(10, 100)
        if whole and hundreds and one.value * 100 + two.value == number.value:
            return {at, at + 1}
    return set()


def _unmatched(ones: tuple[Fact, ...], twos: tuple[Fact, ...]) -> tuple[list[Fact], list[Fact]]:
    left = {at for at, one in enumerate(ones) if not any(_same(one, two) for two in twos)}
    right = {at for at, two in enumerate(twos) if not any(_same(one, two) for one in ones)}
    for mine, my_left, others, their_left in ((ones, left, twos, right), (twos, right, ones, left)):
        for at in sorted(my_left):
            if found := _in_pieces(mine[at], others) or _in_two(mine[at], others):
                my_left.discard(at)
                their_left -= found
    kept = [ones[at] for at in sorted(left)], [twos[at] for at in sorted(right)]
    # "98 22 04" and "982204"
    first, second = (
        "".join(
            f"{int(fact.value)}" + (f"{fact.minute:02}" if fact.minute else "") for fact in side
        )
        for side in kept
    )
    return ([], []) if first == second and len(first) >= 5 else kept


def differ(original: Reading, text: Reading, *, strict: bool = True) -> bool:
    """Whether the two say different times, dates or amounts, as far as both can be read.

    Not `strict`, a number that can't be found at all in the translation is left to a reader.
    """
    missing, added = _unmatched(original.facts, text.facts)
    if any((two, one) in text.ranges and one != two for one, two in original.ranges):
        return True
    if any(fact.firm for fact in missing) and (strict or text.facts):
        return True
    if any(fact.firm for fact in added) and any(fact.firm for fact in original.facts):
        return True
    if _half_lost(original.facts, missing) or _half_lost(text.facts, added):
        return True
    # "Two sisters" and "three sisters". One of them alone may be "a couple", or no number at all.
    return any(_counts(fact) for fact in missing) and any(_counts(fact) for fact in added)


def _half_lost(facts: tuple[Fact, ...], lost: list[Fact]) -> bool:
    """Only one of two numbers side by side is there, as in "five ten" for a time."""
    return any(
        one.next
        and (one in lost) is not (two in lost)
        and not (one.role or two.role)
        and one.value in range(1, 13)
        and two.value in range(10, 60)
        for one, two in pairwise(facts)
    )


def _counts(fact: Fact) -> bool:
    return fact.firm or fact.in_digits or (fact.value != 1 and not fact.doubtful)


def other_part_of_day(original: Reading, text: Reading) -> bool:
    """Morning for evening. Between midnight and four, "morning" and "night" are the same."""
    ones, twos = original.parts, text.parts
    if not ones or not twos or any(two in _NEAR[one] for one in ones for two in twos):
        return False
    # And eleven in the morning is दोपहर for many.
    facts = [*original.facts, *text.facts]
    hours = {fact.value for fact in facts if fact.minute is not None}
    both = {*ones, *twos}
    late = hours & {12, 1, 2, 3, 4, 5} and both <= {MORNING, NIGHT, AM}
    return not (late or (hours & {10, 11} and both <= {MORNING, NOON, AM}))
