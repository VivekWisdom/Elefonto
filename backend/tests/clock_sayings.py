"""How people say a clock time in eleven languages, for tests. Written apart from the checker.

The numbers in `spoken_numbers.json` come from AI4Bharat's indic-numtowords (MIT, see `spoken_numbers.LICENSE`), so a spelling
that the checker doesn't know shows up. The sentences around them are written by hand.
"""

import json
import re
from collections.abc import Callable
from pathlib import Path

from elefonto.core.language import Language

_NUMBERS = json.loads(Path(__file__).with_name("spoken_numbers.json").read_text())
WORDS = {
    language: [
        [word.replace("_", " ") for word in names.split("|")]
        for names in _NUMBERS[language.value].split()
    ]
    for language in Language
    if language is not Language.ENGLISH
}
_ONES = [
    "zero",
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
]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty"]


def english(value: int) -> str:
    if value < 20:
        return _ONES[value]
    return f"{_TENS[value // 10]} {_ONES[value % 10]}".removesuffix(" zero")


ALL = [(hour, minute) for hour in range(1, 13) for minute in range(60)]


def _english(hour: int, minute: int) -> list[str]:
    h, m, after = english(hour), english(minute), english(hour % 12 + 1)
    said = [f"at {hour}:{minute:02}", f"at {hour}:{minute:02} PM", f"at {hour}:{minute:02} am"]
    if not minute:
        return [*said, f"at {h} o'clock", f"at {h}", f"at {hour} pm", f"{h} o'clock"]
    said += [f"at {h} oh {m}" if minute < 10 else f"at {h} {m}", f"at {m} minutes past {h}"]
    if minute >= 10:
        said += [f"at {hour} {minute}", f"at {h} {m.replace(' ', '-')}", f"by {h} {m} pm"]
        said += [f"at {h} {m} in the morning", f"at {hour}.{minute} pm"]
    if minute % 5 == 0:
        said.append(f"at {m} past {h}")
    if minute > 30:
        left = english(60 - minute)
        said += [f"at {left} minutes to {after}", f"at {left} minutes before {after}"]
        said += [f"at {left} to {after}"] if minute % 5 == 0 else []
    if minute == 15:
        said += [f"at a quarter past {h}", f"at quarter past {h}"]
    if minute == 30:
        said += [f"at half past {h}", f"at half past {h} in the evening"]
    if minute == 45:
        said += [f"at a quarter to {after}", f"at quarter to {after}"]
    return said


def _indian(
    language: Language,
    *,
    at: str,  # after digits
    sharp: str,  # after an hour in words
    pair: str,  # hour and minutes, one after the other
    past: str,
    to: list[str],
    half: Callable[[int, list[list[str]]], list[str]],
    quarter: Callable[[int, list[list[str]]], list[str]],
    three: Callable[[int, list[list[str]]], list[str]],
    parts: tuple[str, str],
) -> Callable[[int, int], list[str]]:
    words, zero = WORDS[language], {Language.TAMIL: ""}.get(language)

    def native(text: str) -> str:
        if zero == "":  # Tamil's own digits aren't used
            return text
        base = {
            Language.TELUGU: 0xC66,
            Language.KANNADA: 0xCE6,
            Language.MALAYALAM: 0xD66,
            Language.BENGALI: 0x9E6,
            Language.GUJARATI: 0xAE6,
            Language.PUNJABI: 0xA66,
            Language.ODIA: 0xB66,
        }.get(language, 0x966)
        return "".join(chr(base + int(char)) if char.isdigit() else char for char in text)

    def say(hour: int, minute: int) -> list[str]:
        after, left = hour % 12 + 1, 60 - minute
        clock = f"{hour}:{minute:02}"
        said = [f"{clock}{at}", f"{native(clock)}{at}", f"{clock} PM"]
        said += [f"{parts[0]} {clock}{at}", f"{parts[1]} {clock}{at}"]
        for h in words[hour]:
            if not minute:
                said += [sharp.format(h=h), sharp.format(h=hour)]
                continue
            for m in words[minute]:
                said.append(past.format(h=h, m=m))
                if minute >= 10:
                    said.append(pair.format(h=h, m=m))
        if not minute:
            return said
        said.append(past.format(h=hour, m=minute))
        if minute >= 10:
            said += [f"{hour} {minute}{at}", f"{hour}.{minute}{at}"]
        if minute > 30:
            said += [one.format(h=words[after][0], m=words[left][0]) for one in to]
            said += [one.format(h=after, m=left) for one in to]
        # ഇരുപത്താറ് and ന് make ഇരുപത്താറിന്.
        said = [re.sub("[്ു]~", "ി", one) for one in said]
        for told, says, about in ((30, half, hour), (15, quarter, hour), (45, three, hour)):
            if minute == told:
                said += says(about, words)
        return said

    return say


