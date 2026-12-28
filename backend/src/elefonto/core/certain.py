"""Whether a sentence names one person beyond doubt. No network here.

`core/names.py` finds whoever could be meant, and lets a little pass, because there the user sees the
result. Here the result may open the wrong person's recap. So a name has to sound the same, apart
from a case ending we know, and nothing beside it may make it someone else: "Rohan's mother",
"Papa's friend", "Ravi Sharma". Whatever isn't sure is asked. It may ask too often, never too rarely.
"""
# ruff: noqa: SIM905  the word lists read better as text

import itertools
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from .decisions import TO_HINDI
from .names import _EVERYDAY, _FAMILY, _TITLES, _is_weekday, said_as
from .rules import Person

# --- how a word sounds, exactly

_CONSONANTS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनऩपफबभमयरऱलळऴवशषसह",
        "kKgGnccjJnttdDnttdDnnpPbBmyrrlllvSSsh",
        strict=True,
    )
)
_VOWELS = dict(zip("अआइईउऊएऍऎओऑऒऐऔ", "aaiiuueeeoooEO", strict=True)) | {"ऋ": "ri"}
_SIGNS = dict(zip("ािीुूेॅॆोॉॊैौ", "aiiuueeeoooEO", strict=True)) | {"ृ": "ri"}
_NO_VOWEL = "्"
# Two letters that are one sound come first. "Savitha" is Savita, but Dhara isn't Dara.
_LATIN = {
    "chh": "c", "ch": "c", "kh": "K", "gh": "G", "jh": "J", "th": "t", "dh": "D", "ph": "P",
    "bh": "B", "sh": "S", "zh": "l", "ck": "k", "aa": "a", "ee": "i", "oo": "u", "au": "O",
    "x": "kS", "q": "k", "w": "v", "f": "P", "z": "j", "c": "k",
}  # fmt: skip
# Tamil has one letter for each of these groups, and Bengali and Odia often one for "b" and "v".
_IN_TAMIL = str.maketrans("KgGhJjsStdDPbB", "kkkkcccctttppp")
_IN_BENGALI = str.maketrans("v", "b")


def _alphabet(word: str) -> str:
    """The name of the first letters that aren't Latin."""
    for char in word:
        if char.isalpha() and not (name := unicodedata.name(char, "LATIN")).startswith("LATIN"):
            return name.split()[0]
    return "LATIN"


def _latin(word: str) -> set[str]:
    word = "".join(
        char for char in unicodedata.normalize("NFD", word.lower()) if "a" <= char <= "z"
    )
    said, at = "", 0
    while at < len(word):
        pair = next((one for one in _LATIN if word.startswith(one, at)), word[at])
        said += _LATIN.get(pair, pair)
        at += len(pair)
    said = re.sub("(?<=[^aeiou])y$", "i", said)  # "Mummy", but not "Vijay"
    return {said.replace("ai", "E"), said, re.sub("ai$", "ay", said)}


def _indian(word: str, alphabet: str, cut: bool) -> set[str]:
    """Letters have an "a" of their own. At the end most languages drop it, and in the middle too:
    "कमला" is Kamala and Kamla. `cut`: an ending has taken the last vowel."""
    letters = [char for char in word.translate(TO_HINDI) if char != "\u093c"]  # the dot below
    parts: list[tuple[str, ...]] = []
    for at, char in enumerate(letters):
        after = letters[at + 1] if at + 1 < len(letters) else ""
        if char in _CONSONANTS:
            parts.append((_CONSONANTS[char],))
            if after in _SIGNS or after == _NO_VOWEL:
                continue
            if not after:
                if cut:
                    continue
                if alphabet in ("TAMIL", "TELUGU", "MALAYALAM"):
                    parts.append(("a",))
                elif at and letters[at - 1] == _NO_VOWEL and _CONSONANTS[char] in "nmyrlv":
                    # "कृष्ण" is Krishna, but "हर्ष" is Harsh.
                    parts.append(("", "a"))
                continue
            follows = letters[at + 2] if at + 2 < len(letters) else ""
            between = at > 0 and letters[at - 1] != _NO_VOWEL and after in _CONSONANTS
            spoken = follows in _SIGNS or (follows not in ("", _NO_VOWEL))
            last = not follows and not cut and alphabet in ("TAMIL", "TELUGU", "MALAYALAM")
            parts.append(("a", "") if between and (spoken or last) else ("a",))
        elif char in _VOWELS or char in _SIGNS:
            parts.append(((_VOWELS | _SIGNS)[char],))
        elif char in "ंँ":
            at_end = ("n", "m", "") if char == "ं" else ("n", "")
            parts.append(at_end if not after else ("m",) if after in "पफबभम" else ("n",))
    return {"".join(one) for one in itertools.islice(itertools.product(*parts), 64)}


@dataclass(frozen=True)
class _Word:
    sounds: frozenset[str]
    alphabet: str


def _read(word: str, cut: bool = False) -> _Word:
    """Every way to say it. A double letter counts once, and "Pria" is Priya."""
    word = unicodedata.normalize("NFC", word)
    alphabet = _alphabet(word)
    found = _latin(word) if alphabet == "LATIN" else _indian(word, alphabet, cut)
    return _Word(
        frozenset(re.sub(r"(.)\1+", r"\1", one).replace("iya", "ia") for one in found if one),
        alphabet,
    )


def _same(one: _Word, other: _Word) -> bool:
    mine, theirs = set(one.sounds), set(other.sounds)
    for alphabets, letters in (({"TAMIL"}, _IN_TAMIL), ({"BENGALI", "ORIYA"}, _IN_BENGALI)):
        if one.alphabet != other.alphabet and alphabets & {one.alphabet, other.alphabet}:
            mine = {re.sub(r"(.)\1+", r"\1", each.translate(letters)) for each in mine}
            theirs = {re.sub(r"(.)\1+", r"\1", each.translate(letters)) for each in theirs}
    return bool(mine & theirs)


# --- how a word is spelled

