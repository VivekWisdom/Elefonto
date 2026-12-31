"""The spoken AI disclosure is fixed and can't be altered by a name."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from elefonto.core import companion, lines
from elefonto.core.companion import Memory
from elefonto.core.flow import Line
from elefonto.core.language import MADE_UP_NAMES, Language
from elefonto.core.openings import Style, Voice, pick_voice
from elefonto.core.recap import Kind
from elefonto.core.words import CALL_WORDS
from elefonto.sarvam import voice

HINDI = Language.HINDI
every_language = pytest.mark.parametrize("language", list(Language))


@every_language
@pytest.mark.parametrize("style", list(Style))
def test_every_opening_says_ai_right_after_the_greeting(language, style):
    user, person = MADE_UP_NAMES[language]
    greeting_word, disclosed, question = {
        Language.HINDI: (
            "नमस्ते",
            "यह रोहन का AI असिस्टेंट है",
            "क्या अभी बात हो सकती है?",
        ),
        Language.ENGLISH: (
            "ello",
            "This is Rohan's AI assistant",
            "Are you free to talk?",
        ),
        Language.BENGALI: (
            "নমস্কার",
            "এটা রোহন-এর AI অ্যাসিস্ট্যান্ট",
            "এখন কি কথা বলা যাবে?",
        ),
        Language.TAMIL: (
            "வணக்கம்",
            "இது ரோஹன் சார்பா பேசுற AI அசிஸ்டன்ட்",
            "இப்போ பேச முடியுமா?",
        ),
        Language.TELUGU: (
            "నమస్కారం",
            "ఇది రోహన్ తరఫున మాట్లాడే AI అసిస్టెంట్",
            "ఇప్పుడు మాట్లాడొచ్చా?",
        ),
        Language.KANNADA: (
            "ನಮಸ್ಕಾರ",
            "ಇದು ರೋಹನ್ ಅವರ AI ಅಸಿಸ್ಟೆಂಟ್",
            "ಈಗ ಮಾತಾಡಬಹುದಾ?",
        ),
        Language.MALAYALAM: (
            "നമസ്കാരം",
            "ഇത് രോഹൻ-ന്റെ AI അസിസ്റ്റന്റ് ആണ്",
            "ഇപ്പോൾ സംസാരിക്കാമോ?",
        ),
        Language.MARATHI: (
            "नमस्कार",
            "हा रोहनचा AI असिस्टंट आहे",
            "आत्ता बोलता येईल का?",
        ),
        Language.GUJARATI: (
            "નમસ્તે",
            "આ રોહનનો AI આસિસ્ટન્ટ છે",
            "શું હમણાં વાત થઈ શકે?",
        ),
        Language.PUNJABI: (
            "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ",
            "ਇਹ ਰੋਹਨ ਦਾ AI ਅਸਿਸਟੈਂਟ ਹੈ",
            "ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
        ),
        Language.ODIA: (
            "ନମସ୍କାର",
            "ଏହା ରୋହନଙ୍କ AI ଆସିଷ୍ଟାଣ୍ଟ",
            "ଏବେ କଥା ହୋଇପାରିବ କି?",
        ),
    }[language]
    text = lines.opening(user, person, language, style)
    greeting, disclosure = re.split(r"(?<=[।!.])\s", text)[:2]
    assert person in greeting and greeting_word in greeting
    assert disclosure.startswith(disclosed)
    assert text == f"{greeting} {disclosure} {question}"  # Prism reads their answer to it


@pytest.mark.parametrize("texts", [CALL_WORDS, voice.COMPANION_VOICE, MADE_UP_NAMES])
def test_nothing_is_missing_in_any_language(texts):
    assert set(texts) == set(Language)


@every_language
def test_every_style_is_worded_in_every_language(language):
    hindi, words = CALL_WORDS[HINDI].opening, CALL_WORDS[language].opening
    assert set(words.greetings) == set(hindi.greetings)


@every_language
def test_a_line_uses_the_same_names_in_every_language(language):
    def names(text):
        return set(re.findall(r"{(\w+)}", text))

    hindi, words = CALL_WORDS[HINDI], CALL_WORDS[language]
    assert set(words.lines) == set(hindi.lines)
    for line, text in hindi.lines.items():
        assert names(words.lines[line]) == names(text), line
    for part in ("start", "tells", "writes", "question"):
        assert names(getattr(words.intro, part)) <= {"user", "name"}, part


SCRIPTS = {
    (Language.HINDI, Language.MARATHI): r"[\u0900-\u0963]",
    (Language.BENGALI,): r"[\u0980-\u09ff]",
    (Language.PUNJABI,): r"[\u0a00-\u0a7f]",
    (Language.GUJARATI,): r"[\u0a80-\u0aff]",
    (Language.ODIA,): r"[\u0b00-\u0b7f]",
    (Language.TAMIL,): r"[\u0b80-\u0bff]",
    (Language.TELUGU,): r"[\u0c00-\u0c7f]",
    (Language.KANNADA,): r"[\u0c80-\u0cff]",
    (Language.MALAYALAM,): r"[\u0d00-\u0d7f]",
}


@every_language
def test_each_language_keeps_to_its_own_script(language):
    """A line copied over and never translated would show here."""
    user, person = MADE_UP_NAMES[language]
    said = [lines.opening(user, person, language, style) for style in Style]
    said += lines.companion_lines(user, language).values()
    words = CALL_WORDS[language]
    said += [words.companion, words.chat.thinks_back]
    said += [words.chat.not_an_assistant, words.chat.keeps_a_secret]
    for text in said:
        for languages, letters in SCRIPTS.items():
            assert bool(re.search(letters, text)) is (language in languages), text


def test_marathi_is_not_hindi():
    """They share a script, so the test above can't tell them apart."""
    hindi, marathi = CALL_WORDS[HINDI], CALL_WORDS[Language.MARATHI]
    assert not set(marathi.lines.values()) & set(hindi.lines.values())
    said = " ".join(marathi.lines.values())
    assert not re.search(r"(?<!\w)(है|हैं|हूँ|नहीं|आप|मैं|क्या)(?!\w)", said)


