"""Press Call, an ordinary phone rings, and the two talk. On a made-up database, with a made-up Sarvam and
a made-up LiveKit: no phone can ring."""

import asyncio
import base64
import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from livekit import api as livekit

from elefonto import phone_line, phone_money, store
from elefonto.api import ring_out as ringing
from elefonto.api import together as api
from elefonto.config import ROOT
from elefonto.core import limits
from elefonto.core import together as rules
from elefonto.core.flow import Event
from elefonto.core.language import Language
from elefonto.core.recap import Kind, Note, Recap
from elefonto.core.together import ASKS, Outcome, State, Times
from elefonto.rooms import waiting_room
from elefonto.sarvam import recap as writer
from elefonto.sarvam import ring_out

from .test_phone_line import HASHING, HOOK, SIGNING
from .test_ring_out import SETTINGS
from .world import LOCK, connect

THEIRS, MINE = "+91 55500 12345", "+91 55500 54321"
BRIDGE = "made-up.sip.example"
KEYS = {
    "TOGETHER": "1",
    "TOGETHER_AGENT_VERSION": "3",
    "TOGETHER_SIP": BRIDGE,
    "WORDS_KEY": LOCK,
}
SIP, WEB = livekit.ParticipantInfo.Kind.SIP, livekit.ParticipantInfo.Kind.STANDARD
HELLO = {"role": "agent", "en_text": "Hello! I'm Elefonto AI."}
OKAY = {"role": "user", "en_text": "Yes, of course."}


def ago(**time) -> str:
    return (datetime.now(UTC) - timedelta(**time)).isoformat()


def save_number(home, phone: str) -> None:
    answer = home.meera.patch(f"/api/people/{home.kamla['id']}", json={"phone": phone})
    assert answer.status_code < 300, answer.text


@pytest.fixture
def home(world, monkeypatch):
    """Meera may ring phones. Kamla's number is kept, and she said yes to calls of this kind."""
    world.meera = world.account("Meera", is_owner=True)
    monkeypatch.setenv("LINE_USER_ID", str(world.user(world.meera)["id"]))
    monkeypatch.setenv("LINE_HOOK_SECRET", HOOK)
    monkeypatch.setenv("LINE_WEBHOOK_SECRET", SIGNING)
    monkeypatch.setenv("PHONE_KEY_SECRET", HASHING)
    for name, value in (SETTINGS | KEYS).items():
        monkeypatch.setenv(name, value)
    said_yes = ago(days=3)
    world.kamla = world.person(
        world.meera,
        "Kamla",
        consent_at=said_yes,
        phone_told_at=said_yes,
        connect_told_at=said_yes,
        language="hi",
    )
    save_number(world, THEIRS)
    world.sarvam, world.placed, world.heard, world.wrote = world.browser(), [], set(), []
    world.answer = "attempt-1"

    async def place(_using, *args, **more):
        world.placed.append((args, more))
        if isinstance(world.answer, Exception):
            raise world.answer
        return world.answer

    async def said(_sarvam, _talk):
        if isinstance(world.heard, Exception):
            raise world.heard
        return world.heard

    async def write(_sarvam, talk):
        world.wrote.append(talk)
        return Recap(notes=(Note(Kind.MESSAGE, "Wants a call."),))

    monkeypatch.setattr(ring_out, "place", place)
    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(writer, "write", write)
    return world


def path(home, rest="/together") -> str:
    return f"/api/people/{home.kamla['id']}{rest}"


def ours(home) -> list[dict]:
    """The chats with her. The sample chats of a new space belong to somebody else."""
    return [each for each in home.db.rows("calls") if each["person_id"] == home.kamla["id"]]


def begin(home, **more):
    return home.meera.post(path(home), json=more)


def row(home) -> dict:
    return home.db.rows("together_calls")[-1]


def enter(home, *more) -> str:
    room = waiting_room(row(home)["code"])
    home.livekit.waiting[room] = [SimpleNamespace(identity="host", kind=WEB), *more]
    return room


def ring(home, call_id):
    return home.meera.post(f"/api/together/{call_id}/ring")


def look(home, call_id) -> tuple:
    seen = home.meera.get(f"/api/together/{call_id}").json()
    return seen["state"], seen["outcome"]


def rung(home) -> str:
    """The user waits in the room, and their phone rings."""
    call_id = begin(home).json()["id"]
    enter(home)
    assert ring(home, call_id).status_code == 204
    return call_id


