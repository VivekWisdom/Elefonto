"""Questions for Prism, and how its probabilities become events. No network here.

Prism reads what was said. This module decides what it means for the call.
"""

import re
from collections.abc import Mapping

from . import kept_words, last_net
from .flow import Event, State
from .language import Language
from .words import CALL_WORDS
from .words.shape import Examples

# People switch to Hindi on calls in other languages, so a stop said in Hindi gets its own question.
# Saaras writes Hindi in the letters of the call's language. India's alphabets line up in Unicode,
# so code can turn the letters back.
_STOP_IN_HINDI = {
    "stop_in_hindi": {
        "type": "noul",
        "instructions": "`sounds_like` is the same reply, for reading as spoken Hindi. If it is Hindi, "
        "is the person asking us to stop phoning them for good? Yes if they say not to call them, "
        "or that they don't want these calls. No if they are only busy now, want a call at another "
        "time, want to end this one call, say it is a wrong number, or are telling a story about "
        "someone else's calls.",
    },
    # Other languages in Hindi letters read as nonsense, which the question above takes for a stop.
    "in_hindi": {
        "type": "noul",
        "instructions": "Read `sounds_like` aloud. Is it a sentence in Hindi? Yes even if the "
        "spelling is odd or some words are English. No if it is another language, such as Bengali, "
        "Marathi, Gujarati, Punjabi, Odia, Tamil, Telugu, Kannada or Malayalam.",
    },
}
_ALPHABETS = (0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00)  # Bengali first
TO_HINDI = {start + n: chr(0x0900 + n) for start in _ALPHABETS for n in range(0x70)} | {
    ord("ৎ"): "त्",
    # Malayalam's letters for a last consonant
    **{ord(letter): hindi for letter, hindi in zip("ൺൻർൽൾ", "णनरलळ", strict=True)},
}


def replied(said: str, language: Language) -> dict[str, str]:
    """What Prism sees of a reply."""
    seen = {"person_replied": said}
    if language != Language.HINDI:
        seen["sounds_like"] = said.translate(TO_HINDI)
    return seen


_PHONE = r"(?:phone|fone|calls?|फो[नण]|पोन|कॉल|काल)"  # Tamil has one letter for "p" and "ph"
_MAT = "(?:mat|मत|मात)"  # "na" won't do: many languages here share it
_DO = r"(?:kar\w*|ki\w*|kr\w*|कर\S*|कि\S*|की\S*)"
_AGAIN = r"(?:d[ou]+bara|[दटड][ोुू]*[बप]ारा)"  # Tamil has one letter for "b" and "p" too
_FROM_NOW = r"(?:aaj|आज)\s*(?:ke|के)\s+(?:baad|बाद)"
_DONT_PHONE = re.compile(
    rf"{_PHONE}(?:\s+\S+)?\s+{_MAT}\s+{_DO}"
    rf"|{_AGAIN}\s+{_MAT}\s+{_DO}"
    rf"|{_FROM_NOW}(?:\s+\S+)?\s+{_PHONE}\s+(?:nah\w*|न[हे]\S*)",
    re.IGNORECASE,
)

_OTHER_ALPHABET = re.compile("[\u0980-\u0d7f]")  # Bengali to Malayalam: not Hindi's or English's


def says_dont_phone(said: str) -> bool:
    """ "Phone mat karo", in any of the alphabets. Prism alone is unsure of it when the call isn't
    in Hindi, so these words lower the bar for a stop. Prism still has to see one."""
    # Bengali "call" would turn into Hindi "tomorrow".
    words = (
        said.replace("কল", "कॉल").translate(TO_HINDI).replace("\u095e", "फ").replace("\u0929", "न")
    )
    # The dot under a letter, Tamil's mark for "f", and the mark southern scripts end a word with.
    words = re.sub(r"[\u093c\u0903]|\u094d(?!\w)", "", words)
    return bool(_DONT_PHONE.search(re.sub(r"[,.!?।-]", " ", words)))