_CHILLUS = {f"{plain}\u0d4d\u200d": one for plain, one in zip("ണനരലള", "ൺൻർൽൾ", strict=True)}


def as_written(word: str) -> str:
    """One spelling for what looks the same: joiners nobody sees, and हूँ and हूं."""
    word = unicodedata.normalize("NFC", word).casefold()
    for typed, one in _CHILLUS.items():
        word = word.replace(typed, one)
    return re.sub("[\u200c\u200d]", "", word).replace("\u0901", "\u0902")


def composed(text: str) -> set[str]:
    """The words of a list, the way `as_written` gives them."""
    return {as_written(word) for word in text.split()}


# --- endings

# To, by, from, with. And whose: then it may be about someone else.
_ENDINGS = {
    "DEVANAGARI": ("को ने से ला शी कडे साठी", "का की के चा ची चे चं च्या"),
    "BENGALI": ("কে", "র ের য়ের"),
    "GURMUKHI": ("ਨੂੰ ਨੇ", "ਦਾ ਦੀ ਦੇ"),
    "GUJARATI": ("ને થી એ", "નો ની નું ના"),
    "ORIYA": ("ଙ୍କୁ କୁ", "ଙ୍କର ଙ୍କ ର"),
    "TAMIL": (
        "க்கு வுக்கு ுக்கு யை வை ை யைப் வைப் ைப் கிட்ட விடம் யிடம் ிடம்",
        "ோட வோட யோட வின் யின் ின் உடைய வுடைய யுடைய ுடைய",
    ),
    "TELUGU": ("కి కు ని ను తో గారికి గారితో", "గారి"),
    "KANNADA": ("ಗೆ ಿಗೆ ನಿಗೆ ಯನ್ನು ವನ್ನು ನನ್ನು ನ್ನು", "ಯ ನ"),
    "MALAYALAM": (
        "ക്ക് യ്ക്ക് ിന് യെ നെ ിനെ വിനെ യോട് ോട് ിനോട് വിനോട്",
        "യുടെ ിന്റെ ിൻറെ ന്റെ വിന്റെ",
    ),
}
_PLAIN = {name: plain.split() for name, (plain, _) in _ENDINGS.items()}
_WHOSE = {name: whose.split() for name, (_, whose) in _ENDINGS.items()}
# Dictate also writes an ending as a word of its own: "ரவி கிட்ட", "Mammi એ".
_PLAIN_ALONE = {one for each in _PLAIN.values() for one in each} | composed(
    "ko ne se ku ji जी ਜੀ જી জি গারু గారు கிட்டே கிட்டயே നോട് తోటి ਤੋਂ"
)
_WHOSE_ALONE = {one for each in _WHOSE.values() for one in each} | composed("ka ki ke")
_JI = set("ji जी ਜੀ જી গারু గారు".split())
# After "whose" these say "with": "রবির সঙ্গে", "रवि के साथ".
_TOGETHER = composed(
    """
    saath sath साथ संग सोबत बरोबर সঙ্গে সাথে ਨਾਲ સાથે જોડે ସହ ସହିତ ସଙ୍ଗେ ସାଥିରେ ସାଙ୍ଗରେ
    கூட கூடவே உடன் ಜೊತೆ ಜೊತೆಗೆ ಹತ್ತಿರ കൂടെ ഒപ്പം
    """
)
_WITH = _TOGETHER | composed("பேச பேசு பேசணும் பேசனும் பேசிட்டேன் பேசினேன்")
# And this is theirs in the app: "open Ravi's page".
_PAGE = composed(
    """
    page chats recaps पेज पन्ना पान पानावर পেজ পেজটা পাতা পাতাটা பக்கம் பக்கத்தை பக்கத்தைத் பேஜ் பேஜை పేజీ పేజీని
    ಪುಟ ಪುಟವನ್ನು ಪೇಜ್ പേജ് പേജും પેજ પાનું ਪੇਜ ਪੰਨਾ ପେଜ୍ ପେଜ ପୃଷ୍ଠା
    """
)
_ENDS_A_NAME = _PLAIN_ALONE | _TOGETHER
# Names that look like a shorter one with an ending: Manju and Manjula, Hari and Harini.
_NOT_ENDED = [
    _read(one)
    for one in (
        "manjula urmila sharmila pramila nirmala vimala komala premala sushila sunila kokila "
        "harini nandini yamini malini padmini sarojini sarojani kamini mohini rohini ragini "
        "shalini bhavani shivani hansini ashwini raveena ravina karina"
    ).split()
]


@dataclass(frozen=True)
class _Stem:
    word: _Word
    text: str
    ending: str = ""  # "", "plain" or "whose"


def _stems(word: str) -> Iterator[_Stem]:
    whole = _read(word)
    yield _Stem(whole, word)
    if any(_same(whole, one) for one in _NOT_ENDED):
        return
    for kind, endings in (("whose", _WHOSE), ("plain", _PLAIN)):
        for ending in endings.get(whole.alphabet, ()):
            stem = word.removesuffix(ending).rstrip("\u200c\u200d")
            if stem != word and len(stem) > 1:
                cut = unicodedata.category(ending[0]).startswith("M")
                yield _Stem(_read(stem, cut), stem, kind)


# --- family words

_RELATIONS: dict[str, set[str]] = {}  # each word as it is written
for _relation, _words in _FAMILY.items():
    for _word in _words.split():
        _RELATIONS.setdefault(unicodedata.normalize("NFC", _word), set()).add(_relation)
# They mean someone else in another language here, or anyone at all.
_TWO_MEANINGS = set("tai ताई baba बाबा mama मामा nana नाना dada दादा anna bhai भाई ben".split())


def _relation(stem: str) -> str | None:
    stem = unicodedata.normalize("NFC", stem.casefold())
    found = _RELATIONS.get(stem, set())
    return next(iter(found)) if len(found) == 1 and stem not in _TWO_MEANINGS else None


# --- what may stand beside a name