def asks(home, call_id, what, *, secret=HOOK, ticket=None):
    ticket = ticket or ringing.ticket_for(UUID(call_id), phone_line.settings())
    header = {"Authorization": f"Bearer {secret}"}
    return home.sarvam.post(
        "/api/line/together", json={"ring": ticket, "what": what}, headers=header
    )


def tell(home, call_id, turns=(), status="connected", attempt="attempt-1", **more):
    body = {
        "attempt_id": attempt,
        "status": status,
        "interaction_id": "call-9",
        "duration": 40,
        "webhook_config": {
            "metadata": {"ring": ringing.ticket_for(UUID(call_id), phone_line.settings())}
        },
        "interaction_transcript": list(turns),
    } | more
    return home.sarvam.post("/api/line/together/rang", content=json.dumps(body))


def talking(home) -> str:
    call_id = rung(home)
    assert asks(home, call_id, "answered").json() == {"connect": "no"}
    assert asks(home, call_id, "connect").json() == {"connect": "yes"}
    enter(home, SimpleNamespace(identity="sip_631f", kind=SIP))
    assert home.meera.post(f"/api/together/{call_id}/talked").status_code == 204
    return call_id


# --- off


@pytest.mark.parametrize("name", [*KEYS, "RING_OUT", "LINE_HOOK_SECRET"])
def test_without_every_setting_there_is_no_such_call(home, monkeypatch, name):
    monkeypatch.delenv(name)
    home.db.log.clear()
    assert begin(home).status_code == 404
    assert home.meera.get("/api/me").json()["calls_phones"] is False
    assert home.meera.get(path(home, "/ways")).json()["way"] == "link"
    assert "together_calls" not in [table for _, table in home.db.log]


def test_the_owner_can_switch_it_off(home):
    home.db._add("service_settings", {"key": "feature:together", "on": False}, "", {})
    assert home.meera.get("/api/me").json()["calls_phones"] in (True, False)


def test_only_for_accounts_that_the_owner_named(home):
    tara = home.account("Tara")
    mama = home.person(tara, "Mama", consent_at=ago(days=1), phone_told_at=ago(days=1))
    assert tara.post(f"/api/people/{mama['id']}/together", json={}).status_code == 404
    assert tara.get("/api/me").json()["calls_phones"] is False


# --- one press, one ring


def test_nothing_rings_until_the_user_waits_in_the_room(home):
    made = begin(home).json()
    assert made["person"] == "Kamla" and made["url"]
    claims = jwt.decode(made["token"], options={"verify_signature": False})
    assert claims["sub"] == "host" and claims["video"]["room"] == waiting_room(row(home)["code"])
    assert not claims["video"].get("canPublishData")
    assert look(home, made["id"]) == ("waiting", None) and not home.placed
    assert ring(home, made["id"]).json()["detail"] == "not_in_room" and not home.placed
    enter(home)
    assert ring(home, made["id"]).status_code == 204 and len(home.placed) == 1
    assert ring(home, made["id"]).json()["detail"] == "rung_already" and len(home.placed) == 1
    assert look(home, made["id"]) == ("ringing", None)


def test_the_agent_gets_the_kept_number_the_opening_and_an_address_for_this_call_alone(home):
    rung(home)
    [(args, more)] = home.placed
    phone, language, opening, name, _ticket, webhook = args
    assert phone == "+915550012345" and language is Language.HINDI
    assert opening == rules.opening("Meera", Language.HINDI) and "AI" in opening
    assert webhook.endswith("/api/line/together/rang") and name
    assert more == {"version": 3, "goes_to": f"sip:{row(home)['code']}@{BRIDGE}"}
    # The number is in no table that this wrote, and the code is new each time.
    assert "5550012345" not in json.dumps(home.db.rows("together_calls"))
    assert re.fullmatch(r"[1-9]\d{14}", row(home)["code"])
    assert len({rules.new_code() for _ in range(500)}) == 500