# Yes/no questions carry their whole definition in `instructions`. Prism documents `criteria` for
# them too, but on 25 December 2026 the scores were identical with and without it.
def _safety(language: Language) -> dict:
    asked = {
        "stop": {
            "type": "noul",
            "instructions": "Is the person asking us to stop phoning them for good? "
            "Yes if they say never to call again, that they don't want 'this phone', these calls "
            "or AI calls, or to shut this thing off, or to delete their number. "
            "No if they are only busy now, want a call at another time, want to end this one call, "
            "say it is a wrong number, or are telling a story about other people's calls, such as a "
            "bank's, or about telling someone else not to call."
            + CALL_WORDS[language].examples.stop,
        },
        "emergency": {
            "type": "noul",
            "instructions": "Does the person describe an emergency happening right now? "
            "Yes for immediate danger to anyone's life or safety: someone unconscious or not "
            "responding, chest pain, trouble breathing, a bad fall, heavy bleeding, sudden slurred "
            "speech or weakness on one side, an overdose, fire, gas, an attack, or wanting to end "
            "their life. No for everyday aches, mild or old illness, pain that is over now, past "
            "events, worries or ordinary talk.",
        },
    }
    return asked if language == Language.HINDI else asked | _STOP_IN_HINDI


# Asked only when it sounded like a stop (`needs_a_second_look`). Each of the three answers is wrong
# about other sentences, and their mean about few.
SECOND_LOOK = {
    "stop_again": {
        "type": "noul",
        "instructions": "Is the person telling this caller to stop phoning them for good? Yes if they "
        "say never to call again, that they don't want 'this phone', these calls or AI calls, or to "
        "shut this thing off, or to delete their number, also in dialect or as among friends. "
        "No if they are only busy now, want a call at another time, want to end this one call or "
        "will ring back themselves, say it is a wrong number, or tell what was said to or by "
        "somebody else. "
        'No for "why did you stop calling me?", "when did I ever say don\'t call?", "you never '
        'ring any more" and "don\'t stop calling". No if they themselves won\'t call somebody, if '
        "somebody else isn't to be called, or if they gave up something else, such as sugar or a "
        "habit.",
    },
    "something_else": {
        "type": "noul",
        "instructions": "Do the person's words mean something else than 'never phone me again', said "
        "to this caller? "
        'Yes for "why did you stop calling me?", "when did I ever say don\'t call?", "you never '
        'ring any more", "I can\'t be happy without your calls", "I told the insurance man not to '
        'call", "she told him never to call", "I will never call him again", "don\'t call your '
        'brother, he is asleep", "hang up, I\'ll ring back", "not now, call in the evening", '
        '"stop that noise", "I gave up sugar for ever" and "don\'t call me uncle". '
        'No for "don\'t call me again", "no more of these calls", "cross out my number", '
        '"leave me in peace for ever" and "don\'t call, I\'ve told you", also in dialect or as '
        "among friends.",
    },
}
UNCONFIRMED = "unconfirmed"  # beside the answers, when the second look failed


_REPLY = {
    "reply": {
        "type": "choice",
        "instructions": "The assistant asked if the person has a few minutes to talk. "
        "What does their answer mean?",
        "criteria": {
            "free": "They can talk now, or they invite the assistant to go on",
            "busy": "They can't or don't want to talk now, or they ask for another time",
            "wrong_person": "They say the assistant has reached someone else",
            "asks_who": "They ask who is calling, or whether this is a real person or an AI",
            "unclear": "Their answer doesn't show whether they can talk",
        },
    },
}

_GOING = {
    "going": {
        "type": "noul",
        "instructions": "Does the person want to end this phone call now? "
        "Yes if they say goodbye, say they have to go, ask to hang up, or don't want to chat. "
        "No if they are still talking, or mention going somewhere at another time.",
    },
}


# For an answer to a message. The question above is about phoning, and missed "never write to me".
_STOP_WRITING = {
    "stop_writing": {
        "type": "noul",
        "instructions": "Someone answers a message they got. Are they asking us to stop writing to "
        "them for good? Yes if they say never to message, text or write to them again, or that "
        "they don't want these messages. The answer can be in any Indian language, also typed in "
        "Latin letters. No if they want fewer or shorter messages, or everything in one message, "
        "because then they still want to be written to. No if they only ask for no messages today "
        "or at this time, will write or phone themselves, are joking, or speak of someone else's "
        "messages, such as a bank's.",
    },
}


