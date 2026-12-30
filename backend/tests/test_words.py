"""The words of a chat, kept for a user who asked for it: what is saved, what never is, and who may
see it."""

import asyncio
import base64
import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from elefonto import store
from elefonto.core import decisions, kept_words, recap
from elefonto.core.companion import instructions
from elefonto.core.flow import Event, Line, Outcome, State
from elefonto.core.kept_words import Chat, Keep, Private, Unreadable
from elefonto.core.kept_words import Line as Said
from elefonto.core.language import Language
from elefonto.core.lines import companion_lines, message_lines
from elefonto.core.words import CALL_WORDS
from elefonto.sarvam import prism
from elefonto.sarvam import recap as writer
from elefonto.sarvam import words as checker
from elefonto.sarvam.recap import Talk, Turn
from elefonto.stores import words as saved
from elefonto.worker import agent, unread
from elefonto.worker import words as at_work

from .test_direct import rows_of, rung
from .world import invite

SECRET = "Loan instalments worry me."
NEWS = "Tomorrow I make mango pickle with Kavita."
NOW = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)
CLEAR = Private(everything=False, asked=False)
MONEY = Private(everything=False, asked=True, subjects=("money trouble",))


def master() -> str:
    return base64.urlsafe_b64encode(bytes(range(32))).decode()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("KEEP_WORDS", "1")
    monkeypatch.setenv("WORDS_KEY", master())


# --- the switch and the lock


@pytest.mark.parametrize(
    ("switch", "key", "works"),
    [
        ("1", master(), True),
        ("", master(), False),
        ("1", "", False),
        ("1", "too short", False),
        ("1", base64.urlsafe_b64encode(b"x" * 31).decode(), False),
    ],
)
def test_it_works_only_with_the_switch_and_a_real_key(monkeypatch, switch, key, works):
    monkeypatch.setenv("KEEP_WORDS", switch)
    monkeypatch.setenv("WORDS_KEY", key)
    assert kept_words.is_on() is works


def chat(*texts: str) -> Chat:
    return Chat(Language.HINDI, tuple(Said(at % 2 == 1, text) for at, text in enumerate(texts)))


def test_a_locked_chat_opens_only_with_its_key_in_its_place(on):
    made, call, other = chat("कैसे हैं?", "ठीक हूँ"), uuid4(), uuid4()
    key, locked_key = kept_words.new_key(1)
    locked = kept_words.lock_chat(key, made, call, 1)
    assert "ठीक" not in base64.b64decode(locked.text).decode("utf-8", "ignore")
    assert kept_words.open_key(locked_key, 1) == key
    assert kept_words.open_chat(key, locked, call, 1) == made
    for wrong in (
        lambda: kept_words.open_chat(kept_words.new_key(1)[0], locked, call, 1),
        lambda: kept_words.open_chat(key, locked, other, 1),  # moved to another call
        lambda: kept_words.open_chat(key, locked, call, 2),  # or to another user
        lambda: kept_words.open_key(locked_key, 2),
        lambda: kept_words.open_chat(key, locked._replace(text=locked.nonce), call, 1),
    ):
        with pytest.raises(Unreadable) as trouble:
            wrong()
        assert not str(trouble.value)


def test_another_master_key_opens_nothing(on, monkeypatch):
    _, locked = kept_words.new_key(1)
    monkeypatch.setenv("WORDS_KEY", base64.urlsafe_b64encode(b"x" * 32).decode())
    with pytest.raises(Unreadable):
        kept_words.open_key(locked, 1)


def test_two_locks_of_the_same_words_differ(on):
    key, _ = kept_words.new_key(1)
    made, call = chat("a", "b"), uuid4()
    assert kept_words.lock_chat(key, made, call, 1) != kept_words.lock_chat(key, made, call, 1)


# --- which lines stay


def answers(questions, *, marked=(), **scores):
    """`marked` has the names of questions that get a yes."""
    return {
        key: {"noul": 0.9 if key in marked else scores.get(key.split("_")[0], 0.0)}
        for key in questions
    }


@pytest.fixture
def models(monkeypatch):
    """Prism and 105B, pretended. Everything they are asked is written down here."""
    made = SimpleNamespace(asked=[], marked=set(), scores={}, listed=[], fails=())

    async def ask_safely(_seconds, _sarvam, questions, state):
        made.asked.append((questions, state))
        if any(key.split("_")[0] in made.fails for key in questions):
            return None
        return answers(questions, marked=made.marked, **made.scores)

    async def second(_sarvam, _system, text, _schema=None):
        made.asked.append(("105B", text))
        if "105B" in made.fails:
            raise writer.RecapError
        return {"lines": made.listed}

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(writer, "_write", second)
    return made


TURNS = [
    Turn(False, "How was your day?"),
    Turn(True, NEWS),
    Turn(False, "What else is new?"),
    Turn(True, SECRET),
    Turn(False, "That sounds hard."),
    Turn(True, "The neighbour's cat had kittens."),
]


def left(private, *, turns=TURNS, no_mood=False):
    talk = Talk("Rohan", "Mammi", turns, NOW, Language.ENGLISH)
    found = asyncio.run(checker.may_write_down(None, talk, private, no_mood=no_mood))
    return [line.text for line in found]


def test_an_open_chat_is_kept_as_it_was(models):
    assert left(CLEAR) == [turn.text for turn in TURNS]