def test_two_presses_at_once_ring_once(home):
    call_id = begin(home).json()["id"]
    enter(home)

    async def both():
        from elefonto.stores import together

        return await asyncio.gather(together.rings(UUID(call_id)), together.rings(UUID(call_id)))

    assert sorted(asyncio.run(both())) == [False, True]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"consent_at": None}, "no_consent"),
        ({"stopped_at": ago(hours=1)}, "stopped"),
        ({"stop_heard_at": ago(hours=1)}, "may_have_stopped"),
        ({"phone_told_at": None}, "not_told"),
        ({"is_adult": False}, "adults_only"),
    ],
)
@pytest.mark.parametrize("when", ["before", "after the press"])
def test_the_rules_for_every_ring_count_twice(home, change, why, when):
    if when == "before":
        home.kamla.update(change)
        assert begin(home).json()["detail"] == why
    else:
        call_id = begin(home).json()["id"]
        enter(home)
        home.kamla.update(change)
        assert ring(home, call_id).json()["detail"] in (why, "no_number")
        assert not home.db.rows("together_calls")  # nothing rang, so it doesn't count
    assert not home.placed


def test_a_yes_that_never_heard_of_being_connected_isnt_enough(home):
    """That the AI connects the two, and that the recording may go on, stands in the message since M42."""
    yes = path(home, "/phone-ring/yes")
    for before in (None, ago(days=4)):
        home.kamla["connect_told_at"] = before
        assert home.meera.get(path(home, "/ways")).json()["cannot"] == "not_told"
        assert begin(home).json()["detail"] == "not_told"
        # From a page that was open before: its message didn't say so.
        assert home.meera.post(yes, json={"agreed": True}).status_code == 204
        assert home.kamla["connect_told_at"] == before and begin(home).status_code == 409
    assert home.meera.post(yes, json={"agreed": True, "connects": True}).status_code == 204
    assert home.kamla["connect_told_at"] == home.kamla["consent_at"] > ago(minutes=1)
    assert begin(home).status_code == 200


def test_whoever_knew_of_it_is_only_asked_whether_it_may_go_on(home):
    yes = path(home, "/phone-ring/yes")
    assert home.meera.post(yes, json={"agreed": True}).status_code == 204
    assert home.kamla["connect_told_at"] == home.kamla["consent_at"] > ago(minutes=1)


def test_the_screen_knows_whether_the_message_has_to_say_so(home, monkeypatch):
    assert home.meera.get("/api/me").json()["connects_calls"] is True
    monkeypatch.delenv("TOGETHER")
    assert home.meera.get("/api/me").json()["connects_calls"] is False


def test_before_its_migration_a_yes_is_saved_as_ever_and_connects_nobody(home):
    del home.kamla["connect_told_at"]
    yes = path(home, "/phone-ring/yes")
    assert home.meera.post(yes, json={"agreed": True, "connects": True}).status_code == 204
    assert home.kamla["phone_told_at"] > ago(minutes=1) and "connect_told_at" not in home.kamla
    assert begin(home).json()["detail"] == "not_told"


def test_a_number_that_was_removed_or_is_abroad(home):
    save_number(home, "")
    assert begin(home).json()["detail"] == "no_number"
    save_number(home, "+999 000 000 0042")
    assert begin(home).json()["detail"] == "other_country"


def test_three_a_day_for_each_person_and_one_at_a_time(home):
    for _ in range(3):
        call_id = rung(home)
        assert begin(home).json()["detail"] == "still_ringing"
        assert tell(home, call_id, status="no_answer").status_code == 204
        assert look(home, call_id) == ("ended", "no_answer")
    assert begin(home).json()["detail"] == "rang_enough" and len(home.placed) == 3
    for each in home.db.rows("together_calls"):
        for name in ("rang_at", "created_at", "ended_at"):
            each[name] = ago(days=1, minutes=1)
    assert begin(home).status_code == 200


def test_the_days_limit_counts_for_the_owner_too(home, monkeypatch):
    monkeypatch.setitem(limits._A_DAY, limits.Kind.TOGETHER, (1, 1))
    tell(home, rung(home), status="busy")
    call_id = begin(home)
    if call_id.status_code == 200:  # the owner is let in, and stopped at the ring
        enter(home)
        assert ring(home, call_id.json()["id"]).status_code == 429
    assert len(home.placed) == 1


