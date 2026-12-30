"""A call at a set time that brings the user in, from the timer to the two of them talking. Sarvam's agent,
Prism, LiveKit and the database are made up: nobody is called, and no model is asked."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest

from elefonto import faults, notify, phone_line, phone_money, rings, store, switches
from elefonto.api import bring_in as api
from elefonto.api import ring_out as ringing
from elefonto.api import together
from elefonto.core import bring_in as rules
from elefonto.core import limits
from elefonto.core.language import Language
from elefonto.core.recap import Kind, Note, Recap
from elefonto.sarvam import prism
from elefonto.sarvam import recap as writer

from .test_bring_in_heard import CALM, QUIET
from .test_phone_line import HOOK
from .test_timed_calls import ago, due, set_one, tick, told, wanted
from .test_timed_calls import home as home  # noqa: PLC0414  the fixture
from .test_together import BRIDGE, SIP, WEB

MINE = "+91 55500 54321"
YES, RICE, STOP, HELP = (
    "Yes, of course.",
    "I cooked rice.",
    "Never call me again.",
    "He can't breathe!",
)
CAME = "I was asleep, it's me now."
BYE, NEIGHBOUR, CHILD = "I have to go now.", "This is her neighbour, yes.", "Yes, I'm seven."
SCORES = {
    YES: {"reply": "free", "talk_now": 0.95},
    "Not now, I'm cooking.": {"reply": "busy"},
    "Tell him I can talk now.": {"talk_now": 0.9},
    STOP: {"stop": 0.95, "reply": "busy"},
    HELP: {"emergency": 0.95},
    BYE: {"going": 0.95},
    NEIGHBOUR: {"reply": "free", "talk_now": 0.9, "someone_else": 0.9},
    CHILD: {"reply": "free", "talk_now": 0.9, "child": 0.9},
    CAME: {"came": 0.9},
}
SETTINGS = {
    "BRING_ME_IN": "1",
    "BRING_ME_IN_AGENT_VERSION": "8",
    "BRING_ME_IN_PAGE_AGENT_VERSION": "9",
    "TOGETHER_SIP": BRIDGE,
}


@pytest.fixture
def bring(home, monkeypatch):
    """Kamla also said yes to being connected, and Meera's own number is kept."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    home.kamla["connect_told_at"] = home.kamla["consent_at"]
    home.more, home.prism, home.heard, home.asked = [], dict(SCORES), set(), []
    place = ringing.ring_out.place

    async def note(*args, **more):
        home.more.append(more)
        return await place(*args)

    async def ask(_seconds, _sarvam, questions, state, **_):
        home.asked.append(state)
        found = home.prism.get(state["person_replied"], {})
        if found is None:
            return None
        scores = CALM | QUIET | found
        answers = {key: {"noul": scores.get(key, 0.0)} for key in questions if key != "reply"}
        choice = found.get("reply", "unclear")
        return answers | (
            {"reply": {"choice": choice, "probabilities": {choice: 0.95}}}
            if "reply" in questions
            else {}
        )

    async def said(_sarvam, talk):
        home.checked_words = [turn.text for turn in talk.turns]
        return home.heard

    async def write(_sarvam, talk):
        home.wrote = talk
        return Recap(notes=(Note(Kind.MESSAGE, "She cooked rice."),)), None

    monkeypatch.setattr(ringing.ring_out, "place", note)
    monkeypatch.setattr(prism, "ask_safely", ask)
    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(writer, "write_both", write)
    home.sarvam = home.browser()
    answer = home.meera.put("/api/me/own-number", json={"phone": MINE})
    assert answer.status_code == 204, answer.text
    return home