@pytest.mark.parametrize("name", ["asks", "keep", "reveals"])
def test_a_private_line_goes_with_what_the_ai_said_around_it(models, name):
    models.marked = {f"{name}_line_4"}
    found = left(MONEY)
    assert found == [TURNS[0].text, NEWS, TURNS[5].text]


def test_what_only_the_second_model_finds_goes_too(models):
    models.listed = [4, 99]
    assert SECRET not in left(MONEY)


def test_a_line_of_the_ai_that_repeats_it_goes_alone(models):
    models.marked = {"reveals_line_5"}
    assert left(MONEY) == [turn.text for at, turn in enumerate(TURNS) if at != 4]


@pytest.mark.parametrize("failing", ["asks", "keep", "reveals", "105B", "refuses"])
def test_when_a_check_fails_nothing_it_was_about_is_saved(models, failing):
    models.fails = (failing,)
    assert left(MONEY) == []


def test_an_answer_that_is_missing_counts_as_yes():
    asked = kept_words.by_themselves(["line_1"], MONEY, no_mood=True)
    assert kept_words.goes("line_1", asked, {"reveals_line_1": {"noul": 0.0}})


def test_a_secret_nobody_could_name_leaves_nothing(models):
    """The recap found nothing private, but a line asks for secrecy."""
    models.marked = {"asks_line_4"}
    assert left(CLEAR) == []
    assert left(Private(everything=False, asked=True)) == []


@pytest.mark.parametrize("private", [None, Private()])
def test_tell_him_none_of_this_saves_nothing(models, private):
    assert left(private) == []


def test_what_they_dont_want_to_talk_about_goes(models):
    models.marked = {"avoid_line_4"}
    assert SECRET in left(CLEAR)  # not asked, so not marked
    assert SECRET not in left(replace(CLEAR, avoid=("Doesn't want to talk about money.",)))


def test_after_a_no_to_the_mood_note_feelings_go(models):
    models.marked = {"mood_line_4"}
    assert SECRET in left(CLEAR)
    assert SECRET not in left(CLEAR, no_mood=True)


def test_only_the_ais_words_are_not_a_chat(models):
    models.scores = {"reveals": 0.06}
    assert left(MONEY) == []


def test_dont_write_this_down_is_looked_for_once_more_afterwards(models):
    models.marked = {"refuses"}
    for private in (CLEAR, Private(), None):  # it counts for later calls, so always
        with pytest.raises(checker.Refused):
            left(private)


def test_long_chats_are_checked_in_groups_and_every_line_is(models):
    turns = [Turn(at % 2 == 1, f"line about {at}") for at in range(40)]
    assert len(left(MONEY, turns=turns)) == 40
    seen = {key for asked, _ in models.asked if asked != "105B" for key in asked}
    assert {
        f"{name}_line_{n}" for name in ("asks", "keep", "reveals") for n in range(1, 41)
    } <= seen
    assert max(len(asked) for asked, _ in models.asked if asked != "105B") <= 16


def test_the_recap_says_what_was_private(monkeypatch):
    """The subjects, the marked notes and what to avoid reach the check of the lines."""

    async def _write(_sarvam, _system, _text, schema=None):
        if schema is None:
            return {"text": "Ask how the pickle turned out."}
        if schema is writer._LOOK:
            return {"private": True}
        return {
            "private_subjects": ["money"],
            "avoid": ["Doesn't know anyone called Verma."],
            "notes": [
                {"kind": "fact", "text": "Has a loan.", "private": True},
                {"kind": "story", "text": "Made pickle.", "private": False},
            ],
            "call_back": {"days_from_now": None, "hour": None},
        }

    async def ask_safely(_seconds, _sarvam, questions, _state):
        if "mood" in questions:
            low = {"noul": 0.0}
            mood = {"choice": "okay", "probabilities": {"okay": 0.9}}
            return {"asked_privacy": {"noul": 0.9}, "all_private": low, "mood": mood}
        return None

    monkeypatch.setattr(writer, "_write", _write)
    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    talk = Talk("Rohan", "Mammi", TURNS, NOW, Language.ENGLISH)
    _, private = asyncio.run(writer.write_both(None, talk))
    assert private == Private(
        False, True, ("money", "Has a loan."), ("Doesn't know anyone called Verma.",)
    )


# --- in the call


def test_the_ai_says_that_it_writes_it_down_and_nothing_longer():
    for language, words in CALL_WORDS.items():
        usual = companion_lines("Rohan", language)[Line.COMPANION_INTRO]
        written = companion_lines("Rohan", language, written=True)[Line.COMPANION_INTRO]
        says = words.intro.writes.format(user="Rohan")
        tells = words.intro.tells.format(user="Rohan")
        assert tells in usual
        assert written == usual.replace(tells, says)
        assert len(says.split()) <= 8
        rang = message_lines("Rohan", language, written=True)[Line.OPENING]
        assert says in rang
        assert tells not in rang


def test_the_ai_knows_of_it_only_when_it_is_so():
    usual = instructions("Rohan", "Mammi", Language.ENGLISH)
    assert "written down for" not in usual
    assert "written down for Rohan" in instructions(
        "Rohan", "Mammi", Language.ENGLISH, written=True
    )


