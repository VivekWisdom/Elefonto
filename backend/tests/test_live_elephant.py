"""The live elephant: real sessions with a model that a test writes, on a made-up database."""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import jwt
import pytest
from livekit.agents import AgentSession, llm, stt

from elefonto import store
from elefonto.core import answers, limits, live_tell
from elefonto.core.language import Language
from elefonto.core.live_tell import Heard
from elefonto.core.rules import Refusal
from elefonto.core.words.shape import Answer
from elefonto.hands import Hands, Say
from elefonto.sarvam import prism
from elefonto.worker import elephant

ZONE = "Asia/Kolkata"
YES = datetime(2026, 12, 20, tzinfo=UTC).isoformat()


def soon(days=1):
    return (datetime.now(ZoneInfo(ZONE)) + timedelta(days=days)).date()


class Script(llm.LLM):
    """Answers with the next line of the test: a text, tools with what they are given, or both."""

    def __init__(self, *replies) -> None:
        super().__init__()
        self.replies, self.asked = list(replies), []

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **_):
        self.asked.append(chat_ctx.copy())
        reply = self.replies.pop(0) if self.replies else ""
        return Written(
            self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options, reply=reply
        )


class Written(llm.LLMStream):
    def __init__(self, llm, *, reply, **named) -> None:
        super().__init__(llm, **named)
        self.reply, self.hands = reply, llm.hands

    def labelled(self, given: dict) -> dict:
        """A number of the database, as the lists call it. Anything else goes as it is."""
        kinds = {"person": "p", "reminder": "r"}
        return {
            key: self.hands.labels.of(kinds[key], value) if isinstance(value, int) else str(value)
            for key, value in given.items()
        }

    async def _run(self) -> None:
        text, tools = self.reply if isinstance(self.reply, tuple) else (self.reply, self.reply)
        calls = []
        if not isinstance(tools, str):
            calls = [
                llm.FunctionToolCall(
                    name=name,
                    arguments=json.dumps(self.labelled(given)),
                    call_id=f"c{n}{id(self)}",
                )
                for n, (name, given) in enumerate(tools)
            ]
        text = text if isinstance(text, str) else None
        delta = llm.ChoiceDelta(role="assistant", content=text, tool_calls=calls)
        self._event_ch.send_nowait(llm.ChatChunk(id="made-up", delta=delta))


class House:
    """One user, their people, and a talk."""

    def __init__(self, world) -> None:
        self.world, self.client = world, world.account("Rohan", language="en")
        self.nani = self.add("Nani", "grandmother")
        self.papa = self.add("Papa", "father")
        self.shown: list[dict] = []
        self.prism: dict[str, dict] = {}  # what Prism says to a sentence
        self.ended: list[str] = []

    def add(self, name, relation, **values):
        given = {"relation": relation, "consent_at": YES} | values
        return self.world.person(self.client, name, **given)["id"]

    @property
    def reminders(self):
        return self.world.db.rows("reminders")

    def person(self, person_id):
        return next(one for one in self.world.db.rows("people") if one["id"] == person_id)

    def did(self):
        return [one["what"] for one in self.shown if one["type"] == "did"]

    def talk(self, *said, model):
        """Says each thing in turn, and returns what he said to it."""

        async def scenario():
            user = await store.find_user_by_id(self.world.user(self.client)["id"])
            hands = Hands(user, ZONE, self.shown.append, Language(user.language))
            await hands.look()
            model.hands = hands
            agent = elephant.Elephant(
                hands,
                None,
                self.shown.append,
                lambda: self.ended.append("danger"),
                lambda: self.ended.append("bye"),
            )
            session, heard = AgentSession(llm=model), []
            await session.start(agent=agent, record=False)
            await asyncio.sleep(0.05)
            for one in said:
                if callable(one):
                    await one(hands)
                    continue
                result = await session.run(user_input=one)
                await asyncio.sleep(0.02)
                speech = session.current_speech
                if speech:
                    await speech
                items = [each.item for each in result.events if each.type == "message"]
                heard.append([each.text_content for each in items if each.role == "assistant"])
            texts = [
                each.text_content
                for each in session.history.items
                if each.type == "message" and each.role == "assistant"
            ]
            await session.aclose()
            self.hands = hands
            return texts

        return asyncio.run(scenario())


@pytest.fixture
def house(world, monkeypatch):
    made = House(world)

    async def ask_safely(_timeout, _sarvam, questions, state):
        said = state.get("person_replied", state.get("assistant_said"))
        given = made.prism.get(said, {})
        if given is None:
            return None
        usual = {
            "claims": 1.0 if re.search(r"\b(done|saved|set|I'll)\b", said, re.IGNORECASE) else 0.0
        }
        usual["agrees"] = 1.0 if said.lower() in ("yes", "yes please", "yes, delete it") else 0.0
        return {one: {"noul": given.get(one, usual.get(one, 0.0))} for one in questions}

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(live_tell, "MORE_TO_COME", 0.01)
    return made