# Someone else's: "her mother", "your Papa". Or a name in another language: "মোনা", "More".
_NOT_BESIDE = set(
    """
    who wala wale wali he she him her hers his their them they your you its of or aapka aapki uska uske uski unka
    unki unke tumhara iska iski iske ka ki ke mora more mane mala may maru mara
    आपका आपकी आपके उनका उनकी उनके उसका उसकी उसके तुम्हारा का की के माने माना मना माला
    तुझा तुझी तिचा त्याचा त्यांचा त्यांची त्यांचे ती ते त्या
    sakti karna amar দেব দেবেন রাজি ਕਰਨ
    আপনার তোমার তার তাদের তারা ওর ওদের তাঁর
    உங்க உன் அவங்க அவர் அவள் அவன் அந்த இந்த
    మీ నీ వారు వాళ్లు వాళ్ళు ఆమె ఆయన అతను తను
    ನಿಮ್ಮ ಅವರ ಅವರು ಅವನು ಅವಳು ನಿನಗೆ
    അവരുടെ അവർ അവൻ അവൾ അദ്ദേഹം നീ നിങ്ങൾ
    તમારું એ તે તેઓ મારા મારું મારો
    ਤੁਹਾਡਾ ਉਸ ਇਸ ਉਹ ਉਹਨਾਂ ਉਨ੍ਹਾਂ
    ଆପଣଙ୍କ ତାଙ୍କ ତାଙ୍କର ତାର ତୁମର ସେ ସେମାନେ
    """.split()
)
# Times, "talked with", "want to", "put me through" and "remind me", in the forms and spellings that
# speech is written down in. None of them may be a first name.
_AS_SAARAS_WRITES = composed(
    """
    afternoon afternoons mornings evenings hey connect message text video audio number quick chatting
    speaking phoned rang met just already currently sometime someday recently lately gonna wanna gotta
    actually really then sure thanks thank anything something couple
    jaldi thoda thodi kripya karwao karwa karao karunga karungi karenge karni karke hui huyi gai chahta
    chahti hogi lagwao milwao batana boldo savere saadhe sadhe paune ghante minat bajkar dobara
    vaapas wapas turant

    सवेरे तड़के आधे घंटे घंटा मिनट बजकर बातें करनी करानी करवानी करवाओ कराओ करें कीजिए करूंगा करूंगी
    करेंगे करके हुईं होनी होगी होगा चुका चुकी चुके रहा लेना लूं चाहते चाहूंगा चाहूंगी चाहिये मिलवाओ जोड़ो
    जोड़ कनेक्ट डायल नंबर रिंग मैसेज वीडियो कॉलिंग लगवाओ लगवा लगाइए लगाकर मिलाइए बुलाओ दिलाइए
    दिलवाना बोलिए बताइए पूछिए दिखाइए खोलिए जल्दी तुरंत फ़ौरन फौरन थोड़ी थोड़ा सिर्फ बस तो वापस दोबारा
    दुबारा इक

    वाजून सकाळ दुपारी दुपारच्या संध्याकाळ रात्र पहाटे तास तासाने मिनिटे मिनिटांनी लगेच आजच आत्ताच
    उद्याच वाजले करायचाय करायचीय करायचंय करतो करते करीन करणार करूया लावायचा लावायचाय लावून लावू
    देऊ बोलायचंय बोलायची बोलायचे बोलू बोलणे बोललो बोलून झाली झाले झाला गप्पा हवं हवंय पाहिजे जोडून
    मेसेज सांगा विचारा थोडं थोडा लवकर पुन्हा परत करून फोनवर कॉलवर एकदा

    সকালবেলা বিকেলবেলা সন্ধ্যেবেলা সন্ধেবেলা সন্ধ্যাবেলা দুপুরবেলা রাত্রে রাত্রি ভোরে ঘণ্টা মিনিট
    মিনিটে পরে সাড়ে পৌনে সোয়া এক্ষুনি এক্ষুণি এখুনি এখনি এইমাত্র আজই কালই বলতে চাই বলব বলবো
    বললাম বলেছি বলেছিলাম বলার কথাবার্তা গল্প হয়ে হয় হলো হল গেছে গেল গেলো গিয়েছে চাইছি চাইব
    চাইছিলাম দরকার লাগবে করবো করছি করলাম করেছি করেছিলাম করুন করবেন করানো করাও করাতে হোক ধরিয়ে
    মিলিয়ে লাগিয়ে লাগান প্লীজ একবার আবার তাড়াতাড়ি একটা ফোনে কলে মেসেজ ভিডিও নম্বর রাখো রেখো বলুন

    காலைல மாலைல சாயந்திரம் சாயங்காலத்துல ராத்திரி இரவுல மதியானம் மத்தியானம் மணிநேரம் நிமிஷம் நிமிடம்
    நிமிஷத்துல இப்பவே இப்போவே இன்னிக்கு இன்றைக்கு நாளைக்கே பேசியாச்சு பேசிட்டு பேசிட்டோம் பேசினோம்
    பேசலாம் பேசுங்க பேசுறேன் பேசறேன் பேசப் ஒரு ஒருதடவை பண்ணலாம் பண்ணிட்டு பண்ணிடு பண்ணுறேன் பண்றேன்
    பண்ணச் போடு போட்டு போடுங்க செய்யணும் செய்யுங்க வேண்டும் டயல் நம்பர் மெசேஜ் வீடியோ கனெக்ட் சீக்கிரம்
    மறுபடியும் திரும்ப ஃபோன்ல போன்ல நினைவுபடுத்துங்க ஞாபகம்

    గంటలకి గంటకి గంటల గంట నిమిషాల్లో నిమిషాలు ఉదయాన్నే పొద్దున పొద్దున్న పొద్దున్నే సాయంత్రానికి ఇవాళ
    ఇవ్వాళ ఈరోజే రేపే ఇప్పుడే మాట్లాడా మాట్లాడతాను మాట్లాడదాం మాట్లాడు మాట్లాడి మాట్లాడించు కబుర్లు
    కావాలి చేద్దాం చేస్తా చేశా చేశాను చెయ్యి చెయ్యాలి చెయ్యండి చేయించు కలుపు కలపండి డయల్ నంబర్ మెసేజ్
    వీడియో ఒక ఒక్కసారి మళ్ళీ మళ్లీ త్వరగా కాస్త దయచేసి వెంటనే గుర్తుచెయ్యి చెయ్యమని చెయ్యడం

    ಬೆಳಗ್ಗೆ ಮಧ್ಯಾಹ್ನಕ್ಕೆ ಗಂಟೆ ನಿಮಿಷ ನಿಮಿಷದಲ್ಲಿ ಇವತ್ತೇ ನಾಳೆಯೇ ಈಗಲೇ ಇವಾಗ ಈವಾಗ ಮಾತಾಡು ಮಾತಾಡಿ ಮಾತಾಡೋಣ
    ಮಾತಾಡ್ತೀನಿ ಮಾತಾಡೋಕೆ ಮಾತನಾಡಬೇಕು ಮಾತನಾಡಿದೆ ಮಾತನಾಡು ಮಾತಾಡಿದ್ದೇನೆ ಮಾತುಕತೆ ಮಾತು ಆಯ್ತು ಆಯಿತು
    ಮಾಡಿಸು ಮಾಡ್ಬೇಕು ಮಾಡಿದೆ ಮಾಡೋಣ ಮಾಡೋಕೆ ಹಚ್ಚು ಹಚ್ಚಿ ಡಯಲ್ ನಂಬರ್ ಮೆಸೇಜ್ ವಿಡಿಯೋ ಕನೆಕ್ಟ್ ಒಂದು ಒಮ್ಮೆ ಕೂಡಲೇ
    ತಕ್ಷಣ ಕೊಡು ಕೊಡಿ ಪ್ಲೀಸ್

    മണിയ്ക്ക് മണിക്കൂർ മിനിറ്റ് വൈകിട്ട് വൈകുന്നേരത്ത് ഉച്ചയ്ക്ക് ഉച്ചക്ക് രാത്രിയിൽ ഇന്നുതന്നെ ഇപ്പോൾത്തന്നെ
    ഉടനെ ഉടൻ തന്നെ സംസാരിക്കാൻ സംസാരിക്കാം സംസാരിക്കൂ സംസാരിച്ചിരുന്നു സംസാരിച്ചിട്ടുണ്ട് വിളിച്ചു
    വിളിക്കുക വിളിക്കാം വിളി ഫോണിൽ കണക്ട് ഡയൽ നമ്പർ മെസേജ് വീഡിയോ വേണ്ടി കുറച്ച് ഒരു ഒരിക്കൽ വീണ്ടും
    പെട്ടെന്ന് പ്ലീസ് ഓർമിപ്പിക്കൂ ഓർമ്മിപ്പിക്കുക ഓർമ്മപ്പെടുത്തൂ ഓർമ്മപ്പെടുത്തണം

    વાગે વાગ્યા વાગતા સવારના સાંજના બપોરના રાતે રાત કલાક મિનિટ મિનિટમાં સાડા સવા પોણા હવે વાતો
    વાતચીત થઈ થઇ ગઇ કરવાની કરવાનો કર્યો કર્યું કરાવી કરાવો કરીએ માંગું માગું જોઈએ લગાડ લગાડો લગાવી જોડો
    ડાયલ નંબર મેસેજ વીડિયો કનેક્ટ જલદી જલ્દી તરત ફરી ફરીથી થોડી થોડીવાર એક એકવાર પ્લીઝ કરીને દેજે આપજે
    ફોનમાં કૉલમાં કોલમાં

    ਸਵੇਰ ਦੁਪਹਿਰ ਸ਼ਾਮੀਂ ਰਾਤੀਂ ਘੰਟੇ ਮਿੰਟ ਸਾਢੇ ਪੌਣੇ ਸਵਾ ਭਲਕੇ ਗੱਲਾਂ ਗੱਲਬਾਤ ਹੋ ਹੋਈ ਗਈ ਗਈਆਂ ਕੀਤੀ ਕਰਾਓ ਕਰਵਾਓ
    ਕਰਨੀਆਂ ਚਾਹੁੰਦਾ ਚਾਹੁੰਦੀ ਚਾਹੀਦਾ ਚਾਹੀਦੀ ਲਾ ਲਗਾ ਲਾਉਣਾ ਲਗਾਉਣਾ ਮਿਲਾਓ ਜੋੜੋ ਡਾਇਲ ਨੰਬਰ ਮੈਸੇਜ ਵੀਡੀਓ ਛੇਤੀ ਜਲਦੀ
    ਫਿਰ ਫੇਰ ਦੁਬਾਰਾ ਥੋੜ੍ਹੀ ਥੋੜੀ ਥੋੜ੍ਹਾ ਇੱਕ ਇਕ ਵਾਰੀ ਦਿਵਾ ਦਿਵਾਓ ਦਿਵਾਉਣਾ ਕਰਵਾਉਣਾ ਪਲੀਜ਼

    କଣ ବେଳେ ସକାଳୁ ସନ୍ଧ୍ୟାବେଳେ ଦିପହର ଖରାବେଳେ ରାତି ଘଣ୍ଟା ମିନିଟ ଏଇନେ ଏଇକ୍ଷଣି ଏବେଇ କଥାବାର୍ତ୍ତା ହେବା ହେବାକୁ
    ହେବାର ହେଲି ହେଲା ହୋଇଛି ହୋଇଗଲା ହୋଇଗଲାଣି ଗଲା କହିବାକୁ କହିବି ଚାହେଁ ଚାହୁଁଛି ଦରକାର କରିଦିଅ କରିଦେବ କରିଛି
    କରିଥିଲି ଲଗାଇ ଲଗାନ୍ତୁ ଡାଏଲ ନମ୍ବର ମେସେଜ ଭିଡିଓ ଗୋଟିଏ ଥରେ ପୁଣି ଜଲଦି ଶୀଘ୍ର ଟିକିଏ ପ୍ଲିଜ୍ ଫୋନ୍‌ରେ ଫୋନରେ
    କଲ୍‌ରେ କଲରେ
    """
)
_BESIDE = (
    _EVERYDAY
    | set(
        """
        please hey hi hello ok okay yes ring phone dial contact reach ask tell remind speak spoke
        spoken talked talking chat chatted called calling hear heard show see view open close delete
        remove put add mark note did does had were are say said saying feel feeling doing last time
        recap again right quickly once daily weekly noon night tonight midnight o clock weekend month
        minute minutes hour hours later back up already should must might my dear wants need allow
        agreed agree agrees what how where why this i ve just am pm next app
        january february march july august september october november december
        first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth
        one two three four five six seven eight nine ten eleven twelve half quarter past
        batao bolo bol lagao lagana milao fone kholo khol dikhao hatao puchho pucho puchna yaad dilana
        dilao dena pichli pichle baar kya kaise kaisi kaha bola boli zara haan saath hamari hamare

        बता बताओ बताना बोल बोलो कहो कहा कह कहना बोली बोला बोले कैसे कैसी कैसा थीं रही याद दिला
        दिलाना दिलाओ देना दे लगाओ लगाना लगा मिलाओ मिला मिलाना खोलो खोल दिखाओ दिखा हटाओ हटा मिटाओ
        मिटा डिलीट पूछो पूछना पूछ लो लिख लिखो पिछली पिछले बार प्लीज़ प्लीज कृपया ज़रा जरा हाँ हां ठीक
        बजे सवा साढ़े पौने साथ हर इस चाहिए चाहता चाहती हुई गया गए ली लिया अपनी अपने राज़ी तैयार अलविदा
        तीन चार पाँच पांच छह छः सात आठ नौ दस ग्यारह बारह

        ফোন কল করো কর করে করা করতে করি দাও দিও দেব লাগাও খোলো খোল দেখাও মুছে মোছো সরিয়ে জিজ্ঞেস বলো
        বলেছে বলেছিল বলেছিলেন বললেন বলল বলেছেন কী কি কেমন ছিল ছিলেন আছেন গতবার আগেরবার শেষবার হ্যাঁ
        রাজি সঙ্গে সাথে আজকে কালকে এখন এখনই একটু প্লিজ রোজ প্রতি সকাল সন্ধ্যা সন্ধে বিকেল দুপুর রাত

        போன் ஃபோன் பண்ணு பண்ணுங்க பண்ணி பண்ணணும் பண்ணனும் செய் பேசு பேசணும் பேசனும் பேசிட்டேன்
        பேசினேன் திற காட்டு நீக்கு என்ன சொன்னாங்க சொன்னார் சொன்னா சொல்லிட்டாங்க சரின்னு எப்படி இருந்தாங்க
        இருக்காங்க போன தடவை கடைசியா ப்ளீஸ் கொஞ்சம் இப்போ இப்ப உடனே மணி மணிக்கு தினமும் ஞாபகப்படுத்து
        எங்க எங்கள் திங்கட்கிழமை செவ்வாய்க்கிழமை புதன்கிழமை வியாழக்கிழமை வெள்ளிக்கிழமை சனிக்கிழமை
        ஞாயிற்றுக்கிழமை சனி ஞாயிறு

        ఫోన్ చెయ్ చేయి చేయండి చేయాలి చేయమని చేసి మాట్లాడాలి మాట్లాడాను తెరువు చూపించు తీసేయ్ ఏం ఏమి
        చెప్పింది చెప్పారు చెప్పాడు ఎలా ఉంది ఉన్నారు ఉన్నాడు సరే ఒప్పుకుంది గతసారి పోయినసారి ఇప్పుడు గంటలకు
        గంటకు ప్లీజ్ కొంచెం ఒకసారి ప్రతి సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం

        ಫೋನ್ ಕರೆ ಮಾಡು ಮಾಡಿ ಮಾಡಬೇಕು ಜೊತೆ ಹತ್ತಿರ ಮಾತಾಡಬೇಕು ಮಾತಾಡಿದೆ ತೆರೆ ತೋರಿಸು ತೆಗೆ ಏನು ಹೇಳಿದರು
        ಹೇಳಿದ್ದರು ಅಂದರು ಹೇಗೆ ಇದ್ದರು ಸರಿ ಒಪ್ಪಿದ್ದಾರೆ ಬಾರಿ ಸಲ ಈಗ ಗಂಟೆಗೆ ದಯವಿಟ್ಟು ಸ್ವಲ್ಪ ಪ್ರತಿ ಸೋಮವಾರ ಮಂಗಳವಾರ
        ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ ರವಿವಾರ

        ഫോൺ വിളിക്കൂ വിളിക്കണം വിളിക്കാൻ വിളിക്ക് ചെയ്യൂ ചെയ്യണം സംസാരിക്കണം സംസാരിച്ചു തുറക്കൂ കാണിക്കൂ
        നീക്കൂ എന്താണ് എന്ത് പറഞ്ഞത് പറഞ്ഞു എങ്ങനെ സമ്മതിച്ചു തവണ ഇപ്പോൾ ഇപ്പൊ മണിക്ക് ദയവായി ഒന്ന്
        തിങ്കളാഴ്ച ചൊവ്വാഴ്ച ബുധനാഴ്ച വ്യാഴാഴ്ച വെള്ളിയാഴ്ച ശനിയാഴ്ച ഞായറാഴ്ച

        करा करायचा करायची करायचं लाव लावा उघड दाखव काढून काय म्हणाली म्हणाले म्हणाला कशी कसे कसा होती
        होते होता बोलणं झालं बोलले बोलायचं मागच्या वेळी वाजता आत्ता आता सोबत बरोबर आठवण दर

        ફોન કૉલ કોલ કર કરો કરવો કરવાનું લગાવ લગાવો ખોલ ખોલો બતાવ બતાવો કાઢી શું કહ્યું કેમ કેવી કેવું કેવા
        હતા હતી હતું હા સાથે વખતે હમણાં અત્યારે વાગ્યે જરા મહેરબાની યાદ દર રોજ કાલ આજ સાંજ સવાર

        ਫ਼ੋਨ ਫੋਨ ਕਾਲ ਕਰੋ ਕਰਨਾ ਲਾਓ ਲਗਾਓ ਨਾਲ ਖੋਲ੍ਹੋ ਵਿਖਾਓ ਦਿਖਾਓ ਹਟਾ ਕੀ ਕਿਹਾ ਕਿਵੇਂ ਸੀ ਸਨ ਹਾਂ ਵਾਰ ਵਜੇ ਹੁਣੇ
        ਹੁਣ ਜ਼ਰਾ ਯਾਦ ਕਿਰਪਾ ਹਰ ਰੋਜ਼

        ଫୋନ୍ ଫୋନ କଲ୍ କଲ କର କରନ୍ତୁ କରିବା କରିବାକୁ ସହ ସହିତ ସଙ୍ଗେ ଖୋଲ ଖୋଲନ୍ତୁ ଦେଖାଅ ହଟାଇଦିଅ ଲଗାଅ କ କହିଲେ
        କହିଥିଲେ କହିଛନ୍ତି କେମିତି ଥିଲେ ହଁ ଥର ଏବେ ଟିକେ ଦୟାକରି ପ୍ରତି ସନ୍ଧ୍ୟା ସକାଳ ଗତ ଗତଥର

        reminder calendar yesterday
        करवाना कराना देना दीजिए दीजिएगा
        করার করিয়ে দেবে দেবেন দিয়ে
        நினைவுபடுத்து நினைவூட்டு ஞாபகப்படுத்துங்க
        గుర్తు గుర్తుచెయ్ గుర్తుచేయి చేయడం
        ಮಾಡಲು ಮಾಡೋದು ನೆನಪಿಸು ನೆನಪಿಸಿ ನೆನಪು
        ഓർമ്മിപ്പിക്കൂ ഓർമ്മിപ്പിക്ക് ഓർമ്മിപ്പിക്കണം
        करायला आठवणीने द्या
        કરવા કરાવજે કરાવજો કરાવ યાદી
        ਕਰਾ ਕਰਵਾ ਦੇਣਾ ਦਿਓ
        କରିବାର ପକାଇଦିଅ ପକାଇ ଦିଅ ପକାଇଦେବ ପକାଇଦିଅନ୍ତୁ
        """.split()
    )
    | _AS_SAARAS_WRITES
)
_BESIDE = {as_written(one) for one in _BESIDE} - {as_written(one) for one in _NOT_BESIDE}
# Only after a name: "ask Papa about it", "call Papa and ask". Before one, it is about someone else,
# or there is a second person.
_AFTER = _PLAIN_ALONE | composed(
    "about and that if aur और আর এবং மற்றும் மேலும் అండ్ మరియు ಮತ್ತು ಮತ್ತೆ പിന്നെ आणि અને ਤੇ ਅਤੇ ଆଉ ଏବଂ"
)
# "With" too: in "রোহনের সঙ্গে রবি" there are two of them.
_NEVER_BEFORE = (_AFTER | _TOGETHER) - {"ji"}
# Dictate writes "6টায়" for "ছটায়". Only with a number: "রিটার" is Rita's.
_HOUR = re.compile(
    unicodedata.normalize(
        "NFC",
        r"\d.*|(?:এক|দু|দুই|তিন|চার|পাঁচ|ছ|ছয়|সাত|আট|ন|নয়|দশ|এগারো|বারো|দেড়|আড়াই)?(?:টা|টে|টো)(?:য়|র)?"
        r"|(?:ଗୋଟା|ଦୁଇ|ତିନି|ଚାରି|ପାଞ୍ଚ|ଛଅ|ସାତ|ଆଠ|ନଅ|ଦଶ|ଏଗାର|ବାର|ଦେଢ଼|ଅଢ଼େଇ)?ଟା(?:ରେ|ର|ବେଳେ)?",
    )
)

