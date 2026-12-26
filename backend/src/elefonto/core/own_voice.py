"""What someone reads aloud before their voice is copied, and whether they did. No network here.

The copy is made only from this recording. So the voice that is copied is the one that agrees, and
the three words, new each time, can't be in a recording that somebody else already had.
"""

import hashlib
import hmac
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from .language import Language

TICKET_LASTS = timedelta(minutes=15)
REPORTS = 3  # after this many, the account can't copy a voice any more

# Measured with made-up voices in every language: `scripts/eval_own_voice.py`.
SAID_NEEDS = 0.8  # how much of the text must be heard
EXTRA_AT_MOST = 0.15  # of what was heard, how much may be something else
WORD_NEEDS = 0.7  # how alike a word must be: speech recognition spells them its own way
WORDS_NEED = 2  # of the three

# The first sentence is the consent. Then enough for Sarvam to copy a voice from.
_TEXT = {
    Language.HINDI: "यह मेरी अपनी आवाज़ है, और इसे इस ऐप में क्लोन करने की मेरी अनुमति है। यह मेरे "
    "अपनों को मेरी तरफ़ से नमस्ते कहेगी, और हमेशा बताएगी कि यह AI है। आज के मेरे शब्द हैं: {}, {} और {}।",
    Language.ENGLISH: "This is my own voice, and I agree to clone it for this app. It will say hello "
    "for me to the people I love, and always tell them that it is an AI. My words for today are {}, "
    "{} and {}.",
    Language.BENGALI: "এটা আমার নিজের গলা, আর এই অ্যাপে এটা ক্লোন করার অনুমতি আমি দিচ্ছি। এটা আমার "
    "হয়ে আমার কাছের মানুষদের নমস্কার বলবে, আর সবসময় জানাবে যে এটা একটা AI। আজকের আমার শব্দগুলো হলো {}, {} আর {}।",
    Language.TAMIL: "இது என்னோட சொந்தக் குரல், இந்த ஆப்ல இதை குளோன் பண்ண நான் சம்மதிக்கிறேன். இது எனக்காக "
    "என் அன்பானவங்களுக்கு வணக்கம் சொல்லும், இது ஒரு AI-ன்னு எப்பவும் சொல்லும். இன்னைக்கு என் வார்த்தைகள் {}, {}, {}.",
    Language.TELUGU: "ఇది నా సొంత గొంతు, దీన్ని ఈ యాప్‌లో క్లోన్ చేయడానికి నేను ఒప్పుకుంటున్నాను. ఇది నా తరఫున "
    "నా వాళ్ళకి నమస్కారం చెబుతుంది, ఇది AI అని ఎప్పుడూ చెబుతుంది. ఈరోజు నా మాటలు {}, {}, {}.",
    Language.KANNADA: "ಇದು ನನ್ನ ಸ್ವಂತ ಧ್ವನಿ, ಇದನ್ನು ಈ ಆ್ಯಪ್‌ನಲ್ಲಿ ಕ್ಲೋನ್ ಮಾಡಲು ನಾನು ಒಪ್ಪುತ್ತೇನೆ. ಇದು ನನ್ನ ಪರವಾಗಿ "
    "ನನ್ನ ಪ್ರೀತಿಪಾತ್ರರಿಗೆ ನಮಸ್ಕಾರ ಹೇಳುತ್ತದೆ, ಇದು AI ಎಂದು ಯಾವಾಗಲೂ ಹೇಳುತ್ತದೆ. ಇಂದಿನ ನನ್ನ ಪದಗಳು {}, {}, {}.",
    Language.MALAYALAM: "ഇത് എന്റെ സ്വന്തം ശബ്ദമാണ്, ഈ ആപ്പിൽ ഇത് ക്ലോൺ ചെയ്യാൻ ഞാൻ സമ്മതിക്കുന്നു. ഇത് എനിക്കുവേണ്ടി "
    "എന്റെ പ്രിയപ്പെട്ടവർക്ക് നമസ്കാരം പറയും, ഇത് AI ആണെന്ന് എപ്പോഴും പറയും. ഇന്നത്തെ എന്റെ വാക്കുകൾ {}, {}, {}.",
    Language.MARATHI: "हा माझा स्वतःचा आवाज आहे, आणि या अ‍ॅपमध्ये तो क्लोन करायला माझी परवानगी आहे. तो माझ्या वतीने "
    "माझ्या माणसांना नमस्कार म्हणेल, आणि तो AI आहे हे नेहमी सांगेल. आजचे माझे शब्द आहेत {}, {} आणि {}.",
    Language.GUJARATI: "આ મારો પોતાનો અવાજ છે, અને આ એપમાં એને ક્લોન કરવાની મારી મંજૂરી છે. એ મારા વતી મારા "
    "પ્રિયજનોને નમસ્તે કહેશે, અને એ AI છે એવું હંમેશા જણાવશે. આજના મારા શબ્દો છે {}, {} અને {}.",
    Language.PUNJABI: "ਇਹ ਮੇਰੀ ਆਪਣੀ ਆਵਾਜ਼ ਹੈ, ਅਤੇ ਇਸ ਐਪ ਵਿੱਚ ਇਸਨੂੰ ਕਲੋਨ ਕਰਨ ਦੀ ਮੇਰੀ ਇਜਾਜ਼ਤ ਹੈ। ਇਹ ਮੇਰੇ ਵੱਲੋਂ "
    "ਮੇਰੇ ਆਪਣਿਆਂ ਨੂੰ ਸਤ ਸ੍ਰੀ ਅਕਾਲ ਕਹੇਗੀ, ਅਤੇ ਹਮੇਸ਼ਾ ਦੱਸੇਗੀ ਕਿ ਇਹ AI ਹੈ। ਅੱਜ ਦੇ ਮੇਰੇ ਸ਼ਬਦ ਹਨ {}, {} ਅਤੇ {}।",
    Language.ODIA: "ଏହା ମୋର ନିଜ ସ୍ୱର, ଆଉ ଏହି ଆପ୍‌ରେ ଏହାକୁ କ୍ଲୋନ୍ କରିବାକୁ ମୁଁ ରାଜି। ଏହା ମୋ ତରଫରୁ ମୋ ପ୍ରିୟଜନଙ୍କୁ "
    "ନମସ୍କାର କହିବ, ଆଉ ଏହା AI ବୋଲି ସବୁବେଳେ ଜଣାଇବ। ଆଜିର ମୋ ଶବ୍ଦ ହେଲା {}, {} ଆଉ {}।",
}