class Agent:
    """Does what voice-agents/bring-in.md says, with the words of whoever picked up."""

    def __init__(self, home, row) -> None:
        self.home, self.row = home, row
        self.id = UUID(row["id"])
        language = Language(home.kamla["language"])
        self.turns = [("agent", rules.opening("Meera", language))]
        self.length, self.over = 5, False

    def hears(self, text: str, **more) -> str:
        self.turns.append(("user", text))
        self.length += 15
        answer = self.asks(**more)
        self.turns.append(("agent", f"({answer})"))
        return answer

    def asks(self, *, secret=HOOK, **more) -> str:
        """Only what they said just now, and what the agent had said before it: Sarvam gives a tool
        neither the words of the call nor its length while it goes on."""
        theirs = [text for role, text in self.turns if role == "user"]
        ours = [text for role, text in self.turns if role == "agent"]
        body = {"ring": self.ticket, "interaction": "call-9", "said": theirs[-1], "asked": ours[-1]}
        found = self.home.sarvam.post(
            "/api/line/what-next",
            json=body | more,
            headers={"Authorization": f"Bearer {secret}"},
        )
        assert found.status_code == 200, found.text
        answer = found.json()
        self.goes_to = answer["goes_to"]
        assert bool(self.goes_to) == (answer["say"] == "connect"), "never before it's allowed"
        return answer["say"]

    @property
    def ticket(self) -> str:
        return ringing.ticket_for(self.id, phone_line.settings())

    def reports(self, status="connected", *, more=(), duration=None):
        turns = [*self.turns, *more] if status == "connected" else []
        body = {
            "attempt_id": self.row["attempt_id"] or "attempt-1",
            "status": status,
            "interaction_id": "call-9",
            "duration": self.length if duration is None else duration,
            "webhook_config": {"metadata": {"ring": self.ticket}},
            "interaction_transcript": [{"role": r, "en_text": text} for r, text in turns],
        }
        return self.home.sarvam.post("/api/line/rang", content=json.dumps(body))


def rung(home, comes="phone") -> Agent:
    """The user set it, its time came, and the phone rings."""
    due(set_one(home, comes=comes))
    assert tick(home) == 1
    return Agent(home, home.db.rows("phone_rings")[-1])