# "O'clock", "remember" and "app" sound a little like Mammi and Papa. They are only taken for a name
# if someone's name is just that: "மணிக்கு" is also "to Mani".
_OTHER_WORDS = {
    unicodedata.normalize("NFC", one) for one in "app মনে পাঠিয়ে ମନେ மணி மணிக்கு മണി മണിക്ക്".split()
}

_ONLY_AFTER_DIGITS = {"மணி", "മണി"}

# "In the evening" is fine after a name, "in law" and "from the office" say which one it is.
_WHERE = set("in on at from by with near to".split())
_ARTICLES = set("the a an my".split())


# In a question about last time. They may stand in the sentence, but not beside a name.
_IN_A_QUESTION = composed(
    """
    s tell told mention mentioned mean meant whats hows we us spoke went going news summary update
    conversation page earlier yesterday happened know give read

    tha thi the ne hua hui haal bataya batayi sunao aakhri dafa page
    बताया बताई हाल हालचाल बातचीत हुआ सुनाओ सुना जब आख़िरी आखिरी दफ़ा दफा लास्ट पेज चैट किया

    খবর গত বার শেষের হয়েছিল হয়েছে বলছিল বলছিলেন জানাও শোনাও লাস্ট টাইম পেজ আগের
    போனதடவை கடைசி முறை சொன்னது சொன்னாரு இருந்தார் இருந்தாரு சொல்லு பக்கம் பேஜ் லாஸ்ட் டைம்
    గత పోయిన సారి చివరిసారి చివరి ఏమన్నారు ఏమంది ఉన్నారో చెప్పిందో చెప్పారో చెప్పు పేజీ
    ಕಳೆದ ಹಿಂದಿನ ಹೋದ ಕೊನೆಯ ಏನಂದ್ರು ಏನಂದರು ಹೇಳಿದ್ರು ಹೇಳಿದ ಹೇಳಿದಳು ಹೇಗಿದ್ದರು ಹೇಗಿದ್ರು ಪುಟ ಹೇಳು
    കഴിഞ്ഞ അവസാനം അവസാന ഉണ്ടായിരുന്നു ഉണ്ടായിരുന്നത് എങ്ങനെയുണ്ടായിരുന്നു പറഞ്ഞിരുന്നത് പേജ്
    जा मागील मागे शेवटच्या शेवटी गेल्या वेळेस बोलली बोलला सांग सांगितलं सांगितले पान
    ગઈ ગયા છેલ્લી છેલ્લે વખત વાર કહ્યુ કહેલું બોલ્યા બોલ્યાં બોલી હાલ પેજ
    ਪਿਛਲੀ ਪਿਛਲੇ ਆਖ਼ਰੀ ਆਖਰੀ ਦੱਸਿਆ ਦੱਸੋ ਬੋਲਿਆ ਬੋਲੇ ਬੋਲੀ ਹਾਲ ਸੁਣਾਓ ਪੇਜ ਦਫ਼ਾ
    ଆଗ ଣ କହୁଥିଲେ ବୋଲିଥିଲେ କହିଥିଲା କହିଲା ଖବର ପେଜ୍
    """
)
# Everyday words that are first names too, or are written like one: evening is also Shyam or Sandhya,
# "now" is Abhi, "today" is Indu in Kannada, "I will give" Dev in Bengali, "to do" Karan in Punjabi.
_ALSO_NAMES = composed(
    """
    mark may will march april june august
    abhi ami karna roz sakti samay sham shaam zara
    अभी करना किया ज़रा जरा मिला राज़ी रोज़ रोज शाम संध्या समय
    আমি দেব দেবেন রাজি রোজ সন্ধ্যা সময়
    ଦିଅ କାଲି ସନ୍ଧ୍ୟା ସମୟ
    மாலை ಇಂದು ಸಮಯ જરા રોજ સમય
    ਕਰਨ ਕਰਨਾ ਕਿਰਪਾ ਜ਼ਰਾ ਰੋਜ਼ ਸ਼ਾਮ
    """
)
# "My" and "our", and also Amar.
_MY_OR_AMAR = composed("amar আমার ଆମର")
# "O'clock" after a number, and also Mani.
_HOUR_OR_MANI = composed("மணி மணிக்கு മണി മണിക്ക്")
# After a name: the talk is to be about them. "About" stands before it in English.
_ABOUT = tuple(
    composed("about baare bare बारे बद्दल विषयी ব্যাপারে বিষয়ে பத்தி பற்றி గురించి ಬಗ್ಗೆ കുറിച്ച് વિશે ਬਾਰੇ ବିଷୟ")
)

