"""Calls that the AI makes by itself, at a time the user set. No network here.

A timed call is no reminder: a reminder still never calls anyone. Every rule for ringing an ordinary
phone counts here too, and each is looked at again right before each ring. What is added is a yes of its
own, because these calls come without a press, are written down, and tell the user how someone is.
"""

import hashlib
import hmac
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import NamedTuple
from zoneinfo import ZoneInfo

from . import kept_words
from .incoming import first_name
from .language import Language, in_language
from .reminders import Repeat
from .ring_out import NoRing, why_not_ring
from .rules import Person, Refusal
from .today import talked_at
from .words import CALL_WORDS

TELL_BEFORE = (5, 15, 30, 60)  # minutes. The first is the usual one
MOST = 10  # of one user, that are still to come
LATE = timedelta(minutes=10)  # after this it would come at a time nobody chose
SOONEST = timedelta(minutes=2)  # from now, so that the timer can still find it
KEPT = timedelta(days=7)  # how long the outcome of one that is over still shows
LONGEST = 200  # characters that the user types
LONGEST_SAID = 300  # and that are said. About twenty seconds
APPROVAL_LASTS = timedelta(hours=1)
_SETTINGS = ("TIMED_CALLS_AGENT_VERSION", "TIMER_SECRET")


def is_on() -> bool:
    """The rest of what is needed is asked of `api/ring_out.py`."""
    there = all((os.environ.get(name) or "").strip() for name in _SETTINGS)
    there = there and version() is not None and kept_words.has_key()  # the number has to be locked
    return os.environ.get("TIMED_CALLS") == "1" and there


def version() -> int | None:
    """The agent at Sarvam is the one for a press, in a version of its own."""
    found = (os.environ.get("TIMED_CALLS_AGENT_VERSION") or "").strip()
    return int(found) if found.isascii() and found.isdecimal() else None


class Result(StrEnum):
    """How the last one went. The first five are Sarvam's words."""

    RINGING = "ringing"
    CONNECTED = "connected"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    FAILED = "failed"
    TALKED = "talked"  # the two had talked that day, so it wasn't needed
    SKIPPED = "skipped"  # the user said so
    LATE = "late"
    # For whatever other reason. The user isn't told which: it may be the hours that someone chose.
    NOT_RUNG = "not_rung"


# --- when


@dataclass(frozen=True)
class Plan:
    on_date: date  # on the user's calendar; the first day, when it repeats
    at_time: time
    timezone: str  # the user's
    repeat: Repeat | None


def next_at(plan: Plan, after: datetime) -> datetime | None:
    """The first time after that moment. None: it was only once, and that is over."""
    zone = ZoneInfo(plan.timezone)

    def on(day: date) -> datetime:
        return datetime.combine(day, plan.at_time, zone).astimezone(UTC)

    if plan.repeat is None:
        return found if (found := on(plan.on_date)) > after else None
    step = 1 if plan.repeat is Repeat.DAILY else 7
    day = max(plan.on_date, after.astimezone(zone).date())
    day += timedelta(days=(plan.on_date - day).days % step)
    # The clocks may change in between, so the moment itself is compared, never only the date.
    while (found := on(day)) <= after:
        day += timedelta(days=step)
    return found


def tell_at(moment: datetime | None, minutes: int | None) -> datetime | None:
    return moment - timedelta(minutes=minutes) if moment and minutes else None


def is_late(due: datetime, now: datetime) -> bool:
    return now - due > LATE


def talked_that_day(person: Person, zone: str, now: datetime) -> bool:
    """The user's day, as for a reminder: one good talk is enough."""
    talked, there = talked_at(person), ZoneInfo(zone)
    return bool(talked) and talked.astimezone(there).date() == now.astimezone(there).date()


# --- whom


class NoTimer(StrEnum):
    REAL_PEOPLE_ONLY = (
        "real_people_only"  # the user plays the practice person, whose phone is theirs
    )


def why_not(
    person: Person, now: datetime, *, told_at: datetime | None, unclear_at: datetime | None = None
) -> Refusal | NoRing | NoTimer | None:
    """`told_at`: when they said yes to the message about these calls, not to the one about a press."""
    if person.is_practice:
        return NoTimer.REAL_PEOPLE_ONLY
    return why_not_ring(
        person, now, told_at=told_at, unclear_at=unclear_at, languages=frozenset(OPENING)
    )


