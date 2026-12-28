"""The elephant answers aloud: only fixed lines, only what is so, and a call needs a clear yes."""

import base64
import json
import logging
import re
from asyncio import run
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from elefonto import store
from elefonto.api import answers as module
from elefonto.api import tell as telling
from elefonto.core import answers, at_once, limits, tell, why
from elefonto.core.language import Language
from elefonto.core.words import CALL_WORDS
from elefonto.core.words.shape import Answer
from elefonto.sarvam import dictate, voice
from elefonto.sarvam import tell as listener

from .test_api import client, database  # noqa: F401
from .test_lines import SCRIPTS, every_language
from .test_rules import person
from .test_tell import MAMMI, NANI, NOW, PEOPLE, card, elephant, form, say  # noqa: F401
from .test_voice import wav

TODAY = date(2026, 12, 26)  # a Saturday
SOUND = b"RIFF made up"


def says(line, language=Language.ENGLISH, who=MAMMI, when=None):
    return answers.text(line, language, who, when, TODAY)


# --- the lines


@every_language
def test_every_line_is_there_and_short(language):
    words = CALL_WORDS[language].answers
    assert set(words.lines) == set(Answer)
    assert (len(words.days.split()), len(words.months.split())) == (7, 12)
    for line, text in words.lines.items():
        spoken = re.sub(r"\{[^}]*\}\S*", " ", text)
        assert len(re.findall(r"[^\s.,।?]+", spoken)) <= 10, text
        fields = set(re.findall(r"\{(\w+)", text))
        assert fields <= {"person", "day", "time"}
        assert ("person" in fields) is (line in answers.ABOUT_SOMEONE | answers.ABOUT_A_REMINDER)
        assert ({"day", "time"} <= fields) is (line in answers.ABOUT_A_REMINDER)


@every_language
def test_every_line_is_in_its_own_script(language):
    words = CALL_WORDS[language].answers
    given = [words.today, words.tomorrow, words.days, words.months, words.yes.split()[0]]
    for text in [*words.lines.values(), *words.parts.values(), *given]:
        for languages, letters in SCRIPTS.items():
            assert bool(re.search(letters, text)) is (language in languages), text


@every_language
def test_a_reminder_is_said_with_its_day_and_time(language):
    words = CALL_WORDS[language].answers
    sunday = says(Answer.SAVED, language, when=datetime(2026, 12, 27, 18, 0))
    assert (
        words.tomorrow.format(day=words.days.split()[6]) in sunday
        and "6" in sunday
        and words.parts[max(hour for hour in words.parts if hour <= 18)] in sunday
    )
    assert words.days.split()[2] in says(Answer.SAVED, language, when=datetime(2026, 12, 30, 9, 30))
    assert "9:30" in says(Answer.SAVED, language, when=datetime(2026, 12, 30, 9, 30))
    # A weekday would be the wrong one a week later.
    later = says(Answer.SAVED, language, when=datetime(2027, 1, 2, 18, 0))
    assert words.months.split()[0] in later and words.days.split()[5] not in later
    assert not re.search(r"[{}|]", sunday + later)


def test_the_words_in_english():
    assert says(Answer.SAVED, when=datetime(2026, 12, 27, 18)) == (
        "Done. Tomorrow at 6 PM, call Mammi."
    )
    assert answers.time_text(time(0, 5), Language.ENGLISH) == "12:05 AM"
    assert answers.time_text(time(2), Language.HINDI) == "रात 2 बजे"
    assert says(Answer.CALL) == "Call Mammi now?"


@pytest.mark.parametrize("language", [Language.HINDI, Language.PUNJABI])
def test_tomorrow_is_never_taken_for_yesterday(language):
    """ "कल" and "ਕੱਲ੍ਹ" are both, so the weekday stands beside them. Still at most ten words."""
    words = CALL_WORDS[language].answers
    for days in range(1, 8):  # each weekday
        when = datetime(2026, 12, 26, 18, 30) + timedelta(days=days)
        text = answers.text(Answer.SAVED, language, MAMMI, when, when.date() - timedelta(days=1))
        assert f"{words.tomorrow.split()[0]} {words.days.split()[when.weekday()]} " in text
        named = answers.clean_name(answers.in_language(MAMMI.name, language))
        assert len(re.findall(r"[^\s,।]+", text.replace(named, ""))) <= 10


def test_one_o_clock_is_one_hour_in_telugu():
    assert answers.time_text(time(13), Language.TELUGU) == "మధ్యాహ్నం 1 గంటకు"
    assert answers.time_text(time(14), Language.TELUGU) == "మధ్యాహ్నం 2 గంటలకు"
    assert answers.time_text(time(13, 30), Language.TELUGU) == "మధ్యాహ్నం 1:30 గంటలకు"


def test_112_is_to_be_called_now_in_every_language():
    now = {
        "en": "now", "hi": "अभी", "bn": "এখনই", "ta": "உடனே", "te": "వెంటనే", "kn": "ಈಗಲೇ",
        "ml": "ഇപ്പോൾ", "mr": "आत्ताच", "gu": "હમણાં", "pa": "ਹੁਣੇ", "od": "ଏବେ",
    }  # fmt: skip
    for language in Language:
        assert now[language] in CALL_WORDS[language].answers.lines[Answer.DANGER]


def test_an_ending_fits_the_name():
    rahul, ravi = person(name="രാഹുൽ"), person(name="രവി")
    assert "രാഹുൽ-നെ" in says(Answer.CALL, Language.MALAYALAM, rahul)
    assert "രവി-യെ" in says(Answer.CALL, Language.MALAYALAM, ravi)
    assert "মামার কথা" in says(Answer.IS_IT, Language.BENGALI, person(name="মামা"))


