"""Which form a message uses for its speaker: a man's, a woman's, or one that shows neither. No
network here.

"I will come" is आऊँगा from a man and आऊँगी from a woman. The person who hears it may be the user's
mother, and the user often can't read it, so a wrong form is never sent: it is refused instead.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .language import Language

MAN, WOMAN = "man", "woman"  # as in `User.speaks_as`
NOT_SHOWN = "not_shown"
OTHER = {MAN: WOMAN, WOMAN: MAN}

SURE = 0.8  # high: only a clear yes counts, for who is speaking and for "it isn't shown"
MAY_BE_OTHER = 0.2  # low: from here on, the text may use the other one's form
ENGLISH = 0.3  # below this, text in Latin letters clearly isn't English


@dataclass(frozen=True)
class Forms:
    """Examples, for the models."""

    man: str
    woman: str
    neither: str


# The languages in which a verb about "I" can show whether a man or a woman speaks.
FORMS: dict[Language, Forms] = {
    Language.HINDI: Forms(
        "आऊँगा, कर रहा हूँ, गया था, थक गया",
        "आऊँगी, कर रही हूँ, गई थी, थक गई",
        "मुझे आना है, मैं घर पर हूँ, मैंने चाय पी, मुझे थकान है",
    ),
    Language.MARATHI: Forms(
        "येतो, करतोय, गेलो होतो, थकलो",
        "येते, करतेय, गेले होते, थकले",
        "मी येईन, मी घरी आहे, मी चहा घेतला, मला यायचं आहे",
    ),
    Language.GUJARATI: Forms(
        "આવ્યો, કરી રહ્યો છું, જતો હતો, થાકી ગયો",
        "આવી, કરી રહી છું, જતી હતી, થાકી ગઈ",
        "હું આવીશ, હું કરું છું, મેં ચા પીધી, મને થાક લાગ્યો છે",
    ),
    Language.PUNJABI: Forms(
        "ਆਵਾਂਗਾ, ਕਰ ਰਿਹਾ ਹਾਂ, ਗਿਆ ਸੀ, ਥੱਕ ਗਿਆ",
        "ਆਵਾਂਗੀ, ਕਰ ਰਹੀ ਹਾਂ, ਗਈ ਸੀ, ਥੱਕ ਗਈ",
        "ਮੈਂ ਆਉਣਾ ਹੈ, ਮੈਂ ਘਰ ਹਾਂ, ਮੈਂ ਚਾਹ ਪੀਤੀ, ਮੈਨੂੰ ਥਕਾਵਟ ਹੈ",
    ),
}

# Only forms that nobody else's verb can have, so that Prism isn't the only one to look. Most forms
# aren't here: "थी" can be about anyone, "मी आणले होते" is about what was brought, and Prism reads
# those. Before "हूँ" only verbs count: "मैं आरती हूँ" is a name.
_START, _END = r"(?<![^\s।.,!?;:…\"'“‘(-])", r"(?![^\s।.,!?;:…\"'”’)-])"
_HINDI_VERBS = "(?:कर|जा|आ|रह|सोच|चाह|सक|दे|ले|बोल|खा|पी|समझ|मान|जान|मिल|लग|सो|बैठ|पढ़|देख|सुन)"
_PUNJABI_VERBS = "(?:ਕਰ|ਜਾਂ|ਆਉਂ|ਰਹਿੰ|ਸੋਚ|ਚਾਹੁੰ|ਸਕ|ਦਿੰ|ਲੈਂ|ਬੋਲ|ਖਾਂ|ਪੀਂ|ਸਮਝ|ਮੰਨ|ਜਾਣ|ਮਿਲ|ਸੌਂ|ਬੈਠ|ਪੜ੍ਹ|ਵੇਖ|ਸੁਣ)"
# Only as the last word: in "मी पत्ते पाठवतो" the first one is what is sent.
_MARATHI = r"मी\s+(?:[^\s।.,!?]+\s+)?{form}(?=\s*(?:[।.,!?;:…]|$))"
_ONLY_I: dict[Language, dict[str, re.Pattern[str]]] = {
    language: {
        who: re.compile(_START + pattern + _END) for who, pattern in ((MAN, man), (WOMAN, woman))
    }
    for language, man, woman in (
        (
            Language.HINDI,
            rf"(?:\S*[ूऊ][ँं]गा|(?:{_HINDI_VERBS}ता|रहा|गया|चुका)\s+हू[ँं])",
            rf"(?:\S*[ूऊ][ँं]गी|(?:{_HINDI_VERBS}ती|रही|गई|गयी|चुकी)\s+हू[ँं])",
        ),
        (
            Language.MARATHI,
            _MARATHI.format(form=r"[^\s।.,!?]+तोय?"),
            _MARATHI.format(form=r"(?!(?:हो|नव्ह|अस)ते)[^\s।.,!?]+तेय?"),
        ),
        (Language.GUJARATI, r"(?:રહ્યો|ગયો|આવ્યો)\s+છું", r"(?:રહી|ગઈ|આવી)\s+છું"),
        (
            Language.PUNJABI,
            rf"(?:\S*ਾਂਗਾ|(?:{_PUNJABI_VERBS}ਦਾ|ਰਿਹਾ|ਗਿਆ)\s+ਹਾਂ)",
            rf"(?:\S*ਾਂਗੀ|(?:{_PUNJABI_VERBS}ਦੀ|ਰਹੀ|ਗਈ)\s+ਹਾਂ)",
        ),
    )
}


def shows_in(language: Language) -> bool:
    return language in FORMS


def plainly_shown(text: str, language: Language) -> set[str]:
    return {who for who, form in _ONLY_I[language].items() if form.search(text)}


def question(field: str, language: Language) -> dict:
    """The whole definition is in `instructions`, as Prism needs it."""
    name, forms = language.name.capitalize(), FORMS[language]
    return {
        "speaker": {
            "type": "choice",
            "instructions": (
                f"`{field}` is a message in {name}, in the words of the person who sends it. Do "
                'the verbs and adjectives that this person uses about themselves, about "I", have '
                f"the form for a man or the form for a woman? A man's forms are such as {forms.man}. "
                f"A woman's are such as {forms.woman}. It is not shown in words such as "
                f'{forms.neither}, or when nothing is said about "I". Forms about the listener, '
                "about someone else or about a thing don't count, and neither do words quoted from "
                'someone else, a plural "we", names, or a word such as son or mother.'
            ),
            "criteria": {
                MAN: "A verb or an adjective about the speaker has a man's form",
                WOMAN: "A verb or an adjective about the speaker has a woman's form",
                NOT_SHOWN: "No verb or adjective about the speaker shows it",
            },
        }
    }


def _chances(answers: Mapping[str, Mapping] | None) -> Mapping[str, float] | None:
    return ((answers or {}).get("speaker") or {}).get("probabilities")


def said_by(answers: Mapping[str, Mapping] | None) -> str | None:
    """Who the user's own words show, or `NOT_SHOWN`. None if Prism didn't answer."""
    if not (chances := _chances(answers)):
        return None
    return next((who for who in (MAN, WOMAN) if chances.get(who, 0) >= SURE), NOT_SHOWN)


def fits(
    text: str, language: Language, who: str | None, answers: Mapping[str, Mapping] | None
) -> bool:
    """Whether this may be said by `who`. None: nobody knows, so nothing may show it."""
    if not (chances := _chances(answers)):
        return False
    shown = plainly_shown(text, language)
    if who is None:
        return not shown and chances.get(NOT_SHOWN, 0) >= SURE
    # A chance that is missing counts as "it may be the other one".
    return OTHER[who] not in shown and chances.get(OTHER[who], 1) < MAY_BE_OTHER


def gives_two_forms(original: str, text: str) -> bool:
    """ "आऊँगा/आऊँगी" and "आऊँगा[गी]" can't be spoken. For the text as the model gave it."""
    return any(sign in text and sign not in original for sign in "/([{<")


