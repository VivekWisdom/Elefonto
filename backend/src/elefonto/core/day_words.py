"""The day after tomorrow and the months: whether a translation says another. No network here.

Only a clear contradiction counts. A word that isn't known here, or that the other language leaves
out, is never held against a translation.
"""

import re
import unicodedata

from .language import Language

# One day away, tomorrow or yesterday, and two days away. Some languages have one word for both ways.
_ONE_DAY: dict[Language, str] = {
    Language.ENGLISH: "tomorrow|yesterday|last night",
    Language.HINDI: "कल",
    Language.MARATHI: "उद्या|उद्याच|उद्याची|उद्याचा|काल|कालच",
    Language.GUJARATI: "કાલે|કાલ|આવતીકાલે|ગઈકાલે|આવતીકાલ|ગઈકાલ",
    Language.PUNJABI: "ਕੱਲ੍ਹ|ਕੱਲ|ਕਲ੍ਹ|ਭਲਕੇ|ਭਲਕ",
    Language.BENGALI: "কাল|কালকে|কালকের|আগামীকাল|গতকাল",
    Language.ODIA: "କାଲି|ଆସନ୍ତାକାଲି|ଗତକାଲି",
    Language.TAMIL: "நாளை|நாளைக்கு|நாளைக்கே|நேற்று|நேத்து|நேத்திக்கு",
    Language.TELUGU: "రేపు|రేపే|నిన్న",
    Language.KANNADA: "ನಾಳೆ|ನಾಳೆಯೇ|ನಿನ್ನೆ",
    Language.MALAYALAM: "നാളെ|ഇന്നലെ",
}
# Only the beginnings, because their endings change.
_TWO_DAYS: dict[Language, str] = {
    Language.ENGLISH: "day after tomorrow|day before yesterday|in two days|two days ago",
    Language.HINDI: "परसों|परसो|दो दिन",
    Language.MARATHI: "परवा|दोन दिवस",
    Language.GUJARATI: "પરમદિવસ|પરમ દિવસ|પરમદહાડ|બે દિવસ",
    Language.PUNJABI: "ਪਰਸੋਂ|ਪਰਸੋ|ਦੋ ਦਿਨ",
    Language.BENGALI: "পরশু|দুদিন|দু দিন|দুই দিন",
    Language.ODIA: "ପଅରଦିନ|ପରଦିନ|ପଅର ଦିନ|ଦୁଇ ଦିନ|ଦୁଇଦିନ",
    Language.TAMIL: "நாளன்னை|நாளான்னை|நாளை மறுநா|நாளைக்கு மறுநா|நாளைக்கழி|முந்தாநா|முந்தாநே|நேற்று முன்|ரெண்டு நாள்|இரண்டு நாள்",
    Language.TELUGU: "ఎల్లుండి|మొన్న|రెండు రోజ",
    Language.KANNADA: "ನಾಡಿದ್ದು|ನಾಳಿದ್ದು|ನಾಡಿದ|ಮೊನ್ನೆ|ಎರಡು ದಿನ",
    Language.MALAYALAM: "മറ്റന്നാ|മിനിഞ്ഞാ|രണ്ട് ദിവസ|രണ്ടു ദിവസ",
}