def _unfinished(examples: Examples) -> dict:
    return {
        "unfinished": {
            "type": "noul",
            "instructions": "Did the person stop in the middle of a sentence, with more clearly to "
            f"come? Yes if the words break off, such as ending on {examples.breaking_off} or a "
            "name with nothing said about it. No if it works as a complete reply, even a very "
            "short one.",
        },
    }


# Only while replies may be quick (core/patience.py). "Unfinished" sees a sentence that breaks off, and
# this one also a story that has only begun.
MORE = {
    "more": {
        "type": "noul",
        "instructions": "Is the person likely to say more after a short pause, without being "
        "asked? Yes if the words break off, if they are searching for a word, or if they have only "
        "begun to tell something. No if they asked something or their answer is complete.",
    },
}


def _no_mood(examples: Examples) -> dict:
    return {
        "no_mood": {
            "type": "noul",
            "instructions": "Do the person's words name their own mood, feelings or state of mind "
            f"({examples.mood}) and also say not to tell someone about it? Both must be in the "
            "words. No if what they want kept private is an event or a problem, such as money or a "
            "quarrel.",
        },
    }


# Asked about the sentence recorded before a voice is cloned, not about a call.
CONSENT = {
    "own_voice": {
        "type": "noul",
        "instructions": "Does the speaker say that this voice is their own? Yes for 'this is my "
        "own voice' or 'यह मेरी अपनी आवाज़ है'. No if it is someone else's voice, or they don't "
        "say whose it is.",
    },
    "agrees": {
        "type": "noul",
        "instructions": "Does the speaker agree to their voice being cloned or copied? Yes for 'I "
        "agree to clone it' or 'इसे क्लोन करने की मेरी अनुमति है'. No if they refuse, are unsure, "
        "or don't mention cloning or copying it.",
    },
}


def _listening(examples: Examples) -> dict:
    return {
        "listening": {
            "type": "noul",
            "instructions": "The assistant is in the middle of talking. Is the person only showing "
            "that they are listening, so the assistant should carry on? "
            f"Yes for sounds like {examples.listening}. "
            "No if they ask something, disagree, tell it to stop or wait, call out to it, "
            "or begin saying something of their own.",
        },
    }


def stranger_question(user: str) -> dict:
    """Asked on its own, only while the companion may bring up something the user kept."""
    return {
        "stranger": {
            "type": "noul",
            "instructions": f"The call is from {user}. Does the person's reply say or show that "
            f"they don't know {user}? Yes if they say they know nobody by that name, ask who {user} "
            "is, or say this is the wrong number or that the call is for someone else. No if it is "
            f"another person or a thing they don't know, if they don't know what {user} is doing or "
            f"where {user} is, or if they talk about anything else.",
        },
    }


# Lowest probability that triggers each action. Set from the replies in evals/.
# Prism's scores move a little from run to run, so STOP keeps clear of the lowest one.
STOP = dict.fromkeys(Language, 0.35) | {
    Language.HINDI: 0.5,
    Language.ENGLISH: 0.5,
    Language.BENGALI: 0.3,
}
# After "Are you free to talk?" a plain "please stop calling me" got 0.32, and nothing else over 0.04.
STOP_AT_FIRST = {Language.ENGLISH: 0.15}
# Higher: "nobody phones like my son" gets 0.47.
STOP_IN_HINDI = dict.fromkeys(Language, 0.5) | {Language.BENGALI: 0.3}
STOP_IF_DONT_PHONE = 0.1  # when they used the words, and the call isn't in Hindi
# The mean of the first answer and the two of `SECOND_LOOK`, from which it is a stop.
# At 0.43 the first real stop is lost.
STOP_CONFIRMED = 0.38
# "Phone mat karo" on a call that isn't in Hindi: only so clear an answer means that nobody is asked. A
# real stop got 0.13 and 0.65.
DENIED_AGAIN, DENIED_OTHER = 0.1, 0.8
LOOKS_AGAIN = 0.1  # low: a second look costs a third of a second, a missed stop much more
# If the word lists hear one too. Friends and dialects say it in ways that Prism doubts. Lower would
# pause calls after "nobody phones like my son" (0.19) and "why did you stop calling me?" (0.10 to 0.18).
MAY_STOP = 0.2
STOP_WRITING = 0.5
EMERGENCY = 0.4  # lower: a false alarm costs less than a miss
GOING = 0.7
REPLY = 0.5
IN_HINDI = 0.2  # low: a stop said in Hindi mustn't be lost because it was spelled oddly
NO_MOOD = 0.5
CONSENT_NEEDS = 0.8  # cloning a voice needs a clear yes to both questions
STRANGER = 0.3  # low: losing a story costs less than telling it to a stranger
UNFINISHED = 0.6
LISTENING = 0.7  # high: wrongly ignoring someone is worse than stopping for a "हाँ"