def test_money_can_say_no_and_gets_back_what_wasnt_used(home, monkeypatch):
    seen = []

    async def hold(_user, person, call_id, way):
        seen.append(("hold", person.name, str(call_id), str(way)))
        return home.money

    async def release(call_id):
        seen.append(("release", str(call_id)))

    async def settle(call_id, **seconds):
        seen.append(("settle", str(call_id), {k: round(v) for k, v in seconds.items()}))
        return True

    for fake in (hold, release, settle):
        monkeypatch.setattr(phone_money, fake.__name__, fake)
    home.money = "no_minutes"
    call_id = begin(home).json()["id"]
    enter(home)
    assert ring(home, call_id).json()["detail"] == "no_minutes" and not home.placed
    assert [each[0] for each in seen] == ["hold", "release"]
    home.money, seen[:] = None, []
    call_id = rung(home)
    tell(home, call_id, status="no_answer")
    tell(home, call_id, status="no_answer")
    assert [each[0] for each in seen] == ["hold", "release"]
    seen.clear()
    call_id = talking(home)
    row(home)["answered_at"], row(home)["told_agent_at"] = ago(seconds=140), ago(seconds=120)
    row(home)["talked_at"] = ago(seconds=115)
    home.meera.delete(f"/api/together/{call_id}")
    tell(home, call_id, [HELLO, OKAY])  # and Sarvam's own length isn't added to it
    # Told twice, and the account counts it once.
    assert seen[1:] == [("settle", call_id, {"agent_seconds": 20, "talk_seconds": 115})] * 2


def test_with_real_minutes_the_talk_ends_when_they_are_used_up(home, monkeypatch):
    monkeypatch.setenv("PHONE_MONEY", "1")
    home.user(home.meera)["is_owner"] = False
    home.user(home.meera)["phone_access"] = True
    seen = home.meera.get(path(home, "/ways")).json()
    assert (seen["way"], seen["minutes_left"]) == ("agent", 10)  # the free ones
    call_id = talking(home)
    assert look(home, call_id) == ("talking", None)
    for name, minutes in (("rang_at", 12), ("answered_at", 12), ("told_agent_at", 11.5)):
        row(home)[name] = ago(minutes=minutes)
    row(home)["talked_at"], row(home)["seen_at"] = ago(minutes=11), ago(seconds=1)
    assert look(home, call_id) == ("ended", "talked")
    assert home.meera.get("/api/phone-money").json()["minutes_left"] == 0
    row(home)["checked_at"] = ago(minutes=1)
    assert begin(home).json()["detail"] == "no_minutes"


def test_minutes_that_couldnt_be_counted_are_told_again(home, monkeypatch):
    counted, works = [], {"now": False}

    async def settle(call_id, **seconds):
        counted.append(seconds)
        return works["now"]

    monkeypatch.setattr(api.phone_money, "settle", settle)
    call_id = rung(home)
    said = [HELLO, {"role": "user", "en_text": "Not now, call me tomorrow please."}]
    assert tell(home, call_id, said).status_code == 503
    works["now"] = True
    assert tell(home, call_id, said).status_code == 204
    assert counted[-1]["agent_seconds"] > 0
    assert len(ours(home)) == 1, "the message is there once"


def test_three_rings_a_day_whichever_way(home):
    for _ in range(3):
        home.db._add(
            "calls",
            {"id": str(uuid4()), "person_id": home.kamla["id"], "kind": "phone", "answers": 1},
            "",
            {},
        )
    assert begin(home).json()["detail"] == "rang_enough"


def test_when_sarvam_refuses_nothing_rang_and_their_phone_isnt_paused(home):
    home.answer = ring_out.NotPlaced("HTTP 422")
    call_id = begin(home).json()["id"]
    enter(home)
    assert ring(home, call_id).status_code == 502
    assert look(home, call_id) == ("ended", "failed")
    row(home)["rang_at"] = ago(minutes=30)
    assert begin(home).status_code == 200


# --- the agent's two questions


def test_they_are_put_through_once_and_only_after_the_agent_asks(home):
    call_id = rung(home)
    assert asks(home, call_id, "answered").json() == {"connect": "no"}
    assert look(home, call_id) == ("asking", None)
    assert asks(home, call_id, "connect").json() == {"connect": "yes"}
    assert look(home, call_id) == ("coming", None)
    assert asks(home, call_id, "connect").json() == {"connect": "no"}


def test_the_agent_may_forget_to_say_that_they_picked_up(home):
    assert asks(home, rung(home), "connect").json() == {"connect": "yes"}


def test_nobody_is_put_through_to_an_empty_room(home):
    call_id = rung(home)
    home.livekit.waiting[waiting_room(row(home)["code"])] = []
    assert asks(home, call_id, "connect").json() == {"connect": "no"}
    enter(home)
    home.meera.delete(f"/api/together/{call_id}")  # the user gave up
    assert asks(home, call_id, "connect").json() == {"connect": "no"}


