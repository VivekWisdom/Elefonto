"""Times, dates and amounts must survive a translation. No network here.

Both translation models get "a quarter to nine" wrong far more often than "8:45". Saaras already
writes digits in the Indian languages, but leaves English in words. So English is put into digits
before it is translated, and then plain code compares both sides: the numbers and clock times, in
digits or in words (`said_numbers.py`), the weekdays and the parts of the day.
"""

import re
import unicodedata

from . import day_words, said_numbers
from .language import Language
from .number_words import SPOKEN

_SMALL = {
    word: value
    for value, word in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ],
        1,
    )
}
_TENS = {
    word: value
    for value, word in enumerate(
        ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2
    )
}
_TENS = {word: value * 10 for word, value in _TENS.items()}
_BIG = {"hundred": 100, "thousand": 1000, "lakh": 100_000, "crore": 10_000_000}
_ORDINAL = {
    word: value
    for value, word in enumerate(
        [
            "first",
            "second",
            "third",
            "fourth",
            "fifth",
            "sixth",
            "seventh",
            "eighth",
            "ninth",
            "tenth",
            "eleventh",
            "twelfth",
            "thirteenth",
            "fourteenth",
            "fifteenth",
            "sixteenth",
            "seventeenth",
            "eighteenth",
            "nineteenth",
        ],
        1,
    )
} | {"twentieth": 20, "thirtieth": 30}