def test_a_name_is_never_read_as_a_place_to_fill_in():
    """No such name can be saved, and an old one would be refused here."""
    with pytest.raises(ValueError, match="a name must be"):
        says(Answer.CALL, who=person(name="{day}"))


def test_no_line_shows_whether_anyone_is_a_man_or_a_woman():
    for text in CALL_WORDS[Language.ENGLISH].answers.lines.values():
        assert not re.search(r"\b(he|she|him|her|his|hers)\b", text, re.IGNORECASE)
    # "Can't" goes with the call here, not with a person.
    verbs = r"(?<!\S)(?!सकता|सकती)\S*(ता|ती|ते|गा|गी|गे|रहा|रही|रहे)(?=[\s।?,]|$)"
    for text in CALL_WORDS[Language.HINDI].answers.lines.values():
        assert not re.search(verbs, text), text


@every_language
def test_112_is_told_and_no_help_is_promised(language):
    text = CALL_WORDS[language].answers.lines[Answer.DANGER]
    ones = {
        Language.ENGLISH: "one one two", Language.HINDI: "एक एक दो", Language.MARATHI: "एक एक दोन",
        Language.BENGALI: "এক এক দুই", Language.TAMIL: "ஒன்று ஒன்று இரண்டு",
        Language.TELUGU: "ఒకటి ఒకటి రెండు", Language.KANNADA: "ಒಂದು ಒಂದು ಎರಡ",
        Language.MALAYALAM: "ഒന്ന് ഒന്ന് രണ്ട", Language.GUJARATI: "એક એક બે",
        Language.PUNJABI: "ਇੱਕ ਇੱਕ ਦੋ", Language.ODIA: "ଏକ ଏକ ଦୁଇ",
    }  # fmt: skip
    assert ones[language] in text
    assert not re.search(r"help|coming|on the way", text)


# --- a spoken yes


@pytest.mark.parametrize(
    ("said", "language"),
    [("Yes", "en"), ("Yes, call her now.", "en"), ("Yeah, call Mammi", "en"), ("हाँ", "hi")]
    + [("हाँ जी, लगाओ", "hi"), ("हां मम्मी को कॉल करो", "hi"), ("Yes please", "ta")]
    + [("ஆமா", "ta"), ("ஆமாம், போன் பண்ணுங்க", "ta"), ("അതെ", "ml"), ("অবশ্যই, হ্যাঁ", "bn")]
    + [("అవును", "te"), ("ಹೌದು", "kn"), ("હા", "gu"), ("ਹਾਂ ਜੀ", "pa"), ("ହଁ", "od"), ("हो", "mr")]
    + [("haan ji", "hi"), ("हाँ", "te"), ("हाँ, लगा दो", "hi"), ("कर दो", "hi"), ("जी", "hi")]
    + [("ठीक है", "hi"), ("Okay", "en"), ("Go ahead", "en"), ("Of course, call her", "en")]
    + [("ঠিক আছে", "bn"), ("ठीक आहे", "mr"), ("சரி", "ta"), ("సరే", "te"), ("ಸರಿ", "kn")]
    + [("ശരി", "ml"), ("બરાબર", "gu"), ("ਠੀਕ ਹੈ", "pa"), ("ଠିକ୍ ଅଛି", "od")],
)
def test_a_clear_yes(said, language):
    assert answers.is_yes([said, said], MAMMI, Language(language))
    # Dictate ends each sentence, and in Hindi, Bengali, Punjabi and Odia with this sign.
    assert answers.is_yes([f"{said.rstrip('.')}।", f"{said}!"], MAMMI, Language(language))


@pytest.mark.parametrize(
    "said",
    ["", "No", "Hmm", "Yes, but later", "Yes no", "No yes", "Yes, call Papa", "Call"]
    + ["Yes?", "Yes, tomorrow", "Yesterday", "Don't call", "Yes, don't call her", "I said yes"]
    + [
        "हाँ नहीं",
        "नहीं",
        "हाँ, कल करना",
        "मत करो",
        "Okay, but later",
        "Okay, Papa",
        "ठीक है, बाद में",
        "Do",
        "दो",
        "हाँ पापा को",
        "Not sure",
        "Sure not",
    ]
    + [
        "Mammi",
        "ठीक",
        "Go",
        "Of",
        "Yes she fell down",
        "Is that a yes",
        "வேண்டாம்",
        "সরি",
        "அப்புறம் ஆமா",
    ],
)
def test_anything_else_is_no_yes(said):
    for language in Language:
        assert not answers.is_yes([said], MAMMI, language), language
        assert not answers.is_yes(["Yes", said] if said else [], MAMMI, language)


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("Matt", "मत करो"),
        ("Matt", "phone mat karo"),
        ("Kal", "कल करो"),
        ("Kal", "ठीक है, कल"),
        ("Kali", "କାଲି କର"),
        ("Kale", "ઠીક છે, કાલે"),
        ("मम्मी", "मम्मी जी"),
        ("Papa", "Papa ji"),
        ("मम्मी", "ಫೋನ್ ಮಾಡಿ ಆಯ್ತು"),
        ("मम्मी", "വിളിച്ചോ"),
    ],
)
def test_a_name_never_turns_a_refusal_into_a_yes(name, said):
    person = replace(MAMMI, name=name, relation="")
    for language in Language:
        assert not answers.is_yes([said, f"{said}।"], person, language), language