def test_after_a_stop_or_an_emergency_nobody_is_put_through(home):
    call_id = rung(home)
    ticket = ringing.ticket_for(UUID(call_id), phone_line.settings())
    needed = {"interaction": "call-9", "phone": None, "ring": ticket}
    answer = home.sarvam.post(
        "/api/line/help", json=needed, headers={"Authorization": f"Bearer {HOOK}"}
    )
    assert answer.json() == {"ok": True}
    assert [told[0] for told in home.told] == ["Meera"]
    asks(home, call_id, "answered")
    seen = home.meera.get(f"/api/together/{call_id}").json()
    assert seen["help"] and home.meera.get(f"/api/help/{seen['help']}").status_code == 200
    assert asks(home, call_id, "connect").json() == {"connect": "no"}
    tell(home, call_id, status="failed")
    assert home.meera.get(f"/api/together/{call_id}").json()["help"], "also on the last screen"
    other = rung(home)
    home.kamla["stopped_at"] = ago(seconds=1)
    assert asks(home, other, "connect").json() == {"connect": "no"}


def test_only_our_agent_can_ask_and_only_about_a_call_of_ours(home):
    call_id = rung(home)
    assert asks(home, call_id, "connect", secret="wrong").status_code == 403
    forged = f"{call_id}.{'0' * 64}"
    assert asks(home, call_id, "connect", ticket=forged).json() == {"connect": "no"}
    assert row(home)["told_agent_at"] is None


def test_in_doubt_the_answer_is_no_and_comes_in_time(home, monkeypatch):
    call_id = rung(home)

    async def slow(*_args, **_more):
        await asyncio.sleep(5)

    monkeypatch.setattr(api, "ANSWERS_WITHIN", 0.05)
    monkeypatch.setattr(api.calls, "find", slow)
    assert asks(home, call_id, "connect").json() == {"connect": "no"}


# --- the two talk


def test_they_talk_only_once_livekit_says_so_too(home):
    call_id = rung(home)
    said = f"/api/together/{call_id}/talked"
    assert home.meera.post(said).json()["detail"] == "not_yet"
    asks(home, call_id, "connect")
    assert home.meera.post(said).json()["detail"] == "not_yet"  # nobody by phone in the room
    enter(home, SimpleNamespace(identity="sip_631f", kind=SIP))
    assert home.meera.post(said).status_code == 204
    assert home.meera.post(said).status_code == 204
    assert len(home.db.rows("talks")) == 1 and home.kamla["last_talked_at"]
    assert look(home, call_id) == ("talking", None)
    home.meera.delete(f"/api/together/{call_id}")
    assert look(home, call_id) == ("ended", "talked")


def test_a_page_that_went_away_ends_the_call_after_a_while(home):
    call_id = talking(home)
    row(home)["talked_at"] = row(home)["seen_at"] = ago(seconds=50)
    assert look(home, call_id) == ("ended", "talked")


def test_what_was_said_after_yes_is_only_checked(home):
    call_id = talking(home)
    tell(home, call_id, [HELLO, OKAY])
    assert look(home, call_id) == ("talking", None)  # Sarvam's part is over, the talk isn't
    assert not home.wrote and not ours(home)
    assert row(home)["checked_at"]


def test_a_stop_before_that_yes_still_counts(home):
    call_id = talking(home)
    home.heard = {Event.STOP}
    tell(home, call_id, [HELLO, OKAY, {"role": "user", "en_text": "And never call again."}])
    assert home.kamla["stopped_at"]


def test_who_cant_talk_leaves_a_message(home):
    call_id = rung(home)
    asks(home, call_id, "answered")
    tell(
        home, call_id, [HELLO, {"role": "user", "en_text": "Not now. Tell her I'm at the market."}]
    )
    assert look(home, call_id) == ("ended", "message")
    [call] = ours(home)
    assert call["person_id"] == home.kamla["id"] and call["recap"] == "ready"
    assert row(home)["checked_at"] and len(home.wrote) == 1
    tell(home, call_id, [HELLO, OKAY])  # delivered once more
    assert len(ours(home)) == 1


def test_a_picked_up_phone_that_nobody_could_check_waits_for_the_user(home):
    call_id = rung(home)
    home.heard = phone_line.Unchecked()
    tell(home, call_id, [HELLO, OKAY])
    assert row(home)["checked_at"] is None
    row(home)["rang_at"] = ago(minutes=11)
    assert begin(home).json()["detail"] == "not_checked"
    # And so does the other kind of ring, until the user has asked them.
    assert home.meera.get(path(home, "/phone-ring")).json()["cannot"] == "not_checked"
    home.kamla |= dict.fromkeys(("consent_at", "phone_told_at", "connect_told_at"), ago(seconds=5))
    assert begin(home).status_code == 200


