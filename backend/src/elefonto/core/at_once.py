"""What the elephant on Today may do without a press. No network here.

Only what can be undone: a reminder in which nothing is left to choose, and "not today". Dictate's
form is never enough. The sentence has to be one of a few that ask for just that, word for word: a
question, "I called Mammi at six" and "remind Mammi to call me" hold the same words in another order,
or a few more. Whatever isn't one of these is asked, as before. It may ask too often, never too rarely.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from functools import cache

from . import certain, incoming, numbers, which_day
from .language import Language
from .rules import Person
from .tell import Outcome, Task, Understood, _read

# "Tomorrow night at 12" is the day after to whoever says it, and tomorrow to a calendar.
FIRST_HOUR = 4

_TODAY = certain.composed(
    """
    today tonight आज आजच আজ আজকে আজই இன்று இன்னைக்கு இன்னிக்கு இன்றைக்கு ఈరోజు ఈరోజే ఇవాళ ఇవ్వాళ
    ಇಂದು ಇವತ್ತು ಇವತ್ತೇ ഇന്ന് ഇന്നുതന്നെ આજે આજ ਅੱਜ ଆଜି
    """
)
_TOMORROW = certain.composed(
    """
    tomorrow कल उद्या उद्याच কাল কালকে কালই আগামীকাল நாளை நாளைக்கு நாளைக்கே రేపు రేపే ನಾಳೆ ನಾಳೆಯೇ
    നാളെ કાલે કાલ ਕੱਲ ਕੱਲ੍ਹ ਭਲਕੇ କାଲି ଆସନ୍ତାକାଲି
    """
)
_WEEKDAYS = certain.composed(
    """
    monday tuesday wednesday thursday friday saturday sunday
    सोमवार मंगलवार बुधवार गुरुवार गुरूवार बृहस्पतिवार शुक्रवार शनिवार रविवार इतवार
    सोमवारी मंगळवारी बुधवारी गुरुवारी गुरूवारी शुक्रवारी शनिवारी रविवारी
    সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার শুক্রবার শনিবার রবিবার
    সোমবারে মঙ্গলবারে বুধবারে বৃহস্পতিবারে শুক্রবারে শনিবারে রবিবারে
    திங்கட்கிழமை செவ்வாய்க்கிழமை புதன்கிழமை வியாழக்கிழமை வெள்ளிக்கிழமை சனிக்கிழமை
    ஞாயிற்றுக்கிழமை ஞாயித்துக்கிழமை
    సోమవారం మంగళవారం బుధవారం గురువారం శుక్రవారం శనివారం ఆదివారం
    ಸೋಮವಾರ ಮಂಗಳವಾರ ಬುಧವಾರ ಗುರುವಾರ ಶುಕ್ರವಾರ ಶನಿವಾರ ಭಾನುವಾರ
    തിങ്കളാഴ്ച ചൊവ്വാഴ്ച ബുധനാഴ്ച വ്യാഴാഴ്ച വെള്ളിയാഴ്ച ശനിയാഴ്ച ഞായറാഴ്ച
    સોમવારે મંગળવારે બુધવારે ગુરુવારે ગુરૂવારે શુક્રવારે શનિવારે રવિવારે
    ਸੋਮਵਾਰ ਮੰਗਲਵਾਰ ਬੁੱਧਵਾਰ ਵੀਰਵਾਰ ਸ਼ੁੱਕਰਵਾਰ ਸ਼ਨੀਵਾਰ ਸ਼ਨਿੱਚਰਵਾਰ ਐਤਵਾਰ
    ସୋମବାର ମଙ୍ଗଳବାର ବୁଧବାର ଗୁରୁବାର ଶୁକ୍ରବାର ଶନିବାର ରବିବାର
    """
)
# Which part of the day a word is, and the hours it may mean.
_PARTS = [
    (
        range(FIRST_HOUR, 12),
        """
        morning am सुबह सवेरे सकाळी সকাল সকালে ভোর ভোরে காலை காலையில காலையில் ఉదయం పొద్దున పొద్దున్న
        ಬೆಳಿಗ್ಗೆ ಬೆಳಗ್ಗೆ രാവിലെ સવારે ਸਵੇਰੇ ସକାଳ ସକାଳେ
        """,
    ),
    (
        range(12, 18),
        """
        afternoon दोपहर दुपारी দুপুর দুপুরে மதியம் மத்தியானம் మధ్యాహ్నం ಮಧ್ಯಾಹ್ನ ഉച്ചയ്ക്ക് ഉച്ചക്ക് બપોરે
        ਦੁਪਹਿਰ ਦੁਪਹਿਰੇ ଅପରାହ୍ନ ଦ୍ୱିପ୍ରହର
        """,
    ),
    (
        range(16, 22),
        """
        evening शाम संध्याकाळी सायंकाळी বিকেল বিকেলে বিকাল বিকালে সন্ধ্যা সন্ধ্যায় সন্ধে সন্ধেবেলা மாலை
        மாலையில் சாயங்காலம் சாயந்திரம் సాయంత్రం ಸಂಜೆ ಸಾಯಂಕಾಲ വൈകുന്നേരം വൈകിട്ട് સાંજે ਸ਼ਾਮ
        ਸ਼ਾਮੀਂ ସନ୍ଧ୍ୟା ସନ୍ଧ୍ୟାରେ
        """,
    ),
    (
        range(19, 24),
        """
        night tonight रात रात्री রাত রাতে இரவு ராத்திரி రాత్రి ರಾತ್ರಿ രാത്രി રાત્રે રાતે ਰਾਤ ਰਾਤੀਂ
        ରାତି ରାତିରେ
        """,
    ),
    (range(12, 24), "pm"),
]
_HOURS = {word: hours for hours, words in _PARTS for word in certain.composed(words)}

_PLEASE = "please प्लीज़ प्लीज कृपया প্লিজ ப்ளீஸ் ప్లీజ్ ಪ್ಲೀಸ್ പ്ലീസ് પ્લીઝ ਪਲੀਜ਼ ପ୍ଲିଜ୍"


@dataclass(frozen=True)
class _Asks:
    """The words of one language, each a small pattern: "a|b c" is "a" or "b c"."""

    to: str  # "to Mammi", as a word or an ending
    call: str  # "to call"
    remind: str
    ask: str  # "ask" and "about": one of them has to stand before or after the words of the note
    beside: str  # "and", "of": these may
    not_today: str  # what stands beside "today", and the name if there is one
    me: str = "@@"
    o_clock: str = "@@"
    hours: str = ""  # one to twelve, as they are said before "o'clock"
    after_day: str = "@@"  # "on Sunday", "in the evening"


_ASKS = {
    Language.HINDI: _Asks(
        me="मुझे",
        to="को",
        after_day="को|में",
        o_clock="बजे",
        hours="एक दो तीन चार पाँच|पांच छह|छः|छे सात आठ नौ दस ग्यारह बारह",
        call="(?:फ़ोन|फोन|कॉल) (?:करना|करने की|करने का|करने के लिए|लगाना)",
        remind="याद (?:दिलाना|दिला देना|दिला दो|दिलाओ|दिलाइए|दिलाइएगा|दिला दीजिए|दिला दीजिएगा"
        "|कराना|करा देना|करा दो|करवाना|करवा देना)",
        ask="पूछना पूछ बारे",
        beside="और लेना के की का में उनके उनकी उनका",
        not_today="नहीं|(?:(?:फ़ोन|फोन|कॉल) )?(?:नहीं करना|नहीं करनी|मत करना|मत करो)",
    ),
    Language.MARATHI: _Asks(
        me="मला",
        to="ला|ना|यांना",
        o_clock="वाजता",
        hours="एक दोन तीन चार पाच सहा सात आठ नऊ दहा अकरा बारा",
        call="(?:फोन|फ़ोन|कॉल) (?:करायची|करण्याची|करायला|लावायची)",
        remind="आठवण (?:कर|करा|करून दे|करून द्या)",
        ask="विचार विचारायचं विचारायला बद्दल",
        beside="आणि",
        not_today="नाही|(?:(?:फोन|फ़ोन|कॉल) )?नको",
    ),
    Language.BENGALI: _Asks(
        me="আমাকে|আমায়",
        to="কে",
        o_clock="টায়|টেয়|টার সময়",
        hours="এক দু|দুই|দুটো তিন চার পাঁচ ছ|ছয় সাত আট ন|নয় দশ এগারো বারো",
        call="(?:ফোন|কল) (?:করার কথা|করতে)",
        remind="মনে করিয়ে (?:দিও|দিয়ো|দাও|দিন|দেবেন)",
        ask="জিজ্ঞেস জিজ্ঞাসা কথা",
        beside="আর এবং কোরো করো করতে",
        not_today="নয়|না",
    ),
    Language.TAMIL: _Asks(
        me="எனக்கு|என்னை",
        to="க்கு|வுக்கு|ுக்கு",
        o_clock="மணிக்கு",
        hours="ஒரு ரெண்டு|இரண்டு மூணு|மூன்று நாலு|நான்கு அஞ்சு|ஐந்து ஆறு ஏழு எட்டு ஒன்பது|ஒம்பது பத்து பதினொன்று|பதினொரு பன்னிரண்டு|பன்னெண்டு",
        call="(?:போன்|ஃபோன்|கால்) (?:பண்ண|பண்ணணும்னு|செய்ய)",
        remind="ஞாபகப்படுத்து|ஞாபகப்படுத்துங்க|நினைவுபடுத்து|நினைவுபடுத்துங்க|ஞாபகம் படுத்து",
        ask="பத்தி பற்றி கேக்கணும் கேட்கணும் கேளு",
        beside="",
        not_today="(?:(?:போன்|ஃபோன்|கால்) (?:பண்ண )?)?வேண்டாம்",
    ),
    Language.TELUGU: _Asks(
        me="నాకు",
        to="కి|కు|గారికి",
        o_clock="గంటలకు|గంటలకి|గంటకు|గంటకి",
        hours="ఒంటి|ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు",
        call="(?:ఫోన్|కాల్) (?:చేయమని|చెయ్యమని|చేయాలని|చెయ్యాలని)",
        remind="గుర్తు (?:చెయ్|చెయ్యి|చేయి|చేయండి|చెయ్యండి)",
        ask="గురించి అడగాలి అడుగు",
        beside="",
        not_today="(?:(?:ఫోన్|కాల్) )?వద్దు",
    ),
    Language.KANNADA: _Asks(
        me="ನನಗೆ",
        to="ಗೆ|ಿಗೆ|ನಿಗೆ",
        o_clock="ಗಂಟೆಗೆ",
        hours="ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು",
        call="(?:ಫೋನ್|ಕಾಲ್|ಕರೆ) (?:ಮಾಡಲು|ಮಾಡೋಕೆ|ಮಾಡುವುದನ್ನು|ಮಾಡೋದನ್ನ)",
        remind="ನೆನಪಿಸು|ನೆನಪಿಸಿ|ನೆನಪು (?:ಮಾಡು|ಮಾಡಿ)",
        ask="ಬಗ್ಗೆ ಕೇಳಬೇಕು ಕೇಳು",
        beside="",
        not_today="(?:(?:ಫೋನ್|ಕಾಲ್|ಕರೆ) )?ಬೇಡ",
    ),
    Language.MALAYALAM: _Asks(
        me="എന്നെ",
        to="യെ|നെ|ിനെ|വിനെ",
        o_clock="മണിക്ക്",
        hours="ഒരു രണ്ട് മൂന്ന് നാല് അഞ്ച് ആറ് ഏഴ് എട്ട് ഒമ്പത്|ഒൻപത് പത്ത് പതിനൊന്ന് പന്ത്രണ്ട്",
        call="വിളിക്കാൻ",
        remind="ഓർമ്മിപ്പിക്കൂ|ഓർമ്മിപ്പിക്കണം|ഓർമിപ്പിക്കൂ|ഓർമിപ്പിക്കണം|ഓർമ്മപ്പെടുത്തൂ",
        ask="കുറിച്ച് ചോദിക്കണം ചോദിക്കൂ",
        beside="",
        not_today="വേണ്ട|വിളിക്കേണ്ട|വിളിക്കണ്ട",
    ),
    Language.GUJARATI: _Asks(
        me="મને",
        to="ને",
        o_clock="વાગ્યે|વાગે",
        hours="એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ દસ અગિયાર બાર",
        call="(?:ફોન|કૉલ|કોલ) (?:કરવાનું|કરવાની)",
        remind="યાદ (?:કરાવજે|કરાવજો|કરાવ|કરાવો|અપાવજે|અપાવજો|અપાવ|અપાવો|દેવડાવજે|દેવડાવજો)",
        ask="વિશે પૂછવાનું પૂછજે",
        beside="અને",
        not_today="નહીં|નહિ|(?:(?:ફોન|કૉલ|કોલ) )?નથી કરવો",
    ),
    Language.PUNJABI: _Asks(
        me="ਮੈਨੂੰ",
        to="ਨੂੰ",
        after_day="ਨੂੰ",
        o_clock="ਵਜੇ",
        hours="ਇੱਕ ਦੋ ਤਿੰਨ ਚਾਰ ਪੰਜ ਛੇ ਸੱਤ ਅੱਠ ਨੌਂ|ਨੌ ਦਸ ਗਿਆਰਾਂ ਬਾਰਾਂ",
        call="(?:ਫ਼ੋਨ|ਫੋਨ|ਕਾਲ) (?:ਕਰਨਾ|ਕਰਨ ਦੀ|ਕਰਨ ਲਈ|ਲਾਉਣਾ)",
        remind="ਯਾਦ (?:ਕਰਾਉਣਾ|ਕਰਾ ਦੇਣਾ|ਕਰਾ ਦਿਓ|ਕਰਾਓ|ਕਰਵਾਉਣਾ|ਕਰਵਾ ਦੇਣਾ|ਕਰਵਾ ਦਿਓ|ਦਿਵਾਉਣਾ|ਦਿਵਾ ਦੇਣਾ|ਦਿਵਾ ਦਿਓ)",
        ask="ਬਾਰੇ ਪੁੱਛਣਾ ਪੁੱਛੋ",
        beside="ਅਤੇ ਤੇ ਦੇ ਦੀ ਦਾ",
        not_today="ਨਹੀਂ|(?:(?:ਫ਼ੋਨ|ਫੋਨ|ਕਾਲ) )?(?:ਨਹੀਂ ਕਰਨਾ|ਨਹੀਂ ਕਰਨੀ)",
    ),
    Language.ODIA: _Asks(
        me="ମୋତେ|ମତେ",
        to="ଙ୍କୁ|କୁ",
        o_clock="ଟାରେ|ଟା ବେଳେ|ଟାବେଳେ",
        hours="ଗୋ|ଏକ ଦୁଇ ତିନି ଚାରି ପାଞ୍ଚ ଛଅ ସାତ ଆଠ ନଅ ଦଶ ଏଗାର ବାର",
        call="(?:ଫୋନ୍|ଫୋନ|କଲ୍|କଲ) (?:କରିବାକୁ|କରିବା ପାଇଁ)",
        remind="ମନେ (?:ପକାଇଦିଅ|ପକାଇ ଦିଅ|ପକାଇଦିଅନ୍ତୁ|ପକାଇ ଦିଅନ୍ତୁ|ପକେଇଦିଅ|ପକେଇ ଦିଅ)",
        ask="ବିଷୟରେ ପଚାରିବାକୁ ପଚାର",
        beside="ଆଉ ଏବଂ",
        not_today="ନୁହେଁ|ନାହିଁ|ନା",
    ),
}
_IN_ENGLISH = _Asks(
    to="",
    call="call|ring|phone|talk to|speak to|speak with",
    remind="remind me|set a reminder|set a reminder for",
    ask="ask about",
    beside="and her him them the",
    not_today="",
)

# Their name in the sentence, with its ending. No word looks like this.
_THEM = "@"
_CLOCK = r"\d{1,2}(?:h\d\d)?"  # "6h30" for 6:30, so that it stays one word


def _any(words: Iterable[str]) -> str:
    return "|".join(sorted(map(re.escape, words), key=len, reverse=True))


@cache
def _sentences(language: Language) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Every way to ask for a reminder, and to say "not today"."""
    day, part = _any(_TODAY | _TOMORROW | _WEEKDAYS), _any(_HOURS)
    please = f"(?:{_any(certain.composed(_PLEASE))})"
    if language is Language.ENGLISH:
        words = _IN_ENGLISH
        on = f"(?:on )?(?:{day})(?: (?:{part}))?"
        at = (
            rf"(?:at )?{_CLOCK} ?(?:am|pm|a m|p m)?(?: ?o clock)?"
            rf"(?: in the (?:morning|afternoon|evening)| at night)?"
        )
        when = f"(?:{on} {at}|{at} {on})"
        remind = (
            f"(?:{please} )?(?:{words.remind})(?: (?P<first>{when}))? to (?:{words.call}) {_THEM}"
            f"(?: (?P<then>{when}))?(?: {please})?(?P<rest> .+)?"
        )
        no = f"(?:not|not calling|no call to|don t call|do not call) {_THEM} today|not today"
        return re.compile(remind), re.compile(f"(?:{please} )?(?:{no})(?: {please})?")
    words = _ASKS[language]
    me, to, end = (certain.as_written(one) for one in (words.me, words.to, words.after_day))
    them = f"{_THEM}(?: जी)? ?(?:{to})"
    at = f"(?:{part})(?: (?:{end}))? {_CLOCK} ?(?:{certain.as_written(words.o_clock)})"
    bare = f"{_CLOCK} ?(?:{certain.as_written(words.o_clock)})(?: (?:{part})(?: (?:{end}))?)?"
    when = f"(?:{day})(?: (?:{end}))? (?:{at}|{bare})"
    call, asks = certain.as_written(words.call), certain.as_written(words.remind)
    # "Me" before their name, or after the call: "remind Mammi to call me" has it in between.
    remind = (
        f"(?:{please} )?(?:(?:{me}) )?(?:(?P<first>{when}) (?:(?:{me}) )?{them}|{them} (?P<then>{when}))"
        f" (?:{call}) (?:(?:{me}) )?(?:{asks})(?: {please})?(?P<rest> .+)?"
    )
    today, no = _any(_TODAY), certain.as_written(words.not_today)
    no = f"(?:(?:{today})(?: {them})?|{them} (?:{today})) (?:{no})"
    return re.compile(remind), re.compile(f"(?:{please} )?(?:{no})(?: {please})?")