# January to December, by their beginnings. May is a whole word, because it begins many others.
_MONTHS: dict[Language, str] = {
    Language.ENGLISH: "january february march april may june july august september october november "
    "december",
    Language.HINDI: "जनवरी फरवरी|फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर|सितम्बर अक्टूबर|अक्तूबर नवंबर|नवम्बर दिसंबर|दिसम्बर",
    Language.MARATHI: "जानेवारी फेब्रुवारी मार्च एप्रिल मे जून जुलै ऑगस्ट सप्टेंबर ऑक्टोबर नोव्हेंबर डिसेंबर",
    Language.GUJARATI: "જાન્યુઆરી ફેબ્રુઆરી માર્ચ એપ્રિલ મે જૂન જુલાઈ|જુલાઇ ઓગસ્ટ|ઑગસ્ટ સપ્ટેમ્બર ઓક્ટોબર|ઑક્ટોબર નવેમ્બર ડિસેમ્બર",
    Language.PUNJABI: "ਜਨਵਰੀ ਫਰਵਰੀ|ਫ਼ਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ",
    Language.BENGALI: "জানুয়ারি|জানুয়ারী ফেব্রুয়ারি|ফেব্রুয়ারী মার্চ এপ্রিল মে জুন জুলাই আগস্ট|অগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর",
    Language.ODIA: "ଜାନୁଆରୀ|ଜାନୁଆରି ଫେବୃଆରୀ|ଫେବ୍ରୁଆରୀ|ଫେବୃଆରି ମାର୍ଚ୍ଚ|ମାର୍ଚ୍ ଏପ୍ରିଲ ମଇ|ମେ ଜୁନ ଜୁଲାଇ ଅଗଷ୍ଟ ସେପ୍ଟେମ୍ବର ଅକ୍ଟୋବର ନଭେମ୍ବର ଡିସେମ୍ବର",
    Language.TAMIL: "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்",
    Language.TELUGU: "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై|జులై ఆగస్టు|ఆగస్ట్ సెప్టెంబర్|సెప్టెంబరు అక్టోబర్|అక్టోబరు నవంబర్|నవంబరు డిసెంబర్|డిసెంబరు",
    Language.KANNADA: "ಜನವರಿ ಫೆಬ್ರವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್",
    Language.MALAYALAM: "ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ്|മെയ് ജൂൺ ജൂലൈ|ജൂലായ് ഓഗസ്റ്റ്|ആഗസ്റ്റ് സെപ്റ്റംബർ|സെപ്തംബർ ഒക്ടോബർ നവംബർ ഡിസംബർ",
}
_MAY = 5
# In May, from May: with an ending it is no whole word any more. மேல is "on top", so it isn't here.
_IN_MAY: dict[Language, str] = {
    Language.MARATHI: "मेमध्ये|मेमधे|मेच्या|मेपर्यंत|मेपासून",
    Language.GUJARATI: "મેમાં|મેની|મેના|મેનો|મેનું|મેથી|મેએ",
    Language.BENGALI: "মেতে|মে'র",
    Language.ODIA: "ମଇରେ|ମଇର|ମେରେ|ମଇଠାରୁ",
    Language.TAMIL: "மேயில்|மேயிலே|மேயிலிருந்து",
    Language.TELUGU: "మేలో|మేలోనే|మేనెలలో|మేకి",
    Language.KANNADA: "ಮೇನಲ್ಲಿ|ಮೇಯಲ್ಲಿ|ಮೇಲ್ಲಿ|ಮೇಗೆ|ಮೇನಿಂದ",
    Language.MALAYALAM: "മേയിൽ|മേയ്യിൽ|മെയ്യിൽ|മെയ്യിലാണ്|മേയിലാണ്|മേയിലെ",
}
# "May I come?" is no month, and neither is "march" as a verb.
_ENGLISH_MAY = re.compile(
    r"\b(?:in|of|on|since|till|until|by|next|last|this|from|\d(?:st|nd|rd|th)?) (?:may|march)\b"
    r"|\b(?:may|march) \d"
)


def _words(text: str) -> str:
    """With a space around each word, so that a whole word can be looked for."""
    text = unicodedata.normalize("NFC", text).casefold()
    return f" {' '.join(re.sub(r'[।.,;:!?()“”‘’\"-]', ' ', text).split())} "


def _two_days(words: str, language: Language) -> bool:
    names = unicodedata.normalize("NFC", _TWO_DAYS[language])
    return any(f" {name}" in words for name in names.split("|"))


def _another_day(ones: str, twos: str, source: Language, target: Language) -> bool:
    """परसों became "tomorrow", or the other way round. Prism missed that in Tamil and Odia."""
    if _two_days(ones, source) == _two_days(twos, target):
        return False
    words, language = (twos, target) if _two_days(ones, source) else (ones, source)
    names = unicodedata.normalize("NFC", _ONE_DAY[language])
    return any(f" {name} " in words for name in names.split("|"))


def _months(words: str, language: Language) -> set[int]:
    found = set()
    with_ending = unicodedata.normalize("NFC", _IN_MAY.get(language, ""))
    if any(f" {name} " in words for name in with_ending.split("|") if name):
        found.add(_MAY)
    for month, names in enumerate(_MONTHS[language].split(), 1):
        for name in names.split("|"):
            name = unicodedata.normalize("NFC", name)
            if f" {name}{' ' if month == _MAY else ''}" not in words:
                continue
            verb = language is Language.ENGLISH and name in ("may", "march")
            if not verb or any(name in match.group() for match in _ENGLISH_MAY.finditer(words)):
                found.add(month)
    return found


def differ(original: str, text: str, source: Language, target: Language) -> bool:
    """Whether one says tomorrow and the other the day after, or one March and the other May."""
    ones, twos = _words(original), _words(text)
    if _another_day(ones, twos, source, target):
        return True
    months, translated = _months(ones, source), _months(twos, target)
    return bool(months and translated and not months & translated)
