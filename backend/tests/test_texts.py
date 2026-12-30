"""Texts, both ways, through a link: who may get one, what is checked, and that no AI reads them."""

import asyncio
import base64
import json
import re
from datetime import UTC, datetime, timedelta

import pytest

from elefonto import notify, store
from elefonto.api import messages as module
from elefonto.config import ROOT
from elefonto.core import kept_words, message
from elefonto.core.language import Language
from elefonto.core.rules import Refusal
from elefonto.sarvam import dictate, prism, translate, voice
from elefonto.stores import messages as kept

from .test_chat import AGREED, NOW, ago, home, needs_help, read, recap  # noqa: F401
from .test_voice import wav
from .world import world  # noqa: F401

TEXT = "  कल <b>लड्डू</b> [2]\nwww.example.com  "
THEIRS = {"user_name", "language", "in_voice", "can_open", "can_answer", "text"}
SAFE = {"stop": 0.0, "emergency": 0.0, "stop_in_hindi": 0.0, "in_hindi": 0.0}


@pytest.fixture
def texts(home, monkeypatch):  # noqa: F811
    """`models` has everything that any AI was given."""
    home.models, home.scores, home.heard = [], dict(SAFE), "अच्छा लगा"
    home.mother["language"] = "hi"

    async def ask_safely(*given):
        home.models.append(json.dumps(given[2:], ensure_ascii=False, default=str))
        return home.scores and {key: {"noul": value} for key, value in home.scores.items()}

    async def write_down(_clip, names, rules=None):
        home.models.append(json.dumps(names, ensure_ascii=False))
        return dictate.Written(home.heard, rough=False)

    async def never(*given, **_more):
        home.models.append(repr(given))
        raise AssertionError("no AI may be asked for this")

    monkeypatch.setattr(voice, "client", lambda: None)
    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(dictate, "write_down", write_down)
    for where, name in (
        (translate, "message"),
        (translate, "in_their_words"),
        (translate, "is_english"),
        (voice, "companion_clip"),
        (voice, "in_own_voice"),
    ):
        monkeypatch.setattr(where, name, never)
    monkeypatch.setattr(module, "why_not_call", at_noon)
    return home


def at_noon(person, _now):
    """The real rule, at an hour when calls are allowed."""
    from elefonto.core.rules import why_not_call

    return why_not_call(person, datetime(2026, 12, 28, 6, tzinfo=UTC))


def send(world, text=TEXT, client=None):  # noqa: F811
    path = f"/api/people/{world.mother['id']}/texts"
    return (client or world.me).post(path, json={"text": text})


def their(world, path, **given):  # noqa: F811
    """What the person asks for: no cookie, only the code."""
    return world.browser().post(f"/api/messages/{path}", **given)


def opened(world, code):  # noqa: F811
    return their(world, "open", json={"code": code})


def answer(world, code, text="हाँ"):  # noqa: F811
    return their(world, "write-back", json={"code": code, "text": text})


def row(world):  # noqa: F811
    """As it is in the database, where the words are locked."""
    return world.db.rows("messages")[-1]


def words_of(world, one=None):  # noqa: F811
    """The same, opened."""
    user_id = world.user(world.me)["id"]
    key = asyncio.run(kept.key_of(user_id))
    return kept.opened(one or row(world), user_id, key)


# --- one text there and back


def test_a_text_arrives_exactly_as_it_was_typed_and_so_does_the_answer(texts):
    made = send(texts)
    assert made.status_code == 201 and made.json()["language"] == "hi"
    found = opened(texts, made.json()["code"]).json()
    assert found["text"] == TEXT
    assert set(found) == THEIRS
    back = " ठीक है!\n<i>जल्दी</i> आना "
    said = answer(texts, made.json()["code"], back).json()
    assert said == {"text": back, "emergency": False, "stopped": False}
    [sent, got] = read(texts).json()["entries"]
    assert (sent["text"], sent["in_voice"], sent["opened"], sent["says"]) == (
        TEXT,
        False,
        True,
        None,
    )
    assert (got["text"], got["shown"]) == (back, None)
    assert texts.told[-1][1]["kind"] == "answered"
    assert "ठीक" not in json.dumps(texts.told[-1], ensure_ascii=False)  # who, never what