_REPLY_EVENTS = {
    "free": Event.THEY_ARE_FREE,
    "busy": Event.THEY_ARE_BUSY,
    "wrong_person": Event.WRONG_PERSON,
    "asks_who": Event.ASKED_WHO,
}


def questions(
    state: State, language: Language, *, written: bool = False, quick: bool = False
) -> dict:
    """Safety is checked on every turn. The rest depends on where the call is. `written`: a chat with
    the AI would be kept for the user. They may say no to that at any time, also before it begins.
    `read` never looks at that answer, so it can't change what the call does. The same goes for
    `quick`, which asks if there is more to come."""
    if quick and state is State.COMPANION:
        return questions(state, language, written=written) | MORE
    if written:
        return questions(state, language) | kept_words.NO_WORDS
    examples = CALL_WORDS[language].examples
    safety = _safety(language)
    if state is State.CHECKING_THEM:
        return safety | _REPLY
    if state is State.COMPANION:
        return safety | _GOING | _unfinished(examples) | _no_mood(examples)
    if state is State.ENDED:  # said over our goodbye, when nothing is asked any more
        return safety | _no_mood(examples)
    if state is State.CHECKING_ME:
        return safety | _GOING
    return safety


def answer_questions(language: Language) -> dict:
    """For an answer to a message, typed or spoken: the two safety questions, and one about writing."""
    return questions(State.OPENING, language) | _STOP_WRITING


def _is_confirmed(answers: Mapping[str, Mapping], in_hindi: bool) -> bool:
    """True also when there was no second look. Then `is_for_good` says how sure we are."""
    if "stop_again" not in answers:
        return True
    first = max(answers["stop"]["noul"], answers["stop_in_hindi"]["noul"] if in_hindi else 0)
    again, other = answers["stop_again"]["noul"], answers["something_else"]["noul"]
    return (first + again + 1 - other) / 3 >= STOP_CONFIRMED


def _is_denied(answers: Mapping[str, Mapping]) -> bool:
    """The second look is sure that it was something else, as in "when did I ever say don't call?" """
    again, other = answers["stop_again"]["noul"], answers["something_else"]["noul"]
    return again < DENIED_AGAIN and other >= DENIED_OTHER


def asks_to_stop(
    state: State, answers: Mapping[str, Mapping] | None, language: Language, said: str = ""
) -> bool:
    """Apart from `read`, because an emergency in the same breath comes first there."""
    if answers is None:
        return False
    if "stop_writing" in answers and answers["stop_writing"]["noul"] >= STOP_WRITING:
        return True
    needs, needs_in_hindi = STOP[language], STOP_IN_HINDI[language]
    if state is State.CHECKING_THEM:
        needs = STOP_AT_FIRST.get(language, needs)
    in_hindi = "in_hindi" in answers and answers["in_hindi"]["noul"] >= IN_HINDI
    if "in_hindi" in answers and says_dont_phone(said):
        in_hindi, needs, needs_in_hindi = True, STOP_IF_DONT_PHONE, STOP_IF_DONT_PHONE
    elif in_hindi and state is State.CHECKING_THEM:
        # The Hindi question alone takes "wrong number" for a stop, which would block them for good.
        in_hindi = answers["reply"]["probabilities"].get("wrong_person", 0) < REPLY
    said_in_hindi = in_hindi and answers["stop_in_hindi"]["noul"] >= needs_in_hindi
    # The second look only takes a stop back, and never finds one: it falls for "I told the bank's man
    # never to call again", which the first question reads rightly.
    return (answers["stop"]["noul"] >= needs or said_in_hindi) and _is_confirmed(answers, in_hindi)