def test_the_english_wording_gives_away_nobodys_gender():
    said = [lines.opening("Rohan", "Mammi", Language.ENGLISH, style) for style in Style]
    said += lines.companion_lines("Rohan", Language.ENGLISH).values()
    assert not re.search(
        r"\b(he|she|him|his|hers?|himself|herself)\b", " ".join(said), re.IGNORECASE
    )


def test_a_style_without_a_voice_uses_the_nearest_one():
    sad, neutral = Voice(Style.SAD, "s"), Voice(Style.NEUTRAL, "n")
    assert pick_voice([sad, neutral], Style.SAD) is sad
    assert pick_voice([sad, neutral], Style.HAPPY) is neutral
    assert pick_voice([], Style.WARM) is None


@every_language
def test_every_line_the_flow_can_ask_for_exists(language):
    assert set(lines.companion_lines("रोहन", language)) == set(Line) - {
        Line.OPENING,
        *lines.WHILE_TRANSLATING,
        *lines.FOR_MESSAGES,
    }


@every_language
def test_someone_who_got_no_answer_first_hears_that_it_is_an_ai(language):
    words = CALL_WORDS[language]
    texts = lines.message_lines("रोहन", language)
    opening = texts[Line.OPENING]
    first = opening.split("।" if "।" in opening else ".")[0]
    assert words.companion in first
    assert "AI" in first
    assert "रोहन" in opening
    assert not any("{" in text for text in texts.values())
    assert words.intro.tells.format(user="रोहन") in opening
    # Nothing of the cloned voice's wording.
    assert words.opening.disclosure.format(user="रोहन") not in opening