# --- what is done without a press

EVENING = {"task": "remind", "person": 1, "date": "2026-12-27", "time": "18:00"}
IN_EVENING = EVENING | {"part_of_day": "evening"}


def may(said, heard="", people=PEOPLE, **filled):
    found = tell.understand(form(**filled), said, heard, people, NOW)
    may_do = at_once.may_do(found, form(**filled), said, heard, NOW)
    # The bench of the admin page explains it, and must never say something else.
    assert (why.alone(found, form(**filled), said, heard, NOW)[0] is None) is may_do
    return may_do


@pytest.mark.parametrize(
    "said",
    [
        "Remind me to call Mammi tomorrow at 6 in the evening",
        "रविवार शाम 6 बजे मम्मी को फ़ोन करना याद दिलाना",
        "कल शाम 6 बजे मम्मी को कॉल करना याद दिला देना",
        "আগামীকাল সন্ধ্যা 6টায় মাম্মিকে ফোন করার কথা মনে করিয়ে দিও",
        "நாளைக்கு மாலை 6 மணிக்கு மம்மிக்கு போன் பண்ண ஞாபகப்படுத்து",
        "రేపు సాయంత్రం 6 గంటలకి మమ్మీకి ఫోన్ చేయమని గుర్తు చెయ్యి",
        "ನಾಳೆ ಸಂಜೆ 6 ಗಂಟೆಗೆ ಮಮ್ಮಿಗೆ ಫೋನ್ ಮಾಡಲು ನೆನಪಿಸು",
        "നാളെ വൈകുന്നേരം 6 മണിക്ക് മമ്മിയെ വിളിക്കാൻ ഓർമ്മിപ്പിക്കൂ",
        "उद्या संध्याकाळी 6 वाजता मम्मीला फोन करायची आठवण कर",
        "કાલે સાંજે 6 વાગ્યે મમ્મીને ફોન કરવાનું યાદ કરાવજે",
        "ਕੱਲ੍ਹ ਸ਼ਾਮ 6 ਵਜੇ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾਉਣਾ",
        "କାଲି ସନ୍ଧ୍ୟା 6ଟାରେ ମମ୍ମୀଙ୍କୁ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇଦିଅ",
    ],
)
def test_a_complete_reminder_is_saved_at_once(said):
    assert may(said, said, **IN_EVENING)


@pytest.mark.parametrize(
    ("said", "filled"),
    [
        ("Remind me to call Mammi at 6 in the evening", {"date": None, "part_of_day": "evening"}),
        ("Remind me to call Mammi on Sunday evening", {"time": None, "part_of_day": "evening"}),
        ("Remind me to call Mammi on Sunday at 8", {"time": "08:00"}),  # or eight in the evening
        ("Remind me to call Mammi every Sunday at 6 PM", {"repeat": "weekly"}),
        ("Remind me to call Mammi every Sunday at 6 PM", {}),
        ("Delete the reminder to call Mammi tomorrow at 6 PM", {}),
        ("Don't remind me to call Mammi tomorrow at 6 PM", {}),
        ("Remind me to call Mammi next Sunday at 6 PM", {}),
        ("Remind me to call Mammi tomorrow at 7 PM", {}),
        ("Remind me to call Mammi tomorrow at 6 or 7 PM", {}),
        ("Remind me to call Mammi today at 6 PM", {}),
        ("Remind me to call Mammi tomorrow at 6 in the morning", {"part_of_day": "evening"}),
        ("Remind me to call Mammi tomorrow at 6 in the morning", {}),
        ("Remind me to call Mammi tomorrow at 6 PM if I can", {}),
        ("Remind me to call Mammi today at 9 AM", {"date": "2026-12-26", "time": "09:00"}),  # past
        ("Remind me to call Mammi tomorrow at 6 PM, Sunita too", {}),
        ("Remind me to call Sunita tomorrow at 6 PM", {"name": "Sunita"}),
        ("हर रविवार शाम 6 बजे मम्मी को फ़ोन करना याद दिलाना", {}),
        ("रविवार 8 बजे मम्मी को फ़ोन करना याद दिलाना", {"time": "20:00"}),
    ],
)
def test_whatever_is_open_or_unclear_in_a_reminder_is_asked(said, filled):
    assert not may(said, said, **EVENING | filled)


@pytest.mark.parametrize(
    ("said", "at"),
    [
        ("Remind me to call Mammi tomorrow night at 12", "00:00"),
        ("Remind me to call Mammi on Sunday night at 12:30", "00:30"),
        ("Remind me to call Mammi tomorrow night at 1", "01:00"),
        ("Remind me to call Mammi tomorrow at 3 AM", "03:00"),
        ("Remind me to call Mammi tomorrow at 3 in the morning", "03:00"),
        ("कल रात 12 बजे मम्मी को फ़ोन करना याद दिलाना", "00:00"),
        ("रविवार रात 1 बजे मम्मी को फ़ोन करना याद दिलाना", "01:00"),
    ],
)
def test_the_hours_after_midnight_are_always_asked(said, at):
    """Whoever says it means the night after that day. A calendar puts it a day early."""
    assert not may(said, said, **EVENING | {"time": at})
    # Nor on the day they may have meant.
    assert not may(said, said, **EVENING | {"time": at, "date": "2026-12-28"})