@pytest.mark.parametrize("written", [True, False])
@pytest.mark.parametrize("state", list(State))
def test_prism_listens_for_a_no_whenever_they_are_heard(monkeypatch, state, written):
    asked = []

    async def ask_safely(_seconds, _sarvam, questions, _state):
        asked.append(questions)

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    given = (None, state, "…", "", Language.ENGLISH)
    assert not asyncio.run(prism.understand(*given, written)).no_words
    assert ("no_words" in asked[0]) is written
    # What they are asked about a stop or an emergency is the same, word for word.
    usual = decisions.questions(state, Language.ENGLISH)
    assert {key: asked[0][key] for key in usual} == usual


def test_a_doubtful_no_is_a_no():
    assert kept_words.refuses_words({"no_words": {"noul": 0.31}})
    assert not kept_words.refuses_words({"no_words": {"noul": 0.1}})


# --- a whole call, on the made-up database


@pytest.fixture
def home(world, on):
    """A user who keeps the words of chats, and someone on their list."""
    user = world.account("Rohan")
    assert user.put("/api/words", json={"keep": "30_days"}).status_code == 204
    person = world.person(user, "Mammi", consent_at=store._now(), language="en")
    return SimpleNamespace(world=world, user=user, person=person, id=world.user(user)["id"])


def ring(home, **values) -> dict:
    row = {"person_id": home.person["id"], "created_at": store._now()} | values
    return home.world.db._add("calls", row, "", {})


@pytest.fixture
def finish(home, models, monkeypatch):
    """Run the end of a call, as the worker does. Returns the row of the call."""

    async def write_both(_sarvam, _talk):
        if home.private is None:
            raise writer.RecapError
        return recap.Recap(), home.private

    monkeypatch.setattr(writer, "write_both", write_both)
    monkeypatch.setattr(agent, "build_session", lambda *_: None)
    monkeypatch.setattr(agent.voice, "client", lambda: None)
    monkeypatch.setattr(at_work.asyncio, "sleep", _at_once)
    monkeypatch.setattr(unread, "WAITS", (0.01,))
    monkeypatch.setattr(agent, "UNREAD_SECONDS", 0.5)
    monkeypatch.setattr(agent, "NOBODY_READ_SECONDS", 0.5)
    home.private = CLEAR

    def run(outcome=Outcome.COMPANION, *, turns=TURNS, during=None, call=None):
        row = call or ring(home)

        async def scenario():
            record = await store.find_call(UUID(row["id"]))
            made = agent.Call(SimpleNamespace(), record, [], [])
            made.words = await at_work.for_call(record, made.person, [])
            home.told = made.words is not None
            if during:
                await during(made)
            made.flow.state, made.flow.outcome = State.ENDED, outcome
            made.talk = list(turns)
            await made.finish()

        asyncio.run(scenario())
        return row

    return run


async def _at_once(_seconds):
    pass


@pytest.mark.parametrize("answer", [0.0, 0.9])
@pytest.mark.parametrize("state", list(State))
@pytest.mark.parametrize("marked", ["stop", "emergency"])
def test_a_no_never_hides_a_stop_or_an_emergency(state, marked, answer):
    asked = decisions.questions(state, Language.ENGLISH, written=True)
    found = {
        key: {"noul": 0.9 if key == marked else 0.0}
        if one["type"] == "noul"
        else {"choice": "free", "probabilities": dict.fromkeys(one["criteria"], 0.0)}
        for key, one in asked.items()
    } | {"no_words": {"noul": answer}}
    assert decisions.read(state, found, Language.ENGLISH) == Event(marked)
    assert decisions.asks_to_stop(state, found, Language.ENGLISH) is (marked == "stop")


def say(made, state, reading):
    """Someone says something at this point of the call, and Prism reads it so."""

    async def understand(*_args):
        return reading

    async def scenario():
        made.disclosed.set()
        made.flow.state = state
        made.flow.chatted = state is State.COMPANION
        made.session = SimpleNamespace(user_state="listening", agent_state="listening")
        made.dispatch = lambda event, **_: made.dispatched.append(event) or True
        made.dispatched = []
        made.changed = {}
        made.clips = SimpleNamespace(change=lambda line, maker: made.changed.update({line: maker}))
        made.told_ai = []
        made.companion = SimpleNamespace(update_instructions=lambda text: _note(made, text))
        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(agent.prism, "understand", understand)
            await made.heard("yes, but don't write this down")
        if made.saves:
            await asyncio.wait(made.saves)

    return scenario()


async def _note(made, text):
    made.told_ai.append(text)


@pytest.mark.parametrize("state", [State.CHECKING_THEM, State.CHECKING_ME])
@pytest.mark.parametrize("event", [Event.THEY_ARE_FREE, None])
def test_a_no_before_the_chat_counts_and_the_ai_says_the_usual(home, finish, state, event):
    async def during(made):
        await say(made, state, prism.Reading(event, no_words=True))
        assert made.dispatched == ([event] if event else [])
        [(line, maker)] = made.changed.items()
        assert line is Line.COMPANION_INTRO
        usual = companion_lines("Rohan", Language.ENGLISH)[Line.COMPANION_INTRO]
        assert usual in maker.args
        assert "written down for" not in made.told_ai[-1]

    finish(during=during)
    assert home.person["words_refused_at"]
    assert kept(home) == []


@pytest.mark.parametrize("event", [Event.STOP, Event.EMERGENCY])
@pytest.mark.parametrize("state", [State.CHECKING_THEM, State.CHECKING_ME])
def test_a_no_beside_a_stop_or_an_emergency_never_holds_it_up(home, finish, state, event):
    async def during(made):
        await say(made, state, prism.Reading(event, no_words=True))
        assert made.dispatched == [event]
        assert not made.changed and not made.told_ai  # no chat comes, so nothing is prepared

    finish(during=during)
    assert home.person["words_refused_at"]