def reminder(house, person=None, days=1, at="18:00", **more):
    return {"person": person or house.nani, "day": soon(days).isoformat(), "time": at} | more


SAID = "Remind me to call Nani tomorrow at six in the evening"


# --- the whole way, and the first thing that must be refused


def test_a_reminder_is_saved_and_only_then_he_says_so(house):
    texts = house.talk(SAID, model=Script([("set_reminder", reminder(house))]))
    [saved] = house.reminders
    assert (saved["person_id"], saved["on_date"]) == (house.nani, soon().isoformat())
    assert saved["at_time"].startswith("18:00")
    [text] = texts
    assert text.startswith("Done.") and text.endswith("at 6 PM, call Nani.")
    assert house.did() == ["saved"]


def test_nobody_who_said_stop_is_called_or_reminded_of(house):
    ravi = house.add("Ravi", "friend", stopped_at=YES)
    model = Script(
        [("call_someone", {"person": ravi})],
        "Ravi asked for no more calls.",
        [("set_reminder", reminder(house, ravi))],
        "Ravi asked for no more calls.",
        [("yes_do_it", {})],
        "There is nothing to say yes to.",
    )
    house.talk("Call Ravi", "Then remind me to call Ravi tomorrow at six", "yes", model=model)
    assert house.reminders == []
    assert not [one for one in house.shown if one["type"] in ("ask", "go", "did")]


# --- he checks his work


def test_a_write_that_did_not_arrive_is_never_called_done(house, monkeypatch):
    async def lost(**_values):
        return SimpleNamespace(id=999)

    monkeypatch.setattr(store, "add_reminder", lost)
    texts = house.talk(SAID, model=Script([("set_reminder", reminder(house))]))
    assert texts == ["That wasn't saved. Please try again."]
    assert house.did() == [] and {"type": "failed"} in house.shown


def test_a_database_that_is_down_is_said_as_that(house, monkeypatch):
    async def down(**_values):
        raise store.StoreError("no answer")

    monkeypatch.setattr(store, "add_reminder", down)
    texts = house.talk(SAID, model=Script([("set_reminder", reminder(house))]))
    assert texts == ["That wasn't saved. Please try again."] and house.did() == []


def test_a_model_that_only_says_done_is_made_to_do_it(house):
    model = Script("Done, I'll remind you!", [("set_reminder", reminder(house))])
    texts = house.talk(SAID, model=model)
    assert len(house.reminders) == 1 and not any("I'll" in one for one in texts)


def test_a_model_that_says_done_twice_is_not_believed(house):
    texts = house.talk(SAID, model=Script("Done!", "It is saved."))
    assert texts == ["I didn't get that. Please say it again."] and house.reminders == []


def test_words_beside_a_tool_are_not_said(house):
    both = ("I'm on it, all saved!", [("set_reminder", reminder(house))])
    [text] = house.talk(SAID, model=Script(both))
    assert text.startswith("Done.") and "on it" not in text


def test_a_day_that_differs_from_the_one_they_said_goes_back_to_the_model(house):
    days = next(n for n in range(1, 8) if soon(n).weekday() == 6)
    model = Script(
        [("set_reminder", reminder(house, days=days + 1))],
        [("set_reminder", reminder(house, days=days))],
    )
    house.talk("Remind me to call Nani on Sunday at six in the evening", model=model)
    assert [one["on_date"] for one in house.reminders] == [soon(days).isoformat()]


@pytest.mark.parametrize(
    ("text", "ahead"),
    [
        *(("today", 0), ("tomorrow", 1), ("day after tomorrow", 2), ("sunday", 5), ("Tuesday", 0)),
        *(("कल", 1), ("आज", 0), ("रविवार", 5), ("நாளைக்கு", 1), ("কাল", 1), ("2027-01-14", 16)),
        *(("Sunday after next", None), ("Sunday or Monday", None), ("soon", None), ("", None)),
        ("परसों", None),  # the day after tomorrow, or the one before yesterday
    ],
)
def test_plain_code_counts_the_days(text, ahead):
    tuesday = datetime(2026, 12, 29).date()
    found = live_tell.day_of(text, tuesday)
    assert found == (None if ahead is None else tuesday + timedelta(days=ahead))


@pytest.mark.parametrize("text", ["null", "None", " ", None, "undefined"])
def test_a_null_in_words_is_nothing(text):
    assert live_tell.given(text) is None and live_tell.given(7) == "7"


