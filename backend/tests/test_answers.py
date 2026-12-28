"""The elephant answers aloud: only fixed lines, only what is so, and a call needs a clear yes."""

import base64
import logging
import re
from asyncio import run
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from elefonto import store
from elefonto.api import answers as module
from elefonto.api import tell as telling
from elefonto.core import answers, at_once, limits, tell
from elefonto.core.language import Language
from elefonto.core.words import CALL_WORDS
from elefonto.core.words.shape import Answer
from elefonto.sarvam import dictate, voice
from elefonto.sarvam import tell as listener

from .test_api import client, database  # noqa: F401
from .test_lines import SCRIPTS, every_language
from .test_rules import person
from .test_tell import MAMMI, NANI, NOW, PEOPLE, elephant, form, say  # noqa: F401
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
        words.tomorrow in sunday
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
    + [("haan ji", "hi"), ("हाँ", "te")],
)
def test_a_clear_yes(said, language):
    assert answers.is_yes([said, said], MAMMI, Language(language))


@pytest.mark.parametrize(
    "said",
    ["", "No", "Okay", "Hmm", "Yes, but later", "Yes no", "No yes", "Yes, call Papa", "Call"]
    + ["Yes?", "Yes, tomorrow", "Yesterday", "Don't call", "Yes, don't call her", "I said yes"]
    + ["हाँ नहीं", "नहीं", "हाँ, कल करना", "ठीक है", "मत करो", "हाँ पापा को", "Not sure", "Sure not"]
    + ["Mammi", "जी", "Yes she fell down", "Is that a yes", "வேண்டாம்", "সরি", "அப்புறம் ஆமா"],
)
def test_anything_else_is_no_yes(said):
    for language in Language:
        assert not answers.is_yes([said], MAMMI, language), language
        assert not answers.is_yes(["Yes", said] if said else [], MAMMI, language)


# --- what is done without a press

EVENING = {"task": "remind", "person": 1, "date": "2026-12-27", "time": "18:00"}
IN_EVENING = EVENING | {"part_of_day": "evening"}


def may(said, heard="", people=PEOPLE, **filled):
    found = tell.understand(form(**filled), said, heard, people, NOW)
    return at_once.may_do(found, form(**filled), said, heard, people, NOW)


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
    + ["Not Sunita today", "Never call Mammi", "Not today or tomorrow"],
)
def test_other_words_beside_not_today_are_asked_about(said):
    assert not may(said, said, task="not_today", name="Sunita" if "Sunita" in said else None)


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


def test_a_certain_card_may_be_done_at_once(aloud):
    filled = tomorrow() | {"part_of_day": "evening"}
    assert aloud["client"].get("/api/me").json()["tell_speaks"] is True
    assert say(aloud, CERTAIN, **filled).json()["at_once"] is True
    assert say(aloud, "Not today", task="not_today").json()["at_once"] is True
    assert "at_once" not in say(aloud, "Call Nani", task="call", person=2).json()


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
    assert reply(aloud, "Okay") == {"answer": "unclear", "checked": True}
    assert reply(aloud, "Yes", "yes but later") == {"answer": "unclear", "checked": True}
    assert reply(aloud, "") == {"answer": "silent", "checked": True}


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
    assert both.one.post(where).status_code == 204
    assert both.mine["snoozed_until"]
    assert both.one.post("/api/tell/line", json=said).json() == {"text": "Done. Not Nani today."}
    assert both.one.delete(where).status_code == 204
    assert both.mine["snoozed_until"] is None
    assert both.one.post("/api/tell/line", json=said).status_code == 409