def test_nothing_is_done_by_itself_when_it_is_said_after_midnight():
    """Then "tomorrow" may be the day that has just begun."""
    said = "Remind me to call Mammi tomorrow at 6 in the evening"
    for hour, sure in ((1, False), (3, False), (4, True)):
        now, filled = NOW.replace(hour=hour), form(**EVENING)
        found = tell.understand(filled, said, said, PEOPLE, now)
        assert at_once.may_do(found, filled, said, said, now) is sure


@pytest.mark.parametrize(
    ("said", "at"),
    [
        ("रविवार रात 9 बजे मम्मी को फ़ोन करना याद दिलाना", "21:00"),
        ("कल रात नौ बजे मम्मी को फ़ोन करना याद दिलाना", "21:00"),
        ("ਕੱਲ੍ਹ ਰਾਤ 9 ਵਜੇ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾਉਣਾ", "21:00"),
        ("ਐਤਵਾਰ ਰਾਤ ਨੌਂ ਵਜੇ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾਉਣਾ", "21:00"),
        ("Remind me to call Mammi tomorrow at 9 at night", "21:00"),
        ("Remind me tomorrow at 9 PM to call Mammi", "21:00"),
        ("Remind me to call Mammi tomorrow at half past 6 in the evening", "18:30"),
    ],
)
def test_a_time_at_night_or_with_a_half_is_understood(said, at):
    assert may(said, said, **EVENING | {"time": at})


@pytest.mark.parametrize(
    "said",
    [
        "कल शाम साढ़े 6 बजे मम्मी को फ़ोन करना याद दिलाना",
        "कल शाम सवा 6 बजे मम्मी को फ़ोन करना याद दिलाना",
        "कल शाम पौने 6 बजे मम्मी को फ़ोन करना याद दिलाना",
        "আগামীকাল সন্ধ্যা সাড়ে 6টায় মাম্মিকে ফোন করার কথা মনে করিয়ে দিও",
        "আগামীকাল সন্ধ্যা সোয়া 6টায় মাম্মিকে ফোন করার কথা মনে করিয়ে দিও",
        "நாளைக்கு மாலை 6 அரை மணிக்கு மம்மிக்கு போன் பண்ண ஞாபகப்படுத்து",
        "நாளைக்கு மாலை ஆறரை மணிக்கு மம்மிக்கு போன் பண்ண ஞாபகப்படுத்து",
        "రేపు సాయంత్రం 6 న్నర గంటలకి మమ్మీకి ఫోన్ చేయమని గుర్తు చెయ్యి",
        "రేపు సాయంత్రం ఆరున్నరకి మమ్మీకి ఫోన్ చేయమని గుర్తు చెయ్యి",
        "ನಾಳೆ ಸಂಜೆ 6 ವರೆ ಗಂಟೆಗೆ ಮಮ್ಮಿಗೆ ಫೋನ್ ಮಾಡಲು ನೆನಪಿಸು",
        "ನಾಳೆ ಸಂಜೆ ಆರೂವರೆಗೆ ಮಮ್ಮಿಗೆ ಫೋನ್ ಮಾಡಲು ನೆನಪಿಸು",
        "നാളെ വൈകുന്നേരം 6 അര മണിക്ക് മമ്മിയെ വിളിക്കാൻ ഓർമ്മിപ്പിക്കൂ",
        "നാളെ വൈകുന്നേരം ആറരയ്ക്ക് മമ്മിയെ വിളിക്കാൻ ഓർമ്മിപ്പിക്കൂ",
        "उद्या संध्याकाळी साडे 6 वाजता मम्मीला फोन करायची आठवण कर",
        "उद्या संध्याकाळी साडेसहा वाजता मम्मीला फोन करायची आठवण कर",
        "કાલે સાંજે સાડા 6 વાગ્યે મમ્મીને ફોન કરવાનું યાદ કરાવજે",
        "કાલે સાંજે પોણા 6 વાગ્યે મમ્મીને ફોન કરવાનું યાદ કરાવજે",
        "ਕੱਲ੍ਹ ਸ਼ਾਮ ਸਾਢੇ 6 ਵਜੇ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾਉਣਾ",
        "ਕੱਲ੍ਹ ਸ਼ਾਮ ਸਵਾ 6 ਵਜੇ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾਉਣਾ",
        "କାଲି ସନ୍ଧ୍ୟା ସାଢ଼େ 6ଟାରେ ମମ୍ମୀଙ୍କୁ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇଦିଅ",
        "Remind me to call Mammi tomorrow at half 6 in the evening",
        "Remind me to call Mammi tomorrow evening at 6 and a half",
        "Remind me to call Mammi tomorrow at quarter past 6 in the evening",
        "Remind me to call Mammi tomorrow at 6½ in the evening",
    ],
)
def test_a_half_that_the_form_has_lost_is_asked(said):
    """The form says 18:00."""
    assert not may(said, said, **EVENING)
    # Also if only what was heard still has it.
    assert not may("Remind me to call Mammi tomorrow at 6 PM", said, **EVENING)