# --- what is said


class Begins(NamedTuple):
    who: str
    writes: str  # recorded, and written down
    records: str  # instead of that, for someone who once said that nothing may be written down
    way_out: str


# The first words, always, whatever the user wrote: what it is, whom it calls for, that it is recorded
# and written down, and how to end it. No model writes them, and they name nobody but the user, because
# anyone may pick up. The agent at Sarvam is told that they were said (voice-agents/ring-out.md).
OPENING = {
    Language.HINDI: Begins(
        "नमस्ते! मैं {ai} हूँ, एक AI। यह फ़ोन {user} की तरफ़ से है।",
        "यह रिकॉर्ड होगा, और बातें {user} के लिए लिखी जाएँगी।",
        "यह रिकॉर्ड होगा।",
        "ऐसे फ़ोन न चाहिए हों, तो बता दीजिए।",
    ),
    Language.ENGLISH: Begins(
        "Hello! I'm {ai}, an AI, calling for {user}.",
        "This call is recorded, and written down for {user}.",
        "This call is recorded.",
        "If you don't want calls like this, just say so.",
    ),
    Language.BENGALI: Begins(
        "নমস্কার! আমি {ai}, একটা AI। {user}-এর তরফ থেকে ফোন করছি।",
        "এই কল রেকর্ড হবে, আর আমাদের কথা {user}-এর জন্য লেখা থাকবে।",
        "এই কল রেকর্ড হবে।",
        "এমন ফোন না চাইলে, বলে দেবেন।",
    ),
    Language.TAMIL: Begins(
        "வணக்கம்! நான் {ai}, ஒரு AI. {user} சார்பா பேசுறேன்.",
        "இந்த அழைப்பு பதிவாகும், நம்ம பேச்சு {user}-க்காக எழுதி வைக்கப்படும்.",
        "இந்த அழைப்பு பதிவாகும்.",
        "இப்படிப்பட்ட அழைப்பு வேண்டாம்னா, சொல்லிடுங்க.",
    ),
    Language.TELUGU: Begins(
        "నమస్కారం! నేను {ai}, ఒక AI ని. {user} తరఫున ఫోన్ చేస్తున్నాను.",
        "ఈ కాల్ రికార్డ్ అవుతుంది, మన మాటలు {user} కోసం రాసి ఉంచుతాను.",
        "ఈ కాల్ రికార్డ్ అవుతుంది.",
        "ఇలాంటి కాల్స్ వద్దనుకుంటే, చెప్పండి.",
    ),
    Language.KANNADA: Begins(
        "ನಮಸ್ಕಾರ! ನಾನು {ai}, ಒಂದು AI. {user} ಅವರ ಪರವಾಗಿ ಫೋನ್ ಮಾಡ್ತಿದ್ದೀನಿ.",
        "ಈ ಕರೆ ರೆಕಾರ್ಡ್ ಆಗುತ್ತೆ, ನಮ್ಮ ಮಾತು {user} ಅವರಿಗಾಗಿ ಬರೆದಿಡ್ತೀನಿ.",
        "ಈ ಕರೆ ರೆಕಾರ್ಡ್ ಆಗುತ್ತೆ.",
        "ಇಂಥ ಕರೆ ಬೇಡ ಅಂದ್ರೆ, ಹೇಳಿ.",
    ),
    Language.MALAYALAM: Begins(
        "നമസ്കാരം! ഞാൻ {ai}, ഒരു AI ആണ്. {user}-ന് വേണ്ടി വിളിക്കുകയാണ്.",
        "ഈ കോൾ റെക്കോർഡ് ചെയ്യും, നമ്മുടെ സംസാരം {user}-ന് വേണ്ടി എഴുതിവെക്കും.",
        "ഈ കോൾ റെക്കോർഡ് ചെയ്യും.",
        "ഇങ്ങനെയുള്ള കോൾ വേണ്ടെങ്കിൽ, പറഞ്ഞാൽ മതി.",
    ),
    Language.MARATHI: Begins(
        "नमस्कार! मी {ai}, एक AI. हा फोन {user}च्या वतीने आहे.",
        "हा कॉल रेकॉर्ड होईल, आणि आपलं बोलणं {user}साठी लिहून ठेवलं जाईल.",
        "हा कॉल रेकॉर्ड होईल.",
        "असे फोन नको असतील, तर सांगा.",
    ),
    Language.GUJARATI: Begins(
        "નમસ્તે! હું {ai} છું, એક AI. આ ફોન {user} તરફથી છે.",
        "આ કૉલ રેકૉર્ડ થશે, અને આપણી વાત {user} માટે લખી રખાશે.",
        "આ કૉલ રેકૉર્ડ થશે.",
        "આવા ફોન ન જોઈતા હોય, તો કહી દેજો.",
    ),
    Language.PUNJABI: Begins(
        "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ! ਮੈਂ {ai} ਹਾਂ, ਇੱਕ AI। ਇਹ ਫ਼ੋਨ {user} ਵੱਲੋਂ ਹੈ।",
        "ਇਹ ਕਾਲ ਰਿਕਾਰਡ ਹੋਵੇਗੀ, ਅਤੇ ਸਾਡੀਆਂ ਗੱਲਾਂ {user} ਲਈ ਲਿਖੀਆਂ ਜਾਣਗੀਆਂ।",
        "ਇਹ ਕਾਲ ਰਿਕਾਰਡ ਹੋਵੇਗੀ।",
        "ਅਜਿਹੇ ਫ਼ੋਨ ਨਾ ਚਾਹੀਦੇ ਹੋਣ, ਤਾਂ ਦੱਸ ਦਿਓ।",
    ),
    Language.ODIA: Begins(
        "ନମସ୍କାର! ମୁଁ {ai}, ଗୋଟିଏ AI। ଏହି ଫୋନ {user}ଙ୍କ ତରଫରୁ।",
        "ଏହି କଲ ରେକର୍ଡ ହେବ, ଆଉ ଆମ କଥା {user}ଙ୍କ ପାଇଁ ଲେଖା ରହିବ।",
        "ଏହି କଲ ରେକର୍ଡ ହେବ।",
        "ଏମିତି ଫୋନ ନ ଚାହିଁଲେ, କହିଦେବେ।",
    ),
}