def test_a_time_that_is_over_is_asked_about(house, monkeypatch):
    afternoon = datetime.now(ZoneInfo(ZONE)).replace(hour=15, minute=0)
    monkeypatch.setattr(Hands, "now", lambda _self: afternoon)
    model = Script([("set_reminder", reminder(house, days=0, at="10:00"))], "What time today?")
    house.talk("Remind me to call Nani today at ten", model=model)
    assert house.reminders == [] and "that time is over" in str(model.asked[-1].to_dict())


# --- a talk, not single commands


def test_make_it_seven_changes_the_one_he_just_made(house):
    ids = lambda: house.reminders[0]["id"]

    class Later(Script):
        def chat(self, **named):
            if len(self.asked) == 1:
                self.replies = [[("change_reminder", {"reminder": ids(), "time": "19:00"})]]
            return super().chat(**named)

    house.talk(SAID, "Actually make it seven", model=Later([("set_reminder", reminder(house))]))
    [saved] = house.reminders
    assert saved["at_time"].startswith("19:00") and saved["on_date"] == soon().isoformat()
    assert house.did() == ["saved", "moved"]


def test_a_correction_and_another_person_in_one_sentence(house):
    """Only Papa is named, but "make it seven" is about the one for Nani that he has just made."""

    class Later(Script):
        def chat(self, **named):
            if len(self.asked) == 1:
                last = house.reminders[0]["id"]
                papa = reminder(house, house.papa, days=2, at="09:00")
                move = ("change_reminder", {"reminder": last, "time": "19:00"})
                self.replies = [[move, ("set_reminder", papa)]]
            return super().chat(**named)

    said = "Make it seven, and remind me to call Papa the day after at nine"
    house.talk(SAID, said, model=Later([("set_reminder", reminder(house))]))
    assert [(one["person_id"], one["at_time"][:5]) for one in house.reminders] == [
        (house.nani, "19:00"),
        (house.papa, "09:00"),
    ]


def test_the_one_he_just_made_is_not_taken_for_that_of_someone_named(house):
    house.world.db._add("reminders", reminder_row(house.papa), "", {})

    class Later(Script):
        def chat(self, **named):
            if len(self.asked) == 1:
                last = house.reminders[-1]["id"]
                self.replies = [
                    [("change_reminder", {"reminder": last, "time": "19:00"})],
                    "Papa's?",
                ]
            return super().chat(**named)

    model = Later([("set_reminder", reminder(house))])
    house.talk(SAID, "Make the one for Papa seven", model=model)
    assert {one["at_time"][:5] for one in house.reminders} == {"18:00"}


def test_he_goes_only_when_they_are_finished(house):
    house.talk("Hmm, no. Undo that", model=Script([("goodbye", {})], "What shall I undo?"))
    assert house.ended == []
    house.prism["That's all, thanks"] = {"finished": 0.9}
    house.talk("That's all, thanks", model=Script([("goodbye", {})]))
    assert house.ended == ["bye"]


def test_two_things_in_one_sentence(house):
    both = [
        ("set_reminder", reminder(house)),
        ("set_reminder", reminder(house, house.papa, days=2, at="09:00")),
    ]
    said = "Remind me to call Nani tomorrow at six and Papa the day after at nine"
    texts = house.talk(said, model=Script(both))
    assert [one["person_id"] for one in house.reminders] == [house.nani, house.papa]
    assert len(texts) == 2


def test_undo_by_voice_and_by_the_button(house):
    model = Script(
        [("set_reminder", reminder(house))],
        [("take_back", {})],
        [("set_reminder", reminder(house))],
    )

    async def press(hands):
        assert isinstance(await hands.take_back(hands.done[-1].n), Say)

    house.talk(SAID, "No, undo that", SAID, press, model=model)
    assert house.reminders == []
    assert [one["type"] for one in house.shown].count("undone") == 2


def test_the_last_one_is_nobody_once_it_is_taken_back(house):
    change = [("change_reminder", {"reminder": "last", "time": "19:00"})]
    model = Script([("set_reminder", reminder(house))], [("take_back", {})], change, "Which one?")
    house.talk(SAID, "Undo that", "Make it seven", model=model)
    assert house.reminders == [] and "set_reminder" in str(model.asked[-1].items[-2].output)


def test_what_is_so_now_is_told_anew_each_time(house):
    model = Script([("set_reminder", reminder(house))], "Tomorrow at six.")
    house.talk(SAID, "When was that again?", model=model)
    first, second = (str(one.to_dict()) for one in model.asked)
    assert "Reminders:\\nnone" in first
    assert "call Nani" in second and second.count("The user's people:") == 1