@cache
def _hours(language: Language) -> tuple[re.Pattern[str], dict[str, str]]:
    """ "Six o'clock": Dictate may write the hour out. "Half six" keeps its "half", and is asked."""
    each = enumerate(certain.as_written(_ASKS[language].hours).split(), start=1)
    said = {word: str(hour) for hour, words in each for word in words.split("|")}
    clock = certain.as_written(_ASKS[language].o_clock)
    return re.compile(rf"(?<!\S)({_any(said)})(?= ?(?:{clock})(?!\S))"), said


def _plain(text: str, person: Person | None, language: Language) -> str | None:
    """The sentence as `_sentences` has it. None if it asks something, or breaks off."""
    text = numbers.in_digits(unicodedata.normalize("NFC", text), language)
    if re.search(r"[?？…]|\.\.", text) or any(unicodedata.category(one) == "No" for one in text):
        return None  # and "½" isn't in a word of its own
    text = "".join(str(unicodedata.digit(one)) if one.isdecimal() else one for one in text)
    text = re.sub(r"(?<!\d)(\d{1,2})[:.](\d\d)(?!\d)", r"\1h\2", text)
    # "6-7", "6/12", "+91 6": the signs would be lost with the words.
    if _THEM in text or re.search(r"\d\s*[-–—/+,:]\s*\d|[+*%₹$]", text):
        return None
    words = certain.marked(text, person, _THEM) if person else certain.others(text, [])
    said = " ".join(words).strip("!। ")
    if language is Language.ENGLISH:
        return said
    pattern, hours = _hours(language)
    return pattern.sub(lambda found: hours[found[1]], said)