_HOURS = list(_SMALL)[:12]
_HOUR = rf"(?P<hour>{'|'.join(sorted(_HOURS, key=len, reverse=True))}|1[0-2]|[1-9])\b"
_ONES, _TEENS = "|".join(list(_SMALL)[:9]), "|".join(list(_SMALL)[9:])
_TENS_WORDS = "|".join(_TENS)
_TWO_DIGITS = rf"(?:(?:{_TENS_WORDS})(?:[ -](?:{_ONES}))?|{_TEENS})"
_MINUTES = rf"(?:{_TWO_DIGITS}|{_ONES}|[1-5]?\d)\b"
_THINGS = (
    r"rupees?|rs|bucks|paise|percent|per cent|hundred|thousand|lakhs?|crores?|kilos?|kg|grams?|"
    r"kilomet(?:er|re)s?|km|lit(?:er|re)s?|people|persons?|guests|kids|children|friends|minutes?|mins|"
    r"hours?|days?|weeks?|months?|years?|seconds?|times|tablets?|pills?|point|degrees?|pieces|boxes|"
    r"packets|rotis|chapatis|steps|pages|more|others?"
)
_NUMBER = "|".join([*_SMALL, *_TENS, *_ORDINAL])
_MORE = rf"(?![ -]?(?:{_THINGS})\b)(?![ -](?:{_NUMBER})\b)(?! and a )"
_SIGN = r"\b(?:at|by|till|until|before|after|since|exactly|nearly|almost) "
_SIGNED = re.compile(rf"{_SIGN}$", re.IGNORECASE)
_GOES_ON = re.compile(rf"\b(?:{_NUMBER}|{'|'.join(_BIG)})[ -]$", re.IGNORECASE)
_PARTS_SAID = dict.fromkeys(("at", "part", "said", "bare", "way", "how", "by", "hour", "after"))
_FROM = re.compile(r"\b(?:from|between) $", re.IGNORECASE)
_QUARTERS = re.compile(
    rf"\b(?:an? )?(?P<part>quarter|half)[ -](?P<way>past|to|after|before|till) {_HOUR}"
    rf"|(?P<at>{_SIGN})(?:a )?(?P<said>quarter) (?P<how>of) {_HOUR.replace('hour', 'after')}{_MORE}",
    re.IGNORECASE,
)
# "Five to ten people" is not a time, so the minutes need a sign that it is one. Nor is "from ten to
# five". "Twenty to four" can be nothing else, because nobody counts down.
_MINUTES_TO = re.compile(
    rf"(?:(?P<at>{_SIGN}|\b(?:it's|it’s|its|it is|it was) )(?P<part>{_MINUTES}) (?P<way>past|to|after)"
    rf"|\b(?P<said>{_MINUTES}) (?:minutes|minute|mins)"
    rf" (?P<how>past|to|after|before|till|of|short of)"
    rf"|\b(?P<bare>{_MINUTES}) (?P<by>past|to)) {_HOUR}{_MORE}",
    re.IGNORECASE,
)
_ZERO = rf"(?:(?:oh|o|zero) (?:{_ONES})|0[1-9])"
_HOUR_MINUTES = re.compile(
    rf"(?<![\d:.,-])\b{_HOUR}[ -](?P<part>{_TWO_DIGITS}|{_ZERO.replace('oh|o|zero) ', 'oh|o|zero)[ -]')})\b"
    rf"{_MORE}",
    re.IGNORECASE,
)
_HUNDREDS = re.compile(  # "three fifty rupees"
    rf"(?<![\d:.,-])\b{_HOUR} (?P<part>{_TWO_DIGITS}) (?=(?:rupees|bucks)\b)", re.IGNORECASE
)
# "Ten fifteen people" and "it's five ten" need the sign: many say two numbers for "about ten".
_ABOUT = {(5, 10), (10, 12), (10, 15), (10, 20), (12, 15), (5, 15), (12, 13), (8, 10), (4, 10)}
_IN_DIGITS = re.compile(
    rf"(?P<at>{_SIGN})(?P<hour>1[0-2]|[1-9]) (?P<part>[0-5]\d)\b{_MORE}"
    rf"|(?<![\d:.,])\b(?P<alone>1[0-2]|[1-9])[ .]?(?P<minutes>[0-5]\d)(?= ?[ap]\.?m\b| o'?clock)"
    rf"|(?P<by>{_SIGN})(?P<dotted>1[0-2]|[1-9])\.(?P<then>[0-5]\d)\b{_MORE}",
    re.IGNORECASE,
)
# "At fifteen forty five". Nineteen and twenty would be years.
_DAY_HOURS = {13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen"} | {
    18: "eighteen",
    21: "twenty[ -]one",
    22: "twenty[ -]two",
    23: "twenty[ -]three",
}
_AFTER_NOON = re.compile(
    rf"(?P<at>\b(?:at|by|till|until|before|after) )(?P<hour>{'|'.join(_DAY_HOURS.values())})"
    rf" (?P<part>{_TWO_DIGITS}){_MORE}",
    re.IGNORECASE,
)
# What a number after these is: no time, though it sounds like one.
_NAMED = re.compile(
    r"\b(?:room|flat|house|number|flight|bus|coach|platform|gate|page|pin|code|block|plot|ward|bed|"
    r"route|sector|apartment|door|extension|no) (?:number |no )?$",
    re.IGNORECASE,
)
_TRAVELS = re.compile(
    r"\b(?:train|bus|flight|leaves?|leaving|left|starts?|come|coming|came|meet|meeting|reach|now|late|"
    r"time|clock|alarm|wake|woke|arrives?|appointment|class|shift|show|movie|match|call|lands?)\b",
    re.IGNORECASE,
)
_AMOUNT = re.compile(r"\b(?:rupees?|rs|bucks)\b|₹", re.IGNORECASE)
_MANY = re.compile(r" (?!is\b|was\b|this\b|onwards\b)[a-z]+s\b", re.IGNORECASE)
_RUNS = re.compile(r" (?:train|bus|flight|show|sharp|o'?clock)\b", re.IGNORECASE)
_PRICE = re.compile(
    r"\b(?:cost|costs|price|pay|paid|spent|worth|rent|bill|charged?|owes?|gave|sent?d?|rupees|₹)\b",
    re.IGNORECASE,
)
_O_CLOCK = re.compile(rf"\b{_HOUR}(?= o'?clock\b| ?[ap]\.?m\b)", re.IGNORECASE)
_AT_HOUR = re.compile(
    rf"(?P<at>\b(?:at|by|till|until|around|before|after) ){_HOUR}"
    r"(?=\s*[.,?!]|\s*$| (?:in the|at night|tonight|tomorrow|today|on|every|sharp|and|or)\b)",
    re.IGNORECASE,
)

_ON_CLOCK = re.compile(
    r" ?(?:[ap]\.?m\b|o'?clock|in the|at night|tonight|tomorrow|today|sharp|\w+day\b)",
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z]+")
_LEAVE = 13  # "two of us" and "ten minutes" come through a translation well as words
_ROW = 4  # this many single digits in a row are a phone number or a code

