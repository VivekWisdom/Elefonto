"""Features that the owner switches off on the admin page: the strictest wins, off stops what is new,
and a stop, an emergency and people's own data never depend on a switch. All made up."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID

import pytest

from elefonto import notify, store, switches
from elefonto.api import admin, ring_out
from elefonto.core import incoming
from elefonto.core.language import Language
from elefonto.sarvam import planner
from elefonto.stores import words as words_store
from elefonto.stores.admin import Kept
from elefonto.switches import Feature

from .test_admin import CODE, TABLES, log, overview, send, wakes_up
from .test_admin import home as admin_home  # noqa: F401
from .test_answers import link as sent_link  # noqa: F401
from .test_api import client, database  # noqa: F401
from .test_asks import TULSI, Page, Sarvam
from .test_chat import home as chat_home  # noqa: F401
from .test_chat import message as in_a_voice
from .test_groups import both_ways, say
from .test_groups import home as group_home  # noqa: F401
from .test_help import need_help
from .test_live import (  # noqa: F401
    KEY,
    OTHER,
    house,
    look,
    on_the_phone,
    press,
    ring,
    rows,
    says,
    shared,
)
from .test_phone_line import deliver, finished
from .test_planner import Cowork, cowork  # noqa: F401
from .test_ring_out import SETTINGS
from .test_tell import elephant  # noqa: F401
from .test_tell import say as tell_it
from .test_texts import answer, opened, row, texts  # noqa: F401
from .test_texts import send as send_text
from .test_words import finish, models, on, write  # noqa: F401
from .test_words import home as words_home  # noqa: F401
from .test_words import kept as written_down
from .world import LOCK

# Every switch there is. What protects people is in code and has none: the AI's disclosure, consent,
# "stop calling me", calling hours, 112, the rules under 18, and what is private.
ALL = {
    "phone_alerts",
    "join",
    "shared_line",
    "ring_out",
    "timed_calls",
    "own_voice",
    "chat",
    "tell",
    "words",
    "questions",
    "plan_agent",
    "live_mammi",
    "family_call",
    "bring_in",
    "free_notice",
    "together",
    "whatsapp",
    "missed_calls",
    "phone_money",
    "own_line",
    "guard",
    "long_calls",
    "lasting_memory",
    "unused_spaces",
    "missed_line",
    "reports",
}


def off(db, *features) -> None:
    """As the admin page saves it, and the servers have read it since."""
    for feature in features:
        db._add("service_settings", {"key": f"feature:{feature}", "is_on": False}, "", {})
    switches.forget()


def switch(home, feature, to, by=None):
    return send(by or home.owner, "PUT", "/feature", {"feature": feature, "on": to})


def states(home) -> dict[str, str]:
    return {one["feature"]: one["state"] for one in overview(home)["features"]}


# --- which there are, and who decides


def test_nothing_that_protects_people_has_a_switch(admin_home):  # noqa: F811
    assert set(Feature) == ALL == set(states(admin_home))
    for never in ("consent", "stop", "hours", "disclosure", "112", "help", "adults", "private"):
        assert switch(admin_home, never, False).status_code == 422
    assert not log(admin_home)


def test_without_its_setting_on_the_server_a_feature_doesnt_exist(admin_home):  # noqa: F811
    found = states(admin_home)
    there = {name for name, state in found.items() if state != "not_set_up"}
    assert there == {"phone_alerts", "join", "missed_line"} and found["join"] == "on"
    for feature in ALL - there:
        for on_ in (True, False):
            refused = switch(admin_home, feature, on_)
            assert (refused.status_code, refused.json()["detail"]) == (409, "not_set_up")
    assert not log(admin_home)
    # Not even if the database says that it is on.
    row_ = {"key": "feature:chat", "is_on": True}
    admin_home.db._add("service_settings", row_, "", {})
    switches.forget()
    assert states(admin_home)["chat"] == "not_set_up"
    assert admin_home.owner.get("/api/me").json()["can_chat"] is False


def test_every_setting_on_the_server_switches_its_feature_on(shared, monkeypatch):  # noqa: F811
    key = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
    settings_ = SETTINGS | dict.fromkeys(("OWN_VOICE_MESSAGES", "CHAT", "TELL", "KEEP_WORDS"), "1")
    settings_ |= {"PRACTICE_ACTOR": "1", "FAMILY_CALL": "1"}
    settings_ |= {"OWN_QUESTIONS": "1", "PLAN_AGENT_ID": "a", "WORDS_KEY": key}
    settings_ |= {"TIMED_CALLS": "1", "TIMED_CALLS_AGENT_VERSION": "7", "TIMER_SECRET": "tick"}
    settings_ |= {"BRING_ME_IN": "1", "BRING_ME_IN_AGENT_VERSION": "8"}
    settings_ |= {"TOGETHER": "1", "TOGETHER_AGENT_VERSION": "3", "TOGETHER_SIP": "a.example"}
    whatsapp = ("NUMBER_ID", "TOKEN", "APP_SECRET", "VERIFY", "TEMPLATE")
    settings_ |= {"WHATSAPP": "1"} | {f"WHATSAPP_{name}": "w" for name in whatsapp}
    settings_ |= {"MISSED_CALLS": "1", "MISSED_NUMBER": "+915550000009", "MISSED_SECRET": "m" * 32}
    settings_ |= {"PHONE_MONEY": "1", "GUARD": "1", "LONG_CALLS": "1", "LASTING_MEMORY": "1"}
    settings_ |= {"UNUSED_SPACES": "1", "WEB_PUSH_KEY": notify._text(b"\x01" * 32)}
    settings_ |= {"DIAL": "1", "DIAL_TRUNK": "ST_made_up", "FREE_NOTICE": "1"}
    for name, value in settings_.items():
        monkeypatch.setenv(name, value)
    found = admin.on_the_server()
    # On one shared number nobody can be put through.
    assert {name for name, there in found.items() if not there} == {"join"}
    monkeypatch.setenv("LINE_SHARED", "")
    found = admin.on_the_server()
    assert {name for name, there in found.items() if not there} == {"shared_line"}


def test_a_switch_goes_off_and_on_again_and_is_written_down(admin_home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)
    me = lambda: admin_home.other.get("/api/me").json()
    assert me()["paused"] == []
    for on_, state, paused in ((False, "off", ["chat"]), (True, "on", [])):
        for _ in range(2):  # pressing twice is one change
            assert switch(admin_home, "chat", on_).status_code == 204
        assert states(admin_home)["chat"] == state
        assert me()["paused"] == paused
    changed = [(one["what"], one["old_value"], one["new_value"]) for one in log(admin_home)]
    assert changed == [("feature:chat", "on", "off"), ("feature:chat", "off", "on")]


def test_only_the_owner_can_switch(admin_home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)
    assert switch(admin_home, "chat", False, admin_home.other).status_code == 404
    assert states(admin_home)["chat"] == "on"


# --- how long an answer counts, and what if there is none


@pytest.fixture
def clock(monkeypatch):
    now = {"at": 100.0}
    monkeypatch.setattr(switches.time, "monotonic", lambda: now["at"])
    wakes_up()
    return now


@pytest.fixture
def saved(monkeypatch):
    """`kept` is what it answers, or an error."""
    seen = {"kept": Kept(), "asked": 0}

    async def read():
        seen["asked"] += 1
        if isinstance(seen["kept"], Exception):
            raise seen["kept"]
        return seen["kept"]

    monkeypatch.setattr(switches.admin, "read", read)
    return seen


CHAT_OFF = Kept(off=frozenset({"chat", "words"}))
DOWN = store.StoreError("no")


def allowed(feature=Feature.CHAT) -> bool:
    asyncio.run(switches.fresh())
    return switches.allows(feature)


def test_an_answer_counts_for_a_few_seconds(clock, saved):
    assert allowed() and allowed()
    saved["kept"] = CHAT_OFF
    assert allowed() and saved["asked"] == 1
    clock["at"] += switches.LASTS
    assert not allowed() and switches.LASTS <= 5


def test_without_an_answer_the_last_one_still_counts(clock, saved):
    saved["kept"] = CHAT_OFF
    assert not allowed()
    for error in (DOWN, store.Missing("gone")):
        saved["kept"] = error
        clock["at"] += 3600
        assert not allowed()
        asked = saved["asked"]
        assert not allowed() and saved["asked"] == asked  # nor asked again at once
    saved["kept"] = Kept()
    clock["at"] += switches.LASTS
    assert allowed()


def test_a_server_that_never_had_an_answer_goes_by_its_settings(clock, saved):
    saved["kept"] = DOWN
    assert allowed(Feature.CHAT) and allowed(Feature.WORDS)


@pytest.mark.parametrize(
    ("kept", "sure"),
    [(Kept(), True), (CHAT_OFF, False), (DOWN, False), (store.Missing("not yet"), True)],
)
def test_only_with_an_answer_is_anything_written_down(clock, saved, kept, sure):
    """Before the migration there is nothing to be unsure about."""
    saved["kept"] = kept
    assert asyncio.run(switches.surely_allows(Feature.WORDS)) is sure


def test_the_switches_are_read_beside_the_user_and_not_after(admin_home, monkeypatch):  # noqa: F811
    running, together = set(), []
    real = admin_home.db.send

    async def slow(method, table, **request):
        running.add(table)
        together.append(set(running))
        await asyncio.sleep(0.01)
        running.discard(table)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", slow)
    wakes_up()
    assert admin_home.other.get("/api/me/hours").status_code == 200
    assert {"sessions", "service_settings"} in together


# --- the phone line


def test_without_alerts_nobody_is_told_but_an_emergency_always_is(house):  # noqa: F811
    off(house.db, "phone_alerts")
    assert ring(house)["mode"] == "chat"
    assert not house.told and not rows(house)
    need_help(house.sarvam)
    assert [sent["kind"] for _, sent, _ in house.told] == ["emergency"]


def test_a_call_that_began_with_an_alert_still_ends_on_the_screen(house):  # noqa: F811
    page = on_the_phone(house)
    off(house.db, "phone_alerts")
    sent = finished() | {"start_datetime": datetime.now(UTC).isoformat()}
    assert deliver(house.sarvam, sent) == 204
    assert look(house.owner, page)["state"] == "over"


def test_without_join_nobody_is_put_through_also_after_a_press(house):  # noqa: F811
    page = on_the_phone(house)
    assert press(house.owner, page) == 204
    off(house.db, "join")
    assert says(house) == "no"
    found = look(house.owner, page)
    assert (found["state"], found["can_join"]) == ("on", False)
    assert press(house.owner, page) == 404


def test_only_my_people_is_the_users_own_choice_and_has_no_switch(house, monkeypatch):  # noqa: F811
    """Switched off here, it would let in the callers that someone chose to turn away."""
    monkeypatch.setenv("LINE_CLOSES", "1")
    house.user(house.owner)["only_my_people"] = True
    assert switch(house, "only_my_people", False).status_code == 422
    off(house.db, *ALL, "only_my_people")  # also not by hand
    assert ring(house, OTHER)["mode"] == "closed"
    assert house.owner.get("/api/me/line").json()["only_my_people"] is True


def test_without_the_shared_number_callers_are_told_so(shared):  # noqa: F811
    before = ring(shared)
    assert before["mode"] == "chat"
    off(shared.db, "shared_line")
    wakes_up()  # also on a server that has to ask first
    found = ring(shared)
    assert found["mode"] == "closed" and found["user_name"] == ""
    assert "can't take any messages" in found["says_en"] and "one one two" in found["says_en"]
    assert found["says_hi"] == incoming.says(incoming.OFF, Language.HINDI)
    line = shared.owner.get("/api/me/line").json()
    assert not line["shared"] and line["number"] is None
    assert shared.owner.get("/api/me").json()["paused"] == ["shared_line"]
    # Someone who needs help there is still heard, and who was promised a message still leaves it.
    shared.told.clear()
    need_help(shared.sarvam)
    assert [(name, sent["kind"]) for name, sent, _ in shared.told] == [("Meera", "emergency")]
    assert deliver(shared.sarvam, finished() | {"final_agent_variables": before}) == 204
    assert shared.taken == [("Meera", "Kamla")]


def test_without_the_shared_number_a_saved_number_shows_and_can_be_changed_and_removed(shared):  # noqa: F811
    off(shared.db, "shared_line")
    path = f"/api/people/{shared.kamla['id']}"
    me = shared.owner.get("/api/me").json()
    assert me["has_line"] is True and me["paused"] == ["shared_line"]
    assert shared.owner.get(path).json()["phone_ending"] == "1234"
    assert shared.owner.patch(path, json={"phone": OTHER}).status_code == 204
    assert shared.owner.get(path).json()["phone_ending"] == OTHER[-4:]
    assert shared.owner.patch(path, json={"phone": ""}).status_code == 204
    assert not shared.owner.get(path).json()["phone_ending"]


def test_the_shared_number_is_not_paused_for_whoever_has_a_line_of_their_own(house):  # noqa: F811
    off(house.db, "shared_line")
    assert house.owner.get("/api/me").json()["paused"] == []


def test_without_ringing_out_no_phone_is_rung(house, monkeypatch):  # noqa: F811
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    owner = asyncio.run(store.find_user_by_id(house.user(house.owner)["id"]))
    path = f"/api/people/{house.kamla['id']}/phone-ring"
    monkeypatch.setattr(ring_out.rings, "latest", _none)
    assert ring_out.may_use(owner) and house.owner.get(path).json()["on"] is True
    off(house.db, "ring_out")
    assert house.owner.get(path).json()["on"] is False
    assert ring_out.may_use(owner) is None
    assert house.owner.post(path, json={"phone": "x"}).status_code == 404


async def _none(*_):
    return None


# --- messages and the chat


class TestMessages:
    @pytest.fixture
    def home(self, chat_home):  # noqa: F811
        return chat_home

    def test_without_messages_in_a_voice_none_is_made_and_the_old_ones_stay(
        self,
        texts,  # noqa: F811
        monkeypatch,
    ):
        monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
        in_a_voice(texts)
        off(texts.db, "own_voice")
        path = f"/api/people/{texts.mother['id']}/messages"
        text = {"wrote": "Hi", "says": "Hi"}
        for last, sent in (
            ("/say", None),
            ("/draft", {"text": "Hi"}),
            ("/hear", text),
            ("", text | {"approval": "x"}),
        ):
            assert texts.me.post(path + last, json=sent).status_code == 404
        assert len(texts.me.get(path).json()) == 1
        assert opened(texts, "code").status_code == 200
        assert send_text(texts).status_code == 201  # another feature
        assert texts.me.get("/api/me").json()["paused"] == ["own_voice"]
        assert texts.me.delete(f"{path}/{row(texts)['id']}").status_code == 204

    def test_without_the_chat_no_text_is_sent_and_the_old_ones_stay(self, texts):  # noqa: F811
        code = send_text(texts).json()["code"]
        off(texts.db, "chat")
        assert send_text(texts).status_code == 404
        assert opened(texts, code).status_code == answer(texts, code).status_code == 200
        found = texts.me.get(
            f"/api/people/{texts.mother['id']}/chat", params={"timezone": "Asia/Kolkata"}
        )
        assert len(found.json()["entries"]) == 2

    def test_an_emergency_or_a_stop_in_an_answer_counts_whatever_is_switched_off(self, sent_link):  # noqa: F811
        off(sent_link.db, *ALL)
        sent_link.scores |= {"stop": 0.99, "emergency": 0.99}
        found = sent_link.reply("मैं गिर गई")
        assert found.json()["emergency"] and found.json()["stopped"]
        assert sent_link.told[-1][1]["kind"] == "emergency"
        assert sent_link.mother["stopped_at"]
        path = f"/api/people/{sent_link.mother['id']}/chat/help"
        assert sent_link.me.get(path).json()["urgent"] is True

    def test_before_the_migration_a_text_is_sent(self, texts):  # noqa: F811
        texts.db.missing |= TABLES
        wakes_up()
        assert send_text(texts).status_code == 201
        me = texts.me.get("/api/me").json()
        assert me["can_chat"] and me["paused"] == []


# --- the elephant's card, questions, and the week plan's agent


def test_without_the_elephants_card_nothing_is_listened_to(elephant):  # noqa: F811
    assert tell_it(elephant).status_code == 200
    asked = len(elephant["asked"])
    switches._heard(Kept(off=frozenset({"tell"})))
    assert tell_it(elephant).status_code == 404 and len(elephant["asked"]) == asked
    me = elephant["client"].get("/api/me").json()
    assert not (me["can_tell"] or me["tell_speaks"] or me["tell_stays"])


def test_without_questions_from_recaps_none_is_made_or_shown(world, monkeypatch):
    monkeypatch.setenv("OWN_QUESTIONS", "1")
    here = Page(world, monkeypatch, Sarvam(TULSI))
    here.ask()
    assert here.ask()["question"] == TULSI
    off(world.db, "questions")
    assert here.ask() is None and len(here.sarvam.written) == 1


def test_without_the_agent_a_sentence_goes_nowhere(group_home, cowork):  # noqa: F811
    talks = cowork(Cowork())
    circle = both_ways(group_home)
    path = f"/api/circles/{circle['id']}/plan"
    assert say(group_home, circle, "Kavya has no time")["outcome"] == "who"
    assert group_home.me.get(path).json()["can_say"] is True
    off(group_home.world.db, "plan_agent")
    sent = {"timezone": "Asia/Kolkata", "said": "Kavya has no time"}
    assert group_home.me.post(f"{path}/say", json=sent).status_code == 404
    assert group_home.me.post(f"{path}/hear", content=b"x").status_code == 404
    assert group_home.me.get(path).json()["can_say"] is False
    assert planner.agent_id() and talks is not None


# --- the words of chats


class TestWords:
    @pytest.fixture
    def home(self, words_home):  # noqa: F811
        return words_home

    def test_without_saving_words_nothing_new_is_written_down(self, words_home, finish):  # noqa: F811
        off(words_home.world.db, "words")
        finish()
        assert words_home.told is False  # so the AI doesn't say that it writes
        assert written_down(words_home) == []

    def test_switched_off_during_the_chat_nothing_is_saved(self, words_home, finish):  # noqa: F811
        async def during(_made):
            off(words_home.world.db, "words")

        finish(during=during)
        assert words_home.told is True and written_down(words_home) == []

    def test_what_is_written_down_can_still_be_read_and_deleted(self, words_home):  # noqa: F811
        call = write(words_home, "I baked a cake", days_ago=1)
        off(words_home.world.db, "words")
        user = words_home.user
        me = user.get("/api/me").json()
        assert me["can_keep_words"] is True and me["paused"] == ["words"]
        found = user.get(f"/api/words/calls/{call['id']}").json()
        assert found["lines"][0]["text"] == "I baked a cake"
        assert user.get("/api/words").json()["any_saved"] is True
        assert user.get("/api/words/file?timezone=Asia/Kolkata").status_code == 200
        assert user.get("/api/words/about-me").status_code == 200
        # The person on the line can have it deleted too, and nobody says that it is written down.
        path = f"/api/calls/{call['id']}/words"
        theirs = words_home.world.browser().get(path).json()
        assert theirs["saved"] is True and theirs["writes_for"] is None
        assert words_home.world.browser().delete(path).status_code == 204
        assert written_down(words_home) == []

    def test_the_user_can_still_delete_what_is_written_down(self, words_home):  # noqa: F811
        write(words_home, "I baked a cake", days_ago=1)
        off(words_home.world.db, "words")
        assert words_home.user.delete("/api/words").status_code == 204
        assert written_down(words_home) == []

    def test_an_invite_doesnt_say_that_words_are_written_down(self, words_home):  # noqa: F811
        user = asyncio.run(store.find_user_by_id(words_home.world.user(words_home.user)["id"]))
        assert asyncio.run(words_store.does(user)) is True
        off(words_home.world.db, "words")
        assert asyncio.run(words_store.does(user)) is False

    def test_nobody_new_can_choose_it_and_whoever_did_can_end_it(self, words_home):  # noqa: F811
        off(words_home.world.db, "words")
        other = words_home.world.account("Tara")
        refused = other.put("/api/words", json={"keep": "year"})
        assert (refused.status_code, refused.json()["detail"]) == (409, "paused")
        assert other.put("/api/words", json={"keep": None}).status_code == 204
        assert words_home.user.put("/api/words", json={"keep": None}).status_code == 204

    def test_if_the_worker_cant_read_the_switch_it_writes_nothing_down(
        self,
        words_home,  # noqa: F811
        monkeypatch,
    ):
        call = write(words_home, "x", days_ago=0)
        record = asyncio.run(store.find_call(UUID(call["id"])))
        assert asyncio.run(words_store.may_write(record, record.person)) is not None
        real = words_home.world.db.send

        async def broken(method, table, **request):
            if table == "service_settings":
                raise store.StoreError("no")
            return await real(method, table, **request)

        monkeypatch.setattr(store, "_send", broken)
        wakes_up()
        assert asyncio.run(words_store.may_write(record, record.person)) is None

    def test_before_the_migration_words_are_written_down(self, words_home):  # noqa: F811
        words_home.world.db.missing |= TABLES
        wakes_up()
        call = write(words_home, "x", days_ago=0)
        record = asyncio.run(store.find_call(UUID(call["id"])))
        assert asyncio.run(words_store.may_write(record, record.person)) is not None


# --- before the migration


def test_the_page_of_an_admin_with_the_code_works_too(admin_home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("OWNER_CODE", CODE)
    space = admin_home.browser()
    space.post("/api/visit", json={"code": CODE})
    assert switch(admin_home, "phone_alerts", False, space).status_code == 204
    assert len(log(admin_home)) == 1