def test_a_turn_before_the_chat_that_nobody_could_check_means_nothing_is_kept(home, finish):
    async def during(made):
        await say(made, State.CHECKING_THEM, prism.Reading(Event.UNCLEAR, failed=True))
        assert made.changed

    finish(during=during)
    assert kept(home) == []
    assert home.person["words_refused_at"] is None  # they didn't say it, so later calls may ask


def test_in_the_chat_a_failed_check_is_made_up_for_afterwards(home, finish):
    async def during(made):
        await say(made, State.COMPANION, prism.Reading(None, failed=True))
        assert not made.changed

    finish(during=during)
    assert len(kept(home)) == 1


def test_a_no_when_asked_for_a_time_isnt_shown_to_the_user(home, finish):
    async def during(made):
        await say(made, State.WRAP_UP, prism.Reading(None, no_words=True))
        assert made.dispatched == [Event.GAVE_TIME]
        assert made.note is None or "write" not in made.note

    finish(Outcome.BUSY, during=during)
    assert home.person["words_refused_at"]


# --- talking again on the same link


def again(home, row) -> dict:
    """The link is answered once more, as the API notes it."""
    [stored] = [one for one in home.world.db.rows("calls") if one["id"] == row["id"]]
    stored["answers"] += 1
    return stored


@pytest.mark.parametrize("second", [*Outcome, "all private", "refused", "no recap"])
def test_the_next_round_first_deletes_what_the_last_one_left(home, finish, models, second):
    row = finish()
    [before] = kept(home)
    before = dict(before)
    outcome = second if isinstance(second, Outcome) else Outcome.COMPANION
    if second == "all private":
        home.private = Private()
    if second == "refused":
        models.marked = {"refuses"}
    if second == "no recap":
        home.private = None
    again(home, row)
    assert home.user.get(f"/api/words/calls/{row['id']}").status_code == 404  # as they talk
    finish(outcome, call=row)
    left = kept(home)
    if second is Outcome.COMPANION:
        assert len(left) == 1
        assert left[0]["ciphertext"] != before["ciphertext"]
    else:
        assert left == []


def test_a_round_without_words_deletes_too(home, finish):
    row = finish()
    home.user.put("/api/words", json={"keep": None})
    finish(call=again(home, row))
    assert not home.told
    assert kept(home) == []


def test_if_that_delete_fails_nothing_new_is_saved_and_the_clean_up_tries_again(
    home, finish, monkeypatch
):
    row = finish()
    [before] = kept(home)

    async def down(_call_id):
        raise store.StoreError("down")

    with monkeypatch.context() as broken:
        broken.setattr(saved, "forget_call", down)
        finish(call=again(home, row))
    assert kept(home) == [before]
    [past] = home.user.get(f"/api/people/{home.person['id']}").json()["recaps"]
    assert not past["has_words"]
    assert home.user.get(f"/api/words/calls/{row['id']}").status_code == 404
    path = f"/api/people/{home.person['id']}/words/search"
    assert home.user.post(path, json={"text": "pickle"}).json() == []
    assert NEWS not in home.user.get("/api/words/file?timezone=Asia/Kolkata").text
    clean_up(home, monkeypatch)
    assert kept(home) == []


def test_a_round_that_is_saved_late_never_replaces_a_newer_one(home):
    row = ring(home)

    async def scenario():
        old = await store.find_call(UUID(row["id"]))
        again(home, row)
        return await saved.save(old, chat("a", "b"))

    assert asyncio.run(scenario()) is False
    assert kept(home) == []


