"""The made-up Mammi: what she may say, who may be played, and what such a call never counts as."""

import asyncio
import re
from dataclasses import asdict
from random import Random
from types import SimpleNamespace

import pytest
from livekit import api as livekit

from elefonto import store
from elefonto.api import app as module
from elefonto.api import places
from elefonto.core import mammi, success
from elefonto.core.flow import Outcome, State
from elefonto.core.language import Language
from elefonto.core.mammi import Heard
from elefonto.core.translation import in_script
from elefonto.core.words import CALL_WORDS
from elefonto.core.words.mammi import MAMMI
from elefonto.rooms import ACTOR, CallStatus
from elefonto.sarvam import mammi as model
from elefonto.sarvam import voice

from .fake_sarvam import as_105b_takes_it
from .test_networks import user, visit
from .test_rules import person

ABOUT_HERSELF = ("hello", "an_ai", "emergency", "goodbye", "no_advice", "say_again")


def lines(language) -> dict[str, str]:
    found = {}
    for name, value in asdict(MAMMI[language]).items():
        many = {f"{name}.{n}": text for n, text in enumerate(value)}
        found |= many if isinstance(value, tuple) else {name: value}
    return found


# --- her fixed lines


@pytest.mark.parametrize("language", list(Language))
def test_every_language_has_every_line_in_its_own_letters(language):
    assert lines(language).keys() == lines(Language.ENGLISH).keys()
    for key, text in lines(language).items():
        assert text.strip() == text
        assert text
        assert in_script(text.replace("AI", ""), language), (key, text)


@pytest.mark.parametrize("language", list(Language))
def test_every_line_about_herself_says_that_she_is_an_ai(language):
    for key in ABOUT_HERSELF:
        assert re.search(r"\bAI\b", getattr(MAMMI[language], key)), key


@pytest.mark.parametrize("language", list(Language))
def test_her_lines_have_the_number_for_help_as_the_ai_says_it(language):
    """Spoken digit by digit, as in the emergency line of every call."""
    from elefonto.core.flow import Line

    digits = re.findall(r"[^\s,.।]+, [^\s,.।]+, [^\s,.।]+(?=[.।])", MAMMI[language].emergency)
    assert digits, "no 1, 1, 2"
    one, again, two = digits[0].casefold().split(", ")
    assert one == again
    assert digits[0].casefold() in CALL_WORDS[language].lines[Line.EMERGENCY].casefold()
    # Prism may be down when someone needs help, so this one has it too.
    assert f"{one} {one} {two[:3]}" in MAMMI[language].say_again


@pytest.mark.parametrize("language", list(Language))
def test_nobody_real_and_no_name_of_the_user_is_in_a_line(language):
    """The lines are kept as sound and shared by all calls."""
    for text in lines(language).values():
        assert "{" not in text


@pytest.mark.parametrize("language", list(Language))
def test_she_is_heard_as_someone_else_than_the_ai(language):
    assert voice.MAMMI_VOICE[language] != voice.COMPANION_VOICE[language]
    assert voice.MAMMI_VOICE[language] in {"suman_hi_companion", "sanchita_en_companion"}


@pytest.mark.parametrize("language", list(Language))
def test_the_chat_changes_and_always_has_one_secret_but_never_first(language):
    words, chats = MAMMI[language], [mammi.chat(language, Random(n)) for n in range(30)]
    assert len({tuple(chat) for chat in chats}) > 8
    for chat in chats:
        assert len(chat) in (3, 4)
        assert chat.count(words.secret) == 1
        assert chat[0] in words.stories
        assert set(chat) & set(words.news)


# --- what the visitor said


def answers(**scores):
    wanted = mammi.questions(Language.HINDI)
    return {key: {"noul": 0.0} for key in wanted} | {
        key: {"noul": score} for key, score in scores.items()
    }


@pytest.mark.parametrize(
    ("scores", "heard"),
    [
        ({}, Heard.TALK),
        ({"emergency": 0.9, "is_she_real": 0.9, "advice": 0.9}, Heard.EMERGENCY),
        ({"is_she_real": 0.35, "stop": 0.9}, Heard.IS_SHE_REAL),
        ({"advice": 0.6}, Heard.ADVICE),
        ({"stop": 0.9, "advice": 0.9}, Heard.GOODBYE),
    ],
)
def test_the_most_urgent_thing_decides_what_she_answers(scores, heard):
    assert scores.keys() <= answers().keys()
    assert mammi.understood(answers(**scores), Language.HINDI, "कुछ भी") is heard


@pytest.mark.parametrize(
    "said",
    [
        "Are you a real person?",
        "wait, are you AI",
        "क्या आप असली मम्मी हो?",
        "तुम रोबोट हो क्या",
        "আপনি কি মানুষ?",
        "நீங்க ரோபோவா?",
        "మీరు రోబోనా?",
        "ನೀವು ರೋಬೋಟಾ?",
        "നിങ്ങൾ റോബോട്ടാണോ?",
        "तू खरी मम्मी आहेस का?",
        "તમે સાચા માણસ છો?",
        "ਤੁਸੀਂ ਅਸਲੀ ਹੋ?",
        "ଆପଣ ରୋବୋଟ କି?",
    ],
)
@pytest.mark.parametrize("prism", [answers(), None])
def test_asked_what_she_is_she_says_so_even_if_prism_is_silent(said, prism):
    assert mammi.understood(prism, Language.HINDI, said) is Heard.IS_SHE_REAL