# Things from any home, that don't sound alike.
_WORDS = {
    Language.HINDI: "आम नदी दीया चाँद किताब बारिश हाथी चाय खिड़की गुलाब पतंग नारियल",
    Language.ENGLISH: "mango river lamp moon book garden elephant kitchen window rose kite coconut",
    Language.BENGALI: "আম নদী প্রদীপ চাঁদ বই বৃষ্টি হাতি চা জানালা গোলাপ ঘুড়ি নারকেল",
    Language.TAMIL: "மாம்பழம் ஆறு விளக்கு நிலா புத்தகம் மழை யானை தேநீர் ஜன்னல் ரோஜா பட்டம் தேங்காய்",
    Language.TELUGU: "మామిడి నది దీపం చందమామ పుస్తకం వర్షం ఏనుగు టీ కిటికీ గులాబీ గాలిపటం కొబ్బరి",
    Language.KANNADA: "ಮಾವು ನದಿ ದೀಪ ಚಂದ್ರ ಪುಸ್ತಕ ಮಳೆ ಆನೆ ಚಹಾ ಕಿಟಕಿ ಗುಲಾಬಿ ಗಾಳಿಪಟ ತೆಂಗಿನಕಾಯಿ",
    Language.MALAYALAM: "മാങ്ങ പുഴ വിളക്ക് ചന്ദ്രൻ പുസ്തകം മഴ ആന ചായ ജനൽ റോസാപ്പൂ പട്ടം തേങ്ങ",
    Language.MARATHI: "आंबा नदी दिवा चंद्र पुस्तक पाऊस हत्ती चहा खिडकी गुलाब पतंग नारळ",
    Language.GUJARATI: "કેરી નદી દીવો ચાંદો પુસ્તક વરસાદ હાથી ચા બારી ગુલાબ પતંગ નારિયેળ",
    Language.PUNJABI: "ਅੰਬ ਨਦੀ ਦੀਵਾ ਚੰਦ ਕਿਤਾਬ ਮੀਂਹ ਹਾਥੀ ਚਾਹ ਖਿੜਕੀ ਗੁਲਾਬ ਪਤੰਗ ਨਾਰੀਅਲ",
    Language.ODIA: "ଆମ୍ବ ନଦୀ ଦୀପ ଚାନ୍ଦ ବହି ବର୍ଷା ହାତୀ ଚା ଝରକା ଗୋଲାପ ଗୁଡ଼ି ନଡ଼ିଆ",
}


