"""Telling the elephant what to do: plain code decides, and nothing happens without a press."""

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from elefonto import store
from elefonto.api import tell as module
from elefonto.core import decisions, limits, reminders, tell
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


def test_an_unknown_name_is_said_and_never_guessed():
    found = told("Call Sunita", task="call", name="Sunita")
    assert (found.outcome, found.word, found.could_be) == (Outcome.UNKNOWN, "Sunita", ())
    # Only a word that was really said is shown as theirs.
    found = told("Call that one", task="call", name="Sunita")
    assert (found.outcome, found.word) == (Outcome.WHO, None)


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
    assert all(f'"{one}"' in rules for one in [*Task, *tell.BY_HAND, *Page])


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


def test_a_card_has_no_more_than_it_needs(elephant):
    assert say(elephant).json() == {
        "outcome": "card",
        "checked": True,
        "task": "call",
        "person": {"id": NANI.id, "name": "Nani", "connected": False},
    }
    assert say(elephant, "What did Nani say?", task="last_time", person=2).json() == {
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
    assert [line for line in source.split("\n") if "store." in line] == [
        "    people = tell.who_may_be_meant([person for person, _ in await store.people_of(user.id)])"
    ]