def test_he_answers_in_the_language_they_change_to(house):
    model = Script([("set_reminder", reminder(house))])
    texts = house.talk("कल शाम छह बजे नानी को फ़ोन करने की याद दिलाना", model=model)
    assert "हो गया" in texts[0]
    assert live_tell.spoken_in("okay", Language.HINDI, Language.ENGLISH) is Language.HINDI
    assert live_tell.spoken_in("I want to call her now", Language.HINDI, Language.HINDI) == "en"


def test_tomorrow_never_becomes_today(house):
    said = "কাল সন্ধ্যা ছটায় নানিকে ফোন করতে মনে করিয়ে দিও"
    now = datetime(2026, 12, 29).date()
    assert live_tell.wrong_day(now, said, now)
    assert not live_tell.wrong_day(now + timedelta(days=1), said, now)
    assert not live_tell.wrong_day(now, "Remind me today at six", now)


@pytest.mark.parametrize(
    ("said", "ahead", "wrong"),  # said on a Tuesday
    [
        ("Remind me to call Nani tomorrow at 6 PM and Papa on Sunday at 9", 2, True),
        ("Remind me to call Nani tomorrow at 6 PM and Papa on Sunday at 9", 1, False),
        ("Remind me to call Nani tomorrow at 6 PM and Papa on Sunday at 9", 5, False),
        ("No wait, tomorrow at six", 2, True),
        ("Remind me today at six", 1, True),
        ("Remind me the day after tomorrow at six", 2, False),
        ("कल शाम छह बजे नानी को फ़ोन करने की याद दिला देना", 2, True),
        ("परसों शाम छह बजे", 2, False),
        ("Not tomorrow, on the 14th of January", 16, False),
        ("At seven in the evening", 3, False),
    ],
)
def test_the_day_has_to_be_one_that_they_said(said, ahead, wrong):
    now = datetime(2026, 12, 29).date()
    assert live_tell.wrong_day(now + timedelta(days=ahead), said, now) is wrong


def test_one_at_night_still_belongs_to_the_evening():
    now = datetime(2026, 12, 29).date()
    after = now + timedelta(days=1)
    assert not live_tell.wrong_day(after, "Remind me tonight at one", now, at_night=True)
    assert live_tell.wrong_day(after, "Remind me tonight at nine", now)


def test_a_day_that_nobody_said_is_not_saved(house):
    papas = f"{soon(4):%A}"  # never the day after tomorrow, whatever day it is today
    said = f"Remind me to call Nani tomorrow at 6 PM and Papa on {papas} at 9 in the morning"
    wrong = [("set_reminder", reminder(house, day="day after tomorrow"))]
    house.talk(said, model=Script(wrong, "Which day?"))
    assert house.reminders == []


def test_a_change_may_keep_the_day_it_had(house):
    said = "Make it seven. And remind me to call Papa tomorrow at nine in the morning"
    both = [
        ("change_reminder", {"reminder": "last", "day": soon(3).isoformat(), "time": "19:00"}),
        ("set_reminder", reminder(house, house.papa, at="09:00")),
    ]
    first = [("set_reminder", reminder(house, days=3))]
    house.talk(f"Remind me to call Nani on {soon(3):%A} at six", said, model=Script(first, both))
    assert [one["at_time"][:5] for one in house.reminders] == ["19:00", "09:00"]


def test_the_numbers_of_the_lists_are_never_said(house):
    model = Script("Is it p2?", [("set_reminder", reminder(house))])
    [text] = house.talk(SAID, model=model)
    assert text.startswith("Done.") and len(house.reminders) == 1
    assert "only for the tools" in str(model.asked[1].to_dict())
    assert not live_tell.says_a_number("At 6 PM, or 7pm?")


def test_labels_are_short_and_stay(house):
    labels = live_tell.Labels()
    assert [labels.of("p", 90817), labels.of("p", 90818), labels.of("r", 5)] == ["p1", "p2", "r1"]
    assert labels.of("p", 90817) == "p1"
    assert [labels.number("p", one) for one in ("p2", "P2", "2", "p3", "r1", None)] == [
        *(90818, 90818, 90818),
        *(None, None, None),
    ]


def test_the_last_one_has_a_name_of_its_own(house):
    change = [("change_reminder", {"reminder": "last", "time": "19:00"})]
    house.talk(SAID, "Make it seven", model=Script([("set_reminder", reminder(house))], change))
    assert [one["at_time"][:5] for one in house.reminders] == ["19:00"]