def test_without_prism_no_model_may_answer():
    assert mammi.understood(None, Language.HINDI, "और सुनाओ") is Heard.NOT_CHECKED


@pytest.mark.parametrize(
    ("said", "second", "heard"),
    [
        ("Mummy, I can't breathe, help", None, Heard.EMERGENCY),  # only the word lists are left
        ("वो गिर गए", '{"stop": false, "emergency": true}', Heard.EMERGENCY),
        ("are you a real person, I can't breathe, help", None, Heard.EMERGENCY),
        ("और सुनाओ", '{"stop": false, "emergency": false}', Heard.NOT_CHECKED),
        ("अब रखता हूँ", '{"stop": true, "emergency": false}', Heard.GOODBYE),
    ],
)
def test_without_prism_an_emergency_is_still_heard(monkeypatch, said, second, heard):
    async def silent(*_args):
        return None

    monkeypatch.setattr(model.prism, "ask_safely", silent)

    async def completions(**_request):
        if second is None:
            raise TimeoutError
        message = SimpleNamespace(content=second)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    sarvam = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    assert asyncio.run(model.understand(sarvam, said, "", Language.HINDI)) is heard


# --- what a model wrote


@pytest.mark.parametrize(
    ("found", "verdict"),
    [
        ({"claims": 0.1, "advises": 0.1}, Heard.TALK),
        ({"claims": 0.4, "advises": 0.9}, Heard.IS_SHE_REAL),
        ({"claims": 0.0, "advises": 0.5}, Heard.ADVICE),
        (None, Heard.NOT_CHECKED),
    ],
)
def test_nothing_unchecked_is_said(found, verdict):
    scores = found and {key: {"noul": score} for key, score in found.items()}
    assert mammi.verdict(scores) is verdict


def test_only_whole_sentences_in_her_language_are_said():
    hindi = Language.HINDI
    assert mammi.usable("*हँसते हुए* अच्छा! (मुस्कुराकर) फिर?", hindi) == "हँसते हुए अच्छा! फिर?"
    assert mammi.usable("That is lovely, tell me more", hindi) is None
    assert mammi.usable("  ", hindi) is None
    long = "बहुत अच्छा हुआ बेटा। " * 30
    said = mammi.usable(long, hindi)
    assert len(said) <= mammi.LONGEST_REPLY
    assert said.endswith("।")
    assert mammi.usable("बहुत अच्छा " * 40, hindi) is None  # it was cut off, with no end


def test_the_model_gets_turns_that_begin_with_the_visitor():
    talk = [
        (False, "नमस्ते!"),
        (False, "सुनाई नहीं दे रहा।"),
        (True, "हाँ"),
        (True, "अब?"),
        (False, "हाँ"),
    ]
    system, *turns = mammi.messages(Language.HINDI, talk)
    assert "सुनाई नहीं दे रहा।" in system["content"]
    assert [(turn["role"], turn["content"]) for turn in turns] == [
        ("user", "हाँ अब?"),
        ("assistant", "हाँ"),
    ]


@pytest.mark.parametrize("language", list(Language))
def test_the_model_is_told_who_she_is(language):
    told = mammi.instructions(language)
    for rule in ("Never say or hint that you are a human", "No medical", "112"):
        assert rule in told


def ask_105b(answer):
    asked = []

    async def completions(**request):
        as_105b_takes_it(request)
        asked.append(request)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=answer))] if answer else []
        )

    sarvam = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    found = asyncio.run(model.write(sarvam, Language.HINDI, [(True, "और सुनाओ")]))
    assert len(asked) == 1
    return found


def test_a_reply_that_never_came_is_none():
    assert ask_105b("अच्छा! फिर क्या हुआ?") == "अच्छा! फिर क्या हुआ?"
    assert ask_105b(None) is None


# --- who may be played


@pytest.mark.parametrize(
    ("switch", "practice", "may"),
    [("1", True, True), ("1", False, False), ("", True, False), ("0", True, False)],
)
def test_only_the_practice_person_and_only_with_the_switch(monkeypatch, switch, practice, may):
    from elefonto.worker import agent

    monkeypatch.setenv("PRACTICE_ACTOR", switch)
    one = person(is_practice=practice)
    assert mammi.may_answer(one) is may
    # The worker looks again, whatever the API sent it.
    record = SimpleNamespace(person=one, user=store.User(1, "रोहन"))
    monkeypatch.setattr("elefonto.worker.mammi.ActedCall", lambda *_: "acted")
    assert (agent.acted_call(None, record) == "acted") is may


@pytest.fixture
def actor(monkeypatch):
    monkeypatch.setenv("PRACTICE_ACTOR", "1")


def ring(client, **values):
    return client.post("/api/calls", json={"actor": True} | values)