@pytest.mark.parametrize(
    "said",
    [
        "Is there a reminder for Mammi tomorrow at 6 PM",
        "Did you remind me to call Mammi tomorrow at 6 PM",
        "Remind me to call Mammi tomorrow at 6 PM?",
        "When do I call Mammi tomorrow at 6 PM",
        "Should I call Mammi tomorrow at 6 PM",
        "I can't call Mammi tomorrow at 6 PM",
        "I talk to Mammi tomorrow at 6 PM",
        "Call Mammi tomorrow at 6 PM",
        "Mammi will call me tomorrow at 6 PM",
        "Remind Mammi to call me tomorrow at 6 PM",
        "Remind me that Mammi will call me tomorrow at 6 PM",
        "Remind me to call Mammi tomorrow at 6 PM, no 7",
        "Remind me to call Mammi tomorrow at 6 PM instead of Sunday",
        "Remind me to call Mammi tomorrow at 6 PM for 5 minutes",
        "Remind me to call Mammi tomorrow after 6 PM",
        "Remind me to call Mammi's doctor tomorrow at 6 PM",
        "क्या कल शाम 6 बजे मम्मी को फ़ोन करना है",
        "कल शाम 6 बजे मम्मी को फ़ोन किया",
        "कल शाम 6 बजे मम्मी से बात हुई",
        "मम्मी कल शाम 6 बजे फ़ोन करेंगी",
        "कल शाम 6 बजे मम्मी को याद दिलाना कि मुझे फ़ोन करें",
        "कल शाम 6 बजे मम्मी को फ़ोन करना याद दिलाना?",
    ],
)
def test_only_a_request_for_a_reminder_is_one(said):
    assert not may(said, said, **EVENING)


def test_a_call_that_was_made_is_no_reminder():
    today = EVENING | {"date": "2026-12-26"}
    for said in ("I called Mammi today at 6 PM", "आज शाम 6 बजे मम्मी को फ़ोन किया"):
        assert not may(said, said, **today)
    said = "Remind me to call Mammi today at 6 PM"
    assert may(said, said, **today)


@pytest.mark.parametrize(
    ("more", "note"),
    [
        (" and ask about her knee", "her knee"),
        (", no cancel it, ask about nothing", "no cancel it, ask about nothing"),
        (", if she is free, ask about her knee", "if she is free, ask about her knee"),
        (" and then every day ask about her knee", "then every day ask about her knee"),
        (" and ask Nani about her knee", "Nani about her knee"),
        (" and Papa", "Papa"),
    ],
)
def test_a_reminder_with_a_note_is_always_asked(more, note):
    plain = "Remind me to call Mammi tomorrow at 6 PM"
    said = plain + more
    assert not may(said, said, **EVENING | {"note": note})
    assert not may(said, said, **EVENING)  # the form has lost it
    assert not may(plain, plain, **EVENING | {"note": note})  # or found one that nobody said
    assert may(plain, plain, **EVENING)


def test_what_was_heard_has_to_agree():
    said = "Remind me to call Mammi tomorrow at 6 PM"
    assert may(said, said, **EVENING)
    assert not may(said, "Remind me to call Mammi tomorrow at 5 PM", **EVENING)
    assert not may(said, "Remind me to call Mammi on Monday at 6 PM", **EVENING)
    assert not may(said, "Remind me to call Sunita tomorrow at 6 PM", **EVENING)


@pytest.mark.parametrize(
    "said",
    ["Not today", "आज नहीं", "আজ নয়", "இன்னைக்கு வேண்டாம்", "ఈరోజు వద్దు", "ಇಂದು ಬೇಡ", "ഇന്ന് വേണ്ട"]
    + ["आज नको", "આજે નહીં", "ਅੱਜ ਨਹੀਂ", "ଆଜି ନୁହେଁ"],
)
def test_not_today_is_done_at_once(said):
    assert may(said, said, task="not_today")


@pytest.mark.parametrize(
    "said",
    ["Not tomorrow", "Not today, my head hurts", "Not today but tomorrow", "Today", "Not now"]
    + ["Not Sunita today", "Never call Mammi", "Not today or tomorrow", "Why not today"]
    + ["Not today?", "Don't forget today", "Not today, Papa", "I can't today", "Not only today"]
    + ["आज क्यों नहीं", "आज फ़ोन करना मत भूलना", "आज फ़ोन नहीं"],
)
def test_other_words_beside_not_today_are_asked_about(said):
    assert not may(said, said, task="not_today", name="Sunita" if "Sunita" in said else None)


@pytest.mark.parametrize(
    ("said", "sure"),
    [
        ("Not Mammi today", True),
        ("Don't call Mammi today", True),
        ("आज मम्मी को नहीं", True),
        ("आज मम्मी को फ़ोन मत करना", True),
        ("Don't forget to call Mammi today", False),
        ("Don't let me forget Mammi today", False),
        ("Not Mammi today, Papa", False),
        ("I did not call Mammi today", False),
        ("Mammi isn't well today", False),
        ("आज मम्मी को फ़ोन करना मत भूलना", False),
        ("आज मम्मी को फ़ोन नहीं किया", False),
        ("आज मम्मी को फ़ोन नहीं", False),
        ("आज मम्मी का फ़ोन नहीं आया", False),
    ],
)
def test_not_today_with_a_name(said, sure):
    assert may(said, said, task="not_today", person=1, name="Mammi") is sure


@pytest.mark.parametrize(
    "task", [one for one in tell.Task if one.value not in ("remind", "not_today")]
)
def test_nothing_else_is_ever_done_without_a_press(task):
    """Above all "we talked", which can't be taken back, and a call."""
    said = "Yes, I talked to Mammi today, call Mammi"
    assert not may(said, said, **IN_EVENING | {"task": task})


# --- the card