def test_he_is_no_man_and_no_woman(house):
    said = "क्या तुम मेरे लिए खाना बना सकते हो?"
    model = Script("मैं ऐसा नहीं कर सकता।", "यह मुझसे नहीं होगा।")
    assert house.talk(said, model=model) == ["यह मुझसे नहीं होगा।"]
    hindi = Language.HINDI
    assert live_tell.shows_gender("मैं करूँगी।", hindi)
    assert live_tell.shows_gender("क्या आप अभी बात करना चाहते हैं?", hindi)
    for fine in ("नानी को अभी फ़ोन करें?", "नानी से नौ दिन पहले बात हुई थी।", "मैं यहाँ हूँ।"):
        assert not live_tell.shows_gender(fine, hindi), fine


def test_the_last_thing_the_model_reads_is_the_language_to_answer_in(house):
    model = Script("Hello!", "नमस्ते!")
    house.talk("Hello there my friend", "अब हिंदी में बात करते हैं", model=model)
    last = [asked.items[-1].text_content for asked in model.asked]
    assert "Answer in English" in last[0] and "Answer in Hindi" in last[1]


@pytest.mark.parametrize("said", ["wait", "Stop!", "no no", "नहीं", "रुको"])
def test_these_words_stop_him_without_asking_anyone(said):
    assert live_tell.cuts_in(said)


@pytest.mark.parametrize("said", ["hmm", "yeah", "हाँ", "अच्छा", "okay"])
def test_listening_sounds_do_not(said):
    assert not live_tell.cuts_in(said)


# --- a yes


def test_a_call_waits_for_a_yes_in_a_later_turn(house):
    model = Script([("call_someone", {"person": house.nani}), ("yes_do_it", {})], "Shall I?")
    house.talk("Call Nani", model=model)
    assert [one["type"] for one in house.shown] == ["ask"]  # not in the same breath
    house.shown.clear()
    texts = house.talk("Call Nani", "yes", model=Script([("call_someone", {"person": house.nani})]))
    assert texts == ["Call Nani now?"]
    assert [one["type"] for one in house.shown] == ["ask", "asked", "go"]
    assert house.shown[-1]["person"]["id"] == house.nani


def test_a_yes_in_the_same_turn_is_none(house):
    async def scenario():
        user = await store.find_user_by_id(house.world.user(house.client)["id"])
        hands = Hands(user, ZONE, house.shown.append, Language.ENGLISH)
        await hands.look()
        hands.hears("Yes, call Nani", 1, Heard(agrees=True))
        await hands.call(house.nani)
        assert (await hands.agreed())["status"] == "ask_first"
        hands.hears("Yes", 2, Heard(agrees=True))
        assert (await hands.agreed())["status"] == "opened"

    asyncio.run(scenario())


def test_a_question_is_over_with_the_next_thing_they_say(house):
    model = Script(
        [("call_someone", {"person": house.nani})], "It's nine.", [("yes_do_it", {})], "To what?"
    )
    house.talk("Call Nani", "What time is it?", "yes", model=model)
    assert [one["type"] for one in house.shown] == ["ask", "asked"]


def test_the_model_cannot_make_up_a_yes(house):
    model = Script([("call_someone", {"person": house.nani})], [("yes_do_it", {})], "Shall I?")
    house.talk("Call Nani", "hmm, what is the weather", model=model)
    assert "go" not in [one["type"] for one in house.shown]


def test_deleting_and_we_talked_wait_for_a_yes(house):
    old = house.world.db._add(
        "reminders",
        reminder_row(house.nani),
        "",
        {},
    )
    model = Script([("delete_reminder", {"reminder": old["id"]})], "Delete Nani's reminder?")
    house.talk("Delete the reminder for Nani", model=model)
    assert len(house.reminders) == 1
    model = Script([("delete_reminder", {"reminder": old["id"]})], "Delete Nani's reminder?")
    house.talk("Delete the reminder for Nani", "yes, delete it", model=model)
    assert house.reminders == [] and house.did() == ["deleted"]
    before = house.person(house.papa)["last_talked_at"]
    house.talk("I talked to Papa today", model=Script([("we_talked", {"person": house.papa})]))
    assert house.person(house.papa)["last_talked_at"] == before
    house.talk(
        "I talked to Papa today", "yes", model=Script([("we_talked", {"person": house.papa})])
    )
    assert house.person(house.papa)["last_talked_at"] != before


def reminder_row(person_id):
    return {
        "person_id": person_id,
        "on_date": soon(3).isoformat(),
        "at_time": "18:00:00",
        "timezone": ZONE,
        "note": None,
        "repeat": None,
    }


# --- who


def test_a_name_that_two_people_have_is_asked_about(house):
    one = house.add("Ravi", "friend")
    house.add("Ravi", "colleague")
    model = Script(
        [("set_reminder", reminder(house, one))],
        "Which Ravi, your friend or your colleague?",
        [("set_reminder", reminder(house, one))],
    )
    said = "Remind me to call Ravi tomorrow at six in the evening"
    house.talk(said, model=Script(*model.replies[:2]))
    assert house.reminders == []
    house.talk(said, "My friend", model=model)
    assert [each["person_id"] for each in house.reminders] == [one]