@dataclass(frozen=True)
class Script:
    language: Language
    words: tuple[str, ...]

    @property
    def text(self) -> str:
        return _TEXT[self.language].format(*self.words)


def new_script(language: Language) -> Script:
    picked = secrets.SystemRandom().sample(_WORDS[language].split(), 3)
    return Script(language, tuple(picked))


def _letters(text: str) -> str:
    """Without spaces, punctuation and the invisible joiners that Indian scripts use."""
    kept = unicodedata.normalize("NFKC", text).casefold()
    return "".join(one for one in kept if unicodedata.category(one)[0] in "LMN")


def _matched(one: str, other: str) -> int:
    blocks = SequenceMatcher(None, one, other, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks)


def _has(heard: str, word: str) -> bool:
    size = len(word)
    return any(
        2 * _matched(word, heard[at : at + size]) / (2 * size) >= WORD_NEEDS
        for at in range(max(1, len(heard) - size + 1))
    )


def likeness(heard: str, script: Script) -> tuple[float, float, int]:
    """How much of the text was heard, how much was something else, and how many of the words."""
    said, wanted = _letters(heard), _letters(script.text)
    if not said:
        return 0.0, 1.0, 0
    same = _matched(wanted, said)
    # The words are the last thing they read, so an "elephant" earlier on doesn't count.
    end = said[-2 * sum(len(_letters(word)) for word in script.words) - 10 :]
    return (
        same / len(wanted),
        1 - same / len(said),
        sum(_has(end, _letters(word)) for word in script.words),
    )


def read_aloud(heard: str, script: Script) -> bool:
    """Whether they read this text, and hardly anything else: the rest would be copied too."""
    share, extra, words = likeness(heard, script)
    return share >= SAID_NEEDS and extra <= EXTRA_AT_MOST and words >= WORDS_NEED


# --- a ticket says which words this user was given, so that nothing has to be stored


def _seal(secret: str, user_id: int, signed: str) -> str:
    return hmac.new(
        secret.encode(), f"voice:{user_id}:{signed}".encode(), hashlib.sha256
    ).hexdigest()


def ticket_for(script: Script, user_id: int, now: datetime, secret: str) -> str:
    known = _WORDS[script.language].split()
    picked = "-".join(str(known.index(word)) for word in script.words)
    signed = f"{script.language}.{picked}.{int((now + TICKET_LASTS).timestamp())}"
    return f"{signed}.{_seal(secret, user_id, signed)}"


def script_of(ticket: str, user_id: int, now: datetime, secret: str) -> Script | None:
    signed, _, seal = ticket.rpartition(".")
    if not hmac.compare_digest(seal.encode(), _seal(secret, user_id, signed).encode()):
        return None
    language, picked, ends = signed.split(".")
    if now.timestamp() > int(ends):
        return None
    known = _WORDS[Language(language)].split()
    return Script(Language(language), tuple(known[int(at)] for at in picked.split("-")))