def test_it_needs_no_copied_voice_and_no_switch_for_messages_in_one(texts, monkeypatch):
    monkeypatch.delenv("OWN_VOICE_MESSAGES", raising=False)
    assert texts.db.rows("voices") == []
    code = send(texts).json()["code"]
    assert opened(texts, code).status_code == answer(texts, code).status_code == 200
    assert (row(texts)["voice_id"], row(texts)["approved"]) == (None, None)


def test_they_can_answer_a_text_by_talking(texts):
    code = send(texts).json()["code"]
    found = their(texts, "answer", content=wav(3), headers={"X-Code": code})
    assert found.json()["text"] == "अच्छा लगा" == words_of(texts)["answer"]


def test_a_text_is_never_spoken_and_a_message_in_a_voice_is_not_answered_in_text(
    texts, monkeypatch
):
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    code = send(texts).json()["code"]
    assert their(texts, "listen", json={"code": code}).status_code == 404
    row(texts).update(voice_id="voice-1", approved="x")
    assert answer(texts, code).status_code == 404
    assert "text" not in opened(texts, code).json()


@pytest.mark.parametrize("wrong", ["", "  \n ", "x" * (message.LONGEST + 1), "a\0b"])
def test_an_empty_or_too_long_text_goes_neither_way(texts, wrong):
    assert send(texts, wrong).status_code == 422
    code = send(texts).json()["code"]
    assert answer(texts, code, wrong).status_code == 422
    assert row(texts)["answers"] == 0


# --- the switch, and who may get one


def test_without_the_switch_there_are_no_texts(texts, monkeypatch):
    code = send(texts).json()["code"]
    answer(texts, code)
    monkeypatch.delenv("CHAT")
    before = len(texts.db.log)
    assert send(texts).status_code == opened(texts, code).status_code == 404
    assert answer(texts, code).status_code == 404
    assert ("GET", "messages") not in texts.db.log[before:]
    assert texts.me.get("/api/messages/answers").json() == []
    # With only messages in a voice, nothing there shows a text either.
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    assert opened(texts, code).status_code == answer(texts, code).status_code == 404
    assert texts.me.get("/api/messages/answers").json() == []
    assert texts.me.get(f"/api/people/{texts.mother['id']}/messages").json() == []


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"consent_at": None}, "no_consent"),
        ({"stopped_at": AGREED}, "stopped"),
        ({"stop_heard_at": AGREED}, "may_have_stopped"),
        ({"is_adult": False}, "adults_only"),
    ],
)
def test_only_adults_who_agreed_and_never_after_a_stop(texts, changed, reason):
    code = send(texts).json()["code"]
    texts.mother.update(changed)
    for refused in (send(texts), opened(texts, code), answer(texts, code)):
        assert (refused.status_code, refused.json()["detail"]) == (409, reason)
    spoken = their(texts, "answer", content=wav(3), headers={"X-Code": code})
    assert spoken.json()["detail"] == reason
    assert len(texts.db.rows("messages")) == 1 and row(texts)["answered_at"] is None
    assert texts.models == []


def test_it_is_written_only_in_calling_hours_but_read_at_any(texts, monkeypatch):
    code = send(texts).json()["code"]
    monkeypatch.setattr(module, "why_not_call", lambda *_: Refusal.OUTSIDE_HOURS)
    assert send(texts).json()["detail"] == "outside_hours"
    assert opened(texts, code).status_code == 200


def test_the_hours_of_someone_with_an_account_are_never_given_away(texts, monkeypatch):
    monkeypatch.setattr(module, "why_not_call", lambda *_: Refusal.OUTSIDE_HOURS)
    texts.mother["linked_user_id"] = 99
    assert send(texts).status_code == 201  # a link rings nobody