def _is_when(when: str, at: datetime, now: datetime) -> bool:
    """Whether these words mean this day and this time, and can mean no other."""
    words = when.split()
    ahead = (at.date() - now.date()).days
    if set(words) & _TODAY:
        right = ahead == 0
    elif set(words) & _TOMORROW:
        right = ahead == 1
    else:  # "Sunday" is the next one. Said on a Sunday, it may be today
        right = which_day.weekdays_in(when) == {at.weekday()} and 0 < ahead < 7
    [clock] = re.findall(_CLOCK, when)
    hour, _, minute = clock.partition("h")
    if not right or int(minute or 0) != at.minute or int(hour) > 23:
        return False
    if int(hour) > 12:
        return int(hour) == at.hour
    said = re.sub(r"\b([ap]) m\b", r"\1m", re.sub(r"(?<=\d)(?=[ap]m\b)", " ", when)).split()
    parts = [_HOURS[word] for word in said if word in _HOURS]
    # "At six" is in the evening: nobody plans a call for six in the morning. "At eight" is either.
    fits = all(at.hour in one for one in parts) if parts else 13 <= at.hour <= 18
    return fits and int(hour) % 12 == at.hour % 12


def _is_the_note(rest: str, note: str, language: Language) -> bool:
    """What they said after it has to be on the screen as the note: "and ask about her knee"."""
    words, shown = rest.split(), [certain.as_written(one) for one in certain.tokens(note)]
    if not words or not shown:
        return not words and not shown
    ours = _IN_ENGLISH if language is Language.ENGLISH else _ASKS[language]
    left = {*words} - certain.composed(f"{ours.ask} {ours.beside}") - {*shown}
    times = {*words} & (_TODAY | _TOMORROW | _HOURS.keys()) or which_day.weekdays_in(rest)
    whole = f" {' '.join(shown)} " in f" {' '.join(words)} "
    asked = {*words} & certain.composed(ours.ask)
    return whole and bool(asked) and not left and not times and not re.search(r"\d", rest)