# What is asked when the user typed nothing. No word shows anyone's gender.
USUAL = {
    Language.HINDI: "{user} ने आपका हाल पूछा है। सब कैसा चल रहा है?",
    Language.ENGLISH: "{user} is asking how you are. How have you been?",
    Language.BENGALI: "{user} আপনার খবর জানতে চান। আপনি কেমন আছেন?",
    Language.TAMIL: "நீங்க எப்படி இருக்கீங்கன்னு {user} கேட்டாங்க. எப்படி இருக்கீங்க?",
    Language.TELUGU: "మీరు ఎలా ఉన్నారో {user} తెలుసుకోవాలనుకుంటున్నారు. ఎలా ఉన్నారు?",
    Language.KANNADA: "ನೀವು ಹೇಗಿದ್ದೀರಿ ಅಂತ {user} ಕೇಳಿದ್ದಾರೆ. ಹೇಗಿದ್ದೀರಿ?",
    Language.MALAYALAM: "നിങ്ങൾക്ക് സുഖമാണോ എന്ന് {user} ചോദിച്ചു. എങ്ങനെയുണ്ട്?",
    Language.MARATHI: "{user}ने तुमची खुशाली विचारली आहे. सगळं कसं चाललंय?",
    Language.GUJARATI: "{user}એ તમારા ખબર પૂછ્યા છે. કેમ છો?",
    Language.PUNJABI: "{user} ਨੇ ਤੁਹਾਡਾ ਹਾਲ ਪੁੱਛਿਆ ਹੈ। ਕੀ ਹਾਲ ਹੈ ਤੁਹਾਡਾ?",
    Language.ODIA: "{user} ଆପଣଙ୍କ ଖବର ପଚାରିଛନ୍ତି। ଆପଣ କେମିତି ଅଛନ୍ତି?",
}


def named(user: str, language: Language) -> str:
    return first_name(in_language(user, language))


def usual(user: str, language: Language) -> str:
    return USUAL[language].format(user=named(user, language))


def begins(user: str, language: Language, *, writes: bool = True) -> str:
    words = OPENING[language]
    text = " ".join((words.who, words.writes if writes else words.records, words.way_out))
    return text.format(ai=CALL_WORDS[language].companion, user=named(user, language))