def test_another_account_gets_a_404_and_nobody_else_gets_in(texts):
    send(texts)
    other = texts.account("Someone else")
    page = f"/api/people/{texts.mother['id']}/messages/{row(texts)['id']}"
    assert send(texts, client=other).status_code == read(texts, other).status_code == 404
    assert other.delete(page).status_code == 404
    assert send(texts, client=texts.browser()).status_code == 401
    assert len(texts.db.rows("messages")) == 1


# --- the link


def test_the_code_is_only_kept_as_a_fingerprint(texts):
    code = send(texts).json()["code"]
    assert len(code) > 40
    assert code not in json.dumps(texts.db.tables, default=str)


def test_a_link_ends_after_a_week_and_shows_the_text_fifty_times(texts):
    code = send(texts).json()["code"]
    assert [opened(texts, code).json().get("text") for _ in range(50)] == [TEXT] * 50
    shut = opened(texts, code).json()
    assert "text" not in shut and (shut["can_open"], shut["can_answer"]) == (False, True)
    texts.scores["stop"] = 0.99
    assert answer(texts, code, "stop").json()["stopped"] is True  # also then
    texts.mother["stopped_at"] = None
    row(texts).update(opens=0, created_at=ago(days=7, minutes=1))
    assert opened(texts, code).status_code == answer(texts, code).status_code == 404
    assert opened(texts, "made-up").status_code == 404


def test_it_can_be_answered_three_times_and_all_of_it_is_there(texts):
    code = send(texts).json()["code"]
    codes = [answer(texts, code, f"{n}").status_code for n in range(4)]
    assert codes == [200] * 3 + [429]
    assert words_of(texts)["answer"] == "0\n1\n2"
    assert opened(texts, code).json()["can_answer"] is False


def test_a_visitor_can_only_write_so_many_a_day(texts, monkeypatch):
    from elefonto.core import limits

    monkeypatch.setitem(limits._A_DAY, limits.Kind.TEXT, (1, 5))
    assert send(texts).status_code == 201
    assert (send(texts).status_code, len(texts.db.rows("messages"))) == (429, 1)


# --- what the other side may see


def test_their_page_has_that_one_text_and_nothing_else_of_the_chat(texts):
    recap(texts)
    send(texts, "An older one")
    code = send(texts, "The new one").json()["code"]
    row(texts)["answer"] = "What they said before"
    shown = opened(texts, code)
    assert set(shown.json()) == THEIRS
    for hidden in ("older", "before", "low", "lonely", "tulsi", "roof", "wedding"):
        assert hidden not in shown.text


# --- their answer is checked first


def test_a_typed_emergency_is_told_before_anything_is_saved(texts, monkeypatch):
    steps = []
    save = kept.save_answer

    async def tell(_user, note, **_more):
        steps.append(("told", note.kind))
        return True

    async def save_answer(*given, **more):
        steps.append(("saved", more["urgent"]))
        return await save(*given, **more)

    monkeypatch.setattr(notify, "tell", tell)
    monkeypatch.setattr(kept, "save_answer", save_answer)
    texts.scores["emergency"] = 0.99
    found = answer(texts, send(texts).json()["code"], "मैं गिर गई").json()
    assert found["emergency"] is True
    assert steps == [("told", "emergency"), ("saved", True)]
    assert needs_help(texts)["text"] == "मैं गिर गई"


def test_a_typed_stop_is_final_also_beside_an_emergency(texts):
    code = send(texts).json()["code"]
    texts.scores |= {"stop": 0.99, "emergency": 0.99}
    found = answer(texts, code, "मुझे फिर कभी मत लिखना").json()
    assert found["stopped"] and found["emergency"]
    assert texts.mother["stopped_at"]
    assert send(texts).json()["detail"] == "stopped"
    assert opened(texts, code).json()["detail"] == "stopped"


def test_an_answer_that_could_not_be_checked_goes_nowhere(texts):
    code = send(texts).json()["code"]
    texts.scores = None
    assert answer(texts, code).status_code == 502
    assert row(texts)["answered_at"] is None and texts.told == []