def _asks_for(text: str, person: Person, at: datetime, note: str, now: datetime) -> bool:
    language = incoming.language_of(text, Language.HINDI)
    for one in {language, Language.MARATHI if language is Language.HINDI else language}:
        said = _plain(text, person, one)
        found = _sentences(one)[0].fullmatch(said) if said else None
        if not found or bool(found["first"]) == bool(found["then"]):
            continue
        rest = (found["rest"] or "").replace("।", " ").replace("!", " ")
        if _is_when(found["first"] or found["then"], at, now) and _is_the_note(rest, note, one):
            return True
    return False


def _is_not_today(text: str, person: Person | None) -> bool:
    language = incoming.language_of(text, Language.HINDI)
    return any(
        (said := _plain(text, person, one)) is not None
        and _sentences(one)[1].fullmatch(said)
        and (_THEM in said) is (person is not None)
        for one in {language, Language.MARATHI if language is Language.HINDI else language}
    )


def may_do(found: Understood, form: str | None, said: str, heard: str, now: datetime) -> bool:
    """Whether it can be done now and only told. `now` is the user's local time, `heard` the
    sentence before names were spelled our way. Whether danger was looked for is up to the caller."""
    if found.outcome is not Outcome.CARD or not said:
        return False
    texts, person, draft = [text for text in (said, heard) if text], found.person, found.draft
    if found.task is Task.NOT_TODAY:
        # The practice person can't be put aside. Whom "not today" without a name is for, the screen
        # knows: it has the suggestion.
        if person and person.is_practice:
            return False
        return all(_is_not_today(text, person) for text in texts)
    if found.task is not Task.REMIND or not person or not draft or draft.repeat:
        return False
    row = _read(form)
    if not draft.on_date or not draft.at_time or not isinstance(row.get("date"), str):
        return False
    if not isinstance(row.get("time"), str) or min(draft.at_time.hour, now.hour) < FIRST_HOUR:
        return False
    at = datetime.combine(draft.on_date, time(draft.at_time.hour, draft.at_time.minute), now.tzinfo)
    if at <= now + timedelta(minutes=1):
        return False
    return all(_asks_for(text, person, at, draft.note or "", now) for text in texts)