# --- the sentence

# "6টায়" and "6-ന്" are one word: an hour with its ending.
_TOKEN = re.compile(
    r"(?:\d+-(?=[^\W\d_])|\w)(?:[^\W_]|[\u0300-\u036f\u0900-\u0963\u0966-\u0d7f\u200c\u200d])*|[.!?।…]"
)


def tokens(text: str) -> list[str]:
    """Without full stops: in "Dr. Ravi" there is no new sentence."""
    return [one for one in _TOKEN.findall(unicodedata.normalize("NFC", text)) if one != "."]


def _names_alone(person: Person) -> list[str]:
    """Each word of their name that names them by itself."""
    return [one for one in tokens(person.name) if len(one) > 1 and said_as(one) not in _TITLES]


@dataclass(frozen=True)
class _Found:
    first: int
    last: int
    ending: str
    written: str = ""  # the ending as it stands there


def _rest(word: str, stem: _Stem) -> str:
    return word.removeprefix(stem.text).strip("\u200c\u200d") if stem.ending else ""


def _named(words: Sequence[str], person: Person) -> list[_Found]:
    """Where they are named, by the very sound of their name, or as "Papa"."""
    whole = [_read(one) for one in tokens(person.name) if one[0].isalpha()]
    alone = [_read(one) for one in _names_alone(person)]
    known_as = {person.relation, _relation(person.name)} - {None, ""}
    found, at = [], 0
    while at < len(words):
        last = at + len(whole) - 1
        if len(whole) > 1 and last < len(words):
            before = zip(whole[:-1], words[at:last], strict=True)
            if all(_same(name, _read(word)) for name, word in before):
                stem = next((x for x in _stems(words[last]) if _same(whole[-1], x.word)), None)
                if stem:
                    found.append(_Found(at, last, stem.ending, _rest(words[last], stem)))
                    at = last + 1
                    continue
        for stem in _stems(words[at]):
            if any(_same(one, stem.word) for one in alone) or _relation(stem.text) in known_as:
                found.append(_Found(at, at, stem.ending, _rest(words[at], stem)))
                break
        at += 1
    return found


