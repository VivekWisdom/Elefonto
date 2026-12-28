"""An answer to a message, in a voice or as text, when something goes wrong on the way: it is never
lost or shown to be safe when it wasn't checked, and a used-up link can't stop somebody else."""

import asyncio
from datetime import UTC, datetime

import pytest

from elefonto import store
from elefonto.api import messages as module
from elefonto.core import limits, message
from elefonto.core.rules import Refusal
from elefonto.sarvam import dictate, translate, voice
from elefonto.stores import messages as kept

from .test_chat import AGREED, add, home, needs_help, read  # noqa: F401
from .test_chat import message as in_a_voice
from .test_texts import answer, at_noon, opened, row, send, texts, their, words_of  # noqa: F401
from .test_voice import wav
from .world import LOCK, NEVER, two, world  # noqa: F401


@pytest.fixture(params=["text", "voice"])
def link(request, texts, monkeypatch):  # noqa: F811
    """A link of either kind, and how its answer is given."""
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    if request.param == "text":
        code = send(texts).json()["code"]
        texts.reply = lambda said="हाँ", code=code: answer(texts, code, said)
    else:
        code = "code"
        in_a_voice(texts, code=code)

        def reply(said="हाँ", code=code):
            texts.heard = said
            headers = {"X-Code": code}
            return their(texts, "answer", content=wav(3), headers=headers)

        texts.reply = reply
        texts.me.patch("/api/me", json={"language": "hi"})  # nothing to translate
    texts.code = code
    return texts


async def broken(*_given, **_more):
    raise store.StoreError("x")


# --- an emergency always ends with 112


@pytest.mark.parametrize("where", ["save_answer", "stop_calls", "both"])
def test_an_emergency_ends_with_112_also_when_the_rest_fails(link, monkeypatch, where):
    link.scores |= {"stop": 0.99, "emergency": 0.99}
    if where != "stop_calls":
        monkeypatch.setattr(kept, "save_answer", broken)
    if where != "save_answer":
        monkeypatch.setattr(store, "stop_calls", broken)
    found = link.reply("मैं गिर गई")
    assert found.status_code == 200 and found.json()["emergency"] is True
    assert found.json()["stopped"] is (where == "save_answer")  # never claimed when it isn't so
    assert [one[1]["kind"] for one in link.told] == ["emergency"]


def test_what_failed_beside_an_emergency_is_tried_once_more(link, monkeypatch):
    link.scores |= {"stop": 0.99, "emergency": 0.99}
    for where, name in ((kept, "save_answer"), (store, "stop_calls")):
        works, tried = getattr(where, name), []

        async def once_broken(*given, works=works, tried=tried, **more):
            tried.append(1)
            return await (works if len(tried) > 1 else broken)(*given, **more)

        monkeypatch.setattr(where, name, once_broken)
    link.reply("मैं गिर गई")
    assert link.mother["stopped_at"] and words_of(link)["answer"] == "मैं गिर गई"
    assert row(link)["urgent"] is True


def test_112_never_waits_for_a_translation(texts, monkeypatch):  # noqa: F811
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    in_a_voice(texts)
    texts.scores["emergency"] = 0.99
    steps, shows = [], module.Understood

    async def translated(*_given):
        steps.append("translated")
        return "I fell"

    def understood(**given):
        steps.append("answered")
        return shows(**given)

    monkeypatch.setattr(translate, "message", translated)
    monkeypatch.setattr(module, "Understood", understood)
    found = their(texts, "answer", content=wav(3), headers={"X-Code": "code"})
    assert found.json()["emergency"] is True
    assert steps == ["answered", "translated"]
    assert words_of(texts)["answer_shown"] == "I fell"


# --- a failure gives the answer back


def test_failed_checks_do_not_use_up_the_link(link):
    good, link.scores = link.scores, None
    assert [link.reply().status_code for _ in range(4)] == [502] * 4
    assert (row(link)["answers"], row(link)["tries"]) == (0, 4)
    link.scores = good | {"stop": 0.99}
    assert link.reply("मुझे फ़ोन मत करो").json()["stopped"] is True