# Saaras sometimes leaves a quarter or a half in words. It means a time only before "o'clock".
_CLOCK_WORDS: dict[Language, tuple[dict[str, tuple[int, int]], str, dict[str, str], str]] = {
    # prefixes (hours to add, minutes), the hours from one to twelve, whole words, "o'clock"
    Language.HINDI: (
        {"पौने": (-1, 45), "सवा": (0, 15), "साढ़े": (0, 30)},
        "एक दो तीन चार पाँच|पांच छह|छः|छे सात आठ नौ दस ग्यारह बारह",
        {"डेढ़": "1:30", "ढाई": "2:30"},
        " बज",
    ),
    Language.MARATHI: (
        {"पावणे": (-1, 45), "सव्वा": (0, 15), "साडे": (0, 30)},
        "एक दोन तीन चार पाच सहा सात आठ नऊ दहा अकरा बारा",
        {"दीड": "1:30", "अडीच": "2:30"},
        " वाज",
    ),
    Language.GUJARATI: (
        {"પોણા": (-1, 45), "સવા": (0, 15), "સાડા": (0, 30)},
        "એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ દસ અગિયાર બાર",
        {"દોઢ": "1:30", "અઢી": "2:30"},
        " વાગ",
    ),
    Language.PUNJABI: (
        {"ਪੌਣੇ": (-1, 45), "ਸਵਾ": (0, 15), "ਸਾਢੇ": (0, 30)},
        "ਇੱਕ ਦੋ ਤਿੰਨ ਚਾਰ ਪੰਜ ਛੇ ਸੱਤ ਅੱਠ ਨੌਂ ਦਸ ਗਿਆਰਾਂ ਬਾਰਾਂ",
        {"ਡੇਢ": "1:30", "ਢਾਈ": "2:30"},
        " ਵਜ",
    ),
    Language.BENGALI: (
        {"পৌনে": (-1, 45), "সোয়া": (0, 15), "সাড়ে": (0, 30)},
        "এক দুই|দু তিন চার পাঁচ ছয়|ছ সাত আট নয়|ন দশ এগারো|এগারোটা বারো",
        {"দেড়": "1:30", "আড়াই": "2:30"},
        "ট",
    ),
    Language.ODIA: (
        {"ପୌଣେ": (-1, 45), "ସୱା": (0, 15), "ସାଢ଼େ": (0, 30)},
        "ଏକ|ଗୋଟିଏ ଦୁଇ ତିନି ଚାରି ପାଞ୍ଚ ଛଅ ସାତ ଆଠ ନଅ ଦଶ ଏଗାର ବାର",
        {"ଦେଢ଼": "1:30", "ଅଢ଼େଇ": "2:30"},
        "ଟା",
    ),
}

