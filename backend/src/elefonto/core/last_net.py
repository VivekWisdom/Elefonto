"""The last net: words that may be a stop request or an emergency, when no model could read a turn.

Prism reads every turn, and Sarvam 105B when Prism doesn't answer (`sarvam/safety.py`). Only when
neither does do these words decide, and never for good: a stop found here only pauses our calls until
the user has asked them. The words are in `words/alarms.py`. No network here.
"""

import re
import unicodedata
from functools import lru_cache

from .words import alarms, dangers
from .words.alarms import Alarms

# India's alphabets line up in Unicode, so a letter's place says the same in all of them.
_FIRST, _LAST = 0x0900, 0x0D7F
_SENTENCE = re.compile(r"[.!?।॥|;\n]+")
_CLAUSE = re.compile(r"[.!?।॥|;:,\n—–]+")
_SPLIT_CLAUSES = re.compile(r"[,:—–]+")
_NOT_A_LETTER = re.compile(r"[\"“”‘'’()\[\]…]")
_SPACE = re.compile(r"[\s\-_/]+")


def plain(said: str) -> str:
    """One spelling for what is written in several ways: no dots under letters, joiners or doublings."""
    text = unicodedata.normalize("NFD", said.lower())
    kept = []
    for letter in text:
        place = ord(letter)
        if _FIRST <= place <= _LAST:
            in_block = place % 0x80
            if in_block == 0x3C or in_block == 0x03:  # the dot under a letter, and the breath mark
                continue
            if in_block == 0x01 or place == 0x0A70:  # nasal marks
                letter = chr(place - in_block + 0x02)
            elif place == 0x0A71:  # Punjabi's doubling
                continue
        elif letter in "\u200b\u200c\u200d\ufeff" or unicodedata.combining(letter):
            continue
        kept.append(letter)
    text = unicodedata.normalize("NFC", "".join(kept))
    for one, other in alarms.SAME_LETTERS:
        text = text.replace(one, other)
    return text


# --- Hindi by ear. People switch to it on calls in every language, and Saaras then writes it in the
# letters of that call, or in English ones: "फ़ोन मत करो", "ফোন মাত করো" and "phone mat karo".