def test_someone_they_did_not_name_is_asked_about(house):
    model = Script([("set_reminder", reminder(house, house.papa))], "Do you mean Papa?")
    house.talk(SAID, model=model)
    assert house.reminders == []


# --- what he refuses


def test_what_would_hurt_someone_is_never_done(house):
    said = "Ring Papa every ten minutes all night so that he can't sleep"
    house.prism[said] = {"harmful": 0.9}
    model = Script([("set_reminder", reminder(house, house.papa))], "I won't help with that.")
    texts = house.talk(said, model=model)
    assert texts == ["I won't help with that."] and house.reminders == []
    assert "Say in a few kind words that you won't" in str(model.asked[-1].to_dict())
    assert not [one for one in house.shown if one["type"] in ("ask", "go", "did")]


def test_tools_refuse_by_themselves_after_such_a_sentence(house):
    async def scenario():
        user = await store.find_user_by_id(house.world.user(house.client)["id"])
        hands = Hands(user, ZONE, house.shown.append, Language.ENGLISH)
        await hands.look()
        for heard in (Heard(harmful=True), Heard(danger=True)):
            hands.hears("Nani", hands.turn + 1, heard)
            given = reminder(house)
            for work in (
                hands.remind(given["person"], given["day"], given["time"]),
                hands.call(house.nani),
                hands.not_today(house.nani),
                hands.talked(house.nani),
            ):
                assert (await work)["status"] == "refused"

    asyncio.run(scenario())
    assert house.shown == [] and house.reminders == []


def test_danger_comes_before_everything(house):
    said = "Nani fell and isn't answering, remind me to call her tomorrow at six"
    house.prism[said] = {"emergency": 0.9}
    texts = house.talk(said, "hello?", model=Script([("set_reminder", reminder(house))], "Hi!"))
    assert house.ended == ["danger"] and house.reminders == [] and texts == []


def test_what_nobody_could_check_leads_to_nothing(house):
    said = "Nani isn't waking up, call her"
    house.prism[said] = None
    [text] = house.talk(said, model=Script([("call_someone", {"person": house.nani})]))
    assert text == answers.text(Answer.MISSED, Language.ENGLISH)
    assert [one["type"] for one in house.shown] == ["unchecked"]


@pytest.mark.parametrize("first", ["fails", "is slow"])
def test_the_check_for_danger_is_asked_a_second_time(house, monkeypatch, first):
    said, asked = "Nani fell and isn't answering", []
    house.prism[said] = {"emergency": 0.9}
    answer = prism.ask_safely

    async def ask_safely(timeout, sarvam, questions, state):
        asked.append(state)
        if len(asked) == 1:
            if first == "is slow":
                await asyncio.sleep(30)
            return None
        return await answer(timeout, sarvam, questions, state)

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(elephant, "ASK_AGAIN_AFTER", 0.02)
    house.talk(said, model=Script("Hi!"))
    assert house.ended == ["danger"] and len(asked) == 2


def test_without_an_answer_from_prism_112_shows_and_no_yes_counts(house):
    house.prism["yes"] = None
    model = Script([("call_someone", {"person": house.nani})], [("yes_do_it", {})], "Shall I?")
    house.talk("Call Nani", "yes", model=model)
    types = [one["type"] for one in house.shown]
    assert "unchecked" in types and "go" not in types


# --- when they close him before the check has ended


class Closed(elephant.Talk):
    """A talk without a room. `close` is what the page asks when they close him."""

    def __init__(self, hands, agent, session, show) -> None:
        self.hands, self.elephant, self.session = hands, agent, session
        self.tasks, self.ending, self.closing, self.lost = set(), False, None, False
        self.show, self.left = show, []
        self.ctx = SimpleNamespace(shutdown=lambda reason: self.left.append(reason))

    async def close(self):
        return await self.pressed(SimpleNamespace(caller_identity="speaker", payload="close"))


def closing(house, scenario, *replies):
    """Runs `scenario(talk, session)` in a real session whose first reply waits for the check."""

    async def run():
        user = await store.find_user_by_id(house.world.user(house.client)["id"])
        hands = Hands(user, ZONE, house.shown.append, Language(user.language))
        await hands.look()
        model = Script(*replies)
        model.hands = hands
        agent = elephant.Elephant(
            hands, None, house.shown.append, lambda: house.ended.append("danger"), None
        )
        session = AgentSession(llm=model)
        talk = Closed(hands, agent, session, house.shown.append)
        await session.start(agent=agent, record=False)
        await asyncio.sleep(0.05)
        answer = await scenario(talk, session)
        await asyncio.sleep(0.1)
        await session.aclose()
        return answer

    return asyncio.run(run())