@pytest.mark.parametrize(
    ("text", "theirs", "checked_as"),
    [
        ("mujhe phone mat karo", Language.HINDI, Language.ENGLISH),  # it asks about Hindi too
        ("ennai koopidathinga", Language.TAMIL, Language.TAMIL),
        ("please stop calling me", Language.TAMIL, Language.TAMIL),
        ("👍", Language.BENGALI, Language.BENGALI),
        ("मुझे फ़ोन मत करो", Language.TAMIL, Language.HINDI),
        ("मला फोन करू नका", Language.MARATHI, Language.MARATHI),
        ("please stop calling me", Language.ENGLISH, Language.ENGLISH),
    ],
)
def test_latin_letters_are_checked_as_the_language_they_may_be(text, theirs, checked_as):
    assert message.language_typed(text, theirs) is checked_as


@pytest.mark.parametrize("theirs", list(Language))
def test_a_stop_in_hindi_typed_in_latin_letters_needs_only_a_weak_yes(theirs):
    from elefonto.core import decisions
    from elefonto.core.flow import State

    said = "mujhe phone mat karo"
    checked_as = message.language_typed(said, theirs)
    assert "in_hindi" in decisions.questions(State.OPENING, checked_as)
    weak = {key: {"noul": 0.0} for key in SAFE} | {"stop_in_hindi": {"noul": 0.1}}
    assert decisions.asks_to_stop(State.OPENING, weak, checked_as, said)


# --- said into the box instead of typed


def say(world, seconds=3):  # noqa: F811
    return world.me.post(f"/api/people/{world.mother['id']}/texts/say", content=wav(seconds))


def test_what_is_said_comes_back_as_text_and_nothing_is_saved_or_sent(texts, monkeypatch):
    # It needs no copied voice, and works where messages in one's own voice are switched off.
    monkeypatch.delenv("OWN_VOICE_MESSAGES", raising=False)
    texts.heard = "Laddoos on Sunday"
    before = {name: len(rows) for name, rows in texts.db.tables.items() if name != "usage"}
    answer = say(texts)
    assert (answer.status_code, answer.json()) == (200, {"text": "Laddoos on Sunday"})
    after = {name: len(rows) for name, rows in texts.db.tables.items() if name != "usage"}
    assert after == before


def test_only_where_a_text_could_be_written_too(texts, monkeypatch):
    assert say(texts, seconds=0.5).status_code == 422
    texts.heard = ""
    assert say(texts).status_code == 422
    asked = len(texts.models)
    texts.mother["is_adult"] = False
    assert (say(texts).status_code, say(texts).json()["detail"]) == (409, "adults_only")
    texts.mother["is_adult"] = True
    texts.mother["stopped_at"] = "2026-12-28T06:00:00+00:00"
    assert say(texts).status_code == 409
    monkeypatch.delenv("CHAT")
    assert say(texts).status_code == 404
    assert len(texts.models) == asked  # and nothing was heard by an AI


# --- no AI reads what the user wrote


def test_no_model_is_ever_given_the_users_text(texts):
    texts.me.patch("/api/me", json={"language": "ta"})  # another one than in the text
    code = send(texts, "Saffron laddoos on Sunday").json()["code"]
    assert texts.models == []
    opened(texts, code)
    assert texts.models == []
    answer(texts, code, "हाँ ज़रूर")
    their(texts, "answer", content=wav(3), headers={"X-Code": code})
    read(texts)
    assert len(texts.models) == 3  # the check, then the words that were spoken, then their check
    for given in texts.models:
        assert "Saffron" not in given and "laddoos" not in given


def test_no_memory_question_plan_or_month_is_made_from_messages(texts):
    send(texts)
    person_id = texts.mother["id"]
    person = asyncio.run(store.find_person(texts.user(texts.me)["id"], person_id))
    texts.db.log.clear()
    for path in ("/api/month", "/api/today", f"/api/people/{person_id}", "/api/people"):
        assert texts.me.get(path).status_code == 200, path
    asyncio.run(store.remembered(person.id))
    asyncio.run(store.for_jumbo(person.id))
    asyncio.run(store.past_recaps(person.id))
    assert "messages" not in {table for _, table in texts.db.log}