def _with(before: str, after: str, *, next_: bool = False, special: dict[int, str] | None = None):
    """साढ़े तीन: a word in front of the hour."""

    def say(hour: int, words: list[list[str]]) -> list[str]:
        if special and hour in special:
            return [special[hour] + after]
        return [before + word + after for word in words[hour % 12 + 1 if next_ else hour]]

    return say


def _each(*texts: str):
    """ஏழரை: written out for every hour, because the word changes."""
    rows = [text.split("|") for text in texts]
    assert all(len(row) == 12 for row in rows), [len(row) for row in rows]
    return lambda hour, _words: [row[hour - 1] for row in rows]


SAY: dict[Language, Callable[[int, int], list[str]]] = {
    Language.ENGLISH: _english,
    Language.HINDI: _indian(
        Language.HINDI,
        at=" बजे",
        sharp="{h} बजे",
        pair="{h} {m} पर",
        past="{h} बजकर {m} मिनट पर",
        to=["{h} बजने में {m} मिनट पर", "{h} बजने से {m} मिनट पहले", "{h} बजे से {m} मिनट पहले"],
        half=_with("साढ़े ", " बजे", special={1: "डेढ़", 2: "ढाई"}),
        quarter=_with("सवा ", " बजे"),
        three=_with("पौने ", " बजे", next_=True),
        parts=("सुबह", "शाम"),
    ),
    Language.MARATHI: _indian(
        Language.MARATHI,
        at=" वाजता",
        sharp="{h} वाजता",
        pair="{h} {m}ला",
        past="{h} वाजून {m} मिनिटांनी",
        to=["{h} वाजायला {m} मिनिटं असताना", "{h} वाजायला {m} मिनिटे कमी असताना"],
        half=lambda hour, words: [
            *_with("साडे", " वाजता", special={1: "दीड", 2: "अडीच"})(hour, words),
            *_with("साडे ", " वाजता", special={1: "दीड", 2: "अडीच"})(hour, words),
        ],
        quarter=lambda hour, words: [
            *_with("सव्वा", " वाजता")(hour, words),
            *_with("सव्वा ", " वाजता")(hour, words),
        ],
        three=lambda hour, words: [
            *_with("पावणे", " वाजता", next_=True)(hour, words),
            *_with("पावणे ", " वाजता", next_=True)(hour, words),
        ],
        parts=("सकाळी", "संध्याकाळी"),
    ),
    Language.GUJARATI: _indian(
        Language.GUJARATI,
        at=" વાગ્યે",
        sharp="{h} વાગ્યે",
        pair="{h} ને {m}ે",
        past="{h} વાગીને {m} મિનિટે",
        to=["{h} વાગવામાં {m} મિનિટે", "{h} વાગવામાં {m} મિનિટ બાકી હોય ત્યારે"],
        half=_with("સાડા ", " વાગ્યે", special={1: "દોઢ", 2: "અઢી"}),
        quarter=_with("સવા ", " વાગ્યે"),
        three=_with("પોણા ", " વાગ્યે", next_=True),
        parts=("સવારે", "સાંજે"),
    ),
    Language.PUNJABI: _indian(
        Language.PUNJABI,
        at=" ਵਜੇ",
        sharp="{h} ਵਜੇ",
        pair="{h} {m} ਤੇ",
        past="{h} ਵੱਜ ਕੇ {m} ਮਿੰਟ ਤੇ",
        to=["{h} ਵੱਜਣ ਵਿੱਚ {m} ਮਿੰਟ ਤੇ", "{h} ਵੱਜਣ ਤੋਂ {m} ਮਿੰਟ ਪਹਿਲਾਂ"],
        half=_with("ਸਾਢੇ ", " ਵਜੇ", special={1: "ਡੇਢ", 2: "ਢਾਈ"}),
        quarter=_with("ਸਵਾ ", " ਵਜੇ"),
        three=_with("ਪੌਣੇ ", " ਵਜੇ", next_=True),
        parts=("ਸਵੇਰੇ", "ਸ਼ਾਮ ਨੂੰ"),
    ),
    Language.BENGALI: _indian(
        Language.BENGALI,
        at="টায়",
        sharp="{h}টায়",
        pair="{h}টা {m}ে",
        past="{h}টা বেজে {m} মিনিটে",
        to=["{h}টা বাজতে {m} মিনিটে", "{h}টা বাজার {m} মিনিট আগে"],
        half=_with("সাড়ে ", "টায়", special={1: "দেড়", 2: "আড়াই"}),
        quarter=_with("সোয়া ", "টায়"),
        three=_with("পৌনে ", "টায়", next_=True),
        parts=("সকাল", "সন্ধ্যা"),
    ),
    Language.ODIA: _indian(
        Language.ODIA,
        at="ଟାରେ",
        sharp="{h}ଟାରେ",
        pair="{h}ଟା {m}ରେ",
        past="{h}ଟା ବାଜି {m} ମିନିଟରେ",
        to=["{h}ଟା ବାଜିବାକୁ {m} ମିନିଟ ଥିବାବେଳେ", "{h}ଟା ବାଜିବାର {m} ମିନିଟ ପୂର୍ବରୁ"],
        half=_with("ସାଢ଼େ ", "ଟାରେ", special={1: "ଦେଢ଼", 2: "ଅଢ଼େଇ"}),
        quarter=_with("ସୱା ", "ଟାରେ"),
        three=_with("ପୌଣେ ", "ଟାରେ", next_=True),
        parts=("ସକାଳ", "ସନ୍ଧ୍ୟା"),
    ),
    Language.TAMIL: _indian(
        Language.TAMIL,
        at=" மணிக்கு",
        sharp="{h} மணிக்கு",
        pair="{h} {m}க்கு",
        past="{h} மணி {m} நிமிஷத்துக்கு",
        to=["{h} மணிக்கு {m} நிமிஷம் முன்னாடி", "{h} மணிக்கு {m} நிமிடம் இருக்கும்போது"],
        half=_each(
            "ஒன்றரை மணிக்கு|இரண்டரை மணிக்கு|மூன்றரை மணிக்கு|நான்கரை மணிக்கு|ஐந்தரை மணிக்கு|ஆறரை மணிக்கு|"
            "ஏழரை மணிக்கு|எட்டரை மணிக்கு|ஒன்பதரை மணிக்கு|பத்தரை மணிக்கு|பதினொன்றரை மணிக்கு|பன்னிரண்டரை மணிக்கு",
            "ஒண்ணரை மணிக்கு|ரெண்டரைக்கு|மூணரைக்கு|நாலரைக்கு|அஞ்சரைக்கு|ஆறரைக்கு|ஏழரைக்கு|எட்டரைக்கு|ஒம்பதரைக்கு|"
            "பத்தரைக்கு|பதினொண்ணரைக்கு|பன்னெண்டரைக்கு",
        ),
        quarter=_each(
            "ஒன்றேகால் மணிக்கு|இரண்டேகால் மணிக்கு|மூன்றேகால் மணிக்கு|நான்கேகால் மணிக்கு|ஐந்தேகால் மணிக்கு|"
            "ஆறேகால் மணிக்கு|ஏழேகால் மணிக்கு|எட்டேகால் மணிக்கு|ஒன்பதேகால் மணிக்கு|பத்தேகால் மணிக்கு|"
            "பதினொன்றேகால் மணிக்கு|பன்னிரண்டேகால் மணிக்கு",
            "ஒண்ணே காலுக்கு|ரெண்டே காலுக்கு|மூணே காலுக்கு|நாலே காலுக்கு|அஞ்சே காலுக்கு|ஆறே காலுக்கு|ஏழே காலுக்கு|"
            "எட்டே காலுக்கு|ஒம்பதே காலுக்கு|பத்தே காலுக்கு|பதினொண்ணே காலுக்கு|பன்னெண்டே காலுக்கு",
        ),
        three=_each(
            "ஒன்றே முக்கால் மணிக்கு|இரண்டே முக்கால் மணிக்கு|மூன்றே முக்கால் மணிக்கு|நான்கே முக்கால் மணிக்கு|"
            "ஐந்தே முக்கால் மணிக்கு|ஆறே முக்கால் மணிக்கு|ஏழே முக்கால் மணிக்கு|எட்டே முக்கால் மணிக்கு|"
            "ஒன்பதே முக்கால் மணிக்கு|பத்தே முக்கால் மணிக்கு|பதினொன்றே முக்கால் மணிக்கு|பன்னிரண்டே முக்கால் மணிக்கு",
            "ஒண்ணேமுக்காலுக்கு|ரெண்டேமுக்காலுக்கு|மூணேமுக்காலுக்கு|நாலேமுக்காலுக்கு|அஞ்சேமுக்காலுக்கு|"
            "ஆறேமுக்காலுக்கு|ஏழேமுக்காலுக்கு|எட்டேமுக்காலுக்கு|ஒம்பதேமுக்காலுக்கு|பத்தேமுக்காலுக்கு|"
            "பதினொண்ணேமுக்காலுக்கு|பன்னெண்டேமுக்காலுக்கு",
        ),
        parts=("காலை", "சாயங்காலம்"),
    ),
    Language.TELUGU: _indian(
        Language.TELUGU,
        at=" గంటలకు",
        sharp="{h} గంటలకు",
        pair="{h} {m}కి",
        past="{h} గంటల {m} నిమిషాలకు",
        to=["{h} గంటలకు {m} నిమిషాలు తక్కువ", "{h} గంటలకు {m} నిమిషాల ముందు", "{m} నిమిషాలు తక్కువ {h}"],
        half=_each(
            "ఒకటిన్నర గంటలకు|రెండున్నర గంటలకు|మూడున్నర గంటలకు|నాలుగున్నర గంటలకు|ఐదున్నర గంటలకు|ఆరున్నర గంటలకు|"
            "ఏడున్నర గంటలకు|ఎనిమిదిన్నర గంటలకు|తొమ్మిదిన్నర గంటలకు|పదిన్నర గంటలకు|పదకొండున్నర గంటలకు|"
            "పన్నెండున్నర గంటలకు",
            "ఒకటిన్నరకి|రెండున్నరకి|మూడున్నరకి|నాలుగున్నరకి|ఐదున్నరకి|ఆరున్నరకి|ఏడున్నరకి|ఎనిమిదిన్నరకి|తొమ్మిదిన్నరకి|"
            "పదిన్నరకి|పదకొండున్నరకి|పన్నెండున్నరకి",
        ),
        quarter=_each(
            "ఒకటింపావుకి|రెండుంపావుకి|మూడుంపావుకి|నాలుగుంపావుకి|ఐదుంపావుకి|ఆరుంపావుకి|ఏడుంపావుకి|ఎనిమిదింపావుకి|"
            "తొమ్మిదింపావుకి|పదింపావుకి|పదకొండుంపావుకి|పన్నెండుంపావుకి",
        ),
        three=_each(
            "పావు తక్కువ రెండు గంటలకు|పావు తక్కువ మూడు గంటలకు|పావు తక్కువ నాలుగు గంటలకు|పావు తక్కువ ఐదు గంటలకు|"
            "పావు తక్కువ ఆరు గంటలకు|పావు తక్కువ ఏడు గంటలకు|పావు తక్కువ ఎనిమిది గంటలకు|పావు తక్కువ తొమ్మిది గంటలకు|"
            "పావు తక్కువ పది గంటలకు|పావు తక్కువ పదకొండు గంటలకు|పావు తక్కువ పన్నెండు గంటలకు|పావు తక్కువ ఒంటిగంటకి",
        ),
        parts=("ఉదయం", "సాయంత్రం"),
    ),
    Language.KANNADA: _indian(
        Language.KANNADA,
        at=" ಗಂಟೆಗೆ",
        sharp="{h} ಗಂಟೆಗೆ",
        pair="{h} {m}ಕ್ಕೆ",
        past="{h} ಗಂಟೆ {m} ನಿಮಿಷಕ್ಕೆ",
        to=["{h} ಗಂಟೆಗೆ {m} ನಿಮಿಷ ಮುಂಚೆ", "{h} ಗಂಟೆಗೆ {m} ನಿಮಿಷ ಕಡಿಮೆ", "{h} ಗಂಟೆಯಾಗಲು {m} ನಿಮಿಷ ಇರುವಾಗ"],
        half=_each(
            "ಒಂದೂವರೆ ಗಂಟೆಗೆ|ಎರಡೂವರೆ ಗಂಟೆಗೆ|ಮೂರೂವರೆ ಗಂಟೆಗೆ|ನಾಲ್ಕೂವರೆ ಗಂಟೆಗೆ|ಐದೂವರೆ ಗಂಟೆಗೆ|ಆರೂವರೆ ಗಂಟೆಗೆ|"
            "ಏಳೂವರೆ ಗಂಟೆಗೆ|ಎಂಟೂವರೆ ಗಂಟೆಗೆ|ಒಂಬತ್ತೂವರೆ ಗಂಟೆಗೆ|ಹತ್ತೂವರೆ ಗಂಟೆಗೆ|ಹನ್ನೊಂದೂವರೆ ಗಂಟೆಗೆ|ಹನ್ನೆರಡೂವರೆ ಗಂಟೆಗೆ",
            "ಒಂದೂವರೆಗೆ|ಎರಡೂವರೆಗೆ|ಮೂರೂವರೆಗೆ|ನಾಲ್ಕೂವರೆಗೆ|ಐದೂವರೆಗೆ|ಆರೂವರೆಗೆ|ಏಳೂವರೆಗೆ|ಎಂಟೂವರೆಗೆ|ಒಂಬತ್ತೂವರೆಗೆ|ಹತ್ತೂವರೆಗೆ|"
            "ಹನ್ನೊಂದೂವರೆಗೆ|ಹನ್ನೆರಡೂವರೆಗೆ",
        ),
        quarter=_each(
            "ಒಂದೂಕಾಲು ಗಂಟೆಗೆ|ಎರಡೂಕಾಲು ಗಂಟೆಗೆ|ಮೂರೂಕಾಲು ಗಂಟೆಗೆ|ನಾಲ್ಕೂಕಾಲು ಗಂಟೆಗೆ|ಐದೂಕಾಲು ಗಂಟೆಗೆ|ಆರೂಕಾಲು ಗಂಟೆಗೆ|"
            "ಏಳೂಕಾಲು ಗಂಟೆಗೆ|ಎಂಟೂಕಾಲು ಗಂಟೆಗೆ|ಒಂಬತ್ತೂಕಾಲು ಗಂಟೆಗೆ|ಹತ್ತೂಕಾಲು ಗಂಟೆಗೆ|ಹನ್ನೊಂದೂಕಾಲು ಗಂಟೆಗೆ|ಹನ್ನೆರಡೂಕಾಲು ಗಂಟೆಗೆ",
        ),
        three=_each(
            "ಒಂದೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಎರಡೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಮೂರೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ನಾಲ್ಕೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಐದೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|"
            "ಆರೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಏಳೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಎಂಟೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಒಂಬತ್ತೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಹತ್ತೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|"
            "ಹನ್ನೊಂದೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ|ಹನ್ನೆರಡೂ ಮುಕ್ಕಾಲು ಗಂಟೆಗೆ",
        ),
        parts=("ಬೆಳಿಗ್ಗೆ", "ಸಂಜೆ"),
    ),
    Language.MALAYALAM: _indian(
        Language.MALAYALAM,
        at=" മണിക്ക്",
        sharp="{h} മണിക്ക്",
        pair="{h} {m}~ന്",
        past="{h} മണി {m} മിനിറ്റിന്",
        to=["{h} മണിയാകാൻ {m} മിനിറ്റുള്ളപ്പോൾ", "{h} മണിക്ക് {m} മിനിറ്റ് മുമ്പ്"],
        half=_each(
            "ഒന്നര മണിക്ക്|രണ്ടര മണിക്ക്|മൂന്നര മണിക്ക്|നാലര മണിക്ക്|അഞ്ചര മണിക്ക്|ആറര മണിക്ക്|ഏഴര മണിക്ക്|എട്ടര മണിക്ക്|"
            "ഒമ്പതര മണിക്ക്|പത്തര മണിക്ക്|പതിനൊന്നര മണിക്ക്|പന്ത്രണ്ടര മണിക്ക്",
            "ഒന്നരയ്ക്ക്|രണ്ടരയ്ക്ക്|മൂന്നരയ്ക്ക്|നാലരയ്ക്ക്|അഞ്ചരയ്ക്ക്|ആറരയ്ക്ക്|ഏഴരയ്ക്ക്|എട്ടരയ്ക്ക്|ഒമ്പതരയ്ക്ക്|പത്തരയ്ക്ക്|"
            "പതിനൊന്നരയ്ക്ക്|പന്ത്രണ്ടരയ്ക്ക്",
        ),
        quarter=_each(
            "ഒന്നേകാലിന്|രണ്ടേകാലിന്|മൂന്നേകാലിന്|നാലേകാലിന്|അഞ്ചേകാലിന്|ആറേകാലിന്|ഏഴേകാലിന്|എട്ടേകാലിന്|ഒമ്പതേകാലിന്|"
            "പത്തേകാലിന്|പതിനൊന്നേകാലിന്|പന്ത്രണ്ടേകാലിന്",
            "ഒന്നേ കാൽ മണിക്ക്|രണ്ടേ കാൽ മണിക്ക്|മൂന്നേ കാൽ മണിക്ക്|നാലേ കാൽ മണിക്ക്|അഞ്ചേ കാൽ മണിക്ക്|ആറേ കാൽ മണിക്ക്|"
            "ഏഴേ കാൽ മണിക്ക്|എട്ടേ കാൽ മണിക്ക്|ഒമ്പതേ കാൽ മണിക്ക്|പത്തേ കാൽ മണിക്ക്|പതിനൊന്നേ കാൽ മണിക്ക്|"
            "പന്ത്രണ്ടേ കാൽ മണിക്ക്",
        ),
        three=_each(
            "ഒന്നേമുക്കാലിന്|രണ്ടേമുക്കാലിന്|മൂന്നേമുക്കാലിന്|നാലേമുക്കാലിന്|അഞ്ചേമുക്കാലിന്|ആറേമുക്കാലിന്|ഏഴേമുക്കാലിന്|"
            "എട്ടേമുക്കാലിന്|ഒമ്പതേമുക്കാലിന്|പത്തേമുക്കാലിന്|പതിനൊന്നേമുക്കാലിന്|പന്ത്രണ്ടേമുക്കാലിന്",
        ),
        parts=("രാവിലെ", "വൈകുന്നേരം"),
    ),
}