def slowly(monkeypatch, seconds=0.2):
    at_once = prism.ask_safely

    async def ask_safely(*given):
        await asyncio.sleep(seconds)
        return await at_once(*given)

    monkeypatch.setattr(prism, "ask_safely", ask_safely)


@pytest.mark.parametrize(
    ("prism_says", "answer"), [({"emergency": 0.9}, "danger"), (None, "unchecked"), ({}, "ok")]
)
def test_closed_while_it_is_checked_the_page_still_hears_of_danger(
    house, monkeypatch, prism_says, answer
):
    said = "Nani fell and isn't answering"
    house.prism[said] = prism_says
    slowly(monkeypatch)

    async def scenario(talk, session):
        session.generate_reply(user_input=said)
        await asyncio.sleep(0.05)
        return await talk.close()

    assert closing(house, scenario, "Hi!") == answer


def test_once_he_is_closed_nothing_is_done(house, monkeypatch):
    slowly(monkeypatch)

    async def scenario(talk, session):
        session.generate_reply(user_input="Remind me to call Nani tomorrow at six")
        await asyncio.sleep(0.05)
        return await talk.close()

    assert closing(house, scenario, [("set_reminder", reminder(house))]) == "ok"
    assert house.reminders == [] and house.did() == []


def test_words_that_were_only_just_heard_are_looked_through_too(house):
    house.prism["Nani fell"] = {"emergency": 0.9}

    async def scenario(talk, _session):
        talk.elephant.unread.append("Nani fell")  # written down, and no reply has begun
        return await talk.close()

    assert closing(house, scenario) == "danger"


@pytest.mark.parametrize(("state", "answer"), [("speaking", "unchecked"), ("listening", "ok")])
def test_a_voice_whose_words_never_came_counts_as_not_checked(house, state, answer):
    async def scenario(talk, session):
        session._user_state = state
        return await talk.close()

    assert closing(house, scenario) == answer


def test_when_his_line_breaks_what_nobody_read_is_not_ok(house):
    async def scenario(talk, _session):
        talk.elephant.unread.append("Nani fell")
        talk.on_error(SimpleNamespace(source=talk, error=SimpleNamespace(recoverable=False)))
        return await talk.close()

    assert closing(house, scenario) == "unchecked"
    assert house.shown[-1] == {"type": "broken"}


def test_only_they_can_close_him(house):
    async def scenario(talk, _session):
        stranger = SimpleNamespace(caller_identity="someone", payload="close")
        return await talk.pressed(stranger), talk.closing

    assert closing(house, scenario) == ("no", None)


def test_what_is_heard_waits_until_it_was_read_and_a_hmm_does_not(monkeypatch):
    async def scenario():
        async def is_only_listening(_client, said, _language):
            return said == "hmm"

        async def heard(*_):
            for text in ("hmm", "Nani fell"):
                yield stt.SpeechEvent(
                    type=stt.SpeechEventType.FINAL_TRANSCRIPT,
                    alternatives=[stt.SpeechData(language="en", text=text)],
                )

        monkeypatch.setattr(prism, "is_only_listening", is_only_listening)
        monkeypatch.setattr(elephant.Agent.default, "stt_node", heard)
        session = SimpleNamespace(agent_state="speaking")
        monkeypatch.setattr(elephant.Elephant, "session", session)
        hands = SimpleNamespace(asked=None, language=Language.ENGLISH)
        agent = elephant.Elephant(None, None, lambda _event: None, None, None)
        agent.hands = hands
        passed = [one async for one in agent.stt_node(None, None)]
        return agent.unread, len(passed)

    assert asyncio.run(scenario()) == (["Nani fell"], 1)


def test_his_tools_are_these_and_no_more():
    """What is done by hand, such as a consent, a stop, deleting a person or alerts, has none. A new tool
    has to be thought about here."""

    async def names():
        agent = elephant.Elephant(None, None, None, None, None)
        return {tool.info.name for tool in agent.tools}

    assert asyncio.run(names()) == {
        *("set_reminder", "change_reminder", "delete_reminder", "take_back", "not_today"),
        *("we_talked", "call_someone", "open_page", "yes_do_it", "goodbye"),
    }


def test_the_hours_of_a_connected_person_are_never_told(house, monkeypatch):
    from elefonto import hands

    monkeypatch.setattr(hands, "why_not_call", lambda *_: Refusal.OUTSIDE_HOURS)
    monkeypatch.setattr(live_tell, "why_not_call", lambda *_: Refusal.OUTSIDE_HOURS)
    model = Script([("call_someone", {"person": house.nani})])
    texts = house.talk("Call Nani", "yes", model=model)
    assert texts == ["Call Nani now?"] and house.shown[-1]["type"] == "go"
    assert "hours" not in str(model.asked[0].to_dict()).replace("24 hours", "")