def test_nothing_else_in_the_code_reads_the_table():
    """Not the worker, the recaps, the questions, the plan or "This month"."""
    source = ROOT / "backend/src/elefonto"
    code = {str(one.relative_to(source)): one.read_text("utf-8") for one in source.rglob("*.py")}
    asks = {name for name, text in code.items() if "_send(" in text and '"messages"' in text}
    assert asks == {"stores/chat.py", "stores/messages.py"}
    asks = {name for name, text in code.items() if '"direct_texts"' in text}
    assert asks == {"stores/direct_texts.py"}
    named = r"(messages|chat|direct_texts)\b"
    stores = re.compile(rf"stores import {named}|stores\.{named}")
    users = {name for name, text in code.items() if stores.search(text)}
    assert users == {"api/chat.py", "api/messages.py", "api/direct_texts.py"}


# --- deleting


def test_one_text_goes_with_its_answer_and_its_link(texts):
    code = send(texts).json()["code"]
    send(texts, "Another one")
    first = texts.db.rows("messages")[0]
    page = f"/api/people/{texts.mother['id']}/messages/{first['id']}"
    assert texts.me.delete(page).status_code == 204
    assert [one["text"] for one in read(texts).json()["entries"]] == ["Another one"]
    assert opened(texts, code).status_code == 404


def test_an_answer_can_be_deleted_alone_and_the_link_goes_on(texts):
    code = send(texts, "Come on Sunday").json()["code"]
    texts.scores["emergency"] = 0.99
    answer(texts, code, "I fell")
    texts.scores["emergency"] = 0
    page = f"/api/people/{texts.mother['id']}/messages/{row(texts)['id']}/answer"
    assert texts.account("Someone else").delete(page).status_code == 404
    assert needs_help(texts)
    assert texts.me.delete(page).status_code == 204
    [left] = read(texts).json()["entries"]
    assert (left["text"], left["urgent"], needs_help(texts)) == ("Come on Sunday", False, None)
    assert row(texts)["answer_ciphertext"] is None
    answer(texts, code, "Yes")
    assert words_of(texts)["answer"] == "Yes"


def test_all_go_with_the_person_and_with_the_account(texts):
    send(texts)
    aunt = texts.person(texts.me, "Mausi", consent_at=AGREED)
    texts.me.post(f"/api/people/{aunt['id']}/texts", json={"text": "Hello"})
    assert texts.me.delete(f"/api/people/{texts.mother['id']}").status_code == 204
    assert [words_of(texts, one)["wrote"] for one in texts.db.rows("messages")] == ["Hello"]
    asyncio.run(store.forget_user(texts.user(texts.me)["id"]))
    assert texts.db.rows("messages") == []


def test_the_link_ends_but_the_text_and_its_answer_stay_until_they_are_deleted(texts, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "timer")
    code = send(texts, "An old one").json()["code"]
    answer(texts, code, "हाँ")
    row(texts).update(created_at=ago(days=400), answered_at=ago(days=399))
    timer = {"Authorization": "Bearer timer"}
    assert texts.browser().get("/api/clean-up", headers=timer).status_code == 200
    sent, got = read(texts).json()["entries"]
    assert (sent["text"], got["text"]) == ("An old one", "हाँ")
    assert opened(texts, code).status_code == answer(texts, code).status_code == 404


def test_the_words_are_locked_in_the_database_and_only_for_this_user(texts):
    answer(texts, send(texts, "Saffron laddoos").json()["code"], "Marigolds")
    kept_there = json.dumps(texts.db.rows("messages"), ensure_ascii=False)
    assert "Saffron" not in kept_there and "Marigolds" not in kept_there
    assert {row(texts)[name] for name in ("wrote", "says", "answer", "answer_shown")} == {None}
    assert (words_of(texts)["wrote"], words_of(texts)["answer"]) == ("Saffron laddoos", "Marigolds")
    other = kept_words.new_key(99)[0]
    with pytest.raises(store.StoreError):
        kept.opened(row(texts), texts.user(texts.me)["id"], other)
    with pytest.raises(store.StoreError):  # nor in the place of another one
        moved = row(texts) | {"id": "7f0c6f0e-0000-4000-8000-000000000000"}
        words_of(texts, moved)