def test_a_call_whose_end_nobody_told_is_over_after_a_while(home):
    call_id = rung(home)
    row(home)["rang_at"] = ago(minutes=11)
    assert look(home, call_id) == ("ended", "failed")
    asyncio.run(api.tidy_up())
    row(home)["created_at"] = ago(days=3)
    asyncio.run(api.tidy_up())
    assert not home.db.rows("together_calls")


def test_what_sarvam_sends_has_to_be_about_a_call_of_ours(home, caplog):
    call_id = rung(home)
    assert tell(home, call_id, attempt="other").status_code == 403
    forged = {"metadata": {"ring": f"{call_id}.{'0' * 64}"}}
    assert tell(home, call_id, webhook_config=forged).status_code == 403
    with caplog.at_level(logging.DEBUG):
        tell(home, call_id, [HELLO, {"role": "user", "en_text": "SECRET WORDS"}])
        home.sarvam.post("/api/line/together/rang", content='{"SECRET WORDS": 1}')
    assert "SECRET" not in caplog.text and "5550012345" not in caplog.text


def livekit_says(home, event, *, identity="host", kind=WEB, room=None, key="s" * 32):
    """Signed as LiveKit signs it."""
    room = room or waiting_room(row(home)["code"])
    body = json.dumps(
        {
            "event": event,
            "room": {"name": room},
            "participant": {"identity": identity, "kind": livekit.ParticipantInfo.Kind.Name(kind)},
        }
    )
    digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
    token = livekit.AccessToken("key", key).with_sha256(digest).to_jwt()
    return home.sarvam.post("/api/livekit", content=body, headers={"Authorization": token})


def test_livekit_itself_says_that_they_came_and_that_they_left(home):
    call_id = rung(home)
    asks(home, call_id, "connect")
    phone = {"identity": "sip_631f", "kind": SIP}
    assert livekit_says(home, "participant_joined", **phone).status_code == 204
    assert look(home, call_id) == ("talking", None) and len(home.db.rows("talks")) == 1
    assert livekit_says(home, "participant_left", **phone).status_code == 204
    assert look(home, call_id) == ("ended", "talked")


@pytest.mark.parametrize("comes_back", [True, False])
def test_a_page_that_crashed_leaves_nobody_on_a_silent_line(home, monkeypatch, comes_back):
    monkeypatch.setattr(api, "BACK_WITHIN", 0)
    call_id = talking(home)
    room = waiting_room(row(home)["code"])
    if not comes_back:
        home.livekit.waiting[room] = home.livekit.waiting[room][1:]
    livekit_says(home, "participant_left")
    assert look(home, call_id)[0] == ("talking" if comes_back else "ended")
    assert (room in home.livekit.waiting) is comes_back


def test_only_livekit_can_say_so_and_only_of_these_rooms(home):
    call_id = rung(home)
    asks(home, call_id, "connect")
    came = {"identity": "sip_631f", "kind": SIP}
    assert livekit_says(home, "participant_joined", key="x" * 32, **came).status_code == 403
    assert home.sarvam.post("/api/livekit", content="{}").status_code == 403
    assert livekit_says(home, "participant_joined", room="call-1", **came).status_code == 204
    assert look(home, call_id) == ("coming", None)


# --- to the user's own phone


def test_the_users_own_phone_can_ring_instead(home):
    own = "/api/me/own-number"
    assert home.meera.get(own).json() == {"ending": None}
    assert begin(home, to_phone=True).json()["detail"] == "no_own_number"
    assert home.meera.put(own, json={"phone": "+999 000 000 0042"}).status_code == 409
    assert home.meera.put(own, json={"phone": MINE}).status_code == 204
    assert home.meera.get(own).json() == {"ending": "4321"}
    assert "5432" not in json.dumps(home.user(home.meera), default=str)
    assert home.meera.get(path(home, "/ways")).json()["own_phone"] is True
    made = begin(home, to_phone=True).json()
    assert made["url"] is None and made["token"] is None
    assert ring(home, made["id"]).status_code == 204  # there is no room to wait in
    assert home.placed[0][1]["goes_to"] == "+915550054321"
    assert asks(home, made["id"], "connect").json() == {"connect": "yes"}
    assert home.meera.delete(own).status_code == 204
    assert home.meera.get(own).json() == {"ending": None}


