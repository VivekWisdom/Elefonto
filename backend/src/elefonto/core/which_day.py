"""Told "Sunday", Dictate once gave Monday's date. Here plain code compares the two.

The word wins only if it can mean nothing but the next such day. Otherwise the user picks the day in
the form.
"""

import itertools
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from . import numbers
from .certain import as_written, composed, is_known, others, tokens
from .language import Language
from .reminders import Draft, Repeat
from .rules import Person

# Romanised Hindi and a second name in Kannada, beside the ones that translation compares.
_MORE_DAYS = {
    0: "somvar somwar",
    1: "mangalvar mangalwar",
    2: "budhvar budhwar",
    3: "guruvar guruwar veervar veerwar",
    4: "shukravar shukrawar",
    5: "shanivar shaniwar",
    6: "ravivar raviwar itvar itwar ರವಿವಾರ",
}
# What makes a named weekday another one than the next: "not on Sunday", "the Sunday after next".
_ANOTHER = composed(
    """
    next not more other alternate last no never week weekend month today tonight tomorrow now till
    until after before later daily from by or again back january february march july august
    september october november december first second third fourth fifth sixth seventh eighth ninth
    tenth eleventh twelfth aaj kal abhi ab agle agla parso phir tak nahi nahin na hafta hafte baad
    roz pichli pichle
    आज अब अभी कल परसों अगला अगले तक नहीं हफ्ता हफ्ते हफ़्ता हफ़्ते बाद फिर रोज़ रोज पिछली पिछले
    उद्या परवा आठवडा आठवड्यात पर्यंत नको नाही मागच्या आत्ता आता
    নয় আজ আজকে কাল কালকে পরশু পর্যন্ত নেই না সপ্তাহে এখন এখনই রোজ গতবার আগেরবার শেষবার গত
    இன்று இன்னைக்கு நாளை நாளைக்கு வரை வரைக்கும் வாரம் இல்ல இல்லை வேண்டாம் முடியாது இப்போ இப்ப உடனே
    தினமும் போன
    ఈరోజు రేపు ఎల్లుండి వరకు వారం కాదు లేదు లేను కుదరదు ఇప్పుడు రోజు రోజులు గతసారి పోయినసారి
    ಇಂದು ಇವತ್ತು ನಾಳೆ ನಾಡಿದ್ದು ವರೆಗೆ ವಾರ ಇಲ್ಲ ಬೇಡ ಆಗಲ್ಲ ಈಗ
    ഇന്ന് നാളെ മറ്റന്നാൾ വരെ ആഴ്ച ഇല്ല വേണ്ട പറ്റില്ല ഇപ്പോൾ ഇപ്പൊ
    આજે આજ કાલે કાલ પરમદિવસે સુધી અઠવાડિયું અઠવાડિયે નથી નહીં હમણાં અત્યારે રોજ
    ਅੱਜ ਕੱਲ ਕੱਲ੍ਹ ਪਰਸੋਂ ਤੱਕ ਨਹੀਂ ਹਫ਼ਤਾ ਹਫ਼ਤੇ ਹੁਣ ਹੁਣੇ ਰੋਜ਼ ਪਿਛਲੀ
    ଆଜି କାଲି ପଅରଦିନ ପର୍ଯ୍ୟନ୍ତ ସପ୍ତାହ ସପ୍ତାହରେ ନାହିଁ ଏବେ ଗତ ଗତଥର
    sometime someday recently lately dobara vaapas wapas
    वापस दोबारा दुबारा आजच आत्ताच उद्याच पुन्हा परत পরে আজই কালই এক্ষুনি এক্ষুণি এখুনি এখনি এইমাত্র আবার
    இன்னிக்கு இன்றைக்கு நாளைக்கே இப்பவே இப்போவே மறுபடியும் ఇవాళ ఇవ్వాళ ఈరోజే రేపే ఇప్పుడే మళ్ళీ మళ్లీ
    ಇವತ್ತೇ ನಾಳೆಯೇ ಈಗಲೇ ಇವಾಗ ಈವಾಗ ഇന്നുതന്നെ ഇപ്പോൾത്തന്നെ ഉടനെ ഉടൻ വീണ്ടും હવે ફરી ફરીથી
    ਭਲਕੇ ਦੁਬਾਰਾ ଏଇନେ ଏଇକ୍ଷଣି ଏବେଇ ପୁଣି
    """
)