# Monday to Sunday. The beginnings are enough, because the endings change.
_DAYS: dict[Language, str] = {
    Language.ENGLISH: "monday tuesday wednesday thursday friday saturday sunday",
    Language.HINDI: "सोमवार मंगलवार बुधवार गुरुवार|गुरूवार|बृहस्पतिवार शुक्रवार शनिवार रविवार|इतवार",
    Language.MARATHI: "सोमवार मंगळवार बुधवार गुरुवार|गुरूवार शुक्रवार शनिवार रविवार",
    Language.BENGALI: "সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার|বেস্পতিবার শুক্রবার শনিবার রবিবার",
    Language.GUJARATI: "સોમવાર મંગળવાર બુધવાર ગુરુવાર|ગુરૂવાર શુક્રવાર શનિવાર રવિવાર",
    Language.PUNJABI: "ਸੋਮਵਾਰ ਮੰਗਲਵਾਰ ਬੁੱਧਵਾਰ ਵੀਰਵਾਰ ਸ਼ੁੱਕਰਵਾਰ ਸ਼ਨੀਵਾਰ|ਸ਼ਨਿੱਚਰਵਾਰ|ਸ਼ਨੀਚਰਵਾਰ ਐਤਵਾਰ",
    Language.ODIA: "ସୋମବାର ମଙ୍ଗଳବାର ବୁଧବାର ଗୁରୁବାର ଶୁକ୍ରବାର ଶନିବାର ରବିବାର",
    Language.TAMIL: "திங்கள்|திங்கட் செவ்வாய் புதன் வியாழ வெள்ளிக் சனிக் ஞாயிற்று|ஞாயிறு|ஞாயித்து",
    Language.TELUGU: "సోమవార మంగళవార బుధవార గురువార శుక్రవార శనివార ఆదివార",
    Language.KANNADA: "ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ",
    Language.MALAYALAM: "തിങ്കളാ ചൊവ്വാ ബുധനാ വ്യാഴാ വെള്ളിയാ ശനിയാ ഞായറാ",
}
# "Until Friday": alone the word is silver, or Saturn.
_DAYS_BESIDE = {Language.TAMIL: {4: "வெள்ளி (?:வர|முத|அன்)", 5: "சனி (?:வர|முத|அன்)"}}
# Shorter names, and the English ones as people say them. Some mean something else too: "silver" is
# Friday in Tamil. So they never say which day it is, only that the day wasn't lost.
_DAYS_TOO: dict[Language, str] = {
    Language.ENGLISH: r"\b(?:mon|tues?|wed|thur?s?|fri|sat|sun|weekends?)\b",
    Language.HINDI: "मंगल|बुध|गुरु|शुक्र|शनि|शनिच|वीरवार|जुमे|सोम|मंडे|ट्यूज़?डे|वेडनेस|वेन्सडे|थर्सडे|फ्राइडे|फ़्राइडे|सैटरडे|संडे",
    Language.MARATHI: "मंगळ|बुध|गुरु|शुक्र|शनि|रवि|सोम|मंडे|ट्यूज|वेन्सडे|थर्सडे|फ्रायडे|सॅटर्डे|संडे",
    Language.BENGALI: "সোম|মঙ্গল|বুধ|বৃহস্পতি|শুক্র|শনি|রোববার|রবি|মানডে|সানডে|স্যাটারডে|ফ্রাইডে",
    Language.GUJARATI: "સોમ|મંગળ|બુધ|ગુરુ|શુક્ર|શનિ|રવિ|મંડે|સન્ડે|સેટરડે|ફ્રાઇડે",
    Language.PUNJABI: "ਸੋਮ|ਮੰਗਲ|ਬੁੱਧ|ਬੁਧ|ਵੀਰ|ਸ਼ੁੱਕਰ|ਜੁੰਮ|ਸ਼ਨੀ|ਸ਼ਨਿੱਚਰ|ਛਨਿੱਛਰ|ਐਤ|ਮੰਡੇ|ਸੰਡੇ|ਸੈਟਰਡੇ|ਫਰਾਈਡੇ",
    Language.ODIA: "ସୋମ|ମଙ୍ଗଳ|ବୁଧ|ଗୁରୁ|ଶୁକ୍ର|ଶନି|ରବି|ମଣ୍ଡେ|ସଣ୍ଡେ",
    Language.TAMIL: "திங்க|செவ்வா|புதன|வியாழ|வெள்ளி|சனி|ஞாயி|மண்டே|டியூஸ்டே|தர்ஸ்டே|ஃப்ரைடே|சாட்டர்டே|சண்டே",
    Language.TELUGU: "సోమ|మంగళ|బుధ|గురు|బేస్త|లక్ష్మివార|శుక్ర|శని|ఆది|మండే|ఫ్రైడే|సాటర్డే|సండే",
    Language.KANNADA: "ಸೋಮ|ಮಂಗಳ|ಬುಧ|ಗುರು|ಶುಕ್ರ|ಶನಿ|ಭಾನು|ರವಿವಾರ|ಆದಿತ್ಯ|ಮಂಡೇ|ಫ್ರೈಡೇ|ಸಾಟರ್ಡೇ|ಸಂಡೇ",
    Language.MALAYALAM: "തിങ്ക|ചൊവ്വ|ബുധ|വ്യാഴ|വെള്ളി|ശനി|ഞായ|മൺഡേ|ഫ്രൈഡേ|സാറ്റർഡേ|സൺഡേ|സണ്ടേ",
}

# The same by day, Monday to Sunday. "Saturday and Sunday" is "शनि और रविवार" for many, and in Tamil
# Saturday alone could be Saturn. So a day that seems to be missing isn't, if its short name is there.
_SHORT_DAYS: dict[Language, str] = {
    Language.ENGLISH: r"mon tues? wed thur?s? fri sat sun",
    Language.HINDI: "सोम मंगल बुध गुरु|वीरवार शुक्र|जुमे शनि रवि|संडे",
    Language.MARATHI: "सोम मंगळ बुध गुरु|गुरू शुक्र शनि रवि",
    Language.BENGALI: "সোম মঙ্গল বুধ বৃহস্পতি শুক্র শনি রবি|রোববার",
    Language.GUJARATI: "સોમ મંગળ બુધ ગુરુ|ગુરૂ શુક્ર શનિ રવિ",
    Language.PUNJABI: "ਸੋਮ ਮੰਗਲ ਬੁੱਧ|ਬੁਧ ਵੀਰ ਸ਼ੁੱਕਰ|ਜੁੰਮ ਸ਼ਨੀ|ਸ਼ਨਿੱਚਰ ਐਤ",
    Language.ODIA: "ସୋମ ମଙ୍ଗଳ ବୁଧ ଗୁରୁ ଶୁକ୍ର ଶନି ରବି",
    Language.TAMIL: "திங்க செவ்வா புதன வியாழ வெள்ளி சனி ஞாயி",
    Language.TELUGU: "సోమ మంగళ బుధ గురు|బేస్త శుక్ర శని ఆది",
    Language.KANNADA: "ಸೋಮ ಮಂಗಳ ಬುಧ ಗುರು ಶುಕ್ರ ಶನಿ ಭಾನು|ರವಿವಾರ|ಆದಿತ್ಯ",
    Language.MALAYALAM: "തിങ്ക ചൊവ്വ ബുധ വ്യാഴ വെള്ളി ശനി ഞായ",
}