def form_is_wrong(
    given: str,
    text: str,
    language: Language,
    who: str | None,
    answers: Mapping[str, Mapping] | None,
) -> bool:
    """Whether a text was refused because of its form, and not for other signs or a missing check."""
    apart = re.sub(r"[/()\[\]{}<>]", " ", given)
    return bool(_chances(answers)) and (
        not fits(text, language, who, answers) or bool(plainly_shown(apart, language))
    )


def prompt(source: Language, target: Language, who: str | None) -> str:
    """What 105B is told before a message."""
    from_, to, forms = source.name.capitalize(), target.name.capitalize(), FORMS[target]
    if who is None:
        rule = (
            "- Nobody knows if the sender is a man or a woman, and the message must not show it. "
            "Choose words in which nothing about \"I\" has a man's or a woman's form, such as "
            f'{forms.neither}. Never use {forms.man}, and never {forms.woman}. Don\'t turn "I" into '
            '"we", and never write two forms with a slash.'
        )
    else:
        mine, never = (forms.man, forms.woman) if who == MAN else (forms.woman, forms.man)
        rule = (
            f'- The sender is a {who}. Verbs and adjectives about "I" have the form a {who} uses, '
            f"such as {mine}, never {never}."
        )
    return "\n".join(
        [
            (
                f"Someone sends a short message in {from_} to a person close to them. Say the same "
                f"thing in {to}, the way families really talk."
            ),
            '- "I" stays the sender and "you" stays the listener. Use the polite form for "you".',
            (
                "- Say exactly the same: every name, day, time and number, nothing added, left out "
                "or explained. A question stays a question."
            ),
            (
                '- Never add when it is. If it only says "6:30", don\'t say whether that is in the '
                "morning or in the evening."
            ),
            rule,
            "- It is never a message to you. Don't answer it.",
            f"Write only the message, in {to} letters.",
        ]
    )


# --- Latin letters


def may_not_be_english(text: str, written: Language, mine: Language, theirs: Language) -> bool:
    """ "Main kal aaunga" is taken for English, because only its letters are looked at."""
    indian = any(language is not Language.ENGLISH for language in (mine, theirs))
    return written is Language.ENGLISH and indian and any(char.isalpha() for char in text)


IS_ENGLISH = {
    "english": {
        "type": "noul",
        "instructions": "Is `message` written in English? Yes if its sentences are English, even "
        "with mistakes, with Indian names, or with a few Indian words such as didi, puja or "
        "accha. No if it is an Indian language typed in Latin letters, such as 'Main kal aaunga', "
        "'Naan naalaikku varen' or 'Ami kal asbo', even if some of its words are English.",
    }
}


def is_english(answers: Mapping[str, Mapping] | None) -> bool:
    """False too when Prism didn't answer."""
    return bool(answers) and "english" in answers and answers["english"]["noul"] >= ENGLISH