@pytest.fixture
def aloud(elephant, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("TELL_SPEAKS", "1")
    made = elephant
    made |= {"spoken": [], "kept": [], "folder": tmp_path}

    async def companion_says(_sarvam, text, language):
        made["spoken"].append((text, language))
        return SOUND

    async def companion_clip(_sarvam, text, language, pace=1.0):
        made["kept"].append(text)
        path = made["folder"] / "clip.wav"
        path.write_bytes(SOUND)
        return SimpleNamespace(path=path, new=True)

    async def find_person(_user_id, person_id):
        return next((one for one in PEOPLE if one.id == person_id), None)

    monkeypatch.setattr(voice, "companion_says", companion_says)
    monkeypatch.setattr(voice, "companion_clip", companion_clip)
    monkeypatch.setattr(store, "find_person", find_person)
    return made


def tomorrow():
    """The card is made with the real clock, so the sentence has to fit it."""
    day = (datetime.now(NOW.tzinfo) + timedelta(days=1)).date()
    return EVENING | {"date": day.isoformat()}


CERTAIN = "Remind me to call Mammi tomorrow at 6 in the evening"


def test_while_it_is_off_nothing_changes(elephant, monkeypatch):  # noqa: F811
    client = elephant["client"]  # noqa: F811
    filled = tomorrow() | {"part_of_day": "evening"}
    for tells, speaks in (("1", ""), ("1", "0"), ("1", "true"), ("", "1")):
        monkeypatch.setenv("TELL", tells)
        monkeypatch.setenv("TELL_SPEAKS", speaks)
        assert client.get("/api/me").json()["tell_speaks"] is False
        body = {"line": "who"}
        assert client.post("/api/tell/line", json=body).status_code == 404
        assert client.post("/api/tell/speak", json=body).status_code == 404
        assert client.post("/api/tell/yes?person_id=11", content=wav(2)).status_code == 404
        assert client.delete("/api/people/11/not-today").status_code == 404
        if tells:
            assert "at_once" not in say(elephant, CERTAIN, **filled).json()


def test_he_stays_open_only_where_he_also_speaks(elephant, monkeypatch):  # noqa: F811
    client = elephant["client"]  # noqa: F811
    settings = ("TELL", "TELL_SPEAKS", "TELL_STAYS")
    for values in (("1", "1", ""), ("1", "", "1"), ("", "1", "1"), ("1", "1", "true")):
        for name, value in zip(settings, values, strict=True):
            monkeypatch.setenv(name, value)
        assert client.get("/api/me").json()["tell_stays"] is False, values
    for name in settings:
        monkeypatch.setenv(name, "1")
    assert client.get("/api/me").json()["tell_stays"] is True


def test_a_certain_card_may_be_done_at_once(aloud, monkeypatch):
    monkeypatch.setattr(at_once, "FIRST_HOUR", 0)  # from midnight to 3 he always asks first
    filled = tomorrow() | {"part_of_day": "evening"}
    assert aloud["client"].get("/api/me").json()["tell_speaks"] is True
    assert say(aloud, CERTAIN, **filled).json()["at_once"] is True
    assert say(aloud, "Not today", task="not_today").json()["at_once"] is True
    assert "at_once" not in say(aloud, "Call Nani", task="call", person=2).json()


PRACTICE = Path(__file__).with_name(
    "practice_answer.json"
)  # `lib/aloud-screen.test.ts` reads it too


def test_the_practice_person_is_never_put_aside_by_itself(aloud, monkeypatch):
    """The browser isn't told that someone certain is for practice, so it is decided here."""
    practice = person(id=21, name="Mammi", relation="mother", is_practice=True)

    async def people_of(_user_id):
        return [(practice, [])]

    monkeypatch.setattr(store, "people_of", people_of)
    asked = {"task": "not_today", "person": 1, "name": "Mammi"}
    answer = card(say(aloud, "Not Mammi today", **asked))
    assert answer == json.loads(PRACTICE.read_text(encoding="utf-8"))
    real = person(id=21, name="Mammi", relation="mother")
    monkeypatch.setattr(store, "people_of", lambda _user_id: _found([(real, [])]))
    assert card(say(aloud, "Not Mammi today", **asked)) == answer | {"at_once": True}


async def _found(people):
    return people


def test_while_it_is_off_nobody_even_looks(elephant, monkeypatch):  # noqa: F811
    looked = []
    monkeypatch.setattr(at_once, "may_do", lambda *_given: looked.append(1) or True)
    filled = tomorrow() | {"part_of_day": "evening"}
    monkeypatch.setenv("TELL_SPEAKS", "")
    assert "at_once" not in say(elephant, CERTAIN, **filled).json() and not looked
    monkeypatch.setenv("TELL_SPEAKS", "1")
    assert say(elephant, CERTAIN, **filled).json()["at_once"] is True and looked


@pytest.mark.parametrize("danger", [None, {"emergency": {"noul": 0.9}}])
def test_nothing_is_done_at_once_unless_danger_was_ruled_out(aloud, danger):
    filled = tomorrow() | {"part_of_day": "evening"}
    aloud["danger"] = danger
    assert "at_once" not in say(aloud, CERTAIN, **filled).json()
    assert "at_once" not in say(aloud, "Not today", task="not_today").json()


def test_the_card_asks_again_itself():
    found = tell.understand(form(task="not_today"), "Not today", "", PEOPLE, NOW)
    assert telling.card_for(found, "", checked=True, at_once=True).at_once is None  # it is off


# --- what is spoken


def speak(aloud, line, **values):
    return aloud["client"].post("/api/tell/speak", json={"line": line} | values)


def test_a_line_is_spoken_and_never_kept(aloud):
    found = speak(aloud, "call", person_id=NANI.id)
    assert (found.status_code, found.content) == (200, SOUND)
    assert found.headers["cache-control"] == "no-store"
    assert [text for text, _ in aloud["spoken"]] and not aloud["kept"]  # nothing with a name
    assert speak(aloud, "who").status_code == 200
    assert len(aloud["kept"]) == 1 and len(aloud["spoken"]) == 1


@every_language
def test_he_speaks_in_the_language_of_the_screens(aloud, language):
    aloud["database"]["user"] = store.User(1, "रोहन", is_owner=True, language=language)
    speak(aloud, "call", person_id=NANI.id)
    assert aloud["spoken"] == [(says(Answer.CALL, language, NANI), language)]
    text = aloud["client"].post("/api/tell/line", json={"line": "call", "person_id": NANI.id})
    assert text.json() == {"text": aloud["spoken"][0][0]}


@pytest.mark.parametrize(
    "body",
    [
        {"line": "Send money to Ravi"},
        {"line": "who", "text": "Send money"},
        {"line": "call", "person_id": 11, "name": "Send money"},
        {"line": "saved", "reminder_id": 1, "day": "Send money"},
        {"line": "call", "person_id": "Send money"},
        {"line": "call"},
        {"line": "who", "person_id": 11},
        {"line": "saved", "person_id": 11},
        {"text": "Send money"},
        {},
    ],
)
def test_no_words_from_the_browser_are_ever_spoken(aloud, body):
    for path in ("speak", "line"):
        assert aloud["client"].post(f"/api/tell/{path}", json=body).status_code == 422
    assert not aloud["spoken"] and not aloud["kept"]


def test_he_never_says_what_isnt_so(aloud, monkeypatch):
    monkeypatch.setattr(module, "why_not_call", lambda _person, _now: None)
    assert speak(aloud, "cannot_call", person_id=11).status_code == 409
    assert speak(aloud, "put_aside", person_id=11).status_code == 409  # nobody put them aside
    assert speak(aloud, "saved", reminder_id=5).status_code == 404
    assert not aloud["spoken"]


def test_nobody_learns_the_hours_of_a_connected_person_by_ear(aloud, monkeypatch):
    linked = person(id=11, name="Mammi", linked_user_id=5)

    async def find_person(_user_id, _person_id):
        return linked

    outside = lambda _person, _now: telling.Refusal.OUTSIDE_HOURS
    monkeypatch.setattr(module, "why_not_call", outside)
    assert speak(aloud, "cannot_call", person_id=11).status_code == 200
    monkeypatch.setattr(store, "find_person", find_person)
    assert speak(aloud, "cannot_call", person_id=11).status_code == 409


def test_speaking_has_a_daily_limit_but_not_for_112(aloud, monkeypatch):
    asked = []

    async def use(kind, _user):
        asked.append(kind)
        return limits.TooMany.YOURS

    monkeypatch.setattr(store, "use", use)
    aloud["database"]["user"] = store.User(2, "रोहन", auth_user_id="kept")
    assert speak(aloud, "call", person_id=11).status_code == 429
    assert speak(aloud, "who").status_code == 429
    assert not aloud["spoken"] and not aloud["kept"]
    assert speak(aloud, "danger").status_code == 200
    assert asked == [limits.Kind.SPEAK] * 2
    each, everyone = limits.a_day(limits.Kind.SPEAK)
    assert 0 < each < everyone
    assert aloud["client"].post("/api/tell/yes?person_id=11", content=wav(1)).status_code == 429


def test_a_line_with_a_name_never_reaches_a_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "CLIPS", tmp_path)
    made = []

    async def convert(**values):
        made.append(values)
        return SimpleNamespace(audios=[base64.b64encode(SOUND).decode()])

    sarvam = SimpleNamespace(text_to_speech=SimpleNamespace(convert=convert))
    assert run(voice.companion_says(sarvam, "Call Mammi now?", Language.ENGLISH)) == SOUND
    assert not list(tmp_path.rglob("*"))
    [asked] = made
    assert (asked["model"], asked["speaker"]) == (
        voice.COMPANION_MODEL,
        voice.COMPANION_VOICE[Language.ENGLISH],
    )
    run(voice.companion_clip(sarvam, "Who do you mean?", Language.ENGLISH))
    assert made[1] | {"text": ""} == asked | {"text": ""}  # one voice for both