def _same_letters(text: str) -> str:
    """Letters such as ढ़ can be typed in two ways that look the same."""
    return unicodedata.normalize("NFC", text)


# --- into digits


def _clock(hour: str, minutes: int, *, before: bool = False) -> str:
    value = _SMALL.get(hour.lower()) or int(hour)
    if before:
        value, minutes = value - 1 or 12, 60 - minutes
    return f"{value}:{minutes:02}"


def _minute(said: str) -> int:
    words = re.split(r"[ -]", said.lower())
    return sum(
        int(word) if word.isdigit() else _SMALL.get(word) or _TENS.get(word) or 0 for word in words
    )


def _english_times(text: str) -> str:
    def past(match: re.Match) -> str:
        said, ahead = _PARTS_SAID | match.groupdict(), match.string[: match.start()]
        part = (said["part"] or said["said"] or said["bare"]).lower()
        minutes = {"quarter": 15, "half": 30}.get(part) or _minute(part)
        way = (said["way"] or said["how"] or said["by"]).lower()
        before = way not in ("past", "after")
        hour = (said["hour"] or said["after"]).lower()
        # "From twenty to ten" is two numbers, and so is "six to eight".
        ranges = said["bare"] and way == "to"
        ranges = ranges and (minutes <= _minute(hour) or _FROM.search(ahead))
        # "Ten minutes of two songs."
        songs = way == "of" and _MANY.match(match.string, match.end())
        # "Six past one" in "twenty six past one", or in a sentence that breaks off.
        if (
            not minutes
            or ranges
            or songs
            or (part == "half" and before)
            or (not said["at"] and _GOES_ON.search(ahead))
        ):
            return match.group()
        at = said.get("at") or ""
        if way in ("before", "after", "short of") and not at and not _SIGNED.search(ahead):
            at = "at "  # "Come ten minutes before four"
        return at + _clock(hour, minutes, before=before)

    def together(match: re.Match) -> str:
        minutes, ahead = _minute(match["part"]), match.string[: match.start()]
        hour = _SMALL.get(match["hour"].lower()) or int(match["hour"])
        if _GOES_ON.search(ahead):
            return match.group()  # "twenty one fifteen"
        strong = _SIGNED.search(ahead)
        # "I paid three fifty", but not in "send 500 rupees around three fifty".
        price = _PRICE.search(match.string) and not _AMOUNT.search(match.string)
        strong = strong or _RUNS.match(match.string, match.end())
        if minutes >= 60 or _NAMED.search(ahead) or (price and not strong):
            return f"{hour}{minutes:02}"
        after = _ON_CLOCK.match(match.string, match.end())
        if not (strong or after or _TRAVELS.search(match.string)):
            # "It's two fifty" may be a price. Whoever reads the whole sentence can tell.
            if minutes in (10, 20, 25, 50):
                return f"{hour} {minutes}"
            if (hour, minutes) in _ABOUT:
                return match.group()
        return f"{hour}:{minutes:02}"

    def digits(match: re.Match) -> str:
        if match["alone"]:
            return f"{match['alone']}:{match['minutes']}"
        if match["dotted"]:
            return f"{match['by']}{match['dotted']}:{match['then']}"
        return f"{match['at']}{match['hour']}:{match['part']}"

    def later(match: re.Match) -> str:
        hour = next(
            hour for hour, said in _DAY_HOURS.items() if re.fullmatch(said, match["hour"].lower())
        )
        return f"{match['at']}{hour}:{_minute(match['part']):02}"

    def alone(match: re.Match) -> str:
        return (match.groupdict().get("at") or "") + str(
            _SMALL.get(match["hour"].lower(), match["hour"])
        )

    for pattern, digits_of in (
        (_QUARTERS, past),
        (_MINUTES_TO, past),
        (_IN_DIGITS, digits),
        (_AFTER_NOON, later),
        (
            _HUNDREDS,
            lambda match: f"{_clock(match['hour'], _minute(match['part']))} ".replace(":", ""),
        ),
        (_HOUR_MINUTES, together),
        (_O_CLOCK, alone),
        (_AT_HOUR, alone),
    ):
        text = pattern.sub(digits_of, text)
    return text