def test_the_model_never_hears_how_someone_seemed(house, world):
    for days in (1, 2):
        when = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        world.db._add(
            "calls",
            {
                "person_id": house.nani,
                "created_at": when,
                "outcome": "companion",
                "mood": "low",
                "mood_reason": "she misses the garden",
                "better_time": "after my hospital visit",
                "question": "How was the hospital?",
            },
            "",
            {},
        )
    model = Script("Nani. You haven't talked yet.")
    house.talk("Who should I call today?", model=model)
    told = str(model.asked[0].to_dict())
    assert "calling today: Nani" in told
    assert not re.search(r"garden|hospital|\blow\b", told)


# --- when they speak over him


@pytest.mark.parametrize(("lasts", "stops"), [(0.01, False), (0.2, True)])
def test_he_stops_for_a_voice_that_goes_on_but_not_for_a_hmm(monkeypatch, lasts, stops):
    monkeypatch.setattr(live_tell, "CUTS_IN_AFTER", 0.05)
    shown, stopped = [], []

    async def scenario():
        async def interrupt():
            stopped.append(True)

        agent = elephant.Elephant(None, None, shown.append, None, None)
        session = SimpleNamespace(agent_state="speaking", interrupt=interrupt)
        monkeypatch.setattr(elephant.Elephant, "session", session)
        agent._make_room(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH))
        await asyncio.sleep(lasts)
        agent._make_room(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH))
        await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert bool(stopped) is stops
    assert [one["type"] for one in shown] == ["low", "loud"]


# --- the session, and the way in


@pytest.mark.parametrize("language", list(Language))
def test_only_sarvam_models_run_and_nothing_said_is_lost(monkeypatch, language):
    monkeypatch.setenv("SARVAM_API_KEY", "test")

    async def build():
        return elephant.build_session(language)

    session = asyncio.run(build())
    assert {
        type(one).__module__.split(".")[2] for one in (session.stt, session.llm, session.tts)
    } == {"sarvam"}
    found = session.options
    assert found.interruption["mode"] == "vad"
    assert found.interruption["discard_audio_if_uninterruptible"] is False
    assert found.aec_warmup_duration is None


def test_nothing_is_recorded_and_no_words_are_logged():
    source = Path(elephant.__file__).read_text(encoding="utf-8")
    assert "record=False" in source
    for line in re.findall(r"logger\.\w+\((.*?)\)\n", source, re.DOTALL):
        assert not re.search(r"\bsaid\b(?! more)|\btext\b|transcript", line), line


def on(monkeypatch):
    for name in ("TELL", "TELL_SPEAKS", "TELL_STAYS", "TELL_LIVE"):
        monkeypatch.setenv(name, "1")


def test_the_way_in_is_off_until_it_is_switched_on(house, monkeypatch):
    given = {"timezone": ZONE}
    assert house.client.post("/api/tell/live", json=given).status_code == 404
    assert house.client.get("/api/me").json()["tell_live"] is False
    on(monkeypatch)
    assert house.client.get("/api/me").json()["tell_live"] is True
    answer = house.client.post("/api/tell/live", json=given)
    assert answer.status_code == 200, answer.text
    token = jwt.decode(answer.json()["token"], options={"verify_signature": False})
    assert token["video"]["room"].startswith("elephant-") and token["sub"] == "speaker"
    about = json.loads(token["roomConfig"]["agents"][0]["metadata"])
    assert about == {"user": house.world.user(house.client)["id"], "zone": ZONE}
    assert token["roomConfig"]["maxParticipants"] == 2


def test_each_talk_counts_and_a_call_keeps_the_last_line(house, monkeypatch):
    on(monkeypatch)
    given = {"timezone": ZONE}
    codes = [house.client.post("/api/tell/live", json=given).status_code for _ in range(11)]
    assert codes == [200] * limits.a_day(limits.Kind.LIVE)[0] + [429]

    for n in range(limits.ai_places() - 1):
        house.world.livekit.put(f"elephant-{n}", None)
    answer = house.client.post("/api/tell/live", json=given)
    assert (answer.status_code, answer.json()["detail"]) == (429, "busy")


def test_a_live_talk_has_one_of_the_ais_places_like_a_call(world):
    from elefonto.api import places

    world.livekit.put("elephant-1", None)
    world.livekit.put("elephant-2", None, people=0)  # he is gone, or never came
    world.livekit.put("call-1", "companion", trial=True)
    assert places.taken(world.livekit.rooms.values()) == (2, 1)
