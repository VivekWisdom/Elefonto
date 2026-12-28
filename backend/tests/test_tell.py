"""Telling the elephant what to do: plain code decides, and nothing happens without a press."""

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
from sarvamai.core.api_error import ApiError

from elefonto import store
from elefonto.api import tell as module
from elefonto.core import decisions, limits, numbers, reminders, talk, tell, which_day
from elefonto.core.flow import State
from elefonto.core.language import Language
from elefonto.core.tell import Outcome, Page, Task
from elefonto.sarvam import dictate, prism, voice
from elefonto.sarvam import tell as listener

from .test_api import client, database  # noqa: F401
from .test_rules import person
from .test_voice import wav

NOW = datetime(2026, 12, 26, 11, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Saturday
STOP = "2026-12-02T10:00:00+00:00"
MAMMI = person(id=11, name="मम्मी", relation="mother")
NANI = person(id=12, name="Nani", relation="grandmother")
RAVI = person(id=13, name="Ravi", relation="friend")
PEOPLE = [MAMMI, NANI, RAVI]
ELEPHANT = f"/api/tell?timezone={NOW.tzinfo}"


def form(**said) -> str:
    empty = {"danger": False, "several": False, "task": None, "page": None, "name": None}
    empty |= {"person": None, "date": None, "time": None, "part_of_day": None}
    return json.dumps(empty | {"repeat": None, "note": None} | said, ensure_ascii=False)


def told(said: str, people=PEOPLE, heard: str = "", **filled) -> tell.Understood:
    return tell.understand(form(**filled), said, heard, people, NOW)


# --- who is meant


def test_a_person_is_certain_when_the_form_and_the_words_agree():
    found = told("Call Nani", task="call", person=2, name="Nani")
    assert (found.outcome, found.task, found.person) == (Outcome.CARD, Task.CALL, NANI)
    found = told("मम्मी को फ़ोन लगाओ", heard="mummy ko phone lagao", task="call", person=1)
    assert found.person is MAMMI


@pytest.mark.parametrize(
    "said",
    ["ரவிக்கு போன் பண்ணு", "രവിയെ വിളിക്കൂ", "রবিকে ফোন করো", "ರವಿಗೆ ಫೋನ್ ಮಾಡು", "ਰਵੀ ਨੂੰ ਫ਼ੋਨ ਕਰੋ"],
)
def test_names_fit_in_any_script(said):
    assert told(said, task="call", person=3).person is RAVI


def test_the_form_alone_never_makes_anyone_certain():
    found = told("Call my neighbour", task="call", person=3)
    assert (found.outcome, found.person, found.could_be) == (Outcome.WHO, None, (RAVI,))


def test_the_words_alone_dont_either():
    found = told("Call Ravi's brother", task="call", name="Ravi's brother")
    assert (found.outcome, found.person, found.could_be) == (Outcome.WHO, None, (RAVI,))


def test_when_they_differ_the_user_is_asked_between_both():
    found = told("Call Ravi", task="call", person=2)
    assert (found.outcome, found.could_be) == (Outcome.WHO, (NANI, RAVI))


def test_a_strangers_name_that_was_corrected_to_one_of_ours_is_asked_about():
    found = told("Call Nani", heard="call Sunita", task="call", person=2, name="Nani")
    assert (found.outcome, found.person, found.could_be) == (Outcome.WHO, None, (NANI,))


@pytest.mark.parametrize(
    ("said", "name"),
    [("Call Ramu", "Rama"), ("रामू को फ़ोन करो", "Rama"), ("Call Rani", "Rano")],
)
def test_a_name_with_another_ending_is_asked_about(said, name):
    one = person(id=31, name=name, relation="friend")
    for text, heard in ((said, ""), (f"Call {name}", said)):
        found = told(text, [one], heard, task="call", person=1)
        assert (found.outcome, found.could_be) == (Outcome.WHO, (one,)), (text, heard)


@pytest.mark.parametrize(
    ("said", "name"),
    [("Call Geetha", "Gita"), ("ഗീതയെ വിളിക്കൂ", "Geeta"), ("పాపకి ఫోన్ చెయ్", "Papa")]
    + [("Call Dad", "Suresh"), ("मम्मी को फ़ोन करो", "Mummy"), ("Call Sunita Aunty", "Sunita Aunty")],
)
def test_the_same_name_spelled_otherwise_is_certain(said, name):
    one = person(id=31, name=name, relation="father")
    assert told(said, [one], said, task="call", person=1).person is one


def asks_about(one, said, heard="", people=None, **filled):
    """Dictate chose them, whatever the words were."""
    people = people or [one]
    found = told(said, people, heard, task="last_time", person=people.index(one) + 1, **filled)
    return found.person is None and found.outcome is Outcome.WHO and one in found.could_be


OTHER_NAMES = [
    ("Aruna", "Arun"), ("Amita", "Amit"), ("Kiran", "Karan"), ("Sudesh", "Suresh"),
    ("Ravina", "Ravi"), ("Manjula", "Manju"), ("Harini", "Hari"), ("Isha", "Isa"),
    ("Dhara", "Dara"), ("Karn", "Karan"), ("அருணாவுக்கு", "Arun"), ("அருணாவை", "Arun"),
    ("अरुणा", "Arun"), ("अरुणाला", "Arun"), ("अमिता", "Amit"), ("किरण", "Karan"),
    ("सुदेश", "Suresh"), ("रवीना", "Ravi"), ("मंजुला", "Manju"), ("कर्ण", "Karan"), ("हर्ष", "Harsha"),
    ("অরুণাকে", "Arun"), ("অমিতার", "Amit"), ("অমিতাকে", "Amit"), ("అరుణకి", "Arun"),
    ("హరిని", "Hari"), ("కిరణ్‌కి", "Karan"), ("ಅರುಣಾಗೆ", "Arun"), ("ಅಮಿತಾಗೆ", "Amit"),
    ("അരുണയെ", "Arun"), ("അമിതയെ", "Amit"), ("કિરણને", "Karan"), ("અમિતાને", "Amit"),
    ("ਅਮਿਤਾ", "Amit"), ("ਕਿਰਨ", "Karan"), ("ଅରୁଣାଙ୍କୁ", "Arun"), ("ଅମିତାଙ୍କୁ", "Amit"),
]  # fmt: skip


@pytest.mark.parametrize(("said", "name"), OTHER_NAMES)
def test_a_name_that_only_sounds_alike_is_asked_about(said, name):
    one = person(id=31, name=name, relation="friend")
    for name_field in (None, said):
        assert asks_about(one, said, said, name=name_field)
        # Dictate knows the names, so it may have "corrected" the text.
        assert asks_about(one, f"Call {name}", said, name=name)
        assert asks_about(one, said, "", name=name_field)


SOMEONE_ELSE = [
    "Call Papa in law", "Call Ravi from the office", "Call Dr. Ravi", "Call the other Ravi",
    "Ravi wale uncle ko phone karo", "छोटे पापा को फ़ोन करो",
    "Call Rohan's mother", "Call the mother of Rohan", "Call Papa's friend", "Papa Rohan",
    "Call her mother", "Call your papa", "Call Sunita aunty", "Call Ravi Sharma",
    "Call Anil Ravi", "Call the friend of Ravi", "Call Rohan about Ravi", "Call Sunita and Ravi",
    "रोहन की मम्मी को कॉल करो", "उसकी मम्मी को कॉल करो", "पापा के दोस्त को कॉल करो",
    "रवि की बहन को फ़ोन करो", "रवि शर्मा को फ़ोन करो", "রোহনের মাকে ফোন করো",
    "রবির বোনকে ফোন করো", "பாப்பாவோட ஃப்ரெண்டுக்கு கால் பண்ணு", "ரோகனோட அம்மாவுக்கு கால் பண்ணு",
    "ரவியோட அக்காவுக்கு கால் பண்ணு", "రోహన్ అమ్మకి కాల్ చెయ్", "రవి చెల్లికి కాల్ చెయ్",
    "ರೋಹನ್ ಅಮ್ಮನಿಗೆ ಕಾಲ್ ಮಾಡು", "ರವಿಯ ತಂಗಿಗೆ ಕಾಲ್ ಮಾಡು", "രോഹന്റെ അമ്മയെ വിളിക്കൂ",
    "രവിയുടെ പെങ്ങളെ വിളിക്കൂ", "रोहनच्या आईला फोन कर", "रवीच्या बहिणीला फोन कर",
    "રોહનની મમ્મીને ફોન કર", "રવિની બહેનને ફોન કર", "ਰੋਹਨ ਦੀ ਮੰਮੀ ਨੂੰ ਫ਼ੋਨ ਕਰੋ",
    "ਰਵੀ ਦੀ ਭੈਣ ਨੂੰ ਫ਼ੋਨ ਕਰੋ", "ରୋହନଙ୍କ ମମ୍ମିଙ୍କୁ କଲ୍ କର", "ରବିଙ୍କ ଭଉଣୀକୁ କଲ୍ କର",
]  # fmt: skip


@pytest.mark.parametrize("said", SOMEONE_ELSE)
def test_someone_elses_mother_or_an_unknown_name_beside_is_asked_about(said):
    """Whoever Dictate chose, with the name it gives, or without one."""
    papa = person(id=14, name="Papa", relation="father")
    meena = person(id=15, name="Meena", relation="aunt")
    people = [MAMMI, papa, RAVI, meena]
    for one in people:
        assert (
            told(said, people, said, task="last_time", person=people.index(one) + 1).person is None
        )


FINE = [
    ("Delete Ravi from the app", "Ravi"), ("Call Ravi in the evening.", "Ravi"),
    ("Call Ravi on the tenth of January", "Ravi"),
    ("Call Ravi", "Ravi"), ("Please call Ravi now", "Ravi"), ("Call my papa", "Papa"),
    ("Remind me to call Ravi on Friday at six", "Ravi"), ("How was Papa last time?", "Papa"),
    ("Talk to Arun today", "Arun"), ("Call Kamla", "कमला"), ("कमला को फ़ोन करो", "Kamla"),
    ("Call Savitha", "Savita"), ("Call Lakshmi", "Laxmi"), ("लक्ष्मी को कॉल करो", "Laxmi"),
    ("संजय को कॉल करो", "Sanjay"), ("कृष्णा को कॉल करो", "Krishna"), ("Call Krishna", "कृष्णा"),
    ("वैशाली से बात करनी है", "Vaishali"), ("मेरी मम्मी को फ़ोन लगाओ", "Mammi"),
    ("रवि जी को फ़ोन करो", "Ravi"), ("रवि के साथ बात करनी है", "Ravi"), ("प्रिया को कॉल करो", "Priya"),
    ("अरुणला कॉल कर", "Arun"), ("मंजूशी बोलायचं आहे", "Manju"), ("রবির সঙ্গে কথা বলব", "Ravi"),
    ("অরুণকে কল করো", "Arun"), ("அருணுக்கு கால் பண்ணு", "Arun"), ("அருணாவுக்கு கால் பண்ணு", "Aruna"),
    ("கீதாவுக்கு போன் பண்ணு", "Geeta"), ("ரவியோட பேசணும்", "Ravi"), ("సవితకి కాల్ చెయ్", "Savita"),
    ("సురేష్‌కి కాల్ చెయ్", "Suresh"), ("ಸುರೇಶನಿಗೆ ಕಾಲ್ ಮಾಡು", "Suresh"),
    ("ರವಿ ಜೊತೆ ಮಾತಾಡಬೇಕು", "Ravi"), ("അരുണിനെ വിളിക്കൂ", "Arun"), ("സുരേഷിനെ വിളിക്കൂ", "Suresh"),
    ("കമലയെ വിളിക്കൂ", "Kamala"), ("અરુણને ફોન કર", "Arun"), ("ਅਮਿਤ ਨੂੰ ਕਾਲ ਕਰੋ", "Amit"),
    ("ଅରୁଣଙ୍କୁ କଲ୍ କର", "Arun"), ("Ravi-க்கு கால் பண்ணு", "Ravi"), ("Raviకి కాల్ చెయ్", "Ravi"),
    ("Call Ravi Kumar", "Ravi Kumar"), ("Call Ravi", "Ravi Kumar"), ("விஜய்க்கு கால் பண்ணு", "Vijay"),
]  # fmt: skip


@pytest.mark.parametrize(("said", "name"), FINE)
def test_the_name_with_a_case_ending_or_an_everyday_word_beside_it_is_certain(said, name):
    one = person(id=31, name=name, relation="father" if name == "Papa" else "friend")
    assert told(said, [one, NANI], said, task="call", person=1).person is one


@pytest.mark.parametrize(
    "said",
    ["நாளைக்கு பத்து மணிக்கு {}க்கு போன் பண்ணு", "നാളെ പത്ത് മണിക്ക് {}യെ വിളിക്കൂ"]
    + ["{}কে ফোন করার কথা মনে করিয়ে দিও", "{}ଙ୍କୁ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇଦିଅ"]
    + ["delete {} from the app"],
)
def test_words_for_a_time_or_a_reminder_are_a_name_only_if_someone_has_it(said):
    papa = person(id=14, name="Papa", relation="father")
    ravi = {"க்": "ரவி", "യെ": "രവി", "কে": "রবি", "ଙ୍": "ରବି"}
    said = said.format(next((name for end, name in ravi.items() if "{}" + end in said), "Ravi"))
    assert told(said, [RAVI, MAMMI, papa], said, task="call", person=1).person is RAVI
    called_that = {"மணிக்கு": "Mani", "മണിക്ക്": "Mani", "মনে": "Mane", "ମନେ": "Mane", "app": "App"}
    name = next(name for word, name in called_that.items() if word in said)
    other = person(id=41, name=name, relation="friend")
    assert told(said, [RAVI, other], said, task="call", person=1).person is None


def test_mani_is_mani_and_asked_about_beside_a_mammi():
    mani = person(id=41, name="Mani", relation="friend")
    for said in ("மணிக்கு போன் பண்ணு", "മണിക്ക് ഫോൺ ചെയ്യൂ", "Call Mani"):
        assert told(said, [mani, RAVI], said, task="call", person=1).person is mani
        for picked in (1, 2):
            assert told(said, [mani, MAMMI], said, task="call", person=picked).person is not MAMMI


@pytest.mark.parametrize("word", ["tai", "ताई", "baba", "बाबा", "mama", "nana", "नाना", "dada"])
def test_a_family_word_with_two_meanings_is_asked_about(word):
    """ "Nana" is a grandfather in Hindi and a father in Telugu."""
    for relation in ("father", "grandfather", "sister", "uncle", "brother"):
        one = person(id=31, name="Shyam", relation=relation)
        assert told(word, [one], word, task="last_time", person=1).person is None


def test_an_unknown_name_is_said_and_never_guessed():
    found = told("Call Sunita", task="call", name="Sunita")
    assert (found.outcome, found.word, found.could_be) == (Outcome.UNKNOWN, "Sunita", ())
    # Only a word that was really said is shown as theirs.
    found = told("Call that one", task="call", name="Sunita")
    assert (found.outcome, found.word) == (Outcome.WHO, None)


AS_WRITTEN_DOWN = [
    ("আমি এখন {রবির} সঙ্গে কথা বলতে চাই।", 3), ("কাল সকাল 10 টায় {রবিকে} ফোন করবো।", 3),
    ("আজ {নানির} সঙ্গে কথা হয়ে গেছে।", 2), ("চারটেয় {রবিকে} ফোন করো", 3),
    ("நான் இப்போ {ரவி} கிட்ட பேசணும்.", 3), ("{ரவி} கூட ஒரு தடவை பேசணும்", 3),
    ("કાલે સવારે 10 વાગે {રવિને} ફોન કરવો છે.", 3), ("{Ravi} ને કોલ કર", 3), ("હવે {રવિ} જોડે વાત કરાવો", 3),
    ("ଆଜି {ନାନୀଙ୍କ} ସହ କଥା ହୋଇଗଲା", 2), ("ସକାଳ 10 ଟାରେ {ରବିକୁ} ଫୋନ୍ କର", 3),
    ("मैंने आज {नानी} से बातें कीं", 2), ("तुरंत {रवि} को फोन लगाइए", 3), ("लगेच {रवी} ला फोन लावा", 3),
    ("ఇవాళ {నాని} తో మాట్లాడాను", 2), ("వెంటనే {రవి} కి కాల్ చెయ్యండి", 3),
    ("ಇವಾಗ {ರವಿ} ಜೊತೆಗೆ ಮಾತಾಡಬೇಕು", 3), ("ഉടനെ {രവി} യെ വിളിക്കാം", 3), ("ਛੇਤੀ {ਰਵੀ} ਨੂੰ ਫੋਨ ਲਾ", 3),
    ("This afternoon {Ravi} please", 3), ("ಇಂದು {ರವಿಗೆ} ಫೋನ್ ಮಾಡು", 3), ("ಇಂದು {ನಾನಿ} ಜೊತೆ ಮಾತಾಡಿದೆ", 2),
]  # fmt: skip


@pytest.mark.parametrize(("said", "who"), AS_WRITTEN_DOWN)
def test_a_plain_sentence_as_speech_is_written_down_is_certain(said, who):
    """Endings as words of their own, other spellings, and the name with its ending. Geeta and Gita
    are there because "கிட்ட" (to) sounds like them."""
    name = said[said.index("{") + 1 : said.index("}")]
    said = said.replace("{", "").replace("}", "")
    people = [*PEOPLE, person(id=15, name="Geeta"), person(id=16, name="Gita")]
    found = told(said, people, said, task="call", person=who, name=name)
    assert found.person is people[who - 1]


@pytest.mark.parametrize(
    "said",
    ["রিটার রবিকে ফোন করো", "রোহনের সঙ্গে রবি কথা বলবে", "রিটার রবির সঙ্গে কথা", "ரோகன் கூட ரவி பேசணும்"]
    + ["ରୀତାର ରବିକୁ ଫୋନ୍ କର", "ਰੋਹਨ ਨਾਲ ਰਵੀ ਨੂੰ ਫ਼ੋਨ ਕਰੋ", "ਕਰਨ ਰਵੀ ਨੂੰ ਫ਼ੋਨ ਕਰੋ", "রবির বোনের সঙ্গে কথা"]
    + ["ரவி கிட்ட ரோகன் கூட ரவி", "રોહન જોડે રવિ વાત કરશે", "ರೋಹನ್ ಮತ್ತೆ ರವಿಗೆ ಫೋನ್ ಮಾಡು"]
    + [
        "রোহন টার রবিকে ফোন করো",
        "দেব রবিকে ফোন করো",
        "Call Amar Ravi",
        "மணி ரவிக்கு கால் பண்ணு",
        "മണി രവിയെ വിളിക്കൂ",
    ],
)
def test_more_everyday_words_never_let_a_stranger_through(said):
    assert told(said, heard=said, task="call", person=3, name="Ravi").person is None


def test_the_name_dictate_gives_has_to_be_only_the_name():
    said = "রবির সঙ্গে কথা বলব"
    assert told(said, heard=said, task="call", person=3, name="রবির").person is RAVI
    said = "রবির বোনের সঙ্গে কথা বলব"
    assert told(said, heard=said, task="call", person=3, name="রবির বোনের").person is None


@pytest.mark.parametrize(
    "said",
    [
        "Take me to Ravi's page",
        "रवि का पेज खोलो",
        "রবির পাতাটা খোলো",
        "ரவியோட பக்கத்தைத் திற",
        "రవి పేజీ తెరువు",
    ]
    + [
        "ರವಿಯ ಪುಟ ತೆರೆ",
        "രവിയുടെ പേജ് തുറക്കൂ",
        "रवीच्या पानावर जा",
        "રવિનું પેજ ખોલ",
        "ਰਵੀ ਦਾ ਪੇਜ ਖੋਲ੍ਹੋ",
        "ରବିଙ୍କ ପେଜ୍ ଖୋଲ",
    ],
)
def test_their_page_is_theirs(said):
    asked = {"task": "open", "page": "person", "person": 3}
    assert told(said, heard=said, **asked).person is RAVI
    for other in (
        "Open Ravi's wife's page",
        "रवि की पत्नी का पेज खोलो",
        "Open Rohan and Ravi's page",
    ):
        assert told(other, heard=other, **asked).person is None


def test_people_called_alike_are_both_offered():
    geeta, gita = person(id=21, name="Geeta"), person(id=22, name="Gita")
    for said in ("Call Geeta", "Call Gita", "গীতাকে ফোন করো"):
        for picked in (3, 4):
            found = told(said, [MAMMI, RAVI, geeta, gita], said, task="call", person=picked)
            assert (found.outcome, found.could_be) == (Outcome.WHO, (geeta, gita))


def test_indu_is_a_name_and_today_is_still_today():
    appa = person(id=14, name="ಅಪ್ಪ", relation="father")
    asked = {"task": "last_time", "person": 1}
    for said, who in (
        ("ಕಳೆದ ಬಾರಿ ಇಂದು ಅಪ್ಪನಿಗೆ ಏನು ಹೇಳಿದರು?", None),
        ("ಕಳೆದ ಬಾರಿ ಅಪ್ಪ ಏನು ಹೇಳಿದರು?", appa),
    ):
        assert told(said, [appa, RAVI], said, **asked).person is who
    said = "ಇಂದು ರವಿಗೆ ಫೋನ್ ಮಾಡು"
    found = told(said, [appa, RAVI], said, task="call", person=2, date="2026-12-26")
    assert (found.task, found.person) == (Task.CALL, RAVI)


def test_an_everyday_word_is_still_someone_with_that_name():
    dev = person(id=21, name="Dev")
    said = "দেব আর রবিকে ফোন করো"
    assert told(said, [RAVI, dev], said, task="call", person=1).person is None


def test_two_people_that_fit_are_asked_about():
    kavi, kavita = person(id=21, name="Kavi"), person(id=22, name="Kavita")
    twins = [person(id=23, name="Geeta"), person(id=24, name="Gita")]
    for said, people in (("Call Kavit", [kavi, kavita]), ("Call Geetha", twins)):
        found = told(said, people, task="call", person=1)
        assert (found.outcome, found.person) == (Outcome.WHO, None)
        assert list(found.could_be) == people
    found = told("Call Mammi and Nani", task="call", person=1, name="Mammi")
    assert (found.outcome, found.could_be) == (Outcome.WHO, (MAMMI, NANI))


def test_someone_who_is_only_in_the_note_isnt_the_one_to_call():
    said = "Call Nani tomorrow and ask about Ravi's exam"
    found = told(said, task="remind", person=2, note="Ravi's exam", date="2026-12-27")
    assert (found.outcome, found.person) == (Outcome.CARD, NANI)


@pytest.mark.parametrize(
    ("said", "note"),
    [
        ("Call Nani and Ravi", "Ravi"), ("Call Nani, Ravi", "Ravi"),
        ("Call Nani and Mammi", "and Mammi"), ("नानी और रवि को कॉल करो", "रवि"),
        ("நானிக்கும் ரவிக்கும் கால் பண்ணு", "ரவி"), ("নানি আর রবিকে কল করো", "রবি"),
        ("નાનીને અને રવિને કૉલ કર", "રવિને"), ("ਨਾਨੀ ਤੇ ਰਵੀ ਨੂੰ ਕਾਲ ਕਰੋ", "ਰਵੀ"),
        ("నానికి, రవికి కాల్ చెయ్", "రవికి"), ("ନାନୀଙ୍କୁ ଆଉ ରବିକୁ କଲ୍ କର", "ରବିକୁ"),
    ],
)  # fmt: skip
def test_a_name_that_dictate_puts_in_the_note_still_counts(said, note):
    found = told(said, heard=said, task="call", person=2, note=note)
    assert (found.outcome, found.person) == (Outcome.WHO, None)


@pytest.mark.parametrize(
    ("said", "note"),
    [
        ("Call Nani and ask about Ravi", "Ravi"), ("Call Nani, ask about Ravi's exam", "Ravi's exam"),
        ("नानी को कॉल करो और रवि की परीक्षा पूछो", "रवि की परीक्षा"),
        ("नानी को कॉल करो और रवि के बारे में पूछो", "रवि के बारे में"),
        ("நானிக்கு கால் பண்ணி ரவியைப் பத்தி கேளு", "ரவியைப் பத்தி"),
    ],
)  # fmt: skip
def test_whom_to_talk_about_isnt_whom_to_call(said, note):
    assert told(said, heard=said, task="call", person=2, note=note).person is NANI


TOLD_BY_SOMEONE = [
    "What did Rohan tell Papa last time?", "Rohan spoke to Papa", "What did Mark tell Papa?",
    "What did Papa and Rohan say?", "ಕಳೆದ ಬಾರಿ ಇಂದು ಪಾಪಾಗೆ ಏನು ಹೇಳಿದರು?", "What did Amar tell Papa last time?", "Amar papa ko kya bola?",
    "What did Abhi tell Papa?", "What did Zara say to Papa?", "अभी ने पापा को क्या कहा?",
    "ज़रा ने पापा को क्या कहा?", "আমার গতবার পাপাকে কী বলেছিল?", "আমার পাপাকে কী বলেছিল?",
    "দেব পাপাকে কী বলেছিল?", "மணி பாப்பாகிட்ட என்ன சொன்னார்?", "பாப்பா மணிக்கு என்ன சொன்னாங்க?",
    "മണി പാപ്പയോട് എന്താണ് പറഞ്ഞത്?", "ਕਰਨ ਨੇ ਪਾਪਾ ਨੂੰ ਕੀ ਕਿਹਾ ਸੀ?", "ଆମର ପାପାଙ୍କୁ କଣ କହିଥିଲେ?", "रोहन ने कल पापा को फ़ोन किया", "शाम ने पापा को क्या कहा?",
    "পাপাকে গতবার রোহন কী বলেছিল?", "রোহন গতবার পাপাকে কী বলেছিল?",
    "போன தடவை ரோகன் நேத்து பாப்பாகிட்ட என்ன சொன்னான்?", "రోహన్ గతసారి పాపాకి ఏం చెప్పాడు?",
    "ರೋಹನ್ ಕಳೆದ ಬಾರಿ ಪಾಪಾಗೆ ಏನು ಹೇಳಿದ?", "രോഹൻ കഴിഞ്ഞ തവണ പാപ്പയോട് എന്താണ് പറഞ്ഞത്?",
    "रोहन मागच्या वेळी पापाला काय म्हणाला?", "રોહને ગઈ વખતે પાપાને શું કહ્યું હતું?",
    "ਰੋਹਨ ਨੇ ਪਿਛਲੀ ਵਾਰ ਪਾਪਾ ਨੂੰ ਕੀ ਕਿਹਾ ਸੀ?", "ରୋହନ ଗତ ଥର ପାପାଙ୍କୁ କ’ଣ କହିଥିଲା?",
]  # fmt: skip


@pytest.mark.parametrize("said", TOLD_BY_SOMEONE)
@pytest.mark.parametrize(
    "asked", [{"task": "last_time"}, {"task": "open", "page": "person"}], ids=["last", "page"]
)
def test_what_opens_at_once_wants_every_word_to_be_plain(said, asked):
    """A recap opens without a press, so "Rohan" may stand nowhere, also only in what was heard."""
    papa = person(id=14, name="Papa", relation="father")
    plain = "How was Papa last time?"
    for spelled, heard, note in ((said, said, None), (plain, said, None), (said, said, "Rohan")):
        found = told(spelled, [papa, NANI], heard, person=1, note=note, **asked)
        assert (found.outcome, found.person) == (Outcome.WHO, None)


@pytest.mark.parametrize(
    ("said", "note"),
    [
        ("What did Papa say last time?", None),
        ("আমার পাপা গতবার কী বলেছিল?", None), ("ଆମର ପାପା ଗତଥର କଣ କହିଥିଲେ?", None),
        ("6 மணிக்கு பாப்பா என்ன சொன்னாங்க?", None), ("6 മണിക്ക് പാപ്പ എന്താണ് പറഞ്ഞത്?", None), ("How was Papa yesterday?", None),
        ("What did Papa tell me about Rohan's exam?", "Rohan's exam"),
        ("What did Papa say about his knee last time?", "his knee"),
        ("What did my papa say in the last call?", None), ("पापा कल कैसे थे?", None),
        ("पिछली बार पापा ने क्या बताया?", None), ("मागच्या वेळी पापा काय म्हणाले?", None),
        ("पिछली बार पापा ने घुटने के बारे में क्या कहा?", "घुटने के"),
    ],
)  # fmt: skip
def test_an_ordinary_question_about_last_time_still_opens(said, note):
    papa = person(id=14, name="Papa", relation="father")
    assert told(said, [papa, NANI], said, task="last_time", person=1, note=note).person is papa


REMINDERS = [
    "রবিবার সন্ধ্যা 6টায় {নানি}কে ফোন করার কথা মনে করিয়ে দিও।", "6:30টায় {নানি}কে ফোন করিয়ে দিও",
    "ରବିବାର ସନ୍ଧ୍ୟା 6ଟାରେ {ନାନୀ}ଙ୍କୁ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇଦିଅ।", "{ନାନୀ}ଙ୍କୁ 6ଟାରେ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇ ଦିଅ",
    "रविवार शाम 6 बजे {नानी} को फ़ोन करना याद दिलाना।", "Remind me on Sunday at 6pm: {Nani}",
    "ஞாயிற்றுக்கிழமை சாயங்காலம் 6 மணிக்கு {நானி}க்கு ஃபோன் பண்ண ஞாபகப்படுத்து.",
    "ఆదివారం సాయంత్రం 6 గంటలకు {నాని}కి ఫోన్ చేయమని గుర్తు చేయి.",
    "ಭಾನುವಾರ ಸಂಜೆ 6 ಗಂಟೆಗೆ {ನಾನಿ}ಗೆ ಫೋನ್ ಮಾಡಲು ನೆನಪಿಸು.",
    "ഞായറാഴ്ച വൈകുന്നേരം 6-ന് {നാനി}യെ വിളിക്കാൻ ഓർമ്മിപ്പിക്കൂ.",
    "रविवारी संध्याकाळी 6 वाजता {नानी}ला फोन करायची आठवण कर।",
    "રવિવારે સાંજે 6 વાગ્યે {નાની}ને ફોન કરવાનું યાદ કરાવજે.",
    "ਐਤਵਾਰ ਸ਼ਾਮ 6 ਵਜੇ {ਨਾਨੀ} ਨੂੰ ਫੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾ ਦੇਣਾ।",
]  # fmt: skip


@pytest.mark.parametrize("said", REMINDERS)
def test_a_reminder_with_the_hour_in_digits_knows_who(said):
    """Dictate writes digits with the ending of the word: "6টায়"."""
    said = said.replace("{", "").replace("}", "")
    asked = {"task": "remind", "person": 2, "date": "2026-12-27", "time": "18:00"}
    found = told(said, heard=said, **asked)
    assert (found.outcome, found.person) == (Outcome.CARD, NANI)


# --- the day that was said

SUNDAYS = [said for said in REMINDERS if "6:30" not in said and "}ଙ୍କୁ 6" not in said]


@pytest.mark.parametrize("said", SUNDAYS)
def test_the_weekday_that_was_said_wins_over_a_wrong_date(said):
    """Live, "રવિવારે" came with Monday's date."""
    said = said.replace("{", "").replace("}", "")
    asked = {"task": "remind", "person": 2, "time": "18:00"}
    for wrong in ("2026-12-28", "2026-12-26", "2027-01-02", None):
        found = told(said, heard=said, date=wrong, **asked)
        assert f"{found.draft.on_date} {found.draft.at_time}" == "2026-12-27 18:00:00"
    for right in ("2026-12-27", "2027-01-03"):  # "the Sunday after" is Dictate's to work out
        assert f"{told(said, heard=said, date=right, **asked).draft.on_date}" == right


@pytest.mark.parametrize("language", list(Language))
def test_every_weekday_in_every_language(language):
    days = numbers._DAYS[language].split()
    for day, spelled in enumerate(days):
        for name in spelled.split("|"):
            assert which_day.weekdays_in(name) == {day}


@pytest.mark.parametrize(
    "said",
    [
        "Remind me to call Nani next Sunday", "Remind me to call Nani, not on Sunday",
        "Remind me to call Nani the Sunday after Christmas", "Remind me to call Nani before Sunday",
        "Remind me to call Nani on Sunday the 3rd", "Remind me to call Nani on Sunday 3/1",
        "Remind me to call Nani in 2 Sundays", "Remind me to call Nani in two Sundays",
        "Remind me to call Nani in 2 more Sundays", "दो रविवार, नानी को फ़ोन करना याद दिलाना",
        "2 રવિવારે નાનીને ફોન કરવાનું યાદ કરાવજે", "రెండు ఆదివారం నానికి ఫోన్ చేయమని గుర్తు చెయ్",
        "Remind me to call Nani tomorrow or on Sunday", "Remind me to call Nani on Saturday",
        "अगले रविवार नानी को फ़ोन करना याद दिलाना", "रविवार तक नानी को फ़ोन करना याद दिलाना",
        "रविवार नहीं, नानी को फ़ोन करना याद दिलाना", "রবিবার নয়, নানিকে ফোন করার কথা মনে করিয়ে দিও",
        "அடுத்த ஞாயிற்றுக்கிழமை நானிக்கு போன் பண்ண ஞாபகப்படுத்து",
        "వచ్చే ఆదివారం నానికి ఫోన్ చేయమని గుర్తు చెయ్", "ಮುಂದಿನ ಭಾನುವಾರ ನಾನಿಗೆ ಫೋನ್ ಮಾಡಲು ನೆನಪಿಸು",
        "അടുത്ത ഞായറാഴ്ച നാനിയെ വിളിക്കാൻ ഓർമ്മിപ്പിക്കൂ", "पुढच्या रविवारी नानीला फोन करायची आठवण कर",
        "આવતા રવિવારે નાનીને ફોન કરવાનું યાદ કરાવજે", "ਅਗਲੇ ਐਤਵਾਰ ਨਾਨੀ ਨੂੰ ਫ਼ੋਨ ਕਰਨਾ ਯਾਦ ਕਰਾ ਦੇਣਾ",
        "ଆସନ୍ତା ରବିବାର ନାନୀଙ୍କୁ ଫୋନ୍ କରିବାକୁ ମନେ ପକାଇଦିଅ",
    ],
)  # fmt: skip
def test_a_day_that_isnt_plain_is_left_open(said):
    """Said on a Saturday, so "Saturday" may be today or in a week."""
    found = told(said, heard=said, task="remind", person=2, date="2026-12-29", time="18:00")
    assert (found.task, found.draft.on_date) == (Task.REMIND, None)
    assert f"{found.draft.at_time}" == "18:00:00"


def test_the_day_is_only_touched_when_one_weekday_was_said():
    asked = {"task": "remind", "person": 2, "date": "2026-12-29"}
    for said in ("Remind me to call Nani on the 29th", "Call Nani on Sunday or on Monday"):
        assert f"{told(said, **asked).draft.on_date}" == "2026-12-29"
    # Every week too, and a day that only what was heard has makes it unclear.
    said = "Remind me to call Nani every Sunday"
    assert f"{told(said, repeat='weekly', **asked).draft.on_date}" == "2026-12-27"
    assert told(said, heard="Remind me to call Nani every Monday", **asked).draft.on_date is None


def test_a_weekday_with_a_wrong_date_is_never_a_call_now():
    for said, day in (("Call Nani on Sunday", "2026-12-27"), ("Call Nani next Sunday", "None")):
        found = told(said, task="call", person=2, date="2026-12-26")
        assert (found.task, f"{found.draft.on_date}") == (Task.REMIND, day)
    said = "Call Nani and ask about Sunday"
    assert told(said, task="call", person=2, note="Sunday", date="2026-12-26").task is Task.CALL


def test_without_a_name_nobody_is_offered():
    found = told("Call someone", task="call")
    assert (found.outcome, found.could_be, found.word) == (Outcome.WHO, (), None)


def test_a_label_in_the_sentence_is_nobody():
    assert tell.people_said("Call P1 now", PEOPLE).everyone == frozenset()


def test_the_practice_person_never_stands_in_the_way_of_a_real_one():
    practice = person(id=1, name="Mummy", is_practice=True)
    assert tell.who_may_be_meant([practice, *PEOPLE]) == PEOPLE
    assert tell.who_may_be_meant([practice, NANI]) == [practice, NANI]


# --- someone who asked us to stop


def test_dictate_hears_nothing_about_someone_who_said_stop():
    papa = person(id=14, name="Papa", relation="father", stopped_at=STOP)
    people = tell.offered([papa, *PEOPLE])
    assert people == PEOPLE and "Papa" not in tell.form_rules(people, NOW)


def test_whoever_said_stop_is_no_choice_for_a_reminder():
    ram = person(id=14, name="Ram", relation="uncle")
    shyam = person(id=15, name="Shyam", relation="uncle", stopped_at=STOP)
    asked = {"task": "remind", "person": 1, "date": "2026-12-27"}
    found = told("Remind me to call uncle", [ram, shyam], **asked)
    assert (found.outcome, found.task, found.could_be) == (Outcome.WHO, Task.REMIND, (ram,))
    found = told(
        "Remind me to call uncle", [shyam, person(id=16, relation="uncle", stopped_at=STOP)]
    )
    assert found.outcome is Outcome.MISSED  # no task
    stopped = [shyam, person(id=16, name="Raj", relation="uncle", stopped_at=STOP)]
    found = told("Remind me to call uncle", stopped, task="remind", date="2026-12-27")
    assert (found.task, found.draft, found.could_be) == (Task.CALL, None, tuple(stopped))


def test_they_are_known_but_never_reminded_of():
    papa = person(id=14, name="Papa", relation="father", stopped_at=STOP)
    for task in ("call", "remind"):
        found = told("Papa, tomorrow", [papa, *PEOPLE], task=task, date="2026-12-27", name="Papa")
        assert (found.task, found.person, found.draft) == (Task.CALL, papa, None)


# --- the tasks


def test_a_call_with_a_time_becomes_a_reminder():
    found = told("Call Mammi at seven in the evening", task="call", person=1, time="19:00")
    assert (found.task, found.draft.person_id, f"{found.draft.at_time}") == (
        Task.REMIND,
        MAMMI.id,
        "19:00:00",
    )
    assert told("Call Mammi today", task="call", person=1, date="2026-12-26").task is Task.CALL
    assert told("Call Mammi every day", task="call", person=1, repeat="daily").task is Task.REMIND


def test_a_reminder_for_an_unknown_name_opens_the_form_without_one():
    found = told("Remind me to call Sunita tomorrow", task="remind", name="Sunita")
    assert (found.outcome, found.person, found.word) == (Outcome.CARD, None, "Sunita")
    assert found.draft.person_id is None


def test_a_reminder_never_has_a_person_that_isnt_certain():
    found = told("Remind me to call Ravi", task="remind", person=2)
    assert found.outcome is Outcome.WHO
    assert found.draft.person_id is None


def test_tasks_without_a_person():
    assert told("Who should I call today?", task="suggest", person=1).person is None
    assert told("What can you do?", task="help").outcome is Outcome.CARD
    found = told("Not today", task="not_today")
    assert (found.outcome, found.person) == (Outcome.CARD, None)
    assert told("Not Sunita today", task="not_today", name="Sunita").outcome is Outcome.UNKNOWN


@pytest.mark.parametrize("task", ["last_time", "talked"])
def test_these_need_to_know_who(task):
    assert told("Nani", task=task, person=2).person is NANI
    assert told("What was it?", task=task).outcome is Outcome.WHO


def test_only_pages_on_the_list_open():
    assert told("Open the calendar", task="open", page="calendar").page is Page.CALENDAR
    assert told("Open Nani", task="open", page="person", person=2).person is NANI
    for page in (None, "/api/me", "admin", 3):
        assert told("Open it", task="open", page=page).outcome is Outcome.MISSED


@pytest.mark.parametrize("task", [None, "transfer_money", "delete", 7, ["call"], {}])
def test_anything_that_isnt_on_the_list_does_nothing(task):
    assert told("Send Nani 500 rupees", task=task, person=2) == tell.Understood(Outcome.MISSED)


def test_money_is_answered_plainly():
    found = told("Send Nani 500 rupees", task="money", person=2, name="Nani")
    assert found == tell.Understood(Outcome.NOT_HERE)
    assert '"money"' in tell.form_rules(PEOPLE, NOW)


@pytest.mark.parametrize("broken", [None, "", "{", "[]", "3", '"call"'])
def test_a_broken_form_does_nothing(broken):
    found = tell.understand(broken, "Call Nani", "", PEOPLE, NOW)
    assert found == tell.Understood(Outcome.MISSED)


def test_two_things_at_once_are_asked_for_one_by_one():
    found = told("Call Nani and open the calendar", several=True, task="call", person=2)
    assert found == tell.Understood(Outcome.ONE_THING)


@pytest.mark.parametrize("task", list(tell.BY_HAND))
def test_what_is_never_done_by_voice_only_gives_a_page(task):
    found = told("Nani", task=task, person=2, name="Nani")
    assert (found.outcome, found.task, found.draft) == (Outcome.BY_HAND, None, None)
    assert found.page in (Page.PERSON, Page.VOICE, Page.SETTINGS)
    assert (found.person is NANI) == (found.page is Page.PERSON)
    if found.page is Page.PERSON:  # without a clear name, they choose there
        assert told("Delete them", task=task).page is Page.PEOPLE


def test_no_task_on_the_list_is_one_that_is_never_done_by_voice():
    assert not set(tell.BY_HAND) & set(Task)
    rules = tell.form_rules(PEOPLE, NOW)
    alone = [one for one in Task if one not in (Task.MOVE, Task.DROP)]
    assert all(f'"{one}"' in rules for one in [*alone, *tell.BY_HAND, *Page])
    # The other two are only for a conversation. Without it the form doesn't know them.
    assert not any(word in rules for word in ('"move"', '"drop"', '"second"'))
    talks = tell.form_rules(PEOPLE, NOW, tasks=talk.TASKS, second=talk.SECOND)
    assert all(f'"{one}"' in talks for one in [*Task, *tell.BY_HAND, *Page, "second"])


def test_the_reminders_form_is_asked_for_in_the_same_words():
    [key] = [one for one in reminders.form_rules(PEOPLE, NOW).split("\n") if '"date"' in one]
    assert key in tell.form_rules(PEOPLE, NOW)


# --- danger


def test_danger_is_the_same_question_and_threshold_as_on_calls():
    on_calls = decisions.questions(State.OPENING, Language.HINDI)["emergency"]
    assert tell.DANGER == {"emergency": on_calls}
    assert tell.in_danger({"emergency": {"noul": decisions.EMERGENCY}}, None) is True
    assert tell.in_danger({"emergency": {"noul": decisions.EMERGENCY - 0.01}}, None) is False


def test_if_the_check_fails_the_form_can_still_say_so_but_never_that_all_is_well():
    assert tell.in_danger(None, form(danger=True)) is True
    assert tell.in_danger(None, form(danger=False)) is None
    assert tell.in_danger(None, None) is None


def test_if_only_the_form_sees_danger_112_stands_beside_the_card():
    calm = {"emergency": {"noul": 0.1}}
    assert tell.in_danger(calm, form(danger=True)) is None
    assert tell.in_danger(calm, form(danger=False)) is False


# --- the route


@pytest.fixture
def elephant(monkeypatch, client, database):  # noqa: F811
    """It is on, and nothing outside is reached. Any write to the database fails the test."""
    monkeypatch.setenv("TELL", "1")
    seen = {"client": client, "database": database, "people": PEOPLE, "asked": [], "checked": []}
    seen |= {"written": dictate.Written("Call Nani", False, form(task="call", person=2))}
    seen["danger"] = {"emergency": {"noul": 0.0}}

    async def people_of(_user_id):
        return [(one, []) for one in seen["people"]]

    async def write_down(_clip, names, rules=None):
        seen["asked"].append((names, rules))
        if isinstance(seen["written"], Exception):
            raise seen["written"]
        return seen["written"]

    async def ask_safely(_timeout, _sarvam, questions, state):
        seen["checked"].append((questions, state))
        return seen["danger"]

    async def _send(*given, **_values):
        raise AssertionError(f"the database was used: {given}")

    monkeypatch.setattr(store, "people_of", people_of)
    monkeypatch.setattr(store, "_send", _send)
    monkeypatch.setattr(dictate, "write_down", write_down)
    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(voice, "client", lambda: None)
    monkeypatch.setattr(module, "why_not_call", lambda _person, _now: None)
    return seen


def say(elephant, text=None, **filled):
    if text is not None:
        elephant["written"] = dictate.Written(text, False, form(**filled))
    return elephant["client"].post(ELEPHANT, content=wav(2))


def test_it_is_off_unless_switched_on(elephant, monkeypatch):
    assert elephant["client"].get("/api/me").json()["can_tell"] is True
    for value in ("", "0", "true"):
        monkeypatch.setenv("TELL", value)
        assert say(elephant).status_code == 404
        assert elephant["client"].get("/api/me").json()["can_tell"] is False
    assert elephant["asked"] == []


def card(answer) -> dict:
    """Without the user's own words, which go back to them (`test_elephant.py`)."""
    found = answer.json()
    found.pop("told")
    return found


def test_a_card_has_no_more_than_it_needs(elephant):
    assert card(say(elephant)) == {
        "outcome": "card",
        "checked": True,
        "task": "call",
        "person": {"id": NANI.id, "name": "Nani", "connected": False},
    }
    assert card(say(elephant, "What did Nani say?", task="last_time", person=2)) == {
        "outcome": "card",
        "checked": True,
        "task": "last_time",
        "person": {"id": NANI.id, "name": "Nani"},
    }


def test_someone_who_said_stop_cannot_be_called_this_way(elephant, monkeypatch):
    monkeypatch.undo()
    papa = person(id=14, name="Papa", relation="father", stopped_at=STOP)
    found = module.card_for(told("Call Papa", [papa], task="call"), "Call Papa", checked=True)
    assert found.person.cannot_ring == "stopped"


def test_nobody_learns_the_hours_of_someone_with_an_account(elephant, monkeypatch):
    outside = lambda _person, _now: module.Refusal.OUTSIDE_HOURS
    monkeypatch.setattr(module, "why_not_call", outside)
    assert say(elephant).json()["person"]["cannot_ring"] == "outside_hours"
    elephant["people"] = [MAMMI, person(id=12, name="Nani", linked_user_id=5)]
    assert "cannot_ring" not in say(elephant).json()["person"]


def test_a_reminder_comes_back_as_a_form_and_isnt_saved(elephant):
    said = "Remind me to call Nani, ask about her knee"
    found = say(elephant, said, task="remind", person=2, time="18:00", note="her knee").json()
    draft = found["draft"]
    assert (draft["person_id"], draft["time"], draft["note"]) == (NANI.id, "18:00", "her knee")
    assert found["said"] == said


def test_a_choice_shows_who_is_who(elephant):
    found = say(elephant, "Call Ravi", task="call", person=2).json()
    assert [one["relation"] for one in found["could_be"]] == ["grandmother", "friend"]
    assert "person" not in found


def test_danger_shows_112_and_nothing_else(elephant):
    elephant["danger"] = {"emergency": {"noul": 0.9}}
    found = say(elephant, "Nani fell and isn't waking up, call her", task="call", person=2)
    assert found.json() == {"outcome": "danger", "checked": True}
    [(questions, state)] = elephant["checked"]
    assert questions is tell.DANGER
    assert state["person_replied"] == "Nani fell and isn't waking up, call her"


def test_if_danger_cant_be_checked_the_task_goes_on_and_the_screen_knows(elephant):
    elephant["danger"] = None
    found = say(elephant).json()
    assert (found["outcome"], found["checked"]) == ("card", False)
    found = say(elephant, "She isn't breathing", danger=True).json()
    assert found["outcome"] == "danger"


def test_there_is_a_daily_limit_for_accounts_too(elephant, monkeypatch):
    asked = []

    async def use(kind, _user):
        asked.append(kind)
        return limits.TooMany.YOURS

    monkeypatch.setattr(store, "use", use)
    elephant["database"]["user"] = store.User(2, "रोहन", auth_user_id="kept")
    assert say(elephant).status_code == 429
    assert asked == [limits.Kind.TELL] and elephant["asked"] == []
    each, everyone = limits.a_day(limits.Kind.TELL)
    assert 0 < each < everyone


def test_silence_and_bad_clips_are_refused(elephant):
    assert say(elephant, "").json()["code"] == "silent"
    for clip, code in ((b"nothing", "unreadable"), (wav(0.2), "length"), (wav(31), "length")):
        answer = elephant["client"].post(ELEPHANT, content=clip)
        assert (answer.status_code, answer.json()["code"]) == (422, code)
    assert len(elephant["asked"]) == 1


def test_what_was_said_is_in_no_log_and_no_error(elephant, caplog, capsys, tmp_path, monkeypatch):
    caplog.set_level(logging.DEBUG)
    secret = "Xylophone"
    say(elephant, f"Tell Nani {secret}", task=secret, name=secret, note=secret)
    elephant["danger"] = None
    say(elephant, f"Call {secret}", task="call", name=secret)
    elephant["written"] = httpx.ReadTimeout(secret)
    failed = say(elephant)
    assert failed.status_code == 502 and secret not in failed.text
    out = capsys.readouterr()
    assert secret not in caplog.text + out.out + out.err


def test_the_module_can_neither_save_nor_call_nor_log():
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "logg" not in Path(listener.__file__).read_text(encoding="utf-8").split('"""')[2]
    assert "import logging" not in source and "print(" not in source
    assert [line for line in source.split("\n") if re.search(r"\bstore\.(?!User)", line)] == [
        "        for one in await store.reminders_of(user.id)",  # only read
        "    everyone = [person for person, _ in await store.people_of(user.id)]",  # spoken
        "    everyone = [person for person, _ in await store.people_of(user.id)]",  # typed
    ]


# --- typed, by someone who can't speak just now


class Fills:
    """Sarvam 105B, which fills in the form for a typed sentence."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []
        self.chat = self

    async def completions(self, **request):
        self.asked.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        message = SimpleNamespace(content=self.answer)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _tomorrow() -> str:
    return f"{datetime.now(NOW.tzinfo) + timedelta(days=1):%Y-%m-%d}"


def type_it(elephant, monkeypatch, text, answer=None, **filled):
    model = Fills(answer or form(**filled))
    monkeypatch.setattr(voice, "client", lambda: model)
    elephant["model"] = model
    return elephant["client"].post(f"{TYPED}&follows=done", json={"said": text})


TYPED = ELEPHANT.replace("/tell?", "/tell/typed?")


def test_what_is_typed_gives_the_same_card(elephant, monkeypatch):
    found = type_it(elephant, monkeypatch, "Call Nani", task="call", person=2)
    assert card(found) == card(say(elephant, "Call Nani", task="call", person=2))
    [asked] = elephant["model"].asked
    rules, said = (one["content"] for one in asked["messages"])
    assert said == "Call Nani" and "2 = Nani" in rules
    # The form asks for exactly the keys that the schema has.
    assert set(listener.FORM["required"]) == set(re.findall(r'^  "(\w+)":', rules, re.MULTILINE))


def test_nothing_typed_is_done_without_a_press(elephant, monkeypatch):
    for name in ("TELL_SPEAKS", "TELL_STAYS", "TELL_TALKS"):
        monkeypatch.setenv(name, "1")
    said, date = "Remind me to call Nani tomorrow at 6 pm", _tomorrow()
    filled = {"task": "remind", "person": 2, "name": "Nani", "date": date, "time": "18:00"}
    assert say(elephant, said, **filled).json()["at_once"] is True
    found = type_it(elephant, monkeypatch, said, **filled).json()
    assert (found["task"], found["draft"]["date"]) == ("remind", date)
    assert "at_once" not in found
    undo = type_it(elephant, monkeypatch, "Undo that", task="drop").json()
    assert undo["outcome"] == "missed" and "at_once" not in undo


def test_danger_is_found_in_what_is_typed_also_without_a_form(elephant, monkeypatch):
    elephant["danger"] = {"emergency": {"noul": 0.9}}
    said = "Nani fell and isn't waking up"
    for answer in (form(task="call", person=2), TimeoutError(), "not a form"):
        found = type_it(elephant, monkeypatch, said, answer)
        assert found.json() == {"outcome": "danger", "checked": True}
    elephant["danger"] = None  # nobody could tell
    assert type_it(elephant, monkeypatch, said, TimeoutError()).json()["checked"] is False


def test_typing_is_off_with_him_and_takes_no_long_text(elephant, monkeypatch):
    for text in ("", "   ", "a" * 501):
        assert type_it(elephant, monkeypatch, text, task="call").status_code == 422
    monkeypatch.setenv("TELL", "")
    assert type_it(elephant, monkeypatch, "Call Nani", task="call", person=2).status_code == 404
    assert elephant["model"].asked == []


def test_a_busy_service_is_asked_once_more(monkeypatch):
    monkeypatch.setattr(dictate, "RETRY_AFTER", 0)
    busy, broken = ApiError(status_code=429), ApiError(status_code=400)
    for error, tries in ((busy, 2), (broken, 1), (httpx.ReadTimeout("late"), 1)):
        model = Fills(error)
        assert asyncio.run(listener.fill_in(model, "Call Nani", "rules")) is None
        assert len(model.asked) == tries