def leave_out(text: str, people: Sequence[Person]) -> str:
    """Without the everyday words that would be taken for a name, unless someone has that name."""
    text = unicodedata.normalize("NFC", text)
    for word in _OTHER_WORDS & {one.casefold() for one in tokens(text)}:
        if not any(_named([word], person) for person in people):
            hour = r"(?<=\d )" if word in _ONLY_AFTER_DIGITS else ""  # else it is Mani
            text = re.sub(rf"(?<!\w){hour}{re.escape(word)}(?!\w)", "…", text, flags=re.IGNORECASE)
    return text


def _is_everyday(word: str) -> bool:
    """Or the end of the sentence, or a number. The word is as `as_written` gives it."""
    if not word or not word[0].isalnum():
        return True
    return word in _BESIDE or bool(_HOUR.fullmatch(word)) or _is_weekday(word)


def _is_clean(words: Sequence[str], found: _Found) -> bool:
    before = as_written(words[found.first - 1]) if found.first else ""
    if before in _NEVER_BEFORE | _WHOSE_ALONE or not _is_everyday(before):
        return False  # "कल मम्मी" is fine, "रोहन की मम्मी" isn't
    ending_of_an_hour = before[:1] in ("ট", "ଟ") and _HOUR.fullmatch(before)
    if ending_of_an_hour and not (found.first > 1 and words[found.first - 2][0].isdigit()):
        return False  # "10 টায়" is an hour, "রোহন টার" is Rohan's
    after = [as_written(one) for one in words[found.last + 1 : found.last + 6]]
    if after and after[0] in _JI and not found.ending:
        after = after[1:]
    after += [""] * 4
    if found.ending == "whose":
        return after[0] in _WITH | _PAGE
    if found.ending == "plain":
        return after[0] not in _PLAIN_ALONE | _WHOSE_ALONE
    if after[0] in _PLAIN_ALONE:
        return True
    if after[0] in _WHOSE_ALONE | {"s"}:
        return after[1] in _WITH | _PAGE
    if after[0] in _WHERE:
        return _is_everyday(next(one for one in after[1:] if one not in _ARTICLES))
    return after[0] in _AFTER | _WITH | _PAGE or _is_everyday(after[0])