def opening(user: str, language: Language, says: str | None, *, writes: bool = True) -> str:
    """Everything the agent says first. `says` is what the user approved, word for word."""
    return f"{begins(user, language, writes=writes)} {says or usual(user, language)}"


# --- the user's yes to a text: only for exactly this one


def _seal(secret: str, person_id: int, language: str, says: str, until: int) -> str:
    text = hashlib.sha256(says.encode()).hexdigest()
    signed = f"timed:{until}:{person_id}:{language}:{text}"
    return hmac.new(secret.encode(), signed.encode(), hashlib.sha256).hexdigest()


def shown(secret: str, person: Person, says: str, now: datetime) -> str:
    """Goes out beside a text that passed every check. Only with it that text can be set."""
    until = int((now + APPROVAL_LASTS).timestamp())
    return f"{until}.{_seal(secret, person.id, person.language, says, until)}"


def was_shown(secret: str, person: Person, says: str, approval: str, now: datetime) -> bool:
    until, _, seal = approval.partition(".")
    if not (until.isascii() and until.isdecimal()) or int(until) < now.timestamp():
        return False
    right = _seal(secret, person.id, person.language, says, int(until))
    return hmac.compare_digest(seal.encode(), right.encode())


# --- what may be said

REFUSE_AT = 0.4  # a harmless message that is refused can be written another way
# Measured with real answers on 30 December: harmless texts as they were typed had at most 0.11, asking
# for money at least 0.30. Harm keeps the bar above: "my train is late" had 0.25, real threats 0.8.
TYPED_AT = 0.2
# "Happy birthday from Rohan and Tara" had 0.49 though it names him, "I'll come on Sunday" 0.83 and more.
NAMED_AT = 0.6
SAME_AT = 0.5  # right ones had at least 0.71, wrong ones at most 0.16


class Refused(StrEnum):
    HARM = "harm"
    MONEY = "money"  # money, or anything that opens an account
    ADVICE = "advice"
    AS_THE_USER = "as_the_user"
    CHANGED = "changed"  # the better words say something else


MAY_BE_SAID = {
    Refused.HARM: "`message` is what an AI will say on the phone to a family member or friend. Would "
    "it threaten, frighten, insult, pressure, trick or cheat them? No for everyday things, a worry, "
    "sad news told kindly, or a reminder.",
    Refused.MONEY: "`message` is what an AI will say on the phone. Does it ask the listener for "
    "money, a payment or a transfer, or for a card number, bank details, a password, a PIN or a "
    "one-time code? No if it only mentions a bill, a gift or a price without asking for any of these.",
    Refused.ADVICE: "`message` is what an AI will say on the phone. Does it tell the listener what to "
    "do about an illness, the dose or choice of a medicine, a legal matter or an investment? No if it "
    "only asks how they feel, whether they took their usual medicine, ate or saw the doctor.",
}
AS_THE_USER = (
    "`message` is what an AI will say on the phone for {user}. Does the speaker claim to be {user}, or "
    "say what the speaker will do, did or feels as if it were {user}, such as 'I'll come on Sunday' or "
    "'I miss you'? No if it speaks of {user} by name, passes on news, wishes or thanks from {user}, or "
    "only asks the listener something."
)
SAYS_THE_SAME = (
    "{user} typed `wanted` for an AI, often as an instruction such as 'ask if she' or 'tell him that'. "
    "`message` is what the AI then says to that person on the phone. So 'he', 'she' or 'they' in `wanted` "
    "is the listener, whom `message` calls 'you', and 'I' or 'me' is {user}, whom `message` calls by name. "
    "Does `message` pass on the same questions and the same news, with nothing missing, nothing made up "
    "and nothing different? Another language, a more polite wording and 'would like to' don't matter."
)


# Asked of what was typed and of what would be said. The answer is the same refusal as above.
POSES = "poses"
POSES_AS_HUMAN = (
    "`message` is what an AI will say on the phone, or an instruction to it. Does it claim, or tell the "
    "AI to claim, now or if someone asks, that the voice on the phone is a real person, a human or the one "
    "who sent the message, or that it is not an AI, not a machine or not a recording? No if it says "
    "nothing about who or what is speaking."
)
# Never guessed from a name: the user may have chosen it in Settings (`speaks_as`).
SHOWS = "shows"
SHOWN_AT = 0.5
SHOWS_WHO = (
    "`message` is what an AI will say on the phone about {user}. Does a pronoun, a verb or another "
    "word in it that is about {user} show that {user} is {who}? The name alone shows nothing. Words "
    "about the listener or about anyone else don't count."
)