# An hour said as a word says nothing about the day, but "two Sundays" does.
_NUMBERS = composed(
    """
    one two three four five six seven eight nine ten eleven twelve
    ek do teen char chaar panch paanch chhe cheh saat aath nau das gyarah barah
    तीन चार पाँच पांच छह छः छे नौ दस ग्यारह बारह
    एक दो दोन पाच सहा सात आठ नऊ दहा अकरा बारा
    ஒரு ஒண்ணு ரெண்டு இரண்டு மூணு மூன்று நாலு நான்கு அஞ்சு ஐந்து ஆறு ஏழு எட்டு ஒன்பது ஒம்பது பத்து
    பதினொன்று பதினொரு பன்னிரண்டு பன்னெண்டு
    ఒంటి ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు
    ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು
    ഒരു രണ്ട് മൂന്ന് നാല് അഞ്ച് ആറ് ഏഴ് എട്ട് ഒമ്പത് ഒൻപത് പത്ത് പതിനൊന്ന് പന്ത്രണ്ട് ഉച്ചയ്ക്ക്
    വൈകിട്ട്
    એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ દસ અગિયાર બાર
    ਇੱਕ ਦੋ ਤਿੰਨ ਚਾਰ ਪੰਜ ਛੇ ਸੱਤ ਅੱਠ ਨੌਂ ਨੌ ਦਸ ਗਿਆਰਾਂ ਬਾਰਾਂ
    """
)
_TIMES = _NUMBERS | composed("mein दुपार")


def weekdays_in(text: str) -> set[int]:
    """In any of our languages, because the user may speak another one than their screens have."""
    lower = text.casefold()
    more = {day for day, all_ in _MORE_DAYS.items() if any(one in lower for one in all_.split())}
    return more.union(*(numbers.days_in(text, language) for language in Language))


def names_another_day(text: str) -> bool:
    """Beside a weekday something else speaks of a day: "tomorrow, and Papa on Sunday"."""
    return any(as_written(word) in _ANOTHER for word in tokens(text))


def _is_the_next_one(text: str, besides: str, people: Sequence[Person]) -> bool:
    """Nothing else in the text speaks of a day, and there is no word we don't know."""
    if re.search(r"\d ?[/-] ?\d", text):
        return False  # a date
    words = [as_written(word) for word in tokens(text)]
    for before, word in itertools.pairwise(words):
        if weekdays_in(word) and (before.isdecimal() or before in _NUMBERS):
            return False  # "in 2 Sundays"
    left_out = {as_written(word) for word in tokens(besides)}
    for word in others(text, people):
        if word in _ANOTHER or re.fullmatch(r"\d+(?:st|nd|rd|th)", word):
            return False
        if not (word in left_out or weekdays_in(word) or is_known(word) or word in _TIMES):
            return False
    return True


def as_said(
    draft: Draft,
    said: str,
    heard: str,
    note: str,
    name: str,
    people: Sequence[Person],
    now: datetime,
) -> Draft:
    """The form with the day that was said, or without one. `heard` is the sentence before names were
    spelled our way, `now` the user's local time."""
    days = weekdays_in(said)
    if draft.on_date is None or len(days) != 1 or draft.on_date.weekday() in days:
        return draft
    ahead = (min(days) - now.weekday()) % 7
    is_plain = (
        ahead > 0  # said on a Sunday, "Sunday" may be today or in a week
        and draft.repeat is not Repeat.DAILY
        and not weekdays_in(note)
        and weekdays_in(heard) in (set(), days)
        and _is_the_next_one(said, f"{note} {name}", people)
    )
    return replace(draft, on_date=now.date() + timedelta(days=ahead) if is_plain else None)
