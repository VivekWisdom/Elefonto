"""A conversation with the elephant: what a sentence means after the one before."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from elefonto import store
from elefonto.api import tell as module
from elefonto.core import talk, tell
from elefonto.core.language import Language
from elefonto.core.reminders import Reminder, Repeat
from elefonto.core.tell import Outcome, Task, Understood
from elefonto.sarvam import dictate
from elefonto.sarvam import tell as listener

from .test_api import client, database  # noqa: F401
from .test_lines import every_language
from .test_tell import ELEPHANT, MAMMI, NANI, NOW, PEOPLE, RAVI, elephant, form  # noqa: F401
from .test_voice import wav

SUNDAY = date(2026, 12, 27)
SAVED = Reminder(7, NANI.id, SUNDAY, time(18), "Asia/Kolkata", None, None, NOW)


def moves(said: str, at=time(19), on=SUNDAY, old=SAVED, heard: str | None = None) -> bool:
    return talk.may_move((said, heard or said), old, on, at, NOW)


# --- "no, make it seven"

# Seven instead of six, and Monday instead of Sunday.
LATER = {
    Language.ENGLISH: ["No, make it seven", "Make it 7 PM", "Change it to 7:00", "At 7 please"],
    Language.HINDI: ["नहीं, सात बजे कर दो", "शाम को 7 बजे", "इसे 7 बजे कर दीजिए"],
    Language.MARATHI: ["नको, सात वाजता कर", "संध्याकाळी 7 वाजता"],
    Language.BENGALI: ["না, সাতটায় করো", "সন্ধ্যায় 7 টায় করে দাও"],
    Language.TAMIL: ["இல்ல, ஏழு மணிக்கு மாத்துங்க", "மாலை 7 மணிக்கு"],
    Language.TELUGU: ["కాదు, ఏడు గంటలకు మార్చండి", "సాయంత్రం 7 గంటలకు"],
    Language.KANNADA: ["ಇಲ್ಲ, ಏಳು ಗಂಟೆಗೆ ಮಾಡಿ", "ಸಂಜೆ 7 ಗಂಟೆಗೆ"],
    Language.MALAYALAM: ["അല്ല, ഏഴ് മണിക്ക് ആക്കൂ", "വൈകുന്നേരം 7 മണിക്ക്"],
    Language.GUJARATI: ["ના, સાત વાગ્યે કરો", "સાંજે 7 વાગ્યે"],
    Language.PUNJABI: ["ਨਹੀਂ, ਸੱਤ ਵਜੇ ਕਰ ਦਿਓ", "ਸ਼ਾਮ 7 ਵਜੇ"],
    Language.ODIA: ["ନା, ସାତ ଟାରେ କରନ୍ତୁ", "ସନ୍ଧ୍ୟାରେ 7 ଟାରେ"],
}
MONDAY = {
    Language.ENGLISH: "No, on Monday",
    Language.HINDI: "नहीं, सोमवार को",
    Language.MARATHI: "नाही, सोमवारी",
    Language.BENGALI: "না, সোমবার করো",
    Language.TAMIL: "இல்ல, திங்கட்கிழமை",
    Language.TELUGU: "కాదు, సోమవారం",
    Language.KANNADA: "ಇಲ್ಲ, ಸೋಮವಾರ",
    Language.MALAYALAM: "അല്ല, തിങ്കളാഴ്ച",
    Language.GUJARATI: "ના, સોમવારે",
    Language.PUNJABI: "ਨਹੀਂ, ਸੋਮਵਾਰ ਨੂੰ",
    Language.ODIA: "ନା, ସୋମବାର",
}


@every_language
def test_a_plain_correction_is_done_at_once(language):
    for said in LATER[language]:
        assert moves(said), said
    assert moves(MONDAY[language], time(18), date(2026, 12, 28)), MONDAY[language]


@every_language
def test_only_if_the_form_has_just_what_was_said(language):
    for said in LATER[language]:
        assert (
            not moves(said, time(8)) and not moves(said, time(7)) and not moves(said, time(19, 30))
        )
        assert not moves(said, on=date(2026, 12, 28)), said  # another day, which nobody said
    assert not moves(MONDAY[language], time(18), date(2026, 12, 29))
    assert not moves(MONDAY[language], time(19), date(2026, 12, 28))  # another time


@pytest.mark.parametrize(
    "said",
    [
        "Not at seven",
        "Not seven",
        "Make it seven?",
        "Seven or eight",
        "Seven, no eight",
        "Half seven",
    ]
    + ["Make it seven for Ravi", "Make it seven every day", "She sleeps at seven", "Maybe seven"]
    + ["Make it seven and call Ravi", "In the evening", "Make it later", "It was seven", "7 to 8"]
    + ["सात बजे नहीं", "सात बजे मत करो", "साढ़े सात बजे", "सात बजे थी", "क्या सात बजे?"],
)
def test_whatever_else_is_said_is_asked(said):
    assert not moves(said)


def test_what_was_heard_has_to_agree():
    assert moves("Make it 7", heard="make it seven")
    assert not moves("Make it 7", heard="make it eleven")
    assert not talk.may_move(("", ""), SAVED, SUNDAY, time(19), NOW)


def test_some_reminders_are_always_asked_about():
    weekly = Reminder(7, NANI.id, SUNDAY, time(18), "Asia/Kolkata", None, Repeat.WEEKLY, NOW)
    any_time = Reminder(7, NANI.id, SUNDAY, None, "Asia/Kolkata", None, None, NOW)
    assert not moves("Make it 7 PM", old=weekly) and not moves("Make it 7 PM", old=any_time)
    assert not moves("Make it 3 AM", at=time(3))
    today = Reminder(7, NANI.id, NOW.date(), time(12), "Asia/Kolkata", None, None, NOW)
    assert moves("Make it 1 PM", time(13), NOW.date(), today)
    assert not moves("Make it 10 AM", time(10), NOW.date(), today)  # that is over


@pytest.mark.parametrize(
    ("said", "filled", "old", "comes"),
    [
        ("Make it seven", time(7), time(18), time(19)),
        ("Make it seven", time(19), time(9), time(7)),
        ("Make it 7 AM", time(7), time(18), time(7)),
        ("Make it 7am", time(7), time(18), time(7)),
        ("सुबह 7 बजे", time(7), time(18), time(7)),
        ("Make it 19:00", time(19), time(9), time(19)),
        ("Make it twelve", time(12), time(18), time(12)),
        ("Make it seven", time(7), None, time(7)),
        ("On Monday", None, time(18), time(18)),
    ],
)
def test_the_half_of_the_day_stays_unless_they_say_it(said, filled, old, comes):
    draft = tell.Draft(at_time=filled)
    found = tell.Understood(Outcome.CARD, Task.MOVE, draft=draft)
    assert talk.new_time(found, form(), (said, said), old) == comes


# --- "undo that"

UNDO = {
    Language.ENGLISH: "No, undo that",
    Language.HINDI: "रद्द कर दो",
    Language.MARATHI: "रद्द करा",
    Language.BENGALI: "বাতিল করো",
    Language.TAMIL: "கேன்சல் பண்ணுங்க",
    Language.TELUGU: "రద్దు చేయండి",
    Language.KANNADA: "ರದ್ದು ಮಾಡಿ",
    Language.MALAYALAM: "റദ്ദാക്കൂ",
    Language.GUJARATI: "રદ કરો",
    Language.PUNJABI: "ਰੱਦ ਕਰੋ",
    Language.ODIA: "ବାତିଲ କରନ୍ତୁ",
}


@every_language
def test_undo_is_only_that(language):
    said = UNDO[language]
    assert talk.takes_back((said, said))
    assert not talk.takes_back((said, "something else"))
    assert not talk.takes_back((f"{said} Mammi", f"{said} Mammi"))
    assert not talk.takes_back((f"{said}?", f"{said}?"))


@pytest.mark.parametrize("said", ["Don't undo that", "Undo everything", "Delete Ravi", "", "No"])
def test_what_isnt_an_undo(said):
    assert not talk.takes_back((said, said))


# --- two things at once


def two(said, first, second, heard=None, one=None, other=None):
    one, other = one or {"task": "open", "page": "calendar"}, other or {"task": "suggest"}
    filled = form(several=True, first_words=first, second_words=second, second=other, **one)
    return talk.two_parts(filled, said, said if heard is None else heard)


def test_two_things_are_told_apart():
    said = "Open the calendar, and then call Nani."
    first, second = two(
        said, "Open the calendar", "call Nani", "open the calendar and then call naani"
    )
    assert (first.said, first.heard) == ("Open the calendar", "open the calendar")
    assert (second.said, second.heard) == ("call Nani", "call naani")
    first, second = two("मम्मी को फ़ोन लगाओ और कैलेंडर खोलो", "मम्मी को फ़ोन लगाओ", "कैलेंडर खोलो")
    assert (first.said, second.said) == ("मम्मी को फ़ोन लगाओ", "कैलेंडर खोलो")


def test_they_arent_where_a_word_belongs_to_neither():
    assert two("Open the calendar unless you call Nani", "Open the calendar", "call Nani") is None
    assert two("Don't open the calendar and call Nani", "open the calendar", "call Nani") is None
    assert two("Open the calendar and call Nani", "Open the calendar", "ring Nani") is None
    assert two("Open the calendar and call Nani", "call Nani", "Open the calendar") is None
    assert talk.two_parts(form(several=True), "Open the calendar and call Nani", "") is None
    assert talk.two_parts(None, "Open the calendar and call Nani", "") is None


def test_where_the_words_as_heard_cant_be_cut_both_keep_all_of_them():
    first, second = two("Open the calendar and call Nani", "Open the calendar", "call Nani", "xyz")
    assert (first.heard, second.heard) == ("xyz", "xyz")


def decided(said, follows=None, talks=True, danger=0.0, heard=None, **filled):
    written = dictate.Written(said, False, form(**filled), said if heard is None else heard)
    answers = {"emergency": {"noul": danger}}
    return listener.decide(
        written, answers, PEOPLE, NOW, Language.ENGLISH, alone=True, talks=talks, follows=follows
    )


BOTH = {
    "several": True,
    "first_words": "Call Mammi",
    "second_words": "remind me to call Nani tomorrow at 6 PM",
    "task": "call",
    "person": 1,
    "second": {"task": "remind", "person": 2, "date": "2026-12-27", "time": "18:00"},
}


def test_each_is_judged_by_itself_and_a_call_comes_last():
    said = "Call Mammi and remind me to call Nani tomorrow at 6 PM"
    found = decided(said, **BOTH)
    assert (found.found.task, found.found.person, found.at_once) == (Task.REMIND, NANI, True)
    assert (found.then.found.task, found.then.found.person) == (Task.CALL, MAMMI)
    assert not found.then.at_once and found.said == said
    # A name in the wrong half makes nobody certain.
    wrong = BOTH | {"person": 3}
    assert decided(said, **wrong).then.found.outcome is Outcome.WHO


def test_without_a_conversation_two_things_are_still_one_too_many():
    said = "Call Mammi and remind me to call Nani tomorrow at 6 PM"
    found = decided(said, talks=False, **BOTH)
    assert found.found.outcome is Outcome.ONE_THING and found.then is None
    for task in ("move", "drop"):
        assert decided("Undo that", talks=False, task=task).found.outcome is Outcome.MISSED


def test_danger_comes_before_both():
    found = decided("Call Mammi and she fell down", danger=0.99, **BOTH)
    assert found.found.outcome is Outcome.DANGER and found.then is None


# --- what it is about


def test_beside_a_reminder_a_time_alone_is_about_that_one():
    for follows in talk.Follows:
        found = decided("Call her at seven instead", follows, task="call", time="19:00")
        assert found.found.task is Task.MOVE
    assert decided("Call her at seven", task="call", time="19:00").found.task is Task.REMIND
    named = decided("Call Ravi at seven", talk.Follows.DONE, task="call", time="19:00", person=3)
    assert named.found.task is Task.REMIND  # someone else, so it is a new one


def test_beside_an_open_form_a_name_or_a_time_alone_fills_it_in():
    found = decided("Ravi", talk.Follows.FORM, person=3, name="Ravi").found
    assert (found.task, found.person) == (Task.MOVE, RAVI)
    assert decided("At seven", talk.Follows.FORM, time="19:00").found.draft.at_time == time(19)
    assert decided("Ravi", talk.Follows.DONE, person=3, name="Ravi").found.outcome is Outcome.MISSED
    assert decided("Well", talk.Follows.FORM).found.outcome is Outcome.MISSED


def test_which_reminder_is_never_guessed():
    hers, also = SAVED, Reminder(8, NANI.id, SUNDAY, time(9), "Asia/Kolkata", None, None, NOW)
    his = Reminder(9, RAVI.id, SUNDAY, time(9), "Asia/Kolkata", None, None, NOW)

    def which(person, reminders, last=None):
        found = tell.Understood(Outcome.CARD, Task.MOVE, person)
        one = talk.which(found, [(each, SUNDAY) for each in reminders], last)
        return one and one[0].id

    assert which(NANI, [hers, his]) == 7
    assert which(NANI, [hers, also, his]) is None
    assert which(NANI, [hers, also, his], last=8) == 8
    assert which(RAVI, [hers, his], last=7) == 9  # they named someone else
    assert which(None, [hers, his]) is None and which(None, [hers, his], last=9) == 9
    assert which(MAMMI, [hers, his]) is None


# --- the card


@pytest.fixture
def talking(elephant, monkeypatch):  # noqa: F811
    for name in ("TELL_SPEAKS", "TELL_STAYS", "TELL_TALKS"):
        monkeypatch.setenv(name, "1")
    day = (datetime.now(NOW.tzinfo) + timedelta(days=2)).date()
    set_at = datetime.now(UTC) - timedelta(minutes=1)
    elephant["day"] = day
    elephant["mine"] = [Reminder(7, NANI.id, day, time(18), "Asia/Kolkata", "Roses", None, set_at)]

    async def reminders_of(_user_id, reminder_id=None):
        return [one for one in elephant["mine"] if reminder_id in (None, one.id)]

    monkeypatch.setattr(store, "reminders_of", reminders_of)
    return elephant


def say(talking, said, follows="", **filled):
    talking["written"] = dictate.Written(said, False, form(**filled), said)
    found = talking["client"].post(ELEPHANT + follows, content=wav(2))
    assert found.status_code == 200, found.text
    return found.json()


def test_a_correction_has_the_old_and_the_new(talking, monkeypatch):
    monkeypatch.setattr(talk, "FIRST_HOUR", 0)  # from midnight to 3 he always asks first
    card = say(
        talking, "No, make it seven", "&follows=done&reminder_id=7", task="move", time="07:00"
    )
    day = talking["day"].isoformat()
    old = {"id": 7, "person_id": NANI.id, "date": day, "time": "18:00", "note": "Roses"}
    assert (card["task"], card["at_once"], card["person"]["name"]) == ("move", True, "Nani")
    assert card["was"] == old and card["draft"] == old | {"time": "19:00"}


def test_one_that_wasnt_just_saved_waits_for_a_press(talking):
    said = "Move my reminder for Nani to seven in the evening"
    card = say(talking, said, task="move", time="19:00", person=2, name="Nani")
    assert card["task"] == "move" and "at_once" not in card and card["draft"]["time"] == "19:00"
    card = say(talking, "Delete the reminder for Nani", task="drop", person=2, name="Nani")
    assert card["task"] == "drop" and "at_once" not in card and card["was"]["id"] == 7


def test_where_it_isnt_clear_which_the_calendar_shows_them_all(talking):
    card = say(talking, "Move my reminder for Ravi to seven", task="move", time="19:00", person=3)
    assert (card["outcome"], card["page"]) == ("by_hand", "calendar") and "draft" not in card
    card = say(talking, "Delete the reminder for Sunita", task="drop", name="Sunita")
    assert (card["outcome"], card["page"]) == ("by_hand", "calendar")


def test_undo_is_for_what_he_just_did(talking):
    card = say(talking, "Undo that", "&follows=done", task="drop")
    assert card["at_once"] is True and "was" not in card
    # Without anything before it, it is about the one reminder there is, and waits for a press.
    card = say(talking, "Undo that", task="drop")
    assert "at_once" not in card and card["was"]["id"] == 7


def test_a_time_alone_fills_in_the_open_form(talking):
    card = say(talking, "At seven in the evening", "&follows=form", time="19:00")
    assert card["task"] == "move" and card["draft"]["time"] == "19:00"
    assert not {"id", "date"} & card["draft"].keys() and not {"was", "at_once"} & card.keys()
    day = talking["day"]
    card = say(talking, f"On {day:%A}", "&follows=form", task="move", date=day.isoformat())
    assert card["draft"]["date"] == day.isoformat() and "time" not in card["draft"]


def test_seven_after_six_in_the_evening_is_in_the_evening_too(talking):
    after_six = "&follows=form&shown_at=18:00"
    card = say(talking, "Make it seven", after_six, task="move", time="07:00")
    assert card["draft"]["time"] == "19:00"
    card = say(talking, "Seven in the morning", after_six, time="07:00", part_of_day="morning")
    assert card["draft"]["time"] == "07:00"


@pytest.mark.parametrize(
    ("said", "clock", "old", "expected"),
    [
        ("Make it two", "14:00", "10:00", "14:00"),
        ("Make it twelve", "12:00", "11:00", "12:00"),
        ("Make it five", "05:00", "09:00", "17:00"),
        ("Make it 7 a.m.", "07:00", "18:00", "07:00"),
        ("Make it 5 p.m.", "17:00", "10:00", "17:00"),
        ("Make it eleven", "11:00", "10:00", "11:00"),
    ],
)
def test_no_time_ends_up_in_the_night(talking, said, clock, old, expected):
    card = say(talking, said, f"&follows=form&shown_at={old}", task="move", time=clock)
    assert card["draft"]["time"] == expected


def test_a_suggestion_comes_after_what_is_done_first():
    found = [
        listener.Answer("", Understood(Outcome.CARD, task), True)
        for task in (Task.CALL, Task.SUGGEST, Task.OPEN)
    ]
    assert [one.found.task for one in talk.in_order(found)] == [Task.OPEN, Task.SUGGEST, Task.CALL]


def test_both_cards_come_back_and_nothing_is_saved(talking):
    second = {"task": "open", "page": "calendar"}
    words = {"first_words": "Call Nani", "second_words": "open the calendar"}
    said = "Call Nani and open the calendar"
    card = say(talking, said, several=True, task="call", person=2, second=second, **words)
    assert card["task"] == "open" and card["then"]["task"] == "call"
    assert card["told"]["text"] == said and "told" not in card["then"]


def test_when_danger_cant_be_ruled_out_nothing_is_done_at_once(talking):
    talking["danger"] = None
    after = "&follows=done&reminder_id=7"
    card = say(talking, "No, make it seven", after, task="move", time="19:00")
    assert card["checked"] is False and "at_once" not in card
    card = say(talking, "Undo that", after, task="drop")
    assert card["checked"] is False and card["outcome"] == "missed"  # nothing says "taken back"


def test_the_form_knows_a_conversation_only_while_it_is_on(talking, monkeypatch):
    say(talking, "Call Nani", task="call", person=2)
    assert '"move"' in talking["asked"][-1][1]
    assert talking["client"].get("/api/me").json()["tell_talks"] is True
    for name in ("TELL_TALKS", "TELL_STAYS", "TELL_SPEAKS"):
        monkeypatch.setenv(name, "")
        assert talking["client"].get("/api/me").json()["tell_talks"] is False
        card = say(talking, "Undo that", "&follows=done", task="drop")
        assert card["outcome"] == "missed" and '"move"' not in talking["asked"][-1][1]
        monkeypatch.setenv(name, "1")
    assert module.talks()


# --- what a real run with Sarvam showed on 28 December


def test_a_second_half_that_nobody_can_do_belongs_to_the_first():
    """ "Remind me to call Mammi tomorrow at six and ask Nani about her knee" was saved without the end."""
    first, last = "Remind me to call Mammi tomorrow at 6 PM", "ask Nani about her knee"
    halves = {"several": True, "first_words": first, "second_words": last}
    draft = {"task": "remind", "person": 1, "date": "2026-12-27", "time": "18:00"}
    asks = {"task": "remind", "person": 2, "note": "ask about her knee"}
    daily = {"task": "remind", "person": 1, "repeat": "daily", "note": "ask about her knee"}
    for second in ({"task": None, "person": 2}, asks, daily, {"task": "money"}):
        found = decided(f"{first} and {last}", **halves, **draft, second=second)
        assert found.then is None and not found.at_once
        assert (found.found.task, found.found.draft.on_date) == (Task.REMIND, SUNDAY)


def test_of_two_calls_he_asks_which():
    halves = {"several": True, "first_words": "Call Nani", "second_words": "Ravi"}
    second = {"task": "call", "person": 3}
    found = decided("Call Nani and Ravi", **halves, task="call", person=2, second=second)
    assert found.then is None and found.found.outcome is Outcome.WHO


def test_if_he_can_do_only_one_of_two_things_he_does_neither():
    halves = {"several": True, "first_words": "Call Nani", "second_words": "order a pizza"}
    found = decided("Call Nani and order a pizza", **halves, task="call", person=2, second={})
    assert found.then is None and found.found.outcome is Outcome.ONE_THING


def test_undo_is_never_one_of_two_things():
    halves = {"several": True, "first_words": "Undo that", "second_words": "open the calendar"}
    second = {"task": "open", "page": "calendar"}
    said = "Undo that and open the calendar"
    found = decided(said, talk.Follows.DONE, **halves, task="drop", second=second)
    assert found.then is None and found.found.outcome is Outcome.ONE_THING


def test_a_second_reminder_without_a_time_is_still_asked_after_something_else():
    last = "remind me to call Nani tomorrow"
    halves = {"several": True, "first_words": "Open the calendar", "second_words": last}
    second = {"task": "remind", "person": 2, "date": "2026-12-27"}
    said = f"Open the calendar and {last}"
    found = decided(said, **halves, task="open", page="calendar", second=second)
    assert found.found.task is Task.OPEN and found.then.found.task is Task.REMIND
    assert not found.then.at_once