# The same six sentences in each language: a plain one, a date, an amount, a phone number, a year and
# a weekday beside the time.
_FRAMES = {
    Language.ENGLISH: """The train is {t}.
Come on the fourteenth {t}.
Send me five hundred rupees {t}.
Call 98220 41736 {t}.
In 2019 we left {t}.
Come on Monday {t}.""",
    Language.HINDI: """ट्रेन {t} है।
14 तारीख को {t} आना।
मुझे {t} ₹500 भेज देना।
{t} 98220 41736 पर फ़ोन करना।
2019 में हम {t} निकले थे।
सोमवार को {t} आना।""",
    Language.MARATHI: """ट्रेन {t} आहे.
14 तारखेला {t} ये.
मला {t} ₹500 पाठव.
{t} 98220 41736 वर फोन कर.
2019 मध्ये आम्ही {t} निघालो होतो.
सोमवारी {t} ये.""",
    Language.GUJARATI: """ટ્રેન {t} છે.
14 તારીખે {t} આવજે.
મને {t} ₹500 મોકલજે.
{t} 98220 41736 પર ફોન કરજે.
2019માં અમે {t} નીકળ્યા હતા.
સોમવારે {t} આવજે.""",
    Language.PUNJABI: """ਟ੍ਰੇਨ {t} ਹੈ।
14 ਤਰੀਕ ਨੂੰ {t} ਆਈਂ।
ਮੈਨੂੰ {t} ₹500 ਭੇਜ ਦੇਈਂ।
{t} 98220 41736 'ਤੇ ਫ਼ੋਨ ਕਰੀਂ।
2019 ਵਿੱਚ ਅਸੀਂ {t} ਨਿਕਲੇ ਸੀ।
ਸੋਮਵਾਰ ਨੂੰ {t} ਆਈਂ।""",
    Language.BENGALI: """ট্রেন {t}।
১৪ তারিখে {t} এসো।
আমাকে {t} ৫০০ টাকা পাঠিয়ো।
{t} 98220 41736 নম্বরে ফোন কোরো।
2019 সালে আমরা {t} বেরিয়েছিলাম।
সোমবার {t} এসো।""",
    Language.ODIA: """ଟ୍ରେନ {t} ଅଛି।
14 ତାରିଖରେ {t} ଆସ।
ମୋତେ {t} ₹500 ପଠାଅ।
{t} 98220 41736 ରେ ଫୋନ କର।
2019ରେ ଆମେ {t} ବାହାରିଥିଲୁ।
ସୋମବାର {t} ଆସ।""",
    Language.TAMIL: """ட்ரெயின் {t} இருக்கு.
14ஆம் தேதி {t} வா.
எனக்கு {t} ₹500 அனுப்பு.
{t} 98220 41736க்கு கூப்பிடு.
2019ல நாங்க {t} கிளம்பினோம்.
திங்கட்கிழமை {t} வா.""",
    Language.TELUGU: """ట్రైన్ {t} ఉంది.
14వ తేదీన {t} రా.
నాకు {t} ₹500 పంపు.
{t} 98220 41736కి ఫోన్ చెయ్యి.
2019లో మేము {t} బయలుదేరాం.
సోమవారం {t} రా.""",
    Language.KANNADA: """ಟ್ರೈನ್ {t} ಇದೆ.
14ನೇ ತಾರೀಖು {t} ಬಾ.
ನನಗೆ {t} ₹500 ಕಳಿಸು.
{t} 98220 41736ಗೆ ಫೋನ್ ಮಾಡು.
2019ರಲ್ಲಿ ನಾವು {t} ಹೊರಟೆವು.
ಸೋಮವಾರ {t} ಬಾ.""",
    Language.MALAYALAM: """ട്രെയിൻ {t} ആണ്.
14-ാം തീയതി {t} വാ.
എനിക്ക് {t} ₹500 അയക്കൂ.
{t} 98220 41736-ലേക്ക് വിളിക്കൂ.
2019ൽ ഞങ്ങൾ {t} ഇറങ്ങി.
തിങ്കളാഴ്ച {t} വാ.""",
}
FRAMES = {language: text.splitlines() for language, text in _FRAMES.items()}


def wrong_times(hour: int, minute: int) -> dict[str, tuple[int, int]]:
    """Times that a model may write instead."""
    found = {
        "another hour": (hour % 12 + 1, minute),
        "an hour before": ((hour - 2) % 12 + 1, minute),
        "a minute more": (hour, (minute + 1) % 60),
        "ten minutes more": (hour, (minute + 10) % 60),
        "to for past": ((hour - 2) % 12 + 1, 60 - minute) if minute else (hour, 30),
        "no minutes": (hour, 0),
    }
    if 1 <= minute <= 12:
        found["swapped"] = (minute, hour)
    return {name: time for name, time in found.items() if time != (hour, minute)}
