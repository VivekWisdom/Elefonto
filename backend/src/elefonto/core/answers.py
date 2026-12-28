"""What the AI answers on Today, aloud and on the screen. No network here, and no model writes it.

Every line is fixed, in `core/words`. Only a name, a day and a time are filled in. A spoken answer
counts only for "Call Mammi now?", and only if it is nothing but a yes.
"""

import re
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from . import certain
from .language import Language, in_language
from .lines import clean_name
from .rules import Person
from .words import CALL_WORDS
from .words.shape import Answer

# What each line has to be about. The rest have nothing to fill in.
ABOUT_A_REMINDER = {Answer.SAVED}
ABOUT_SOMEONE = {
    line for line, text in CALL_WORDS[Language.ENGLISH].answers.lines.items() if "{person" in text
} - ABOUT_A_REMINDER

# A name ending in one of these takes the second ending: Malayalam and Bengali vowels, Latin ones.
_VOWEL_LAST = re.compile(r"[അ-ഹാ-ൌ\u09be-\u09ccaeiouy]$", re.IGNORECASE)
_THIS_WEEK = 7  # days. "Sunday" is the next one, so a later one is said by its date


class _Name(str):
    """`{person:-നെ|-യെ}` writes the name with the ending that fits."""

    def __format__(self, endings: str) -> str:
        after_consonant, _, after_vowel = endings.partition("|")
        return str(self) + (after_vowel if _VOWEL_LAST.search(self) else after_consonant)


def day_text(day: date, today: date, language: Language) -> str:
    words = CALL_WORDS[language].answers
    weekday = words.days.split()[day.weekday()]
    if day == today:
        return words.today
    if day == today + timedelta(days=1):
        return words.tomorrow.format(day=weekday)
    if today < day < today + timedelta(days=_THIS_WEEK):
        return weekday
    return words.date.format(number=day.day, month=words.months.split()[day.month - 1])


def time_text(at: time, language: Language) -> str:
    """In digits, which the voice says well (`scripts/eval_spoken_numbers.py`)."""
    words = CALL_WORDS[language].answers
    begun = [part for hour, part in words.parts.items() if hour <= at.hour]
    part = begun[-1] if begun else list(words.parts.values())[-1]  # the night goes on after 12
    clock = str(at.hour % 12 or 12)
    if at.minute:
        return words.minutes.format(part=part, clock=f"{clock}:{at.minute:02}")
    said = words.one_o_clock if clock == "1" and words.one_o_clock else words.hour
    return said.format(part=part, clock=clock)


def text(
    line: Answer,
    language: Language,
    person: Person | None = None,
    when: datetime | None = None,
    today: date | None = None,
) -> str:
    """`when` and `today` are on the user's clock, and only for a reminder."""
    filled = {}
    if person:
        filled["person"] = _Name(clean_name(in_language(person.name, language)))
    if when and today:
        filled["day"] = day_text(when.date(), today, language)
        filled["time"] = time_text(when.time(), language)
    return CALL_WORDS[language].answers.lines[line].format(**filled)


# --- a spoken yes


# Some names sound like a refusal: "मत करो" isn't "Matt, do it". So these are looked for first.
_REFUSES = certain.composed(
    """
    no not don never later tomorrow मत mat ना na नहीं नही nahi nahin कल kal परसों parso
    नको नका नाही उद्या না নয় নেই কাল কালকে পরশু ના નહીં નહિ નથી કાલે કાલ ਨਾ ਨਹੀਂ ਮਤ ਕੱਲ ਕੱਲ੍ਹ ਭਲਕੇ
    வேண்டாம் இல்ல இல்லை நாளை நாளைக்கு వద్దు లేదు కాదు రేపు ಬೇಡ ಇಲ್ಲ ನಾಳೆ വേണ്ട ഇല്ല നാളെ
    ନା ନାହିଁ ନୁହେଁ କାଲି
    """
)
_JI = certain.composed("जी ji ਜੀ જી")  # a yes alone, and nothing but polite after a name


def is_yes(texts: Sequence[str], person: Person, language: Language) -> bool:
    """Only if every word is a yes, their name, or one that goes with a yes: "yes, call her now".
    "Okay" and "go ahead" are one too, because he has just asked, and it only opens the call page.
    "Yes, but later", "yes, call Papa" and "hmm" are none. `texts` are the tidy one and the one as it
    was heard, and both have to be. People also say it in Hindi or English."""
    said = [text for text in texts if text]
    words = [CALL_WORDS[one].answers for one in {language, Language.HINDI, Language.ENGLISH}]
    yes = set().union(*(certain.composed(one.yes) for one in words))
    beside = set().union(*(certain.composed(one.beside_yes) for one in words)) | {"!", "।"}
    do_it = [certain.composed(each) for one in words for each in one.do_it.split(",")]
    beside = beside.union(*do_it)

    def is_clear(text: str) -> bool:
        every, left = certain.tokens(text), certain.others(text, [person])
        if _REFUSES & {certain.as_written(word) for word in every}:
            return False
        found = set(left)
        named = len(left) < len(every)
        agrees = bool(found & yes) or any(
            each <= found and not (named and each <= _JI) for each in do_it
        )
        return agrees and found <= yes | beside

    return bool(said) and all(map(is_clear, said))