def _value(words: list[str]) -> int:
    total = part = 0
    for word in words:
        if word == "hundred":
            part = (part or 1) * 100
        elif word in _BIG:
            total, part = total + (part or 1) * _BIG[word], 0
        else:
            value = _SMALL.get(word) or _TENS.get(word) or _ORDINAL.get(word) or 0
            # "Nineteen eighty four" and "twenty twenty six" are years.
            part = part * 100 + value if part in (19, 20) and value >= 10 else part + value
    return total + part


def _goes_on(words: list[str], word: str) -> bool:
    """Whether a number word belongs to the number before it: "eight" after "twenty", not "two"."""
    last = words[-1]
    if last in _ORDINAL:
        return False
    if word in _BIG or last in _BIG:
        return True
    if last in _TENS:
        return (_SMALL.get(word) or _ORDINAL.get(word) or 99) < 10 or (
            words == ["twenty"] and (word in _TENS or word in _SMALL)
        )
    return words == ["nineteen"] and word in _TENS


_SMALL_OR_DIGITS = rf"(?:{_TWO_DIGITS}|{_ONES}|\d+)"
_BROKEN = re.compile(
    rf"\b(?P<whole>{_SMALL_OR_DIGITS}|an?) and (?:an? )?(?P<part>half|quarter|three quarters?)"
    rf" (?P<unit>{'|'.join(_BIG)})s?\b"
    rf"|\b(?:(?P<point>{_SMALL_OR_DIGITS}) point (?P<tenth>{_ONES})|(?P<digits>\d+\.\d+))"
    rf" (?P<size>{'|'.join(_BIG)})s?\b"
    rf"|\bhalf an? (?P<of>{'|'.join(_BIG)})\b",
    re.IGNORECASE,
)
_HALVES = {"half": 0.5, "quarter": 0.25, "three quarter": 0.75, "three quarters": 0.75}