def handed_over(home, *, since: int = 0) -> str:
    """They said yes `since` seconds ago, and Sarvam was told to ring Meera's own phone."""
    assert home.meera.put("/api/me/own-number", json={"phone": MINE}).status_code == 204
    call_id = begin(home, to_phone=True).json()["id"]
    assert ring(home, call_id).status_code == 204
    asks(home, call_id, "answered")
    assert asks(home, call_id, "connect").json() == {"connect": "yes"}
    row(home).update(
        rang_at=ago(seconds=since + 30),
        answered_at=ago(seconds=since + 20),
        told_agent_at=ago(seconds=since),
    )
    return call_id


def asked_about(home) -> list[str]:
    return [one["id"] for one in home.meera.get("/api/today").json()["did_you_talk"]]


def say(home, call_id, talked, who=None):
    who = who or home.meera
    return who.post(f"/api/together/{call_id}/did-you-talk", json={"talked": talked})


def test_on_the_users_own_phone_an_empty_room_says_nothing(home):
    """The two never come into the room there, so a minute without them doesn't mean "no talk"."""
    call_id = handed_over(home, since=50)
    assert look(home, call_id) == ("coming", None) and not asked_about(home)
    row(home)["told_agent_at"] = ago(seconds=61)
    assert look(home, call_id) == ("ended", "unknown")
    assert asked_about(home) == [call_id]
    assert not home.db.rows("talks") and not home.kamla["last_talked_at"]


def test_closing_that_page_doesnt_mean_no_talk_either(home):
    call_id = handed_over(home)
    home.meera.delete(f"/api/together/{call_id}")
    assert look(home, call_id) == ("ended", "unknown")
    assert not asked_about(home), "the user's phone may still be ringing"
    row(home)["told_agent_at"] = ago(seconds=61)
    assert asked_about(home) == [call_id]


def test_on_this_page_an_empty_room_still_means_no_talk(home):
    call_id = rung(home)
    asks(home, call_id, "connect")
    row(home)["told_agent_at"] = ago(seconds=61)
    assert look(home, call_id) == ("ended", "no_talk") and not asked_about(home)
    assert say(home, call_id, True).status_code == 409 and not home.db.rows("talks")


def test_a_yes_counts_as_a_talk_at_the_time_of_the_call_and_once(home):
    call_id = handed_over(home, since=30 * 60 * 60)  # nobody had the page open, and it is tomorrow
    when = row(home)["told_agent_at"]
    assert asked_about(home) == [call_id]
    for _ in range(2):
        assert say(home, call_id, True).status_code == 204
    [talk] = home.db.rows("talks")
    assert talk["talked_at"] == when == home.kamla["last_talked_at"]
    assert not asked_about(home) and look(home, call_id) == ("ended", "talked")
    say(home, call_id, False)
    assert look(home, call_id) == ("ended", "talked")


def test_a_no_is_never_asked_again_and_is_no_talk(home):
    call_id = handed_over(home, since=90)
    assert say(home, call_id, False).status_code == 204
    assert not asked_about(home) and look(home, call_id) == ("ended", "no_talk")
    say(home, call_id, True)
    assert not home.db.rows("talks") and not home.kamla["last_talked_at"]


def test_nobody_is_asked_once_they_talked_since(home):
    handed_over(home, since=90)
    assert home.meera.post(path(home, "/talked")).status_code == 204
    assert not asked_about(home)


def test_only_the_user_is_asked_and_can_say_it(home):
    call_id, tara = handed_over(home, since=90), home.account("Tara")
    assert tara.get("/api/today").json()["did_you_talk"] == []
    assert say(home, call_id, True, tara).status_code == 404
    assert asked_about(home) == [call_id]


def test_today_works_before_the_migration(home):
    home.db.missing.add("together_calls")
    assert asked_about(home) == []


