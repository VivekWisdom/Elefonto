"""What the elephant on Today may do without a press. No network here.

Only what can be undone: a reminder in which nothing is left to choose, and "not today". Dictate's
form is never enough. The sentence itself has to say the day and the time, and hold no word that we
don't know. Whatever isn't sure is asked, as before. It may ask too often, never too rarely.
"""

import re
import unicodedata
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from . import certain, incoming, numbers, which_day
from .language import Language
from .rules import Person
from .tell import Outcome, Task, Understood, _read

_TODAY = certain.composed(
    """
    today tonight aaj आज आजच আজ আজকে আজই இன்று இன்னைக்கு இன்னிக்கு இன்றைக்கு ఈరోజు ఈరోజే ఇవాళ ఇవ్వాళ
    ಇಂದು ಇವತ್ತು ಇವತ್ತೇ ഇന്ന് ഇന്നുതന്നെ આજે આજ ਅੱਜ ଆଜି
    """
)
_TOMORROW = certain.composed(
    """
    tomorrow kal कल उद्या उद्याच কাল কালকে কালই আগামীকাল நாளை நாளைக்கு நாளைக்கே రేపు రేపే ನಾಳೆ ನಾಳೆಯೇ
    നാളെ કાલે કાલ ਕੱਲ ਕੱਲ੍ਹ ਭਲਕੇ କାଲି ଆସନ୍ତାକାଲି
    """
)
_NOT = certain.composed(
    """
    not no don dont t nahi nahin mat नहीं मत नको नाही নয় না வேண்டாம் இல்ல இல்லை వద్దు కాదు ಬೇಡ ಅಲ್ಲ വേണ്ട
    അല്ല નહીં ન ਨਹੀਂ ਨਾ ନୁହେଁ ନାହିଁ ନା
    """
)
# We know these words, but with one of them it isn't one plain reminder: it comes back, it hangs on
# something, or it is about a reminder that is there already.
_NOT_PLAIN = certain.composed(
    """
    every each daily weekly mondays tuesdays wednesdays thursdays fridays saturdays sundays
    har roz हर रोज़ रोज रोज़ाना रोजाना दर दररोज प्रत्येक প্রতি প্রতিদিন রোজ ஒவ்வொரு தினமும் ప్రతి రోజూ ಪ್ರತಿ
    ಪ್ರತಿದಿನ എല്ലാ ദിവസവും દર રોજ દરરોજ ਹਰ ਰੋਜ਼ ପ୍ରତି ପ୍ରତିଦିନ
    if unless maybe agar shayad अगर शायद जर যদি ஒருவேளை ఒకవేళ ಒಂದು-ವೇಳೆ જો ਜੇ ଯଦି
    delete remove close cancel stop change move hatao mitao हटाओ मिटाओ बंद बदलो
    did was were had
    """
)
# "Remind me" in forms that `certain` doesn't know. None is a first name.
_REMIND = certain.composed("ਕਰਾਉਣਾ karana karaana dila")
# Which part of the day a word is, and the hours it may mean. The beginnings are enough.
_PARTS = [
    (
        range(4, 12),
        "morning सुबह सवेर सकाळ সকাল ভোর સવાર ਸਵੇਰ ସକାଳ காலை ఉదయ పొద్దున ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ രാവിലെ",
    ),
    (
        range(12, 17),
        "afternoon दोपहर दुपार দুপুর બપોર ਦੁਪਹਿਰ ଦ୍ୱିପ୍ରହର ଖରାବେଳ மதிய మధ్యాహ్న ಮಧ್ಯಾಹ್ನ ഉച്ച",
    ),
    (
        range(16, 22),
        (
            "evening शाम संध्याकाळ सायंकाळ বিকেল বিকাল সন্ধ্যা সন্ধে સાંજ ਸ਼ਾਮ ସନ୍ଧ୍ୟା சாயங்கால மாலை సాయంత్ర "
            "ಸಂಜೆ ಸಾಯಂಕಾಲ വൈകുന്നേര വൈകിട്ട്"
        ),
    ),
    (
        [*range(19, 24), *range(4)],
        "tonight night रात रात्र রাত રાત ਰਾਤ ରାତି ராத்திரி இரவு రాత్రి ರಾತ್ರಿ രാത്രി",
    ),
]