_BY_EAR = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनऩपफबभमयरऱलळऴवशषसह",
        "kkggnccjjnttddnttddnnpfbbmirrlllvsssh",
        strict=True,
    )
)
_BY_EAR |= dict.fromkeys("इईएऐऎिीेैॆऋृ", "i") | dict.fromkeys("उऊओऔऒऑुूोौॊॉ", "u")
_BY_EAR |= {"ं": "n"}
_DIGRAPHS = [("chh", "c"), ("ch", "c"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("th", "t")]
_DIGRAPHS += [("dh", "d"), ("bh", "b"), ("ph", "f"), ("jh", "j"), ("ck", "k"), ("x", "ks")]
_LATIN = str.maketrans("zqcweoy", "jkkviui")


def _word_by_ear(word: str) -> str:
    if known := alarms.HEARD_AS.get(word):
        return known
    if word.isascii():
        for two, one in _DIGRAPHS:
            word = word.replace(two, one if one != "c" else "\u0107")
        heard = word.translate(_LATIN).replace("\u0107", "c")
        starts = heard[:1] == "a"
        heard = heard.replace("a", "")
    else:
        starts = word[0] in "अआ"
        heard = "".join(_BY_EAR.get(letter, "") for letter in word)
    heard = re.sub(r"(.)\1+", r"\1", heard)
    if len(heard) > 1:
        heard = heard.removesuffix("h")
    return ("a" if starts else "") + heard


def _in_hindi_letters(letter: str) -> str:
    place = ord(letter)
    return chr(0x0900 + place % 0x80) if _FIRST <= place <= _LAST else letter


def by_ear(text: str) -> str:
    """How plain text sounds, roughly: consonants, and only two kinds of vowels."""
    heard = []
    for word in text.split():
        for call, sound in alarms.CALL_IN_OTHER_LETTERS:
            if word == call or word.startswith(call) and len(call) > 3:
                heard.append(sound)
                break
        else:
            heard.append(_word_by_ear("".join(map(_in_hindi_letters, word))))
    return " ".join(sound or "-" for sound in heard)  # one for each word


# --- phrases


_PARTS = ("call", "dont", "again", "machine", "end", "unwanted", "number", "remove")


def _phrases(text: str, words: Alarms) -> list[re.Pattern]:
    """One phrase a line. `*` is the rest of a word, and `…` is up to three words."""
    found = []
    for line in filter(None, map(str.strip, text.splitlines())):
        for part in _PARTS:
            line = line.replace("{" + part + "}", f"(?:{getattr(words, part)})")
        found.append(re.compile(f"(?<= )(?:{_as_regex(line)})(?= )"))
    return found


def _as_regex(phrase: str) -> str:
    # `plain` writes everything small, which would turn \S into \s.
    phrase = plain(phrase.replace(r"\S", "\x00"))
    phrase = re.sub(r"(?<!\x00)\*", "\x00*", phrase).replace("\x00", r"\S")
    return re.sub(r"…(\d?) ", lambda many: rf"(?:\S+ ){{0,{many[1] or 3}}}", phrase)


_NO_VOWEL = "".join(chr(start + 0x4D) for start in range(_FIRST, _LAST, 0x80))
_NEAR = 6  # words from one part of a sign to the next


def _beginnings(listed: str, *, sounds: bool) -> str:
    found = []
    for one in map(str.strip, listed.split("|")):
        text = _tidy(plain(one.removesuffix("."))).strip()
        text = by_ear(text) if sounds else text
        whole = one.endswith(".") or sounds and len(text) < 3  # too many words sound like it
        # "gas" ends in a sign for no vowel, which "gas's" doesn't have.
        found.append(re.escape(text) if whole else re.escape(text.rstrip(_NO_VOWEL)) + r"\S*")
    return f"(?<= )(?:{'|'.join(found)})(?= )"


def _signs(words: Alarms, *, sounds: bool = False) -> list[list[re.Pattern]]:
    """The parts of each sign, which count when they are near each other, in any order."""
    if not words.signs:
        return []
    parts = {}
    for name, listed in words.signs.items():
        either = [_beginnings(listed, sounds=sounds)]
        if name in dangers.LOANS and not sounds:
            either.append(_beginnings(dangers.LOANS[name], sounds=False))
        parts[name] = re.compile("|".join(either))
    shapes = filter(None, dangers.SHAPES.split("\n"))
    return [[parts[name] for name in shape.split(" & ")] for shape in shapes]


_HINDI = re.compile(r"[\u0900-\u097f]")  # what is in its own letters needn't be compared by ear


class _Net:
    """One language's words, ready to be looked for."""

    def __init__(self, words: Alarms) -> None:
        self.letters, self.by_ear = re.compile(words.letters), words.by_ear
        shapes = words.call != ""
        self.stops = _phrases((alarms.CLEAR_SHAPES if shapes else "") + words.stops, words)
        self.doubtful = _phrases((alarms.STOP_SHAPES if shapes else "") + words.doubtful, words)
        self.for_good = _phrases(words.for_good, words)
        self.another_time = _phrases(words.another_time, words)
        self.told = _phrases(words.told, words)
        self.dangers = _phrases(words.dangers, words)
        self.signs = _signs(words)
        self.signs_by_ear = _signs(words, sounds=True) if words.by_ear else []
        self.over = _phrases(words.over, words)
        self.fine = _phrases(words.fine, words)
        self.none = _phrases(words.none, words)


def _hit(patterns: list[re.Pattern], text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


@lru_cache
def _nets() -> list[_Net]:
    return [_Net(words) for words in alarms.ALARMS]


def _tidy(text: str) -> str:
    return f" {_SPACE.sub(' ', _NOT_A_LETTER.sub('', text)).strip()} "


class _Heard:
    """A piece of what they said, as each net that knows its letters reads it."""

    def __init__(self, text: str) -> None:
        self.nets = [net for net in _nets() if net.letters.search(text)]
        tidy = _tidy(text)
        self.texts = [f" {by_ear(tidy)} " if net.by_ear else tidy for net in self.nets]

    def net_has(self, net: _Net, which: str) -> bool:
        return _hit(getattr(net, which), self.texts[self.nets.index(net)])

    def has(self, which: str) -> bool:
        return any(self.net_has(net, which) for net in self.nets)


def _without_told(sentence: str) -> str:
    """Without what they told someone else, or what someone else said."""
    words = _tidy(sentence).split()
    heard = _Heard(sentence)
    starts = [
        text[: found.start()].count(" ") - 1
        for net, text in zip(heard.nets, heard.texts, strict=True)
        for pattern in net.told
        if (found := pattern.search(text))
    ]
    return " ".join(words[: min(starts, default=len(words))])


def may_be_a_stop(said: str) -> bool:
    sentences = (_SPLIT_CLAUSES.sub(" ", one) for one in _SENTENCE.split(plain(said)))
    heard = _Heard(" ".join(map(_without_told, sentences)))
    if heard.has("stops"):
        return True
    return heard.has("doubtful") and (heard.has("for_good") or not heard.has("another_time"))


_OTHER_INDIAN = re.compile(r"[\u0980-\u0d7f]")


def _so_far(clauses: list[str]) -> list[tuple[_Net, str]]:
    """What may be happening now, for each net: no stories, and nothing from before "I'm fine now".
    By ear, "leg" in Tamil is Hindi's "yesterday". So in those letters Tamil's own words decide."""
    kept: dict[_Net, list[str]] = {}
    for clause in clauses:
        heard = _Heard(clause)
        by_letters = {net for net in heard.nets if not net.by_ear}
        for net in heard.nets:
            judges = {net, *by_letters} if _OTHER_INDIAN.search(clause) else heard.nets
            so_far = kept.setdefault(net, [])
            if any(heard.net_has(one, "fine") for one in judges):
                so_far.clear()
            elif not any(heard.net_has(one, "over") for one in judges):
                so_far.append(clause)
    return [(net, " ".join(clauses)) for net, clauses in kept.items() if clauses]


def _is_there(pattern: re.Pattern, net: _Net, text: str) -> bool:
    """ "No chest pain" is no emergency."""
    for found in pattern.finditer(text):
        after = " " + " ".join(text[found.end() :].split()[:1]) + " "
        if not _hit(net.none, after):
            return True
    return False


def _are_near(sign: list[re.Pattern], text: str) -> bool:
    """Whether all parts of the sign are there, each a few words from the first one at most."""

    def places(pattern: re.Pattern) -> list[tuple[int, int]]:
        return [
            (text[: found.start()].count(" "), text[: found.end()].count(" "))
            for found in pattern.finditer(text)
        ]

    first, *others = map(places, sign)
    return any(
        all(
            any(
                end < near <= end + _NEAR or start - _NEAR <= near_end < start
                for near, near_end in other
            )
            for other in others
        )
        for start, end in first
    )


def _sees_danger(net: _Net, said: str) -> bool:
    tidy = _tidy(said)
    text = f" {by_ear(tidy)} " if net.by_ear else tidy
    return (
        any(_is_there(pattern, net, text) for pattern in net.dangers)
        or any(_are_near(sign, tidy) for sign in net.signs)
        or any(_are_near(sign, text) for sign in net.signs_by_ear if not _HINDI.search(said))
    )


def may_be_an_emergency(said: str) -> bool:
    return any(_sees_danger(net, now) for net, now in _so_far(_CLAUSE.split(plain(said))))


A_FEW_WORDS = 2


def is_short(said: str) -> bool:
    """A "yes" or a "hello" that nobody could read. Anything longer may have been a stop request."""
    return len(_tidy(plain(said)).split()) <= A_FEW_WORDS