def test_words_that_could_not_be_heard_or_saved_give_it_back_too(link, monkeypatch):
    with monkeypatch.context() as now:
        now.setattr(kept, "save_answer", broken)
        assert link.reply().status_code == 503
    assert row(link)["answers"] == 0

    async def silence(*_given, **_more):
        return dictate.Written("", rough=False)

    monkeypatch.setattr(dictate, "write_down", silence)
    their(link, "answer", content=wav(3), headers={"X-Code": link.code})
    assert (row(link)["answers"], row(link)["tries"]) == (0, 2)


def test_what_one_link_can_cost_is_bounded(link):
    link.scores = None
    codes = [link.reply().status_code for _ in range(message.TRIES + 3)]
    assert codes == [502] * message.TRIES + [429] * 3
    assert len(link.models) <= 2 * message.TRIES  # with the words written down first
    assert opened(link, link.code).json()["can_answer"] is False


# --- the day's limit


def test_a_used_up_link_does_not_eat_the_day(link):
    day = limits.a_day(limits.Kind.HEARD)[0]
    codes = [link.reply().status_code for _ in range(day + 2)]
    assert codes == [200] * 3 + [429] * (day - 1)
    assert link.reply().json()["detail"] == "link_used_up"
    other = send(link).json()["code"]
    link.scores["emergency"] = 0.99
    assert answer(link, other, "मैं गिर गई").json()["emergency"] is True


def test_listening_too_often_does_not_eat_it_either(texts, monkeypatch):  # noqa: F811
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    monkeypatch.setattr(message, "fingerprint", lambda _message: "x")

    async def spoken(*_given):
        return wav(1)

    monkeypatch.setattr(module, "spoken", spoken)
    in_a_voice(texts)
    listen = lambda: their(texts, "listen", json={"code": "code"})
    codes = [listen().status_code for _ in range(40)]
    assert codes == [200] * 5 + [429] * 35
    assert sum(one["kind"] == "heard" for one in texts.db.rows("usage")) == 5
    shut = opened(texts, "code").json()
    assert (shut["in_voice"], shut["can_open"], shut["can_answer"]) == (True, False, True)


def test_the_days_limit_costs_the_link_nothing(link, monkeypatch):
    monkeypatch.setitem(limits._A_DAY, limits.Kind.HEARD, (0, 5))
    refused = link.reply()
    assert (refused.status_code, refused.json()["detail"]) == (429, "visitor_limit")
    assert (row(link)["answers"], row(link)["tries"]) == (0, 0)
    assert link.models == []


# --- two at once


def test_two_answers_close_together_both_stay(link):
    async def at_once():
        first, second = [await kept.find(module.fingerprint(link.code)) for _ in range(2)]
        assert await kept.take_answer(first) and await kept.take_answer(second)
        one = await kept.save_answer(first, "I fell", urgent=True)
        both = await kept.save_answer(second, "ok", urgent=False)
        await kept.save_translation(first, one, "only the first")
        key = await kept.key_of(first.user.id)
        assert (
            kept.opened(row(link), first.user.id, key)["answer_shown"] is None
        )  # it is no longer the whole answer
        await kept.save_translation(second, both, "both")

    asyncio.run(at_once())
    found = words_of(link)
    assert (found["answer"], found["answer_shown"], found["answers"]) == ("I fell\nok", "both", 2)
    assert found["urgent"] is True


def test_an_answer_that_comes_between_reading_and_writing_is_not_overwritten(link, monkeypatch):
    send_on, between = store._send, []

    async def slow(method, table, **given):
        if method == "PATCH" and "answer" in (given.get("json") or {}) and not between:
            between.append(1)
            row(link).update(answer="I fell", answered_at="2026-12-28T00:00:00+00:00")
        return await send_on(method, table, **given)

    monkeypatch.setattr(store, "_send", slow)
    link.reply("ok")
    assert words_of(link)["answer"] == "I fell\nok"


def test_the_words_of_an_answer_are_never_in_an_address(link):
    link.reply("पहला राज़")
    link.reply("दूसरा")
    assert "राज़" in words_of(link)["answer"]
    assert not any("राज़" in str(params) for _, params in link.db.asked)


# --- after the two have talked