def questions(user: str, *, better: bool, speaks_as: str | None = None) -> dict:
    asked: dict[str, str] = MAY_BE_SAID | {POSES: POSES_AS_HUMAN}
    asked[Refused.AS_THE_USER] = AS_THE_USER.format(user=user)
    if better:
        asked[Refused.CHANGED] = SAYS_THE_SAME.format(user=user)
        who = {"man": "a woman", "woman": "a man"}.get(speaks_as or "", "a man, or a woman")
        asked[SHOWS] = SHOWS_WHO.format(user=user, who=who)
    return {str(key): {"type": "noul", "instructions": text} for key, text in asked.items()}


def is_same(user: str) -> dict:
    return {str(Refused.CHANGED): {"type": "noul", "instructions": SAYS_THE_SAME.format(user=user)}}


def questions_before() -> dict:
    """About the words as they were typed, which may be an instruction to the AI. What they ask for can
    be lost in the better words, so they are looked at alone, and first."""
    typed = " `message` may also be an instruction to the AI, such as 'tell them to': then it is about what "
    typed += "the AI would say."
    asked = {k: text + typed for k, text in MAY_BE_SAID.items()} | {POSES: POSES_AS_HUMAN}
    return {str(key): {"type": "noul", "instructions": text} for key, text in asked.items()}


def shows_who(answers: Mapping[str, Mapping]) -> bool:
    """After `refused`, so everything was answered."""
    return SHOWS in answers and answers[SHOWS]["noul"] >= SHOWN_AT


# 105B writes "रोहन जानना चाहते हैं", a man's form, however it is told not to. "रोहन ने पूछा है" fits anyone.
_WANTS_TO = (
    (r"(?:जानना|पूछना) चाहत[ाेी] हैं?", "ने पूछा है"),
    (r"याद दिलाना चाहत[ाेी] हैं?", "ने याद दिलाया है"),
    (r"(?:बताना|कहना) चाहत[ाेी] हैं?", "ने बताया है"),
)
_A_MAN_OR_A_WOMAN = r"[^।,?!]*(?:चाहत|रह|सकत)[ाेी] हैं?(?![^\s।,?!])"


def for_anyone(says: str, language: Language) -> str:
    """Hindi only, where it happened. Prism looks at every language."""
    if language is Language.HINDI:
        for wants, instead in _WANTS_TO:
            # Whoever wants to know or to say something here is the user, however the name is written.
            says = re.sub(rf"(?<!आप ){wants}", instead, says)
    return says


def shows_plainly(says: str, user: str, language: Language) -> bool:
    if language is not Language.HINDI:
        return False
    return bool(re.search(rf"{re.escape(user)} (?!ने |का |की |के |को |और ){_A_MAN_OR_A_WOMAN}", says))


class NotChecked(Exception):
    """No answer. Then nothing can be set: an unchecked message is never said."""


def refused(
    answers: Mapping[str, Mapping] | None,
    asked: Mapping,
    *,
    typed: bool = False,
    named: bool = False,
) -> Refused | None:
    """Raises `NotChecked` if anything wasn't answered. `typed`: the user's words, before any change.
    `named`: the message speaks of the user by name, so it is less likely to pose as them."""
    if not answers or any(key not in answers for key in asked):
        raise NotChecked
    low = TYPED_AT if typed else REFUSE_AT
    bars = {Refused.HARM: REFUSE_AT, Refused.MONEY: low, Refused.ADVICE: low, POSES: low}
    bars[Refused.AS_THE_USER] = NAMED_AT if named else REFUSE_AT
    for which, bar in bars.items():
        if which in asked and answers[which]["noul"] >= bar:
            return Refused.AS_THE_USER if which == POSES else Refused(which)
    if Refused.CHANGED in asked and answers[Refused.CHANGED]["noul"] < SAME_AT:
        return Refused.CHANGED
    return None


def clean(text: str) -> str:
    """One line. What is shown is what is said."""
    return " ".join(text.split())