def test_the_modules_can_neither_save_nor_call_nor_log():
    for source in (module, answers, at_once):
        text = Path(source.__file__).read_text(encoding="utf-8")
        assert "import logging" not in text and "print(" not in text
        used = set(re.findall(r"store\.(\w+)", text))
        assert used <= {"find_person", "reminders_of"}, source.__name__


def test_no_recap_can_be_read_aloud():
    """There is no line that could hold one, only the one that says where it is."""
    text = Path(module.__file__).read_text(encoding="utf-8")
    assert "recap" not in text and "calls" not in text.split('"""', 2)[2]
    assert "{" not in CALL_WORDS[Language.ENGLISH].answers.lines[Answer.ON_SCREEN]


# --- the yes before a call


def reply(aloud, text, heard=None, danger=False, who=NANI.id):
    aloud["written"] = dictate.Written(
        text, False, f'{{"danger": {str(danger).lower()}}}', heard or text
    )
    return aloud["client"].post(f"/api/tell/yes?person_id={who}", content=wav(1)).json()


def test_only_a_clear_yes_is_a_yes(aloud):
    assert reply(aloud, "Yes") == {"answer": "yes", "checked": True}
    assert reply(aloud, "Yes, call Nani") == {"answer": "yes", "checked": True}
    assert reply(aloud, "No") == {"answer": "unclear", "checked": True}
    assert reply(aloud, "Hmm") == {"answer": "unclear", "checked": True}
    assert reply(aloud, "Yes", "yes but later") == {"answer": "unclear", "checked": True}