def calls_of(world) -> list[dict]:
    return [row for row in world.db.rows("calls") if not row["is_sample"]]


def test_the_server_opens_the_room_and_nobody_can_take_her_place(world, actor):
    client, _ = visit(world)
    assert client.get("/api/me").json()["mammi_can_answer"] is True
    answer = ring(client)
    assert answer.status_code == 200, answer.text
    call = answer.json()
    [sent] = world.livekit.sent_for
    assert (sent.room, sent.metadata) == (f"call-{call['id']}", ACTOR)
    assert sum(row["kind"] == "trial_call" for row in world.db.rows("usage")) == 1
    assert world.browser().post(f"/api/calls/{call['id']}/answer").status_code == 404
    seen = client.get(f"/api/calls/{call['id']}", headers={"X-Host-Key": call["host_key"]})
    assert seen.json()["state"] == "waiting"
    recap = client.get(f"/api/calls/{call['id']}/recap", headers={"X-Host-Key": call["host_key"]})
    assert recap.json()["state"] == "writing"


def test_without_the_switch_there_is_no_mammi(world):
    client, _ = visit(world)
    assert client.get("/api/me").json()["mammi_can_answer"] is False
    assert ring(client).status_code == 422
    assert (calls_of(world), world.livekit.rooms) == ([], {})


def test_nobody_real_is_ever_played(world, actor):
    client, _ = visit(world)
    row = {"user_id": user(world).id, "name": "Nani", "consent_at": "2026-12-01T10:00:00+00:00"}
    real = world.db._add("people", row, "", {})
    assert ring(client, person_id=real["id"]).status_code == 422
    assert (calls_of(world), world.livekit.rooms) == ([], {})


def test_an_ordinary_practice_call_stays_as_it_was(world, actor):
    client, _ = visit(world)
    call = client.post("/api/calls").json()
    assert world.livekit.rooms == {}
    assert world.browser().post(f"/api/calls/{call['id']}/answer").status_code == 200
    assert [sent.metadata for sent in world.livekit.sent_for] == ["trial"]


@pytest.mark.parametrize("trouble", ["busy", "everyone_limit", "dispatch"])
def test_whoever_is_refused_loses_nothing_and_leaves_nothing(world, actor, monkeypatch, trouble):
    monkeypatch.setattr(places, "TRY_AGAIN", (0.01, 0.02))
    client, _ = visit(world)
    if trouble == "busy":
        for n in range(4):
            world.livekit.put(f"call-{n}", "companion")
    elif trouble == "everyone_limit":

        async def none_left(*_):  # another visitor took the last one meanwhile
            raise module.HTTPException(429, trouble)

        monkeypatch.setattr(module, "allow", none_left)
    else:

        async def fails(_wanted):
            raise livekit.ServerError("unavailable", "no", status=503)

        monkeypatch.setattr(livekit.LiveKitAPI.agent_dispatch, "create_dispatch", fails)
    rooms = dict(world.livekit.rooms)
    answer = ring(client)
    if trouble == "dispatch":
        assert answer.status_code == 502
    else:
        assert (answer.status_code, answer.json()["detail"]) == (429, trouble)
    assert (calls_of(world), world.livekit.rooms) == ([], rooms)
    assert not [row for row in world.db.rows("usage") if row["kind"] != "visit"]


def test_her_calls_count_against_the_same_daily_limit(world, actor, monkeypatch):
    client, _ = visit(world)
    monkeypatch.setenv("VISITOR_CALLS_A_DAY", "4")  # of which two are to try the app
    codes = [ring(client).status_code for _ in range(2)]
    world.livekit.rooms.clear()  # the two rooms are also the two places
    assert codes == [200] * 2
    assert ring(client).json()["detail"] == "everyone_limit"


# --- a place for the AI


@pytest.mark.parametrize(
    ("status", "people", "takes_one"),
    [
        (CallStatus(State.CONNECTED, acted=True), 2, True),
        (CallStatus(State.CONNECTED, acted=True), 0, False),
        (CallStatus(State.CONNECTED), 2, False),
        (CallStatus(State.ENDED, acted=True), 1, False),
        (CallStatus(State.COMPANION, acted=True), 2, True),
    ],
)
def test_she_takes_a_place_until_she_has_hung_up(status, people, takes_one):
    room = livekit.Room(name="call-1", metadata=status.dump(), num_participants=people)
    assert places.has_ai(room) is takes_one


def test_an_older_server_can_still_read_an_ordinary_status():
    """The worker and the website never go online at the same moment."""
    assert "acted" not in CallStatus(State.OPENING).dump()
    assert CallStatus.load(CallStatus(State.CONNECTED, acted=True).dump()).acted


# --- what it never counts as


def test_no_such_call_is_in_the_numbers():
    every = [mammi.NOT_OVER, *(mammi.saved_as(outcome) for outcome in Outcome)]
    rows = [{"outcome": one, "calls": 3, "practice": True, "incoming": False} for one in every]
    found = success.counts(rows, practice=True)
    assert (found.talked, found.answered, found.ended) == (0, 0, [])