def look(home, agent, client=None):
    answer = (client or home.meera).get(f"/api/live/{agent.id}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def state(home, agent) -> str:
    return look(home, agent)["brings"]["state"]


def join(home, agent, client=None):
    return (client or home.meera).post(f"/api/brought/{agent.id}/join")


def room_of(agent) -> str:
    return f"with_{agent.row['code']}"


def enter(home, agent, *kinds) -> None:
    names = {WEB: "host", SIP: "sip_1"}
    home.livekit.waiting[room_of(agent)] = [
        SimpleNamespace(identity=names[kind], kind=kind) for kind in kinds
    ]


def later(agent, **time_) -> None:
    """As if so much time had passed."""
    for name, value in agent.row.items():
        if name.endswith("_at") and value:
            agent.row[name] = (datetime.fromisoformat(value) - timedelta(**time_)).isoformat()


def recap_of(home, call_id) -> dict:
    """On the page of the person."""
    recaps = home.meera.get(f"/api/people/{home.kamla['id']}").json()["recaps"]
    return next(each for each in recaps if each["id"] == call_id)


# --- from the timer to the two talking


def test_on_the_users_own_phone(bring):
    agent = rung(bring)
    says, more = bring.placed[0], bring.more[0]
    assert rules.opening("Meera", Language(bring.kamla["language"])) in says
    assert more == {"version": 8}, "Sarvam doesn't get the number yet"
    assert state(bring, agent) == "ringing"

    assert agent.hears("Hello?") == "chat"
    assert state(bring, agent) == "asking"
    assert agent.hears("Tell him I can talk now.") == "told"
    [(_, note, _)] = bring.told
    assert (note["kind"], note["name"], note["open"]) == ("free_now", "Kamla", f"/live#{agent.id}")
    assert state(bring, agent) == "free"

    assert agent.hears(RICE) == "chat"
    assert join(bring, agent).json() == {"url": None, "token": None}
    assert state(bring, agent) == "pressed"
    assert agent.hears(RICE) == "connect"
    assert state(bring, agent) == "connecting"

    later(agent, seconds=61)
    assert state(bring, agent) == "did_you_talk"
    [asked] = bring.meera.get("/api/today").json()["did_you_talk"]
    assert asked == {"id": str(agent.id), "name": "Kamla"}
    path = f"/api/together/{agent.id}/did-you-talk"
    assert bring.meera.post(path, json={"talked": True}).status_code == 204
    assert state(bring, agent) == "over"
    assert bring.kamla["last_talked_at"] and len(bring.db.rows("talks")) == 1
    assert not bring.meera.get("/api/today").json()["did_you_talk"]


def test_on_the_page(bring):
    agent = rung(bring, "page")
    code = agent.row["code"]
    assert bring.more[0] == {"version": 9}
    assert agent.hears(YES) == "told"
    seen = join(bring, agent).json()
    assert seen["url"] and seen["token"]
    # The press alone isn't enough: the user has to be there.
    assert agent.hears(RICE) == "chat"
    enter(bring, agent, WEB)
    assert agent.hears(RICE) == "connect"
    assert agent.goes_to == f"sip:{code}@{BRIDGE}"
    assert bring.meera.post(f"/api/brought/{agent.id}/talked").status_code == 409, "not there yet"
    enter(bring, agent, WEB, SIP)
    assert bring.meera.post(f"/api/brought/{agent.id}/talked").status_code == 204
    assert state(bring, agent) == "talking"
    assert bring.kamla["last_talked_at"] and len(bring.db.rows("talks")) == 1
    assert bring.meera.delete(f"/api/brought/{agent.id}").status_code == 204
    assert state(bring, agent) == "over"
    assert not bring.meera.get("/api/today").json()["did_you_talk"], "the room showed it"


# --- the conversations of the brief, and the table of the design


def test_yes_and_nobody_comes(bring):
    agent = rung(bring)
    assert agent.hears(YES) == "told"
    assert [agent.hears(RICE) for _ in range(6)] == ["chat"] * 5 + ["goodbye"]
    assert told(bring) == ["free_now", "was_free"]
    first, second = (note for _, note, _ in bring.told)
    assert first["tag"] == second["tag"], "the second takes the place of the first"
    agent.reports()
    [chat] = [row for row in bring.db.rows("calls") if row["person_id"] == bring.kamla["id"]]
    assert recap_of(bring, chat["id"])["was_free"] is True
    assert told(bring).count("was_free") == 1


def test_yes_and_the_user_comes_too_late(bring):
    agent = rung(bring)
    agent.hears(YES)
    for _ in range(6):
        agent.hears(RICE)
    seen = look(bring, agent)
    assert seen["brings"] == {"state": "over", "comes": "phone", "was_free": True}
    assert join(bring, agent).status_code == 409
    assert agent.hears(RICE) == "goodbye"
    assert agent.row["told_agent_at"] is None


def test_not_free_is_an_ordinary_call(bring):
    agent = rung(bring)
    assert [agent.hears(said) for said in ("Not now, I'm cooking.", RICE, BYE)] == ["chat"] * 3
    assert join(bring, agent).status_code == 409
    agent.reports()
    assert told(bring) == ["chatted"]
    chat = bring.db.rows("calls")[-1]
    assert recap_of(bring, chat["id"])["was_free"] is False


@pytest.mark.parametrize("who", [NEIGHBOUR, CHILD])
def test_somebody_else_or_a_child_picks_up(bring, who):
    agent = rung(bring)
    assert agent.hears(who) == "chat"
    assert not bring.told and agent.row["free_at"] is None


@pytest.mark.parametrize("pressed", [False, True])
@pytest.mark.parametrize("before", [[], [YES]])
def test_a_stop(bring, before, pressed):
    agent = rung(bring)
    for said in before:
        agent.hears(said)
    if pressed and before:
        join(bring, agent)
    assert agent.hears(STOP) == "stop"
    assert bring.kamla["stopped_at"], "saved at once, as on every call that we make"
    assert agent.hears(YES) == "stop"
    assert agent.row["told_agent_at"] is None
    assert join(bring, agent).status_code == 409
    assert told(bring) == (["free_now", "call_over"] if before else [])


@pytest.mark.parametrize("pressed", [False, True])
def test_an_emergency_after_their_yes_also_just_as_the_user_joins(bring, pressed):
    agent = rung(bring)
    agent.hears(YES)
    if pressed:
        join(bring, agent)
    assert agent.hears(HELP) == "help"
    assert told(bring) == ["free_now", "emergency"], "in a browser the alert takes the other away"
    assert bring.shown[-1].body == rings.BROUGHT["call_over"][Language.ENGLISH]
    seen = look(bring, agent)
    assert seen["help"] and seen["brings"]["state"] == "over"
    assert join(bring, agent).status_code == 409
    assert agent.hears(YES) == "help" and agent.row["told_agent_at"] is None
    agent.reports()
    assert told(bring).count("emergency") == 1


def test_the_agents_own_alert_is_enough(bring):
    """Prism missed it, and the agent didn't."""
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    body = {"interaction": "call-9", "ring": agent.ticket}
    bearer = {"Authorization": f"Bearer {HOOK}"}
    assert bring.sarvam.post("/api/line/help", json=body, headers=bearer).status_code == 200
    assert agent.hears(RICE) == "help" and agent.row["told_agent_at"] is None


def test_a_stop_and_an_emergency_in_one_breath_both_count(bring):
    bring.prism[HELP] = {"emergency": 0.9, "stop": 0.9}
    agent = rung(bring)
    assert agent.hears(HELP) == "help"
    assert bring.kamla["stopped_at"]


def test_their_line_drops_while_the_user_joins(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    agent.reports()
    assert look(bring, agent)["brings"] == {"state": "over", "comes": "phone", "was_free": True}
    assert told(bring)[:2] == ["free_now", "was_free"]
    assert join(bring, agent).status_code == 409


def test_a_notice_that_cant_be_delivered_changes_nothing_on_the_call(bring, monkeypatch):
    async def fails(*_, **__):
        raise RuntimeError("no way out")

    monkeypatch.setattr(notify, "tell", fails)
    agent = rung(bring)
    assert agent.hears(YES) == "told"
    [seen] = bring.meera.get("/api/live").json()
    assert seen == {"id": str(agent.id), "name": "Kamla", "help": None, "free": True}
    join(bring, agent)
    assert agent.hears(RICE) == "connect"
    assert bring.meera.get("/api/live").json() == []


def test_a_notice_that_was_lost_goes_out_with_the_next_answer(bring, monkeypatch):
    real, gone = api.kept.claim_notice, []

    async def fails_once(ring_id):
        if not gone:
            gone.append(1)
            raise store.StoreError("lost")
        return await real(ring_id)

    monkeypatch.setattr(api.kept, "claim_notice", fails_once)
    agent = rung(bring)
    assert agent.hears(YES) == "told" and not bring.told
    assert agent.hears(RICE) == "chat" and told(bring) == ["free_now"]
    agent.hears(RICE)
    assert told(bring) == ["free_now"], "once"


def test_without_prism_nobody_is_connected_and_it_ends_kindly(bring):
    agent = rung(bring)
    bring.prism[YES] = None
    assert agent.hears(YES) == "again" and not bring.told, "once: her yes would be lost"
    assert agent.hears(YES) == "chat" and not bring.told
    bring.prism = dict(SCORES)
    assert agent.hears("Tell him I can talk now.") == "told"
    join(bring, agent)
    bring.prism["Hm."] = None
    assert agent.hears("Hm.") == "chat"
    bring.prism["Hm."] = {}
    assert agent.hears(RICE) == "connect"


def test_a_yes_that_is_said_again_counts_as_the_answer_to_the_fixed_question(bring):
    agent = rung(bring)
    bring.prism[YES] = None
    assert agent.hears(YES) == "again"
    bring.prism = dict(SCORES)
    assert agent.hears(YES) == "told"


def test_whoever_answers_for_them_doesnt_become_them_with_the_next_yes(bring):
    """Each answer comes alone, so our server has to remember who had the phone."""
    agent = rung(bring)
    assert agent.hears(NEIGHBOUR) == "chat" and agent.row["other_at"]
    bring.asked.clear()
    agent.hears(RICE)
    about = next(each for each in bring.asked if "conversation" in each)
    assert "somebody else" in about["conversation"].lower()
    assert agent.row["other_at"], "nothing in it says who speaks"
    assert agent.hears("Tell him I can talk now.") == "chat", "it may still be the neighbour"
    assert agent.row["free_at"] is None
    agent.hears(CAME)
    assert agent.row["other_at"] is None, "the one who was called has come to the phone"
    bring.asked.clear()
    assert agent.hears("Tell him I can talk now.") == "told"
    assert not any(each.get("conversation") for each in bring.asked)


def test_a_stop_that_only_the_word_lists_saw_connects_nobody_and_pauses_our_calls(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    bring.prism[STOP] = None
    assert agent.hears(STOP) == "stop"
    assert bring.kamla["stop_heard_at"] and not bring.kamla["stopped_at"], (
        "only Prism makes it final"
    )
    assert agent.hears(RICE) == "stop" and agent.row["told_agent_at"] is None


def test_the_agent_learns_where_to_only_with_the_word_to_connect(bring):
    """Without it Sarvam's transfer has no destination, whatever its model does by itself."""
    agent = handed_over(bring)
    assert agent.goes_to == MINE.replace(" ", "")
    assert agent.hears(RICE) != "connect" and not agent.goes_to


def test_without_a_number_to_ring_nobody_is_connected(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    assert bring.meera.delete("/api/me/own-number").status_code < 300
    assert agent.hears(RICE) == "chat" and agent.row["told_agent_at"] is None


def test_answers_are_counted_also_while_the_user_isnt_in_the_room_yet(bring):
    agent = rung(bring, "page")
    agent.hears(YES)
    join(bring, agent)
    agent.hears(RICE)
    assert agent.row["answers"] == 2


def test_without_the_database_it_goes_on_as_a_chat(bring, monkeypatch):
    agent = rung(bring)

    async def fails(*_):
        raise store.StoreError("down")

    monkeypatch.setattr(api.kept, "find", fails)
    assert agent.hears(YES) == "chat"


def test_a_slow_answer_is_a_chat(bring, monkeypatch):
    agent = rung(bring)
    monkeypatch.setattr(api, "ANSWERS_WITHIN", 0.05)

    async def slow(*_, **__):
        await asyncio.sleep(1)

    monkeypatch.setattr(api.bring_in, "listen", slow)
    assert agent.hears(YES) == "chat"


def test_an_emergency_is_answered_also_if_it_cant_be_saved(bring, monkeypatch):
    agent = rung(bring)

    async def fails(*_):
        raise store.StoreError("down")

    monkeypatch.setattr(api.kept, "block", fails)
    assert agent.hears(HELP) == "help"
    assert "emergency" in told(bring)


@pytest.mark.parametrize("said", [None, "", "  ", ["Yes"], {"text": "Yes"}])
def test_without_their_words_nobody_is_connected_and_the_owner_hears_of_it(
    bring, monkeypatch, said
):
    noted = []

    async def note(kind, times=1):
        noted.append(kind)

    monkeypatch.setattr(faults, "note", note)
    agent = rung(bring)
    assert agent.hears(YES, said=said) == "again"
    assert agent.hears(YES, said=said) == "chat"
    assert not bring.told and noted == [faults.Fault.CALL], "once for each call"


def test_the_minutes_of_the_ai_are_over(bring):
    agent = rung(bring)
    agent.hears(RICE)
    later(agent, seconds=300)
    assert agent.hears(RICE) == "end"
    assert not bring.told


def test_who_has_to_go_after_a_yes(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    assert agent.hears(BYE) == "goodbye"
    assert told(bring) == ["free_now", "was_free"]


# --- once, and only for whom it is


def test_joining_twice_connects_once(bring):
    agent = rung(bring)
    agent.hears(YES)
    assert join(bring, agent).status_code == join(bring, agent).status_code == 200
    assert agent.hears(RICE) == "connect"
    assert agent.hears(RICE) == "goodbye"


def test_two_questions_at_once_get_one_connect(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    call = asyncio.run(api.kept.find(agent.id))
    both = [asyncio.run(api.kept.connect(call, datetime.now(UTC))) for _ in range(2)]
    assert both == [True, False]


def test_a_press_goes_stale_and_can_be_taken_back(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    agent.row["join_pressed_at"] = ago(seconds=91)
    assert state(bring, agent) == "free"
    assert agent.hears(RICE) == "chat"
    join(bring, agent)
    assert bring.meera.delete(f"/api/brought/{agent.id}/join").status_code == 204
    assert state(bring, agent) == "free" and agent.hears(RICE) == "chat"


def test_a_page_that_was_loaded_again_gets_back_into_its_talk(bring):
    agent = handed_over(bring, "page")
    pressed_at = agent.row["join_pressed_at"]
    enter(bring, agent, WEB, SIP)
    bring.meera.post(f"/api/brought/{agent.id}/talked")
    again = join(bring, agent)
    assert again.status_code == 200 and again.json()["token"]
    assert agent.row["join_pressed_at"] == pressed_at and state(bring, agent) == "talking"
    bring.meera.delete(f"/api/brought/{agent.id}")
    assert join(bring, agent).status_code == 409


def test_someone_elses_account_sees_and_joins_nothing(bring):
    agent = rung(bring)
    agent.hears(YES)
    tara = bring.account("Tara")
    assert tara.get(f"/api/live/{agent.id}").status_code == 404
    assert join(bring, agent, tara).status_code == 404
    for path in ("talked", "join"):
        assert tara.post(f"/api/brought/{agent.id}/{path}").status_code == 404
    assert tara.delete(f"/api/brought/{agent.id}").status_code == 404
    path = f"/api/together/{agent.id}/did-you-talk"
    assert tara.post(path, json={"talked": True}).status_code == 404
    assert tara.get("/api/live").json() == []


def test_two_calls_at_once_arent_mixed_up(bring):
    said_yes = bring.kamla["consent_at"]
    names = ("consent_at", "phone_told_at", "timed_told_at", "connect_told_at")
    ravi = bring.person(bring.meera, "Ravi", **dict.fromkeys(names, said_yes))
    other = "+91 55500 77777"
    assert bring.meera.patch(f"/api/people/{ravi['id']}", json={"phone": other}).status_code < 300
    due(set_one(bring, comes="phone"))
    path = f"/api/people/{ravi['id']}/timed-calls"
    added = bring.meera.post(path, json=wanted(phone=other, time="19:30", comes="phone"))
    assert added.status_code == 201, added.text
    due(bring.db.rows("timed_calls")[-1])
    assert tick(bring) == 2
    kamla, ravi_ = (Agent(bring, row) for row in bring.db.rows("phone_rings")[-2:])
    assert kamla.hears(YES) == ravi_.hears(YES) == "told"
    join(bring, ravi_)
    assert kamla.hears(RICE) == "chat" and ravi_.hears(RICE) == "connect"


@pytest.mark.parametrize("ticket", ["", "x", "00000000-0000-0000-0000-000000000000.abc"])
def test_only_with_our_own_ticket(bring, ticket):
    agent = rung(bring)
    assert agent.hears(YES, ring=ticket) == "chat"
    assert agent.row["free_at"] is None


def test_only_with_the_agents_secret(bring):
    agent = rung(bring)
    wrong = {"Authorization": "Bearer wrong"}
    body = {"ring": agent.ticket, "said": YES}
    assert bring.sarvam.post("/api/line/what-next", json=body, headers=wrong).status_code == 403


def test_an_ordinary_call_at_a_set_time_never_connects(bring):
    due(set_one(bring))
    tick(bring)
    agent = Agent(bring, bring.db.rows("phone_rings")[-1])
    assert bring.more == [{}], "as before"
    assert agent.hears(YES) == "chat" and agent.row["free_at"] is None
    assert bring.meera.get(f"/api/live/{agent.id}").status_code == 404


# --- what is looked at again


@pytest.mark.parametrize(
    "change",
    [
        lambda home: home.kamla.update(connect_told_at=None),
        lambda home: home.kamla.update(connect_told_at=ago(days=9)),
        lambda home: home.kamla.update(stopped_at=ago(days=0)),
        lambda home: home.kamla.update(is_adult=False),
        lambda home: home.db._add(
            "service_settings", {"key": "feature:bring_in", "is_on": False}, "", {}
        ),
    ],
)
def test_right_before_the_ring_every_rule_is_looked_at_again(bring, change):
    row = due(set_one(bring, comes="phone"))
    change(bring)
    switches.forget()
    assert tick(bring) == 0 and not bring.placed
    assert told(bring) == ["not_reached"] and row["next_at"] is None


def test_a_number_removed_just_before_is_named(bring):
    due(set_one(bring, comes="phone"))
    bring.meera.delete("/api/me/own-number")
    assert tick(bring) == 0 and not bring.placed
    assert told(bring) == ["no_own_number"]


def test_after_the_agents_own_alert_nothing_says_that_they_were_free(bring):
    agent = rung(bring)
    agent.hears(YES)
    body = {"interaction": "call-9", "ring": agent.ticket}
    bearer = {"Authorization": f"Bearer {HOOK}"}
    bring.sarvam.post("/api/line/help", json=body, headers=bearer)
    agent.reports()
    assert "was_free" not in told(bring)
    assert look(bring, agent)["brings"]["was_free"] is False


def test_switched_off_during_the_call_connects_nobody(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    bring.db._add("service_settings", {"key": "feature:bring_in", "is_on": False}, "", {})
    switches.forget()
    assert agent.hears(RICE) == "chat"
    assert agent.hears(STOP) == "stop", "a stop always counts"


def test_it_counts_as_one_of_the_days_two(bring):
    agent = rung(bring)
    agent.hears(YES)
    join(bring, agent)
    agent.hears(RICE)
    agent.reports()
    kinds = [row["kind"] for row in bring.db.rows("usage")]
    assert kinds.count(limits.Kind.RING_OUT) == 1 and limits.Kind.TOGETHER not in kinds
    assert not bring.db.rows("together_calls")


# --- after the call


def handed_over(home, comes="phone") -> Agent:
    agent = rung(home, comes)
    agent.hears(YES)
    join(home, agent)
    enter(home, agent, WEB)
    assert agent.hears(RICE) == "connect"
    return agent


def test_nothing_of_the_talk_reaches_the_recap(bring):
    agent = handed_over(bring)
    secret = ("user", "The secret of the two.")
    assert agent.reports(more=[secret], duration=900).status_code == 204
    assert secret[1] not in [turn.text for turn in bring.wrote.turns]
    assert secret[1] in bring.checked_words, "a stop and an emergency still count"
    assert YES in [turn.text for turn in bring.wrote.turns]
    assert agent.row["checked_at"]
    assert secret[1] not in json.dumps(bring.db.tables, default=str)


def test_sarvam_says_it_twice(bring, monkeypatch):
    noted = []
    monkeypatch.setattr(api.usage, "on_the_phone", noted.append)
    agent = handed_over(bring)
    for _ in range(2):
        assert agent.reports(duration=900).status_code == 204
    assert len(noted) == 1 and noted[0] < 120, "only the part with the AI"
    assert (
        len([row for row in bring.db.rows("calls") if row["person_id"] == bring.kamla["id"]]) == 1
    )
    assert told(bring).count("call_over") == 1


def test_a_long_talk_isnt_a_call_that_nobody_checked(bring):
    agent = handed_over(bring)
    path = f"/api/people/{bring.kamla['id']}/timed-calls"
    later(agent, minutes=40)
    assert bring.meera.get(path).json()["cannot"] is None
    later(agent, minutes=40)
    assert bring.meera.get(path).json()["cannot"] == "not_checked", "nobody knows"


def test_what_it_costs(bring, monkeypatch):
    settled = []

    async def settle(call_id, **seconds):
        settled.append(seconds)
        return True

    monkeypatch.setattr(phone_money, "settle", settle)
    agent = handed_over(bring)
    later(agent, seconds=100)
    agent.row["answered_at"] = (
        datetime.fromisoformat(agent.row["told_agent_at"]) - timedelta(seconds=60)
    ).isoformat()
    agent.reports(duration=660)
    assert settled == [{"agent_seconds": 60, "talk_seconds": 600}]


def test_nobody_picks_up(bring):
    agent = rung(bring)
    agent.reports("no_answer")
    assert told(bring) == ["not_reached"]
    assert look(bring, agent)["brings"] == {"state": "over", "comes": "phone", "was_free": False}


def test_the_page_is_told_by_livekit_when_somebody_leaves(bring):
    agent = handed_over(bring, "page")
    enter(bring, agent, WEB, SIP)
    asyncio.run(api.they_came(agent.row["code"]))
    assert state(bring, agent) == "talking"
    asyncio.run(api.somebody_left(agent.row["code"], True))
    assert state(bring, agent) == "over"


def test_a_page_that_crashed_is_ended_by_the_daily_clean_up(bring):
    agent = handed_over(bring, "page")
    enter(bring, agent, WEB, SIP)
    bring.meera.post(f"/api/brought/{agent.id}/talked")
    later(agent, minutes=30)
    asyncio.run(api.tidy_up())
    assert agent.row["ended_at"]


# --- setting one


def test_what_the_form_gets(bring, monkeypatch):
    seen = bring.meera.get(bring.path).json()
    assert seen["brings"] == {
        "ways": ["phone", "page"],
        "asks": rules.ASKS[Language(bring.kamla["language"])].format(user="Meera"),
        "agreed": True,
        "own_ending": "4321",
    }
    bring.kamla["connect_told_at"] = None
    assert bring.meera.get(bring.path).json()["brings"]["agreed"] is False
    monkeypatch.delenv("BRING_ME_IN")
    assert bring.meera.get(bring.path).json()["brings"] is None


def test_what_was_set_is_shown(bring):
    set_one(bring, comes="page")
    [seen] = bring.meera.get(bring.path).json()["calls"]
    assert seen["comes"] == "page" and "Meera" in seen["says"]


@pytest.mark.parametrize(
    ("more", "status", "why"),
    [
        ({"tell_before": None}, 422, None),
        ({"wrote": "Hi", "says": "Hi", "approval": "x"}, 422, None),
        ({"comes": "train"}, 422, None),
    ],
)
def test_what_cant_be_set(bring, more, status, why):
    answer = bring.meera.post(bring.path, json=wanted(comes="phone") | more)
    assert answer.status_code == status
    assert not bring.db.rows("timed_calls")


def refused(home, **more) -> str:
    answer = home.meera.post(home.path, json=wanted(**({"comes": "phone"} | more)))
    assert answer.status_code == 409 and not home.db.rows("timed_calls")
    return answer.json()["detail"]


def test_it_needs_the_users_own_number_and_another_one_than_theirs(bring):
    from .test_phone_line import NUMBER

    bring.meera.put("/api/me/own-number", json={"phone": NUMBER})
    assert refused(bring) == "same_number"
    bring.meera.delete("/api/me/own-number")
    assert refused(bring) == "no_own_number"
    set_one(bring, comes="page")


def test_it_needs_their_new_yes(bring):
    bring.kamla["connect_told_at"] = None
    assert refused(bring) == "not_told"
    set_one(bring)


def test_a_way_that_isnt_there_cant_be_set(bring, monkeypatch):
    monkeypatch.delenv("BRING_ME_IN_PAGE_AGENT_VERSION")
    assert refused(bring, comes="page") == "not_here"
    monkeypatch.delenv("BRING_ME_IN")
    assert refused(bring) == "not_here"


# --- the notice before the call


def soon(home, comes="phone") -> list[str]:
    due(set_one(home, comes=comes), notice=True)
    tick(home)
    return told(home)


def test_the_user_is_told_to_keep_the_phone_near(bring):
    assert soon(bring) == ["timed_brings"]
    assert len(bring.shown) == 1 and not bring.placed


def test_what_only_the_user_can_put_right_is_said_while_there_is_time(bring, monkeypatch):
    row = set_one(bring, comes="phone")
    bring.meera.delete("/api/me/own-number")
    due(row, notice=True)
    tick(bring)
    assert told(bring) == ["no_own_number"]


def test_missing_minutes_are_said_too(bring, monkeypatch):
    async def poor(*_):
        return "no_minutes"

    monkeypatch.setattr(phone_money, "why_not", poor)
    assert soon(bring) == ["no_minutes"]


def test_missing_minutes_at_its_time_are_named_for_every_call_at_a_set_time(bring, monkeypatch):
    async def poor(*_):
        return "no_minutes"

    monkeypatch.setattr(phone_money, "hold", poor)
    due(set_one(bring))
    tick(bring)
    assert told(bring) == ["no_minutes"]


# --- off, and before the migration


def test_the_app_knows_whether_there_are_such_calls(bring, monkeypatch):
    me = bring.meera.get("/api/me").json()
    # The message that asks for their yes then has to say that an AI connects the two.
    assert (me["brings_in"], me["connects_calls"]) == (True, True)
    assert bring.account("Tara").get("/api/me").json()["brings_in"] is False
    for name in SETTINGS:
        monkeypatch.delenv(name)
    me = bring.meera.get("/api/me").json()
    assert (me["brings_in"], me["connects_calls"]) == (False, False)


def test_livekit_reaches_these_calls_also_without_the_other_kind(bring):
    """Nobody presses Call here, and before that migration its table isn't even there."""
    agent = handed_over(bring, "page")
    enter(bring, agent, WEB, SIP)
    asyncio.run(together._they_came(agent.row["code"]))
    assert state(bring, agent) == "talking"
    asyncio.run(together._somebody_left(agent.row["code"], True))
    assert state(bring, agent) == "over"


def test_switched_off_everything_is_as_before(bring, monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name)
    due(set_one(bring))
    assert tick(bring) == 1
    assert bring.more == [{}]
    row = bring.db.rows("timed_calls")[-1]
    assert row["comes"] is None
    assert bring.meera.get("/api/live").json() == []


def test_before_the_migration_todays_calls_go_on(bring, monkeypatch):
    """The columns aren't there, and nothing names them unless this kind of call was set."""
    sent = []
    real = bring.db.send

    async def send(method, table, **more):
        sent.append(json.dumps([method, table, more], default=str))
        return await real(method, table, **more)

    monkeypatch.setattr(store, "_send", send)
    monkeypatch.delenv("BRING_ME_IN")
    due(set_one(bring))
    tick(bring)
    agent = Agent(bring, bring.db.rows("phone_rings")[-1])
    agent.turns.append(("user", RICE))
    agent.reports()
    bring.meera.get("/api/live")
    bring.meera.get("/api/today")
    rings_ = [each for each in sent if '"phone_rings"' in each or '"timed_calls"' in each]
    new = ("comes", "told_agent_at", "free_at", "chat_id", "join_pressed_at", "answers", "other_at")
    assert rings_ and not [each for each in rings_ if any(f'"{name}"' in each for name in new)]


# --- the log


def test_the_log_names_nobody(bring, caplog):
    with caplog.at_level(logging.DEBUG, logger="elefonto"):
        agent = handed_over(bring, "page")
        agent.reports()
        agent = Agent(bring, agent.row)
        agent.hears(YES, said=["?"])
    text = "\n".join(record.getMessage() for record in caplog.records if "elefonto" in record.name)
    for secret in (YES, "Kamla", "Meera", "55500", agent.row["code"], agent.ticket):
        assert secret not in text