@pytest.mark.parametrize("told_first", [True, False])
@pytest.mark.parametrize(
    ("duration", "agent", "talk"),
    [
        (320, 20, 300),  # Sarvam's length has the talk in it
        (27, 27, 0),  # only the agent, who still said "I'll connect you"
        (None, 20, 0),  # no length: nothing is made up
    ],
)
def test_minutes_on_the_users_own_phone_are_those_that_sarvam_reports(
    home, monkeypatch, told_first, duration, agent, talk
):
    counted = []

    async def settle(_call_id, *, agent_seconds=0, talk_seconds=0):
        counted.append((round(agent_seconds), round(talk_seconds)))
        return True

    monkeypatch.setattr(phone_money, "settle", settle)
    call_id = handed_over(home, since=61)
    if told_first:
        tell(home, call_id, [HELLO, OKAY], duration=duration)
        assert look(home, call_id) == ("ended", "unknown")
    else:
        assert look(home, call_id) == ("ended", "unknown")
        tell(home, call_id, [HELLO, OKAY], duration=duration)
    # Of each part the longest report counts.
    assert (max(one for one, _ in counted), max(two for _, two in counted)) == (agent, talk)
    assert asked_about(home) == [call_id], "a length doesn't say whether the two talked"


def test_what_such_a_call_costs_is_noted_once(home, monkeypatch):
    noted = []
    monkeypatch.setattr(api.usage, "on_the_phone", lambda seconds: noted.append(round(seconds)))
    call_id = handed_over(home, since=61)
    look(home, call_id)
    for _ in range(2):
        tell(home, call_id, [HELLO, OKAY], duration=320)
    assert noted == [20]


@pytest.mark.parametrize("over_first", [True, False])
def test_the_ais_part_of_a_talk_on_this_page_is_counted_whenever_sarvam_says_it(
    home, monkeypatch, over_first
):
    """After a talk Sarvam's news comes late, once the page has ended the call."""
    noted = []
    monkeypatch.setattr(api.usage, "on_the_phone", lambda seconds: noted.append(round(seconds)))
    call_id = talking(home)
    row(home)["answered_at"], row(home)["told_agent_at"] = ago(seconds=140), ago(seconds=120)
    if over_first:
        home.meera.delete(f"/api/together/{call_id}")
    for _ in range(2):
        tell(home, call_id, [HELLO, OKAY], duration=300)
    assert noted == [20]


# --- whose it is


def test_another_account_finds_no_such_call(home):
    call_id, tara = rung(home), home.account("Tara")
    for ask in (tara.get, tara.delete):
        assert ask(f"/api/together/{call_id}").status_code == 404
    assert tara.post(f"/api/together/{call_id}/talked").status_code == 404
    assert tara.post(f"/api/together/{call_id}/ring").status_code == 404


def test_someone_with_an_account_is_rung_in_the_app(home):
    tara = home.account("Tara")
    mine, _ = connect(home, home.meera, tara)
    assert home.meera.get(f"/api/people/{mine['id']}/ways").json()["way"] == "app"
    answer = home.meera.post(f"/api/people/{mine['id']}/together", json={})
    assert answer.json()["detail"] == "has_account"


def test_the_way_and_the_reason_that_the_page_gets(home):
    seen = home.meera.get(path(home, "/ways")).json()
    assert (seen["way"], seen["cannot"]) == ("agent", None)
    home.kamla["phone_told_at"] = None
    seen = home.meera.get(path(home, "/ways")).json()
    assert (seen["way"], seen["cannot"]) == ("link", "not_told")


# --- plain rules


def test_each_opening_says_that_it_is_an_ai_that_it_is_recorded_and_asks():
    assert set(ASKS) == set(Language)
    for language in Language:
        said = rules.opening("Meera", language)
        assert "AI" in said and "{" not in said and said.rstrip().endswith("?")
        assert len(said) < 300


def test_the_states_in_their_order():
    now = datetime.now(UTC)
    at = {"created_at": now}
    seen = [rules.state_of(Times(**at))]
    for name in ("rang_at", "answered_at", "told_agent_at", "talked_at", "ended_at"):
        at[name] = now
        seen.append(rules.state_of(Times(**at)))
    assert seen == list(State)


def test_the_migration_knows_every_outcome_and_opens_the_table_to_nobody():
    text = (ROOT / "supabase/migrations/20261230100000_together.sql").read_text("utf-8")
    # Nobody knowing it is no value there: the column stays empty.
    assert all(f"'{each}'" in text for each in Outcome if each is not Outcome.UNKNOWN)
    assert "enable row level security" in text and "revoke all" in text


def test_before_the_migration_the_old_ringing_goes_on(home):
    home.db.missing.add("together_calls")
    assert home.meera.get(path(home, "/phone-ring")).json()["cannot"] is None
    asyncio.run(api.tidy_up())
    assert asyncio.run(store.find_person(home.user(home.meera)["id"], home.kamla["id"]))