def is_clearly(person: Person, text: str) -> bool:
    """The text names them, and each time beyond doubt."""
    words = tokens(text)
    found = _named(words, person)
    return bool(found) and all(_is_clean(words, one) for one in found)


def is_the_name(person: Person, text: str) -> bool:
    """Nothing but their name. Dictate gives it with its ending, as in "রবির সঙ্গে"."""
    words = tokens(text)
    words = words[:-1] if words[-1:] == ["s"] else words  # "Ravi's"
    return bool(words) and _places(_named(words, person)) == set(range(len(words)))


def is_called_like(person: Person, other: Person) -> bool:
    """Geeta and Gita."""
    return bool(_named(_names_alone(other)[:1], person))


def without_endings(text: str, people: Sequence[Person]) -> str:
    """Without an ending or "with" that stands by itself after a name. In "ரவி கிட்ட" it is "to",
    though in Tamil letters it reads just like Gita."""
    text = unicodedata.normalize("NFC", text)
    places = [one for one in _TOKEN.finditer(text) if one.group() != "."]
    words = [one.group() for one in places]
    after = {
        one.last + 1
        for person in people
        for one in _named(words, person)
        if not one.ending and as_written("".join(words[one.last + 1 :][:1])) in _ENDS_A_NAME
    }
    for at in sorted(after, reverse=True):
        text = f"{text[: places[at].start()]}…{text[places[at].end() :]}"
    return text