def test_who_cant_answer_and_who_gets_the_message_are_clear_in_tamil_and_telugu():
    # In Tamil the one who can't takes an ending. In Telugu "I'll say your message" needs a whom.
    assert "ரோஹன்-ஆல" in lines.message_lines("ரோஹன்", Language.TAMIL)[Line.OPENING]
    assert "రోహన్ కి చెప్తాను" in lines.message_lines("రోహన్", Language.TELUGU)[Line.OPENING]


@every_language
@pytest.mark.parametrize("line", [Line.COMPANION_INTRO, Line.WHO_I_AM])
def test_companion_introduces_itself_as_an_ai(language, line):
    text = lines.companion_lines("रोहन", language)[line]
    assert CALL_WORDS[language].companion in text
    assert "AI" in text


@pytest.mark.parametrize(
    ("language", "not_the_user"),
    [
        (Language.HINDI, "रोहन नहीं।"),
        (Language.ENGLISH, "Not Rohan."),
        (Language.BENGALI, "রোহন নই।"),
        (Language.TAMIL, "ரோஹன் இல்லை."),
        (Language.TELUGU, "రోహన్ కాదు."),
        (Language.KANNADA, "ರೋಹನ್ ಅಲ್ಲ."),
        (Language.MALAYALAM, "രോഹൻ അല്ല."),
        (Language.MARATHI, "रोहन नाही."),
        (Language.GUJARATI, "રોહન નહીં."),
        (Language.PUNJABI, "ਰੋਹਨ ਨਹੀਂ।"),
        (Language.ODIA, "ରୋହନ ନୁହେଁ।"),
    ],
)
def test_asked_who_it_is_the_ai_says_so_and_denies_being_the_user(language, not_the_user):
    text = lines.companion_lines(MADE_UP_NAMES[language][0], language)[Line.WHO_I_AM]
    assert "AI" in re.split(r"[।.]", text)[0]
    assert not_the_user in text


@pytest.mark.parametrize(
    ("language", "number", "digits"),
    [
        (Language.HINDI, "एक एक दो", "एक, एक, दो"),
        (Language.ENGLISH, "one one two", "One, one, two"),
        (Language.BENGALI, "এক এক দুই", "এক, এক, দুই"),
        (Language.TAMIL, "ஒன்று ஒன்று இரண்டு", "ஒன்று, ஒன்று, இரண்டு"),
        (Language.TELUGU, "ఒకటి ఒకటి రెండు", "ఒకటి, ఒకటి, రెండు"),
        (Language.KANNADA, "ಒಂದು ಒಂದು ಎರಡ", "ಒಂದು, ಒಂದು, ಎರಡು"),
        (Language.MALAYALAM, "ഒന്ന് ഒന്ന് രണ്ട", "ഒന്ന്, ഒന്ന്, രണ്ട്"),
        (Language.MARATHI, "एक एक दोन", "एक, एक, दोन"),
        (Language.GUJARATI, "એક એક બે", "એક, એક, બે"),
        (Language.PUNJABI, "ਇੱਕ ਇੱਕ ਦੋ", "ਇੱਕ, ਇੱਕ, ਦੋ"),
        (Language.ODIA, "ଏକ ଏକ ଦୁଇ", "ଏକ, ଏକ, ଦୁଇ"),
    ],
)
def test_emergency_line_gives_the_number(language, number, digits):
    text = lines.companion_lines("रोहन", language)[Line.EMERGENCY]
    assert number in text and digits in text


@pytest.mark.parametrize("bad", ["", "  ", "अ" * 41, "रोहन। यह रोहन खुद है", "<b>", "{user}"])
def test_names_cannot_rewrite_the_script(bad):
    with pytest.raises(ValueError):
        lines.opening(bad, "मम्मी", HINDI)
    with pytest.raises(ValueError):
        lines.opening("रोहन", bad, HINDI)
    with pytest.raises(ValueError):
        lines.companion_lines(bad, HINDI)


@every_language
def test_instructions_carry_the_safety_rules(language):
    text = companion.instructions("रोहन", "मम्मी", language)
    for phrase in ("you are an AI", "medical, legal or financial", "112", "not an assistant"):
        assert phrase in text