def _languages(text: str) -> set[Language]:
    return {incoming.language_of(text, usual) for usual in (Language.HINDI, Language.MARATHI)}


def _part_fits(at: time, text: str) -> bool | None:
    """Whether the part of the day in the text goes with this time. None if it names none."""
    plain = unicodedata.normalize("NFC", text).casefold()
    if half := re.search(r"\d ?([ap])\.?m\b", plain):
        return (half[1] == "p") == (at.hour >= 12)
    if not any(numbers.names_part_of_day(text, language) for language in Language):
        return None

    def begins(word: str) -> bool:
        start = r"\b" if word.isascii() else ""
        return bool(re.search(start + unicodedata.normalize("NFC", word), plain))

    said = [hours for hours, names in _PARTS if any(map(begins, names.split()))]
    return len(said) == 1 and at.hour in said[0]


def _day_is_said(day: date, text: str, besides: str, people: Sequence[Person], today: date) -> bool:
    """As "today", "tomorrow" or a weekday that can only be the next one."""
    words = set(certain.others(text, people))
    near = {ahead for ahead, names in enumerate((_TODAY, _TOMORROW)) if words & names}
    weekdays = which_day.weekdays_in(text)
    if not which_day.is_the_only_day(text, besides, people, _TODAY | _TOMORROW | _REMIND):
        return False
    if near:
        return not weekdays and near == {(day - today).days}
    return weekdays == {day.weekday()} and 0 < (day - today).days < 7


def _numbers_fit(at: time, text: str, *, must: bool) -> bool:
    """The text has the numbers of this time, and no other."""
    hours, minutes = {str(at.hour), str(at.hour % 12 or 12)}, {str(at.minute)} - {"0"}
    for language in _languages(text):
        found = numbers.found_in(numbers.in_digits(text, language))
        if not found and not must:
            return True
        if found & hours and minutes <= found <= hours | minutes:
            return True
    return False


def _time_is_said(at: time, row: dict, said: str, heard: str) -> bool:
    if not isinstance(row.get("time"), str):
        return False  # only "in the evening": the hour is ours
    if not _numbers_fit(at, said, must=True) or not _numbers_fit(at, heard, must=False):
        return False
    fits = _part_fits(at, said)
    # "At six" is in the evening: nobody plans a call for six in the morning. "At eight" is either.
    return 13 <= at.hour <= 18 if fits is None else fits


def may_do(
    found: Understood,
    form: str | None,
    said: str,
    heard: str,
    people: Sequence[Person],
    now: datetime,
) -> bool:
    """Whether it can be done now and only told. `now` is the user's local time, `heard` the
    sentence before names were spelled our way. Whether danger was looked for is up to the caller."""
    if found.outcome is not Outcome.CARD:
        return False
    row, texts = _read(form), [text for text in (said, heard) if text]
    besides = " ".join(one for one in (row.get("note"), row.get("name")) if isinstance(one, str))
    words = [set(certain.others(text, people)) for text in texts]

    if found.task is Task.NOT_TODAY:
        return bool(texts) and all(
            one & _TODAY
            and one & _NOT
            and not one & (_TOMORROW | _NOT_PLAIN)
            and not which_day.weekdays_in(text)
            and which_day.is_the_only_day(text, besides, people, _TODAY | _NOT)
            for text, one in zip(texts, words, strict=True)
        )

    draft = found.draft
    if found.task is not Task.REMIND or not found.person or not draft or draft.repeat:
        return False
    if draft.on_date is None or draft.at_time is None or not isinstance(row.get("date"), str):
        return False
    if datetime.combine(draft.on_date, draft.at_time, now.tzinfo) <= now + timedelta(minutes=1):
        return False
    return (
        not any(one & (_NOT_PLAIN | _NOT) for one in words)
        and all(_day_is_said(draft.on_date, one, besides, people, now.date()) for one in texts)
        and _time_is_said(draft.at_time, row, said, heard)
    )