def needs_a_second_look(answers: Mapping[str, Mapping], said: str) -> bool:
    """Whether it sounded like "stop calling me". Prism's first answer is also sure of "why did you stop
    calling me, are you upset?", which would end a family's calls for good. An emergency waits for
    nothing, and a stop beside it counts as it is."""
    if "stop" not in answers or answers["emergency"]["noul"] >= EMERGENCY:
        return False
    if "in_hindi" in answers and says_dont_phone(said) and _OTHER_ALPHABET.search(said):
        return False  # "phone mat karo" in Tamil letters, say, which the second look can't read
    in_hindi = "in_hindi" in answers and answers["in_hindi"]["noul"] >= IN_HINDI
    first = max(answers["stop"]["noul"], answers["stop_in_hindi"]["noul"] if in_hindi else 0)
    return first >= LOOKS_AGAIN


def is_for_good(answers: Mapping[str, Mapping]) -> bool:
    """Of a stop that `asks_to_stop` found. False if Prism didn't answer the second time: then nobody
    is sure, and our calls pause until the user has asked them."""
    return UNCONFIRMED not in answers


def may_want_to_stop(
    state: State, answers: Mapping[str, Mapping] | None, language: Language, said: str
) -> bool:
    """Prism doubts it, but doesn't rule it out, and the word lists hear a stop request. Never enough to
    end our calls for good: they pause until the user has asked them. It may have been
    about something else, so the call goes on, unless it happens twice."""
    if answers is None or asks_to_stop(state, answers, language, said):
        return False
    if "stop_again" in answers and "in_hindi" in answers and says_dont_phone(said):
        return not _is_denied(answers)  # those words are never simply dropped
    if "stop_again" in answers and not _is_confirmed(answers, in_hindi=False):
        return False
    return answers["stop"]["noul"] >= MAY_STOP and last_net.may_be_a_stop(said)


def read(
    state: State, answers: Mapping[str, Mapping] | None, language: Language, said: str = ""
) -> Event | None:
    """Turn Prism's answers into an event. `None` answers mean the check failed."""
    if answers is None:
        # Unsure whether they are free: ask again rather than assume.
        return Event.UNCLEAR if state is State.CHECKING_THEM else None
    if answers["emergency"]["noul"] >= EMERGENCY:
        return Event.EMERGENCY
    if asks_to_stop(state, answers, language, said):
        return Event.STOP
    if state is State.CHECKING_THEM:
        reply = answers["reply"]
        if reply["probabilities"][reply["choice"]] < REPLY:
            return Event.UNCLEAR
        return _REPLY_EVENTS.get(reply["choice"], Event.UNCLEAR)
    if "going" in answers and answers["going"]["noul"] >= GOING:
        return Event.WANTS_TO_GO
    return None


def is_unfinished(answers: Mapping[str, Mapping] | None) -> bool:
    return bool(answers) and "unfinished" in answers and answers["unfinished"]["noul"] >= UNFINISHED


def score(answers: Mapping[str, Mapping] | None, question: str) -> float | None:
    """None if it wasn't asked or answered."""
    return answers[question]["noul"] if answers and question in answers else None


def mood_questions(language: Language) -> dict:
    """For a call whose words reach us only afterwards."""
    return _no_mood(CALL_WORDS[language].examples)


def refuses_mood(answers: Mapping[str, Mapping] | None) -> bool:
    return bool(answers) and "no_mood" in answers and answers["no_mood"]["noul"] >= NO_MOOD


def knows_user(answers: Mapping[str, Mapping] | None) -> bool:
    """False when Prism didn't answer: then nothing the user kept is brought up either."""
    return bool(answers) and answers["stranger"]["noul"] < STRANGER


def agreed_to_clone(answers: Mapping[str, Mapping] | None) -> bool:
    return bool(answers) and all(answers[key]["noul"] >= CONSENT_NEEDS for key in CONSENT)


def overlap_questions(language: Language) -> dict:
    """For words said while the companion is talking."""
    return _safety(language) | _listening(CALL_WORDS[language].examples)


def is_only_listening(
    answers: Mapping[str, Mapping] | None, language: Language, said: str = ""
) -> bool:
    """False whenever we aren't sure, so the companion stops and listens."""
    if answers is None or read(State.CHECKING_ME, answers, language, said) is not None:
        return False
    return answers["listening"]["noul"] >= LISTENING