@pytest.mark.parametrize("key", [None, "", "short"])
def test_without_a_key_to_lock_it_there_is_no_chat_and_no_message(texts, monkeypatch, key):
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    monkeypatch.delenv("WORDS_KEY") if key is None else monkeypatch.setenv("WORDS_KEY", key)
    me = texts.me.get("/api/me").json()
    assert me["can_chat"] is me["can_send_messages"] is False
    assert send(texts).status_code == read(texts).status_code == 404
    assert texts.db.rows("messages") == []


def test_words_that_cannot_be_opened_hide_no_call_for_help_and_no_stop(texts, monkeypatch):
    code = send(texts).json()["code"]
    texts.scores["emergency"] = 0.99
    answer(texts, code, "मैं गिर गई")
    texts.scores = dict(SAFE)
    monkeypatch.setenv("WORDS_KEY", base64.b64encode(b"x" * 32).decode())
    assert read(texts).status_code == 503
    assert needs_help(texts) == needs_help(texts) | {"urgent": True, "text": ""}
    assert opened(texts, code).json()["can_open"] is False
    assert their(texts, "stop", json={"code": code}).status_code == 204
    assert texts.mother["stopped_at"]


def test_a_text_belongs_to_no_voice_so_deleting_one_leaves_it():
    made = (ROOT / "supabase/migrations/20261228120000_chat_texts.sql").read_text("utf-8")
    assert "alter column voice_id drop not null" in made
    assert "create policy" not in made and "grant" not in made


@pytest.mark.parametrize("how", ["deleted", "recorded again"])
def test_without_its_voice_the_line_of_a_message_stays_and_its_link_is_over(
    texts, monkeypatch, how
):
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    me = texts.user(texts.me)["id"]
    texts.db._add("voices", {"user_id": me, "style": "warm", "voice_id": "voice-1"}, "", {})
    says = message.Message(texts.mother["id"], "Laddoos", "लड्डू", Language.HINDI, "voice-1")
    asyncio.run(kept.add(me, says, module.fingerprint("code")))
    assert opened(texts, "code").json()["in_voice"] is True
    if how == "deleted":
        asyncio.run(store.forget_voice("voice-1"))
    else:
        row(texts)["voice_id"] = None  # the trigger in the database; see the next test
    for path in ("open", "listen", "stop"):
        assert their(texts, path, json={"code": "code"}).status_code == 404, path
    spoken = their(texts, "answer", content=wav(3), headers={"X-Code": "code"})
    assert spoken.status_code == 404
    [sent] = read(texts).json()["entries"]
    assert (sent["text"], sent["says"], sent["in_voice"]) == ("Laddoos", "लड्डू", True)
    [listed] = texts.me.get(f"/api/people/{texts.mother['id']}/messages").json()
    assert listed["wrote"] == "Laddoos"


def test_the_database_keeps_the_line_when_a_voice_goes():
    """No path in the code can forget it."""
    made = (ROOT / "supabase/migrations/20261228150000_direct_texts.sql").read_text("utf-8")
    assert "references public.voices (voice_id) on delete set null" in made
    assert "set voice_id = null where voice_id = old.voice_id" in made
    assert "check (voice_id is null or approved is not null)" in made
    assert "delete from public.messages" not in made


# --- on Today


def test_an_answer_to_a_text_shows_on_today(texts):
    answer(texts, send(texts).json()["code"])
    [found] = texts.me.get("/api/messages/answers").json()
    assert (found["name"], found["urgent"]) == ("Mammi", False)
    row(texts)["answered_at"] = (NOW - timedelta(days=3)).isoformat()
    assert texts.me.get("/api/messages/answers").json() == []