def _english_parts(text: str) -> str:
    """ "Two and a half lakh"."""

    def whole(match: re.Match) -> str:
        if match["of"]:
            return str(_BIG[match["of"].lower()] // 2)
        if match["digits"]:
            value, unit = float(match["digits"]), match["size"]
        elif match["point"]:
            value, unit = (
                _minute(match["point"]) + _SMALL[match["tenth"].lower()] / 10,
                match["size"],
            )
        else:
            said = match["whole"].lower()
            value = (1 if said in ("a", "an") else _minute(said)) + _HALVES[match["part"].lower()]
            unit = match["unit"]
        return str(round(value * _BIG[unit.lower()]))

    return _BROKEN.sub(whole, text)


_UNITS = "|".join(_BIG)
_WITH_UNITS = re.compile(  # "1 lakh 50 thousand"
    rf"(?<![\d:.,])\b\d{{1,3}} (?:{_UNITS})s?\b(?:(?: and)? \d{{1,3}} (?:{_UNITS})s?\b)*",
    re.IGNORECASE,
)
_AND_A_HALF = re.compile(rf"\b(?:an?|one) ({_UNITS}) and a half\b", re.IGNORECASE)
_PLURAL = re.compile(rf"(?<=[a-z\d] )({_UNITS})s(?= (?!of\b))", re.IGNORECASE)


def _english_units(text: str) -> str:
    """ "1 lakh 50 thousand", "a lakh and a half", "two lakhs"."""

    def total(match: re.Match) -> str:
        pairs = re.findall(rf"(\d+) ({_UNITS})", match.group(), re.IGNORECASE)
        return str(sum(int(count) * _BIG[unit.lower()] for count, unit in pairs))

    text = _AND_A_HALF.sub(lambda match: str(_BIG[match[1].lower()] * 3 // 2), text)
    return _PLURAL.sub(r"\1", _WITH_UNITS.sub(total, text))


def _english_amounts(text: str) -> str:
    found = list(_WORD.finditer(text))
    known = _SMALL.keys() | _TENS.keys() | _BIG.keys() | _ORDINAL.keys()
    pieces, done, at = [], 0, 0
    while at < len(found):
        words, end = [], at
        while end < len(found):
            word = found[end].group().lower()
            between = text[found[end - 1].end() : found[end].start()] if end > at else ""
            joins = word == "and" and words and words[-1] in _BIG and between == " "
            after = found[end + 1].group().lower() if end + 1 < len(found) else ""
            if joins and after in known - _BIG.keys():
                end += 1
                continue
            if word not in known or (words and between not in (" ", "-")):
                break
            if words and not _goes_on(words, word):
                break
            words.append(word)
            end += 1
        if not words:
            at += 1
            continue
        start = found[at].start()
        value = _value(words)
        exact = words[-1] not in _ORDINAL
        rest = text[found[end - 1].end() :].lower()
        money = re.match(r" (?:rupees?|percent|per cent)\b", rest)
        half = rest.startswith((" and a half", " and a quarter"))
        if (value >= (_LEAVE if exact else 4) or money) and not half:
            if words[0] in _BIG and re.search(r"\ba $", text[done:start], re.IGNORECASE):
                start -= 2
            ending = "" if exact else "th"
            if not exact and value % 100 not in (11, 12, 13):
                ending = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
            pieces += [text[done:start], f"{value}{ending}"]
            done = found[end - 1].end()
        at = end
    return "".join([*pieces, text[done:]])


def _english_rows(text: str) -> str:
    """Phone numbers, said one digit at a time, also with "double two"."""
    digit = "|".join(["zero", "oh", "o(?!['’])", *list(_SMALL)[:9]])
    one = rf"(?:(?:double|triple) )?(?:{digit})"

    def join(match: re.Match) -> str:
        found, times = [], 1
        for word in match.group().lower().split():
            if word in ("double", "triple"):
                times = 2 if word == "double" else 3
                continue
            found.append(str(_SMALL.get(word, 0)) * times)
            times = 1
        return "".join(found) if len("".join(found)) >= _ROW else match.group()

    return re.sub(rf"\b{one}\b(?: {one}\b)+", join, text, flags=re.IGNORECASE)


def _english(text: str) -> str:
    return _english_amounts(_english_units(_english_parts(_english_times(_english_rows(text)))))


def _indian_times(text: str, language: Language) -> str:
    """Halves, quarters and "twenty to four", which the models get wrong when they are words."""
    if language in _CLOCK_WORDS:
        prefixes, hours, whole, clock = _CLOCK_WORDS[language]
        for prefix, (add, minutes) in prefixes.items():
            for hour, names in enumerate(hours.split(), 1):
                digits = f"{hour + add or 12}:{minutes}"
                pattern = rf"{_same_letters(prefix)}\s*(?:{_same_letters(names)})(?={clock})"
                text = re.sub(pattern, digits, text)
        for word, digits in whole.items():
            text = re.sub(rf"{_same_letters(word)}(?={clock})", digits, text)
    pieces, done = [], 0
    for fact in said_numbers.read(text, language).facts:
        if not fact.how or fact.minute is None:
            continue
        # "Until half past seven": the "until" stays, whether it is a word of its own or not.
        clock, end = SPOKEN[language].o_clock, fact.end
        if fact.how == "pair":  # "3 26"
            clock, end = "", fact.until
        elif fact.how == "part":
            endings = [
                ending
                for ending in SPOKEN[language].half_endings.split("|")
                if ending and text[fact.start : fact.until].endswith(ending)
            ]
            glued = max(endings, key=len, default="")
            if not glued or unicodedata.category(glued[0]) == "Lo":
                clock, end = "", fact.until - len(glued)
        pieces += [text[done : fact.start], f"{fact.value}:{fact.minute:02}{clock}"]
        done = end
    return "".join([*pieces, text[done:]])


def in_digits(text: str, language: Language) -> str:
    """The same words, with times, dates and larger amounts written as digits."""
    if language is Language.ENGLISH:
        return _english(text)
    text = _same_letters(text)
    # People mix: "three twenty six पर", and codemix writes it like that.
    if re.search("[A-Za-z]{3}", text):
        text = _english(text)
    return _indian_times(text, language)


# --- comparing


def found_in(text: str) -> set[str]:
    """The numbers in a text, whatever digits it uses. "7:00" is the same as "7"."""
    plain = "".join(str(unicodedata.digit(char)) if char.isdecimal() else char for char in text)
    plain = re.sub(r"(?<=\d),(?=\d{2,3}(?!\d))", "", plain)
    plain = re.sub(r"(?<=\d)[:.]00(?!\d)", "", plain)
    return {number.lstrip("0") or "0" for number in re.findall(r"\d+", plain)}


def days_in(text: str, language: Language) -> set[int]:
    text = _same_letters(text).casefold()
    return {
        day
        for day, names in enumerate(_DAYS[language].split())
        if any(_same_letters(name) in text for name in names.split("|"))
    } | {day for day, beside in _DAYS_BESIDE.get(language, {}).items() if re.search(beside, text)}


def as_read(text: str, language: Language) -> tuple[str, said_numbers.Reading]:
    """What is found in a text, and the text in which its places count."""
    text = in_digits(text, language)
    if language is Language.ENGLISH:
        text = re.sub(
            rf"\b(?:(?P<whole>{_SMALL_OR_DIGITS}) and an? (?P<part>half|quarter)"
            rf"|an? (?P<thing>[a-z]+) and an? (?P<rest>half|quarter))\b",
            lambda found: str(
                (_minute(found["whole"]) if found["whole"] else 1)
                + _HALVES[(found["part"] or found["rest"]).lower()]
            ),
            text,
            flags=re.IGNORECASE,
        )
    return text, said_numbers.read(text, language)


def days_at(text: str, language: Language) -> list[tuple[int, int, int]]:
    """Each weekday, 0 for Monday, and where it begins and ends. Also those said in English."""
    found = []
    for one in {language, Language.ENGLISH}:
        names = [
            (name, day) for day, names in enumerate(_DAYS[one].split()) for name in names.split("|")
        ] + [(name, day) for day, name in _DAYS_BESIDE.get(one, {}).items()]
        for name, day in names:
            for match in re.finditer(rf"(?<!\w){_same_letters(name)}", text, re.IGNORECASE):
                found.append((match.start(), match.end(), day))
    return sorted(found)


def _are_named(days: set[int], text: str, language: Language) -> bool:
    """Whether each of these is there, even if only by its short name."""
    names, text = _SHORT_DAYS[language].split(), _same_letters(text).casefold()
    end = r"\b" if language is Language.ENGLISH else ""
    return all(re.search(rf"(?<!\w)(?:{_same_letters(names[day])}){end}", text) for day in days)


def _names_a_day(text: str, language: Language) -> bool:
    names = _same_letters(_DAYS_TOO[language])
    return bool(re.search(names, _same_letters(text).casefold()))


def names_part_of_day(text: str, language: Language) -> bool:
    return bool(said_numbers.read(text, language).parts)


def without_added_part(original: str, text: str, source: Language, target: Language) -> str:
    """Takes out a part of the day next to a time when nobody said it. Models like to add one.

    Elsewhere it stays: in Hindi, dinner is "the night's food".
    """
    _, said = as_read(original, source)
    # "15:26" says the half of the day too.
    if not said.facts or said.parts or any(fact.half for fact in said.facts):
        return text
    return _without_part_beside(_same_letters(text), target)


def _without_part_beside(text: str, language: Language) -> str:
    """The text without any part of the day that stands beside a time."""
    read = said_numbers.read(text, language)
    if language is Language.ENGLISH:
        parts = "morning|afternoon|evening|night"
        ends = {fact.end for fact in read.facts}
        starts = {fact.start for fact in read.facts}
        after = rf" ?(?:[ap]\.m\.|[ap]\.?m\b|(?:in the|at) (?:{parts})\b|tonight\b)"
        before = rf" (?:{parts})(?= at (?P<time>\S))"

        def gone(match: re.Match) -> str:
            beside = match.start("time") in starts if match["time"] else match.start() in ends
            return "" if beside else match.group()

        return re.sub(rf"{after}|{before}", gone, text, flags=re.IGNORECASE)
    pieces, done = [], 0
    for start, end in read.beside:
        pieces.append(text[done:start])
        done = end
    return "".join([*pieces, text[done:]])


def adds(original: str, text: str, source: Language, target: Language) -> bool:
    """Whether the text names a number or a weekday though the original has none at all. Models like to
    make up a day and a time: "ask if the parcel came" once became "came on Monday at 3"."""
    digits = re.search(r"\d", text) and not re.search(r"\d", in_digits(original, source))
    if digits and not as_read(original, source)[1].facts:
        return True
    said = days_in(original, source) or _names_a_day(original, source)
    return bool(days_in(text, target) and not said)


def survive(
    original: str, text: str, source: Language, target: Language, *, strict: bool = True
) -> bool:
    """Whether a translation kept every time, number, weekday and part of the day, and added none.

    When not `strict`, a number may also have become a word that only a reader can check.
    """
    (_, before), (_, after) = as_read(original, source), as_read(text, target)
    days, translated = days_in(original, source), days_in(text, target)
    if not days or not translated:
        if days and strict and not _names_a_day(text, target):
            return False
    elif not (
        _are_named(days - translated, text, target)
        and _are_named(translated - days, original, source)
    ):
        return False
    if day_words.differ(original, text, source, target):
        return False
    if said_numbers.other_part_of_day(before, after):
        return False
    if said_numbers.differ(before, after, strict=strict):
        return False
    if not before.facts or (not after.facts and not strict):
        return True
    if before.parts:
        # "Eight in the morning" must not become a bare "eight".
        said = _same_letters(in_digits(original, source))
        beside = _without_part_beside(said, source) != said
        told = after.parts or any(fact.half for fact in after.facts)
        return bool(told) or not beside or not strict
    return without_added_part(original, text, source, target) == _same_letters(text)