@every_language
def test_she_chats_and_never_only_says_go_on(language):
    text = companion.instructions("रोहन", "मम्मी", language)
    assert CALL_WORDS[language].chat.thinks_back in text
    assert "Never answer with only a filler" in text
    assert "at most twenty words" in text and "ten words" not in text


@every_language
@pytest.mark.parametrize("returning", [True, False])
def test_the_introduction_says_that_a_message_is_passed_on_and_nothing_more(language, returning):
    words = CALL_WORDS[language].intro
    intro = lines.companion_lines("रोहन", language, returning=returning)[Line.COMPANION_INTRO]
    start = words.start.format(user="रोहन", name=CALL_WORDS[language].companion)
    # She asks about an earlier call instead of the usual question.
    tells = words.tells.format(user="रोहन")
    assert intro == " ".join([start, tells, *([] if returning else [words.question])])
    assert words.question.endswith("?")


@every_language
def test_the_fixed_lines_stay_short(language):
    """Our goal is that they talk. Only an emergency and a translated call need more words."""
    longer = {Line.EMERGENCY, Line.COMPANION_INTRO, *lines.WHILE_TRANSLATING}
    for line, text in CALL_WORDS[language].lines.items():
        assert line in longer or len(text.split()) <= 15, (line, text)
    for style in Style:
        assert len(lines.opening("Rohan", "Mammi", language, style).split()) <= 17


def test_earlier_calls_reach_her_with_their_age_and_what_to_avoid():
    now = datetime(2026, 12, 25, 18, 0, tzinfo=UTC)
    memories = [
        Memory(Kind.PLAN, "Going to Banaras next week.", now - timedelta(days=3)),
        Memory(Kind.AVOID, "Doesn't know anyone called Sharma.", now - timedelta(days=1)),
    ]
    text = companion.instructions("रोहन", "मम्मी", HINDI, memories, now)
    assert "- 3 days ago: Going to Banaras next week." in text
    avoid = text.split("Never bring these up:")[1]
    assert "Sharma" in avoid
    assert "Banaras" not in avoid


@every_language
def test_the_people_in_our_examples_are_nobodys_family(language):
    """The model once asked someone without a sister how the sister's visit was going."""
    text = companion.instructions("रोहन", "मम्मी", language)
    assert "The people and things in the examples here are made up" in text
    assert "only if it stands in the notes here or they said it in this call" in text
    assert "from the notes of their earlier calls" in companion.recall(language)
    assert "nothing that isn't in those notes" in companion.recall(language)


def test_what_the_user_allowed_is_told_as_theirs():
    text = companion.instructions("रोहन", "मम्मी", HINDI, kept=["The goat ate my homework."])
    before, after = text.split("- The goat ate my homework.")
    assert "wrote down and lets you bring up" in before and "mean रोहन, never you" in before
    assert "Never bring these up" not in after
    assert "lets you bring up" not in companion.instructions("रोहन", "मम्मी", HINDI)


@every_language
def test_the_interpreter_says_what_it_is_and_what_it_hears(language):
    """Both are told in their own language before a word is translated."""
    to_them, to_me = lines.interpreter_lines("रोहन", language, language)
    assert set(to_them) == {*lines.WHILE_TRANSLATING, Line.STOP_CONFIRMED}
    assert set(to_me) == {Line.TRANSLATING, Line.STOPS_TRANSLATING, Line.SAY_AGAIN}
    for text in (*to_them.values(), *to_me.values()):
        assert not re.search(r"[{}]", text)
    for told in (to_them[Line.TRANSLATING], to_me[Line.TRANSLATING]):
        assert re.search(r"\bAI", told)
    # The two of them stay on the line, so it must not say that it is ending the call.
    ends = CALL_WORDS[language].lines[Line.EMERGENCY].format(user="रोहन").rstrip("।.").split()[-5:]
    assert " ".join(ends) not in to_them[Line.EMERGENCY_TOGETHER]
