"""The last net: words that may be a stop request or an emergency, when no model could read a turn.

Prism reads every turn, and Sarvam 105B when Prism doesn't answer (`sarvam/safety.py`). Only when
neither does do these words decide, and never for good: a stop found here only pauses our calls until
the user has asked them. The words are in `words/alarms.py`. No network here.
"""

import re
import unicodedata
from functools import lru_cache

from .words import alarms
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

    def has(self, which: str) -> bool:
        return any(
            _hit(getattr(net, which), text) for net, text in zip(self.nets, self.texts, strict=True)
        )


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


def _so_far(clauses: list[str]) -> str:
    """What may be happening now: no stories, and nothing from before "I'm fine now"."""
    kept: list[str] = []
    for clause in clauses:
        heard = _Heard(clause)
        if heard.has("fine"):
            kept.clear()
        elif not heard.has("over"):
            kept.append(clause)
    return " ".join(kept)


def _is_there(pattern: re.Pattern, net: _Net, text: str) -> bool:
    """ "No chest pain" is no emergency."""
    for found in pattern.finditer(text):
        after = " " + " ".join(text[found.end() :].split()[:1]) + " "
        if not _hit(net.none, after):
            return True
    return False


def may_be_an_emergency(said: str) -> bool:
    now = _Heard(_so_far(_CLAUSE.split(plain(said))))
    return any(
        _is_there(pattern, net, text)
        for net, text in zip(now.nets, now.texts, strict=True)
        for pattern in net.dangers
    )


A_FEW_WORDS = 2


def is_short(said: str) -> bool:
    """A "yes" or a "hello" that nobody could read. Anything longer may have been a stop request."""
    return len(_tidy(plain(said)).split()) <= A_FEW_WORDS