def test_a_later_harmless_answer_does_not_bring_the_red_box_back(link):
    link.scores["emergency"] = 0.99
    link.reply("मैं गिर गई")
    link.scores["emergency"] = 0
    link.reply("धन्यवाद")
    assert needs_help(link)  # not yet talked, so it stays
    assert link.me.get("/api/messages/answers").json()[0]["urgent"] is True
    link.mother["last_talked_at"] = datetime.now(UTC).isoformat()
    link.reply("फिर से धन्यवाद")
    assert needs_help(link) is None
    assert read(link).json()["entries"][-1]["urgent"] is False
    assert link.me.get("/api/messages/answers").json()[0]["urgent"] is False


def test_a_new_call_for_help_does_bring_it_back(link):
    link.mother["last_talked_at"] = datetime.now(UTC).isoformat()
    link.scores["emergency"] = 0.99
    link.reply("मैं गिर गई")
    assert needs_help(link)


# --- who may get a message in a voice


def test_nobody_under_18_gets_one_in_a_voice_either(link):
    link.mother["is_adult"] = False
    base = f"/api/people/{link.mother['id']}/messages"
    said = {"wrote": "a", "says": "a"}
    for refused in (
        link.me.post(f"{base}/say", content=wav(3)),
        link.me.post(f"{base}/draft", json={"text": "a"}),
        link.me.post(f"{base}/hear", json=said),
        link.me.post(base, json=said | {"approval": "x"}),
        opened(link, link.code),
        link.reply(),
    ):
        assert (refused.status_code, refused.json()["detail"]) == (409, "adults_only")
    assert link.models == []


def test_hours_are_never_given_away_by_a_message_in_a_voice(two, world, monkeypatch):  # noqa: F811
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)
    monkeypatch.setattr(voice, "client", lambda: None)
    one, other, mine, _ = two
    world.user(other)["ring_hours"] = NEVER
    base = f"/api/people/{mine['id']}/messages"
    said = {"wrote": "नमस्ते", "says": "नमस्ते"}
    assert one.post(f"{base}/draft", json={"text": "नमस्ते"}).status_code == 200
    # The next step is refused only because this user has no voice.
    assert one.post(f"{base}/hear", json=said).json()["detail"] == "no_voice"
    sent = one.post(base, json=said | {"approval": "x"})
    assert sent.json()["detail"] == "no_voice"


# --- the button that ends it


def test_the_button_ends_it_for_good_and_asks_no_ai(link):
    assert their(link, "stop", json={"code": link.code}).status_code == 204
    assert link.mother["stopped_at"] and link.models == []
    assert send(link).json()["detail"] == Refusal.STOPPED
    assert opened(link, link.code).json()["detail"] == Refusal.STOPPED
    first = link.mother["stopped_at"]
    assert their(link, "stop", json={"code": link.code}).status_code == 204
    assert link.mother["stopped_at"] == first


@pytest.mark.parametrize(
    "changed", [{"is_adult": False}, {"consent_at": None}, {"stop_heard_at": AGREED}]
)
def test_the_button_works_also_when_nothing_else_on_the_link_does(link, changed):
    row(link).update(opens=99, answers=9, tries=99)
    link.mother.update(changed)
    assert their(link, "stop", json={"code": link.code}).status_code == 204
    assert link.mother["stopped_at"]


def test_the_button_ends_it_for_both_when_they_have_accounts(two, world, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)
    one, _, mine, theirs = two
    code = one.post(f"/api/people/{mine['id']}/texts", json={"text": "Hello"}).json()["code"]
    assert world.browser().post("/api/messages/stop", json={"code": code}).status_code == 204
    assert mine["stopped_at"] and theirs["stopped_at"]


def test_a_wrong_code_and_a_switch_that_is_off_stop_nobody(link, monkeypatch):
    assert their(link, "stop", json={"code": "made-up"}).status_code == 404
    monkeypatch.delenv("CHAT")
    monkeypatch.delenv("OWN_VOICE_MESSAGES")
    assert their(link, "stop", json={"code": link.code}).status_code == 404
    assert link.mother["stopped_at"] is None


def test_the_migration_has_what_the_code_writes():
    from elefonto.config import ROOT

    made = (ROOT / "supabase/migrations/20261228120000_chat_texts.sql").read_text("utf-8")
    assert "add column tries smallint not null default 0" in made
    assert "add column urgent_at timestamptz" in made
    assert "set urgent_at = answered_at where urgent" in made