def clean_up(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s")
    answer = home.user.get("/api/clean-up", headers={"Authorization": "Bearer s"})
    assert answer.status_code == 200


def test_switched_off_the_clean_up_leaves_the_tables_alone(home, monkeypatch):
    monkeypatch.setenv("KEEP_WORDS", "")
    home.world.db.log.clear()
    clean_up(home, monkeypatch)
    touched = {table for _, table in home.world.db.log}
    assert touched.isdisjoint({"saved_words", "word_keys", "rpc/forget_old_rounds"})


# --- under 18


def test_becoming_a_minor_during_the_call_counts(home, finish):
    async def during(_made):
        home.person["is_adult"] = False

    finish(during=during)
    assert kept(home) == []


def test_crossing_18_deletes_what_is_saved(home):
    write(home, "a", NEWS)
    path = f"/api/people/{home.person['id']}"
    assert home.user.patch(path, json={"age_group": "60_74"}).status_code == 204
    assert len(kept(home)) == 1
    assert home.user.patch(path, json={"age_group": "13_17"}).status_code == 204
    assert kept(home) == []


def kept(home) -> list[dict]:
    return home.world.db.rows("saved_words")


def test_a_chat_is_saved_locked_and_the_user_can_read_it(home, finish):
    row = finish()
    [one] = kept(home)
    assert set(one) >= {"call_id", "user_id", "made_at", "delete_at", "nonce", "ciphertext"}
    assert NEWS not in json.dumps(home.world.db.tables)
    ends = datetime.fromisoformat(one["delete_at"]) - datetime.fromisoformat(one["made_at"])
    assert ends == timedelta(days=30)
    shown = home.user.get(f"/api/words/calls/{row['id']}")
    assert shown.headers["cache-control"] == "no-store"
    assert [line["text"] for line in shown.json()["lines"]] == [turn.text for turn in TURNS]
    [past] = home.user.get(f"/api/people/{home.person['id']}").json()["recaps"]
    assert past["has_words"]


def test_a_private_line_never_reaches_the_database(home, finish, models, monkeypatch, caplog):
    """Not in any request, not in a log, and nothing shows that something is missing."""
    caplog.set_level(logging.DEBUG)
    sent, opened = [], []
    send, lock = store._send, kept_words.lock_chat

    async def watch(*args, **more):
        sent.append(repr((args, more)))
        return await send(*args, **more)

    def look(key, made, *place):
        opened.append(made)
        return lock(key, made, *place)

    monkeypatch.setattr(store, "_send", watch)
    monkeypatch.setattr(kept_words, "lock_chat", look)
    home.private, models.listed = MONEY, [4]
    row = finish()
    assert SECRET not in "".join(sent) + caplog.text + repr(opened)
    [made] = opened  # what went into the lock
    assert [line.text for line in made.lines] == [TURNS[0].text, NEWS, TURNS[5].text]
    shown = home.user.get(f"/api/words/calls/{row['id']}").json()
    assert set(shown) == {"language", "lines"}
    assert all(set(line) == {"by_person", "text"} for line in shown["lines"])
    for text in (NEWS, "kittens"):
        assert text not in caplog.text


@pytest.mark.parametrize(
    "outcome", [outcome for outcome in Outcome if outcome is not Outcome.COMPANION]
)
def test_only_a_chat_with_the_ai_is_written_down(home, finish, outcome):
    finish(outcome)
    assert kept(home) == []


def test_nothing_is_saved_when_the_recap_failed(home, finish):
    home.private = None
    row = finish()
    assert row["recap"] == "failed"
    assert kept(home) == []


@pytest.mark.parametrize("event", [Event.STOP, Event.EMERGENCY])
def test_a_stop_or_an_emergency_counts_whatever_the_call_ended_with(home, finish, event):
    async def during(made):
        made.words.heard(prism.Reading(event))

    finish(during=during)
    assert kept(home) == []


@pytest.mark.parametrize(
    ("whose", "values"),
    [
        ("person", {"is_adult": False}),
        ("person", {"words_refused_at": "2026-12-01T10:00:00+00:00"}),
        ("user", {"keep_words": None}),
        ("user", {"keep_words_since": "2100-01-01T00:00:00+00:00"}),  # switched on after the call
        ("user", {"auth_user_id": None}),  # a visitor
    ],
)
def test_who_is_never_written_down(home, finish, whose, values):
    row = home.person if whose == "person" else home.world.user(home.user)
    row |= values
    finish()
    assert not home.told  # so the AI doesn't say that it writes it down either
    assert kept(home) == []


def test_a_chat_is_kept_also_where_the_ai_would_translate_once_the_user_joins(home, finish):
    home.person |= {"translate_calls": True, "language": "ta"}
    finish()
    assert len(kept(home)) == 1


def test_a_new_account_keeps_nothing_before_it_was_told(home, finish):
    """However they signed in. The app tells them once, and switches it on with that."""
    user = home.world.user(home.user)
    new = home.world.user(home.world.account("Tara"))
    user |= {key: new[key] for key in ("keep_words", "keep_words_since")}
    assert home.user.get("/api/words").json()["undecided"] is True
    finish()
    assert not home.told and kept(home) == []
    home.user.put("/api/words", json={"keep": "30_days"})
    assert home.user.get("/api/words").json()["undecided"] is False
    finish()
    assert len(kept(home)) == 1


def test_who_said_no_or_was_there_before_is_never_told_again(home):
    home.user.put("/api/words", json={"keep": None})
    assert home.user.get("/api/words").json()["undecided"] is False
    home.world.user(home.user).update(keep_words=None, keep_words_since=None)
    assert home.user.get("/api/words").json()["undecided"] is False


def test_without_the_switch_nothing_is_there(home, finish, monkeypatch):
    call = ring(home)
    monkeypatch.setenv("KEEP_WORDS", "")

    async def alone(_sarvam, _talk):
        return recap.Recap()

    monkeypatch.setattr(writer, "write", alone)
    home.world.db.log.clear()
    finish(call=call)
    assert not home.told
    assert kept(home) == []
    assert {"saved_words", "word_keys"}.isdisjoint(table for _, table in home.world.db.log)
    for method, path in (
        ("get", "/api/words"),
        ("put", "/api/words"),
        ("delete", "/api/words"),
        ("get", "/api/words/file?timezone=Asia/Kolkata"),
        ("get", f"/api/words/calls/{call['id']}"),
        ("post", f"/api/people/{home.person['id']}/words/search"),
        ("get", f"/api/calls/{call['id']}/words"),
        ("post", f"/api/calls/{call['id']}/words/refuse"),
        ("delete", f"/api/calls/{call['id']}/words"),
    ):
        assert home.user.request(method, path).status_code == 404, path
    assert home.user.get("/api/me").json()["can_keep_words"] is False


def test_said_in_the_chat_it_counts_for_this_call_and_all_later_ones(home, finish):
    async def during(made):
        made.disclosed.set()
        made.flow.state = State.COMPANION
        made.session = SimpleNamespace(user_state="listening", agent_state="listening")
        original = prism.understand

        async def understand(*_args):
            return prism.Reading(None, no_words=True)

        agent.prism.understand = understand
        try:
            await made.heard("please don't write this down")
        finally:
            agent.prism.understand = original
        await asyncio.wait(made.saves)

    finish(during=during)
    assert home.person["words_refused_at"]
    finish()
    assert not home.told
    assert kept(home) == []


def test_a_no_that_was_only_noticed_afterwards_counts_too(home, finish, models):
    models.marked = {"refuses"}
    finish()
    assert home.person["words_refused_at"]
    assert kept(home) == []


def test_the_recap_is_there_even_when_the_words_cant_be_saved(home, finish, monkeypatch, caplog):
    async def broken(*_args):
        raise ValueError(SECRET)

    monkeypatch.setattr(saved, "save", broken)
    row = finish()
    assert row["recap"] == "ready"
    assert kept(home) == []
    assert SECRET not in caplog.text


def test_without_a_recap_the_words_go_again(home, finish, monkeypatch):
    async def broken(*_args):
        raise store.StoreError("down")

    monkeypatch.setattr(store, "save_recap", broken)
    monkeypatch.setattr(agent.asyncio, "sleep", _at_once)
    finish()
    assert kept(home) == []


def test_a_decision_while_it_is_being_saved_still_counts(home, monkeypatch):
    call = ring(home)
    send = store._send

    async def and_then_refuse(method, table, **more):
        found = await send(method, table, **more)
        if (method, table) == ("POST", "saved_words"):
            home.person["words_refused_at"] = store._now()
        return found

    monkeypatch.setattr(store, "_send", and_then_refuse)

    async def scenario():
        record = await store.find_call(UUID(call["id"]))
        return await saved.save(record, chat("a", "b"))

    assert asyncio.run(scenario()) is False
    assert kept(home) == []


def test_two_keys_made_at_once_become_one(home):
    async def both():
        return await asyncio.gather(saved._key(home.id), saved._key(home.id))

    one, other = asyncio.run(both())
    assert one == other
    assert len(home.world.db.rows("word_keys")) == 1


# --- how long


def write(home, *texts, days_ago=0, **values) -> dict:
    """A chat that is saved already."""
    made = datetime.now(UTC) - timedelta(days=days_ago)
    since = home.world.user(home.user)
    since["keep_words_since"] = "2020-01-01T00:00:00+00:00"
    row = ring(home, created_at=made.isoformat(), recap="ready", outcome="companion", **values)

    async def scenario():
        return await saved.save(await store.find_call(UUID(row["id"])), chat(*texts))

    assert asyncio.run(scenario())
    return row


def ends(home) -> list:
    return [one["delete_at"] and one["delete_at"][:10] for one in kept(home)]


def test_a_shorter_time_counts_for_what_is_saved_and_a_longer_one_doesnt(home):
    home.user.put("/api/words", json={"keep": "until_deleted"})
    write(home, "a", "b")
    assert ends(home) == [None]
    home.user.put("/api/words", json={"keep": "year"})
    year = ends(home)
    home.user.put("/api/words", json={"keep": "30_days"})
    month = ends(home)
    assert month < year
    home.user.put("/api/words", json={"keep": "until_deleted"})
    assert ends(home) == month


def test_switching_off_stops_it_and_keeps_what_is_there(home):
    row = write(home, "a", NEWS)
    home.user.put("/api/words", json={"keep": None})
    assert home.user.get("/api/words").json() == {
        "keep": None,
        "undecided": False,
        "any_saved": True,
        "endless": False,
    }
    assert home.user.get(f"/api/words/calls/{row['id']}").status_code == 200


def test_changing_the_time_doesnt_count_as_switching_on_again(home):
    since = home.world.user(home.user)["keep_words_since"]
    home.user.put("/api/words", json={"keep": "year"})
    assert home.world.user(home.user)["keep_words_since"] == since


def test_what_is_due_cant_be_read_and_the_clean_up_takes_it_away(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s")
    home.user.put("/api/words", json={"keep": "30_days"})
    old, new = write(home, "a", NEWS, days_ago=31), write(home, "a", NEWS, days_ago=29)
    assert home.user.get(f"/api/words/calls/{old['id']}").status_code == 404
    found = home.user.post(
        f"/api/people/{home.person['id']}/words/search", json={"text": "pickle"}
    ).json()
    assert [one["call_id"] for one in found] == [new["id"]]
    assert home.user.get("/api/clean-up", headers={"Authorization": "Bearer s"}).status_code == 200
    assert [one["call_id"] for one in kept(home)] == [new["id"]]


# --- using it


def test_searching_finds_the_line_whatever_the_case(home):
    write(home, "How are you?", NEWS)
    write(home, "How are you?", "Fine.")
    path = f"/api/people/{home.person['id']}/words/search"
    [found] = home.user.post(path, json={"text": "MANGO  pickle"}).json()
    assert [line["text"] for line in found["lines"]] == [NEWS]
    assert home.user.post(path, json={"text": "p"}).status_code == 422
    assert not any("pickle" in repr(asked).lower() for asked in home.world.db.asked)


def test_everything_can_be_downloaded_and_deleted(home, monkeypatch):
    monkeypatch.setattr(saved, "PAGE", 2)
    for n in range(5):
        write(home, "How are you?", f"Story {n}.", days_ago=5 - n)
    answer = home.user.get("/api/words/file?timezone=Asia/Kolkata")
    assert answer.headers["content-type"].startswith("text/plain")
    assert "attachment" in answer.headers["content-disposition"]
    assert answer.headers["cache-control"] == "no-store"
    said = [line for line in answer.text.splitlines() if line.startswith("Mammi: ")]
    assert said == [f"Mammi: Story {n}." for n in range(5)]
    assert home.user.delete("/api/words").status_code == 204
    assert kept(home) == []
    assert home.user.get("/api/words").json()["any_saved"] is False


def test_trouble_with_the_key_shows_before_the_download_begins(home, monkeypatch):
    write(home, "a", NEWS)
    monkeypatch.setenv("WORDS_KEY", base64.urlsafe_b64encode(b"x" * 32).decode())
    answer = home.user.get("/api/words/file?timezone=Asia/Kolkata")
    assert answer.status_code == 500
    assert "attachment" not in answer.headers.get("content-disposition", "")


def test_only_what_has_no_end_is_shortened_by_a_year(home):
    write(home, "a", "b")
    assert home.user.get("/api/words").json()["endless"] is False
    home.user.put("/api/words", json={"keep": "until_deleted"})
    write(home, "a", "b")
    assert home.user.get("/api/words").json()["endless"] is True


def test_another_account_gets_nothing(home):
    row = write(home, "How are you?", NEWS)
    other = home.world.account("Tara")
    assert other.get(f"/api/words/calls/{row['id']}").status_code == 404
    path = f"/api/people/{home.person['id']}/words/search"
    assert other.post(path, json={"text": "pickle"}).status_code == 404
    assert NEWS not in other.get("/api/words/file?timezone=Asia/Kolkata").text
    other.delete("/api/words")
    assert len(kept(home)) == 1


def test_a_visitor_has_no_such_thing(home):
    visitor = home.world.browser()
    visitor.post("/api/visit", json={})
    assert visitor.get("/api/me").json()["can_keep_words"] is False
    for path in ("/api/words", "/api/words/file?timezone=Asia/Kolkata"):
        assert visitor.get(path).status_code == 403
    assert visitor.put("/api/words", json={"keep": "year"}).status_code == 403


def test_deleting_takes_the_words_and_the_key_along(home, monkeypatch):
    call = write(home, "a", "b")
    write(home, "a", "b")
    asyncio.run(store._send("DELETE", "calls", params={"id": f"eq.{call['id']}"}))
    assert len(kept(home)) == 1
    assert home.user.delete(f"/api/people/{home.person['id']}").status_code == 204
    assert kept(home) == []
    assert home.world.db.rows("word_keys")
    asyncio.run(store.forget_user(home.id))
    assert home.world.db.rows("word_keys") == []


def test_a_row_that_was_moved_shows_no_words_and_no_details(home, caplog):
    one, other = write(home, "a", NEWS), write(home, "a", "b")
    first, second = kept(home)
    first["ciphertext"], second["ciphertext"] = second["ciphertext"], first["ciphertext"]
    for call in (one, other):
        answer = home.user.get(f"/api/words/calls/{call['id']}")
        assert answer.status_code == 500
        assert NEWS not in answer.text
    assert NEWS not in caplog.text


# --- the person on the line


def test_the_page_of_the_call_says_it_and_takes_a_no(home, finish):
    row, them = ring(home), home.world.browser()
    path = f"/api/calls/{row['id']}/words"
    assert them.get(path).json() == {"writes_for": "Rohan", "refused": False, "saved": False}
    proof = them.post(f"{path}/refuse").json()["proof"]
    finish(call=row)
    assert not home.told
    assert kept(home) == []
    # Whoever has only the link, such as the user, learns nothing and can't take it back.
    nothing = {"writes_for": None, "refused": False, "saved": False}
    assert them.get(path).json() == nothing
    assert home.user.post(f"{path}/allow", json={"proof": "0" * 64}).status_code == 403
    assert them.get(path, headers={"X-Words-Proof": proof}).json() == nothing | {"refused": True}
    assert them.post(f"{path}/allow", json={"proof": f"{'0' * 64},{proof}"}).status_code == 204
    assert them.get(path).json()["writes_for"] == "Rohan"
    assert them.get(path, headers={"X-Words-Proof": proof}).json()["refused"] is False


def test_an_old_proof_doesnt_undo_a_newer_no(home):
    them, path = home.world.browser(), f"/api/calls/{ring(home)['id']}/words"
    old = them.post(f"{path}/refuse").json()["proof"]
    home.person["words_refused_at"] = "2027-01-01T00:00:00+00:00"
    assert them.post(f"{path}/allow", json={"proof": old}).status_code == 403


def test_the_user_never_sees_that_they_refused(home):
    home.person["words_refused_at"] = home.person["words_deleted_at"] = store._now()
    for path in (f"/api/people/{home.person['id']}", "/api/people", "/api/today", "/api/words"):
        text = home.user.get(path).text
        assert "refused_at" not in text
        assert "deleted_at" not in text
    edit = {"words_refused_at": None}
    assert home.user.patch(f"/api/people/{home.person['id']}", json=edit).status_code == 422


def test_they_can_have_it_all_deleted_also_what_isnt_saved_yet(home, finish):
    write(home, "a", NEWS, days_ago=2)
    row, them = ring(home), home.world.browser()
    path = f"/api/calls/{row['id']}/words"
    assert them.get(path).json()["saved"] is True

    async def during(_made):
        assert them.delete(path).status_code == 204

    finish(call=row, during=during)
    assert kept(home) == []
    finish()  # later calls are written down again: they didn't say no to that
    assert len(kept(home)) == 1


def test_nobody_reads_a_word_with_the_link(home):
    row = write(home, "a", NEWS)
    them = home.world.browser()
    assert NEWS not in them.get(f"/api/calls/{row['id']}/words").text
    assert them.get(f"/api/words/calls/{row['id']}").status_code != 200
    assert them.get(f"/api/calls/{uuid4()}/words").status_code == 404


def test_a_caller_with_an_account_can_say_no_there(world, two, on):
    one, other, mine, theirs = two
    other.put("/api/words", json={"keep": "year"})
    path = rung(one, mine)
    assert one.get(f"{path}/words").json()["writes_for"] == mine["name"]
    assert other.get(f"{path}/words").status_code == 404  # it isn't their chat
    assert world.account("Zoya").get(f"{path}/words").status_code == 404
    # The link routes are for calls with a link: there this ID would mean the other person.
    assert one.get(f"/api/calls/{path.rsplit('/', 1)[1]}/words").status_code == 404
    proof = one.post(f"{path}/words/refuse").json()["proof"]
    assert theirs["words_refused_at"]
    assert mine["words_refused_at"] is None
    assert one.get(f"{path}/words").json()["writes_for"] is None
    assert one.post(f"{path}/words/allow", json={"proof": proof}).status_code == 204
    assert theirs["words_refused_at"] is None


def test_the_ai_that_answers_for_someone_writes_into_their_space(
    world, two, on, models, monkeypatch
):
    from livekit.agents.llm import LLM

    from elefonto.worker.message import MessageCall, on_the_line

    # Made inside a running loop, it would connect ahead of the first question.
    monkeypatch.setattr(LLM, "prewarm", lambda *_args, **_more: None)

    one, other, mine, _ = two
    other.put("/api/words", json={"keep": "year"})
    path = rung(one, mine)
    other.post(f"{path}/decline")
    one.post(f"{path}/jumbo")
    _, row = rows_of(world, path)

    async def scenario():
        record = await store.find_call(row["id"])
        rang = await agent.direct.for_message(record.id)
        person = on_the_line(rang.caller.user, rang.caller.person, record.person)
        made = MessageCall(SimpleNamespace(), record, person, record.user)
        made.words = await at_work.for_call(record, person, [])
        says = CALL_WORDS[made.language].intro.writes.format(user=made.user_name)
        assert says in str(made.lines_to_speak()._makers)
        talk = Talk("Tara", "Meera", TURNS, NOW, Language.ENGLISH)
        await made.words.keep(None, talk, CLEAR)

    asyncio.run(scenario())
    [kept_one] = world.db.rows("saved_words")
    assert kept_one["user_id"] == world.user(other)["id"]
    row["recap"] = "ready"
    assert other.get(f"/api/words/calls/{row['id']}").status_code == 200
    assert one.get(f"/api/words/calls/{row['id']}").status_code == 404


def test_every_period_has_an_end_or_says_that_it_has_none():
    made = datetime(2026, 1, 1, tzinfo=UTC)
    found = [kept_words.delete_at(keep, made) for keep in Keep]
    assert found == [made + timedelta(days=30), made + timedelta(days=365), None]


@pytest.mark.parametrize("keeps", [True, False])
def test_an_invitation_says_it_only_when_it_is_so(world, on, keeps):
    one, other = world.account("Meera"), world.account("Tara")
    one.put("/api/words", json={"keep": "year" if keeps else None})
    code = invite(one, world.person(one, "Didi", timezone="Asia/Kolkata"))
    for looking in (other, world.browser()):
        found = looking.post("/api/connect/look", json={"code": code}).json()
        assert found["writes"] is keeps


# --- someone with an account, about what others have


@pytest.fixture
def about(world, two, on):
    """Tara said something to the AI, on a call from Meera and on one of her own."""
    one, other, mine, _theirs = two
    assert one.put("/api/words", json={"keep": "year"}).status_code == 204
    for number in range(2):
        row = world.db._add("calls", {"person_id": mine["id"], "recap": "ready"}, "", {})

        async def scenario(call_id=row["id"], number=number):
            return await saved.save(await store.find_call(UUID(call_id)), chat("a", str(number)))

        assert asyncio.run(scenario())
    return SimpleNamespace(world=world, whose=one, about=other, person=mine)


@pytest.mark.parametrize("since", ["nothing", "stopped", "disconnected"])
def test_they_can_delete_what_others_have_as_long_as_it_exists(about, since):
    path = "/api/words/about-me"
    if since == "stopped":
        asyncio.run(store.stop_calls(about.person["id"]))
    if since == "disconnected":
        for row in about.world.db.rows("people"):
            if row["user_id"] == about.world.user(about.about)["id"] and row["linked_user_id"]:
                assert about.about.delete(f"/api/people/{row['id']}").status_code == 204
    assert about.about.get(path).json() == {"any": True}  # and never whose app has it
    assert about.whose.get(path).json() == {"any": False}
    about.whose.delete(path)
    assert len(about.world.db.rows("saved_words")) == 2
    assert about.about.delete(path).status_code == 204
    assert about.world.db.rows("saved_words") == []
    assert about.about.get(path).json() == {"any": False}
    seen = about.whose.get(f"/api/people/{about.person['id']}")
    assert "deleted_at" not in seen.text


def test_with_their_account_goes_what_others_have(about):
    asyncio.run(store.forget_user(about.world.user(about.about)["id"]))
    assert about.world.db.rows("saved_words") == []