def test_a_clip_in_which_nobody_was_understood_is_not_checked(aloud):
    """Something was loud, or the browser would have sent nothing. So 112 is shown."""
    assert reply(aloud, "") == {"answer": "silent", "checked": False}


def test_danger_in_the_answer_comes_before_a_yes(aloud):
    aloud["danger"] = {"emergency": {"noul": 0.9}}
    assert reply(aloud, "Yes") == {"answer": "danger", "checked": True}
    [(questions, state)] = aloud["checked"]
    assert questions is tell.DANGER and state["person_replied"] == "Yes"
    aloud["danger"] = None  # nobody could tell
    assert reply(aloud, "Yes") == {"answer": "unclear", "checked": False}
    assert reply(aloud, "Yes", danger=True)["answer"] == "danger"


def test_a_yes_for_someone_elses_person_goes_nowhere(aloud):
    assert aloud["client"].post("/api/tell/yes?person_id=99", content=wav(1)).status_code == 404
    assert not aloud["asked"]


def test_a_yes_that_fails_calls_nobody(aloud, monkeypatch):
    async def failing(*_given, **_values):
        raise httpx.ReadTimeout("Xylophone")

    monkeypatch.setattr(dictate, "write_down", failing)
    failed = aloud["client"].post("/api/tell/yes?person_id=12", content=wav(1))
    assert failed.status_code == 502 and "Xylophone" not in failed.text


def test_what_was_answered_is_in_no_log_and_no_reply(aloud, caplog):
    caplog.set_level(logging.DEBUG)
    assert "Xylophone" not in str(reply(aloud, "Yes Xylophone"))
    assert "Xylophone" not in caplog.text
    assert listener.YES_FORM.count('"') == 2  # the form asks about danger and nothing else


# --- two accounts, on a made-up database


@pytest.fixture
def both(world, monkeypatch):
    monkeypatch.setenv("TELL", "1")
    monkeypatch.setenv("TELL_SPEAKS", "1")
    spoken = []

    async def companion_says(_sarvam, text, _language):
        spoken.append(text)
        return SOUND

    monkeypatch.setattr(voice, "client", lambda: None)
    monkeypatch.setattr(voice, "companion_says", companion_says)
    one, other = (world.account(name, language="en") for name in ("Tara", "Rohan"))
    return SimpleNamespace(one=one, other=other, mine=world.person(one, "Nani"), spoken=spoken)


def remind(client, who, **values):  # noqa: F811
    day = (datetime.now(UTC) + timedelta(days=3)).date()
    body = {"person_id": who["id"], "date": day.isoformat(), "time": "18:00"}
    body |= {"timezone": "Asia/Kolkata", "note": None, "repeat": None} | values
    return client.post("/api/reminders", json=body)


def test_nothing_about_another_users_person_is_ever_said(both):
    asked = [{"line": line.value, "person_id": both.mine["id"]} for line in answers.ABOUT_SOMEONE]
    made = remind(both.one, both.mine)
    assert made.status_code in (200, 201), made.text
    asked.append({"line": "saved", "reminder_id": made.json()["id"]})
    for body in asked:
        for path in ("line", "speak"):
            assert both.other.post(f"/api/tell/{path}", json=body).status_code == 404, body
    where = f"/api/people/{both.mine['id']}/not-today"
    assert both.other.delete(where).status_code == 404
    assert not both.spoken


def test_a_reminder_is_said_only_while_it_is_there(both):
    body = {"line": "saved", "reminder_id": remind(both.one, both.mine).json()["id"]}
    assert both.one.post("/api/tell/speak", json=body).status_code == 200
    [text] = both.spoken
    assert text.startswith("Done. ") and text.endswith(" at 6 PM, call Nani.")
    assert both.one.post("/api/tell/line", json=body).json() == {"text": text}
    assert both.one.delete(f"/api/reminders/{body['reminder_id']}").status_code == 204  # Undo
    assert both.one.post("/api/tell/speak", json=body).status_code == 404


def test_a_repeated_or_open_reminder_isnt_said_as_a_plain_one(both):
    for values in ({"repeat": "weekly"}, {"time": None}):
        body = {"line": "saved", "reminder_id": remind(both.one, both.mine, **values).json()["id"]}
        assert both.one.post("/api/tell/line", json=body).status_code == 409


def test_undo_brings_them_back(both):
    where = f"/api/people/{both.mine['id']}/not-today"
    said = {"line": "put_aside", "person_id": both.mine["id"]}
    assert both.one.post("/api/tell/line", json=said).status_code == 409
    assert both.one.post(where).json() == {"already": False}
    assert both.mine["snoozed_until"]
    assert both.one.post("/api/tell/line", json=said).json() == {"text": "Done. Not Nani today."}
    assert both.one.delete(where).status_code == 204
    assert both.mine["snoozed_until"] is None
    assert both.one.post("/api/tell/line", json=said).status_code == 409


def test_someone_put_aside_already_is_known(both):
    """Then the browser offers no Undo: it would bring back more than was there before."""
    where = f"/api/people/{both.mine['id']}/not-today"
    assert both.one.post(where).json() == {"already": False}
    assert both.one.post(where).json() == {"already": True}
    both.mine["snoozed_until"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert both.one.post(where).json() == {"already": False}  # that was yesterday