def words_that_are_nobody(text: str, people: Sequence[Person]) -> set[str]:
    """The everyday words of the text. "கிட்ட" is "to" and sounds a little like Gita. A word that is
    also a first name isn't among them, or that is the very name of one of these people."""
    also_names = _ALSO_NAMES | _MY_OR_AMAR | _HOUR_OR_MANI
    return {
        word
        for word in set(tokens(text))
        if as_written(word) in (_BESIDE | _PLAIN_ALONE | _WITH) - also_names
        and not any(_named([word], person) for person in people)
    }


def _places(found: Iterable[_Found]) -> set[int]:
    return {at for one in found for at in range(one.first, one.last + 1)}


def others(text: str, people: Sequence[Person]) -> list[str]:
    """Every word of the text that names none of these people."""
    words = tokens(text)
    theirs = _places([one for person in people for one in _named(words, person)])
    return [as_written(word) for at, word in enumerate(words) if at not in theirs]


def marked(text: str, person: Person, mark: str) -> list[str]:
    """The words of the text, with `mark` in place of their name. Its ending stays on it."""
    words = tokens(text)
    found = {one.first: one for one in _named(words, person)}
    inside = _places(found.values()) - found.keys()
    return [
        mark + as_written(found[at].written) if at in found else as_written(word)
        for at, word in enumerate(words)
        if at not in inside
    ]


def is_known(word: str) -> bool:
    return _is_everyday(word) or word in _AFTER | _WHOSE_ALONE | _WITH | _PAGE | _OTHER_WORDS


def _without_the_subject(text: str, note: str) -> str:
    """ "What did Papa say about Rohan's exam?" is about a chat with Papa. Only what stands beside
    "about" is left out: Dictate may put anything in the note."""
    words, subject = tokens(text), tokens(note)
    size = len(subject)
    for at in range(1, len(words) - size + 1) if size else ():
        after = (words[at + size].casefold() if at + size < len(words) else "").startswith(_ABOUT)
        if words[at : at + size] == subject and (after or words[at - 1].casefold() == "about"):
            return " ".join(words[:at] + words[at + size :])
    return text


def is_only_about(person: Person, text: str, note: str = "") -> bool:
    """ "What did Rohan tell Papa?" names Papa beyond doubt, and still isn't about him. So this wants
    no word at all that could be someone else."""
    words = tokens(_without_the_subject(text, note))
    found, words = _named(words, person), [as_written(word) for word in words]
    # "আমার পাপা" is "my Papa". Anywhere else, or before "to Papa", it may be Amar.
    mine = {
        one.first - 1
        for one in found
        if not one.ending and not {*words[one.last + 1 :][:1]} & (_PLAIN_ALONE | _WHOSE_ALONE)
    }
    theirs = _places(found)
    for at, word in enumerate(words):
        if at in theirs:
            continue
        if word in _MY_OR_AMAR and (at not in mine or word.isascii()):
            return False
        if word in _HOUR_OR_MANI and not (at and words[at - 1].isdecimal()):
            return False
        if word in _ALSO_NAMES or not (is_known(word) or word in _IN_A_QUESTION | {*_ABOUT}):
            return False
    return True


def is_a_subject(person: Person, text: str) -> bool:
    """They are what to talk about, not whom to call: "ask about Ravi's exam", not "and Ravi"."""
    words = tokens(text)
    found = _named(words, person)
    for one in found:
        before = words[one.first - 1].casefold() if one.first else ""
        after = [word.casefold() for word in words[one.last + 1 : one.last + 3]] + ["", ""]
        whose = one.ending == "whose" and after[0] not in _WITH
        whose |= after[0] in _WHOSE_ALONE | {"s"} and after[1] not in _WITH
        if not (whose or before == "about" or after[0].startswith(_ABOUT)):
            return False
    return bool(found)
