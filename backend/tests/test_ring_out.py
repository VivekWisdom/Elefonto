"""The AI rings an ordinary phone: never without the setting, the press and their yes. All made up."""

import asyncio
import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from elefonto import phone_line, store
from elefonto.api import ring_out as api
from elefonto.config import ROOT
from elefonto.core import incoming, limits, rules
from elefonto.core import ring_out as core
from elefonto.core.flow import Event
from elefonto.core.language import Language
from elefonto.core.ring_out import OPENING, NoRing, opening
from elefonto.core.rules import Refusal
from elefonto.sarvam import ring_out
from elefonto.stores import numbers
from elefonto.stores import ring_out as rings

from .test_api import client, database  # noqa: F401
from .test_phone_line import NUMBER, after, line  # noqa: F401
from .test_rules import person

NOW = datetime(2026, 12, 26, 7, 0, tzinfo=UTC)  # 12:30 PM in India

SETTINGS = {
    "RING_OUT": "1",
    "RING_OUT_KEY": "k",
    "RING_OUT_ORG": "org",
    "RING_OUT_WORKSPACE": "space",
    "RING_OUT_AGENT": "agent",
    "RING_OUT_AGENT_VERSION": "1",
    "RING_OUT_CONNECTION": "connection",
    "RING_OUT_NUMBER": "+915550000001",
}
PATH = "/api/people/1/phone-ring"
NO_NUMBER = {"number": False}  # none is kept
YES = f"{PATH}/yes"
SAID_YES = {"json": {"agreed": True}}
TOLD = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)  # with the yes that `person` has


def why_not_ring(who, now, *, told_at=TOLD, unclear_at=None):
    return core.why_not_ring(who, now, told_at=told_at, unclear_at=unclear_at)


@pytest.fixture
def out(monkeypatch, line, database):  # noqa: F811
    """Everything is switched on, she said yes knowing of these calls, and it is a good time to call."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    database["person"] = person(phone_ending="1234")
    monkeypatch.setattr(rules, "in_calling_hours", lambda *_: True)
    line |= {"placed": [], "days": set(), "ended": [], "given_back": 0, "full": None, "kinds": []}
    line |= {"told": rings.Told(TOLD), "checked": [], "was_checked": True}

    async def place(_using, *args):
        line["placed"].append(args)
        if isinstance(line.get("answer"), Exception):
            raise line["answer"]
        return line.get("answer", "attempt-1")

    async def claim(person_id, day, _timed_call=None):
        if (person_id, day) in line["days"]:
            return None
        line["days"].add((person_id, day))
        line["ring"] = uuid4()
        return line["ring"]

    async def give_back(_ring_id):
        line["given_back"] += 1

    async def placed(_ring_id, attempt):
        line["attempt"] = attempt

    async def end(ring_id, state):
        line["ended"].append((ring_id, state))
        return len(line["ended"]) == 1  # new only the first time

    async def latest(_person_id):
        return line.get("latest")

    async def find(ring_id):
        if ring_id != line.get("ring"):
            return None
        who = database["person"]
        checked = NOW if ring_id in line["checked"] else None
        what = (ring_id, NOW, "ringing", line.get("attempt"), who, database["user"])
        return rings.Rung(*what, checked_at=checked)

    async def told(_person_id):
        return line["told"]

    async def of(_user_id, _person_id):
        return line.get("kept")

    async def checked(ring_id):
        line["checked"].append(ring_id)

    async def was_checked(_call_id):
        return line["was_checked"]

    async def they_answered(call_id, person_id, _at):
        new = call_id not in line["known"]
        line["known"].append(call_id)
        return new

    async def use(kind, _user):
        line["kinds"].append(kind)
        return line["full"]

    monkeypatch.setattr(ring_out, "place", place)
    monkeypatch.setattr(store, "use", use)
    ours = (claim, give_back, placed, end, latest, find, they_answered)
    for fake in (*ours, told, checked, was_checked):
        monkeypatch.setattr(rings, fake.__name__, fake)
    monkeypatch.setattr(numbers, "of", of)
    return line


def press(client, phone=NUMBER, **more):  # noqa: F811
    return client.post(PATH, json={"phone": phone} | more)


# --- when no phone may ring


@pytest.mark.parametrize("name", SETTINGS)
def test_without_every_setting_no_phone_rings(out, client, monkeypatch, name):  # noqa: F811
    monkeypatch.delenv(name)
    assert ring_out.settings() is None
    assert press(client).status_code == 404
    assert (
        client.get(PATH).json()
        == {"on": False, "asks": False, "cannot": None, "state": None} | NO_NUMBER
    )
    assert client.post(YES, **SAID_YES).status_code == 404
    assert not out["placed"]


def test_only_a_press_or_a_time_the_user_set_can_place_a_call():
    """One place in the code asks for a call, and it is the user's own request."""
    source = ROOT / "backend" / "src" / "elefonto"
    users = [path for path in source.rglob("*.py") if "ring_out.place(" in path.read_text()]
    # And in one more, after which the two talk: only for a press (tests/test_together.py).
    asks = {path.relative_to(source).as_posix(): path.read_text() for path in users}
    assert set(asks) == {"api/ring_out.py", "api/together.py"}
    assert all(text.count("ring_out.place(") == 1 for text in asks.values())
    # And that place is reached in two ways: a press, and a time that the user set.
    ways = {
        path.relative_to(source).as_posix(): path.read_text().count("await ring_once(")
        + path.read_text().count("ringing.ring_once(")
        for path in source.rglob("*.py")
    }
    assert {name: count for name, count in ways.items() if count} == {
        "api/ring_out.py": 1,
        "api/timed_calls.py": 1,
    }


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"consent_at": None}, Refusal.NO_CONSENT),
        ({"consent_at": None, "is_practice": True}, Refusal.NO_CONSENT),
        ({"stopped_at": NOW}, Refusal.STOPPED),
        ({"stop_heard_at": NOW}, Refusal.MAY_HAVE_STOPPED),
        ({"is_adult": False}, NoRing.ADULTS_ONLY),
        ({"language": Language.TAMIL}, NoRing.OTHER_LANGUAGE),
        ({"phone_ending": None}, NoRing.NO_NUMBER),
    ],
)
def test_the_rules_say_no(out, client, database, values, reason):  # noqa: F811
    database["person"] = person(**{"phone_ending": "1234"} | values)
    response = press(client)
    assert (response.status_code, response.json()["detail"]) == (409, reason)
    assert client.get(PATH).json()["cannot"] == reason
    assert not out["placed"]


def test_outside_the_times_that_suit_them_it_asks_first(out, client, database):  # noqa: F811
    """No hour is barred, so this is what keeps a phone from ringing at a bad time."""
    away = {"usual": [], "once": [], "away": [{"from": "2020-01-01", "to": "2090-01-01"}]}
    database["person"] = person(phone_ending="1234", availability=away)
    response = press(client)
    assert (response.status_code, response.json()["detail"]) == (409, "outside_their_times")
    assert not out["placed"]
    assert press(client, confirmed=True).status_code < 300 and out["placed"]


def test_whatever_stops_a_call_in_the_app_stops_this_one_too():
    for who in (person(consent_at=None), person(stopped_at=NOW), person(stop_heard_at=NOW)):
        assert why_not_ring(who, NOW) == rules.why_not_call(who, NOW) is not None


@pytest.mark.parametrize(
    ("typed", "status", "detail"),
    [("hello", 422, "Not a phone number"), ("+915550009999", 409, "other_number")],
)
def test_only_the_number_saved_for_them_can_be_rung(out, client, typed, status, detail):  # noqa: F811
    response = press(client, typed)
    assert (response.status_code, response.json()["detail"]) == (status, detail)
    assert not out["placed"] and not out["days"]


def test_a_number_abroad_is_refused(out, client, database, monkeypatch):  # noqa: F811
    async def found(*_):
        return database["person"]

    monkeypatch.setattr(store, "find_by_phone", found)
    assert press(client, "+12025550123").json()["detail"] == "other_country"
    assert not out["placed"]


# --- one press, one try


def test_a_press_rings_once_and_says_first_what_it_is(out, client):  # noqa: F811
    assert press(client).status_code == 204
    ((phone, language, says, name, ticket, webhook),) = out["placed"]
    assert phone == NUMBER and language is Language.HINDI and name == "रोहन"
    assert says == opening("रोहन", Language.HINDI)
    assert ticket.startswith(str(out["ring"])) and webhook.endswith("/api/line/rang")
    assert out["kinds"] == ["ring_out"]


def test_a_second_press_that_day_rings_nobody(out, client):  # noqa: F811
    press(client)
    assert press(client).json()["detail"] == "rang_today"
    assert len(out["placed"]) == 1


@pytest.mark.parametrize(
    ("answer", "status", "ended"),
    [(ring_out.NotPlaced("HTTP 400"), 502, ["failed"]), (None, 204, [])],
)
def test_a_call_that_failed_is_never_tried_again(out, client, answer, status, ended):  # noqa: F811
    out["answer"] = answer
    assert press(client).status_code == status
    assert [state for _, state in out["ended"]] == ended
    assert press(client).json()["detail"] == "rang_today"
    assert len(out["placed"]) == 1


def test_the_days_limit_counts_for_the_owner_too(out, client):  # noqa: F811
    out["full"] = limits.TooMany.YOURS
    assert press(client).status_code == 429
    assert not out["placed"] and out["given_back"] == 1
    each, everyone = limits.a_day(limits.Kind.RING_OUT)
    assert 0 < each <= everyone <= 10


@pytest.mark.parametrize("step", ["claim", "use"])
@pytest.mark.parametrize(
    ("then", "reason"),
    [
        ({"stopped_at": "2026-12-26T06:59:59+00:00"}, "stopped"),
        ({"stop_heard_at": "2026-12-26T06:59:59+00:00"}, "may_have_stopped"),
        ({"consent_at": None}, "no_consent"),
    ],
)
def test_a_stop_that_comes_while_we_prepare_the_call_wins(
    out,
    client,  # noqa: F811
    database,  # noqa: F811
    monkeypatch,
    step,
    then,
    reason,
):
    """Between the first check and the ring are several trips to the database."""
    where = rings if step == "claim" else store
    does = getattr(where, step)

    async def meanwhile(*args):
        database["person"] = person(phone_ending="1234", **then)
        return await does(*args)

    monkeypatch.setattr(where, step, meanwhile)
    answer = press(client)
    assert (answer.status_code, answer.json()["detail"]) == (409, reason)
    assert not out["placed"] and out["given_back"] == 1


def test_the_number_is_neither_logged_nor_sent_back(out, client, caplog):  # noqa: F811
    out["answer"] = ring_out.NotPlaced("HTTP 400")
    with caplog.at_level(logging.DEBUG):
        response = press(client)
    assert NUMBER not in caplog.text and NUMBER[-10:] not in response.text


def test_an_unheard_outcome_is_not_called_ringing_for_ever(out, client):  # noqa: F811
    now = datetime.now(UTC)
    out["latest"] = rings.Ring(uuid4(), now, "ringing", None)
    assert client.get(PATH).json()["state"] == "ringing"
    late = person(timezone="UTC"), now.replace(hour=12, minute=0)
    out["latest"] = rings.Ring(uuid4(), late[1] - timedelta(minutes=11), "ringing", None)
    seen = asyncio.run(api.today_with(store.User(1, "रोहन"), late[0], out["told"], late[1]))
    assert seen.state == "unknown"


# --- what Sarvam is sent


def test_one_request_is_sent_and_never_repeated(monkeypatch):
    asked = []

    def refuse(request):
        asked.append(request)
        return httpx.Response(429, json={"phone": NUMBER})

    real = httpx.AsyncClient
    fake = httpx.MockTransport(refuse)
    monkeypatch.setattr(ring_out.httpx, "AsyncClient", lambda **kw: real(transport=fake, **kw))
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    args = (NUMBER, Language.HINDI, "नमस्ते", "रोहन", "ticket", "https://example.test/rang")
    with pytest.raises(ring_out.NotPlaced) as problem:
        asyncio.run(ring_out.place(ring_out.settings(), *args))
    assert NUMBER not in str(problem.value) and len(asked) == 1
    body = json.loads(asked[0].content)
    assert body["user_config"] == {"user_phone_number": NUMBER}
    assert body["app_config"]["app_overrides"]["initial_bot_message"] == "नमस्ते"
    assert set(body["app_config"]["agent_variables"]) == {"user_name", "ring"}


# --- how it went


def rang(client, out, status="connected", ticket=None, attempt="attempt-1", said="ठीक है"):  # noqa: F811
    ticket = api.ticket_for(out["ring"], phone_line.settings()) if ticket is None else ticket
    turns = [{"role": "agent", "en_text": "Hello"}]
    if said:
        turns.append({"role": "user", "en_text": said})
    body = {
        "attempt_id": attempt,
        "status": status,
        "interaction_id": "call-9",
        "webhook_config": {"url": "x", "metadata": {"ring": ticket}},
        "interaction_transcript": turns,
    }
    return client.post("/api/line/rang", content=json.dumps(body)).status_code


@pytest.fixture
def taken(monkeypatch, out):
    async def take(call, user, who):
        out["taken"].append((call, who))

    monkeypatch.setattr(phone_line, "take", take)
    return out


def test_a_talk_is_taken_once_and_marked_as_ours(taken, client):  # noqa: F811
    press(client)
    assert rang(client, taken) == rang(client, taken) == 204
    ((call, who),) = taken["taken"]
    assert call.by_us and who.id == 1 and call.phone == "1234"
    assert taken["ended"][0] == (taken["ring"], "connected")


@pytest.mark.parametrize(
    ("status", "said"), [("no_answer", None), ("busy", None), ("connected", "")]
)
def test_without_a_word_from_them_only_the_outcome_is_kept(taken, client, status, said):  # noqa: F811
    press(client)
    assert rang(client, taken, status, said=said) == 204
    assert not taken["taken"] and taken["ended"][0][1] == status


def test_an_outcome_without_our_proof_is_refused(taken, client):  # noqa: F811
    press(client)
    forged = f"{taken['ring']}.{'0' * 64}"
    for ticket in (forged, "", "x", "ü", str(taken["ring"])):
        assert rang(client, taken, ticket=ticket) == 403
    assert rang(client, taken, attempt="another") == 403
    assert not taken["taken"] and not taken["ended"]


def test_a_bad_outcome_never_repeats_what_was_said(out, client):  # noqa: F811
    response = client.post("/api/line/rang", content=json.dumps({"attempt_id": "a", "said": "घर"}))
    assert response.status_code == 422 and "घर" not in response.text


def test_stop_calling_me_on_our_own_call_blocks_all_later_ones(after):  # noqa: F811
    """We dialled their number ourselves, so nobody can have faked it."""
    after["events"] = {Event.STOP}
    call = incoming.Finished(uuid4(), "1234", NOW, [(True, "फ़ोन मत करना")], by_us=True)
    asyncio.run(phone_line.take(call, store.User(1, "रोहन"), person()))
    assert after["saved"]["stop_calls"][0] == (1,)
    assert "may_have_stopped" not in after["saved"]
    assert after["talk"].rang is False


# --- what is said


@pytest.mark.parametrize("language", list(OPENING))
def test_the_opening_discloses_the_ai_and_the_recording_before_anything_else(language):
    says = opening("Asha Rao", language)
    recorded = min(says.find(word) for word in ("record", "रिकॉर्ड") if word in says)
    assert says.index("AI") < recorded < says.index("Asha", recorded) and says.index("AI") < 40
    assert "Rao" not in opening("Asha Rao", language)
    assert len(says) <= 125  # as little as possible: the user decided on no more
    assert ("Elefonto AI, an AI" if language is Language.ENGLISH else "एलेफ़ोंटो AI हूँ, एक AI") in says
    # A press rings in these two only. A call at a set time has more (test_timed_calls.py).
    assert set(OPENING) == {Language.HINDI, Language.ENGLISH} < set(ring_out.LANGUAGES)


def test_the_agents_page_starts_with_the_ai_and_the_recording():
    text = (ROOT / "voice-agents/shared-line.md").read_text(encoding="utf-8")
    for greeting, says in (("**Hindi**", "{{says_hi}}"), ("**English**", "{{says_en}}")):
        first = text.split(greeting)[1].strip().splitlines()[0]
        assert "AI" in first.split(says)[0] and first.endswith(says)
        assert "record" in first or "रिकॉर्ड" in first


# --- as Sarvam's page describes it: docs.sarvam.ai/voice-agents/api/instant-outbound, read 28 December


def test_the_request_is_what_sarvams_page_asks_for(monkeypatch):
    asked = []

    def accept(request):
        asked.append(request)
        return httpx.Response(200, json={"attempt_id": "attempt-1"})

    real = httpx.AsyncClient
    fake = httpx.MockTransport(accept)
    monkeypatch.setattr(ring_out.httpx, "AsyncClient", lambda **kw: real(transport=fake, **kw))
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    args = (NUMBER, Language.ENGLISH, "Hello", "Rohan", "ticket", "https://example.test/rang")
    assert asyncio.run(ring_out.place(ring_out.settings(), *args)) == "attempt-1"
    (request,) = asked
    assert request.method == "POST" and request.headers["X-API-Key"] == "k"
    assert str(request.url) == (
        "https://apps.sarvam.ai/api/outbounds/v1/orgs/org/workspaces/space/outbounds"
    )
    assert json.loads(request.content) == {
        "app_config": {
            "app_id": "agent",
            "app_version": 1,
            "connection_config": {
                "connection_id": "connection",
                "agent_phone_number": "+915550000001",
            },
            "agent_variables": {"user_name": "Rohan", "ring": "ticket"},
            "app_overrides": {"initial_bot_message": "Hello", "initial_language_name": "English"},
        },
        "user_config": {"user_phone_number": NUMBER},
        "webhook_config": {"url": "https://example.test/rang", "metadata": {"ring": "ticket"}},
    }


def documented(out, status, **more):
    """Every field that the page lists, with null where it says null."""
    ticket = api.ticket_for(out["ring"], phone_line.settings())
    nothing = ("duration", "interaction_id", "failure_reason", "final_agent_variables")
    return (
        {
            "attempt_id": "attempt-1",
            "status": status,
            "channel_info": {"channel_type": "v2v", "channel_provider": "x"},
            "app_id": "agent",
            "app_version": 1,
            "webhook_config": {"url": "x", "metadata": {"ring": ticket}},
            "interaction_transcript": None,
        }
        | dict.fromkeys(nothing)
        | more
    )


@pytest.mark.parametrize(
    ("status", "more"),
    [
        ("no_answer", {}),
        ("busy", {}),
        ("failed", {"failure_reason": "x: Phone number is registered under TRAI NDNC"}),
    ],
)
def test_each_documented_outcome_is_understood(taken, client, status, more):  # noqa: F811
    press(client)
    body = json.dumps(documented(taken, status, **more))
    assert client.post("/api/line/rang", content=body).status_code == 204
    assert taken["ended"] == [(taken["ring"], status)] and not taken["taken"]


def test_an_answered_call_without_its_words_is_counted_as_a_fault(taken, client, monkeypatch):  # noqa: F811
    """They may have asked us to stop, and nobody can check."""
    seen = []

    async def note(kind, times=1):
        seen.append(kind)

    monkeypatch.setattr(api.faults, "note", note)
    press(client)
    body = json.dumps(documented(taken, "connected", duration=12.5, interaction_id="20261228/1"))
    for _ in range(2):  # Sarvam may deliver it more than once
        assert client.post("/api/line/rang", content=body).status_code == 204
    assert seen.count(api.faults.Fault.RECAP) == 1


# --- attempts to get round the rules


def test_an_account_alone_is_no_yes_to_a_call_on_the_ordinary_phone():
    """They agreed to calls in the app. The hours they chose there count too, and come last."""
    yes = datetime(2026, 12, 1, tzinfo=UTC)
    nights = {
        day: {"from": "22:00", "to": "04:00"}
        for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    }
    side = rules.TheirSide(agreed=True, ring_hours=None, timezone="Asia/Kolkata")
    who = person(phone_ending="1234", linked_user_id=2, their_side=side, consent_at=yes.isoformat())
    noon, night = (datetime(2026, 12, 26, hour, 30, tzinfo=UTC) for hour in (6, 18))
    assert why_not_ring(who, noon, told_at=None) == NoRing.NOT_TOLD
    assert why_not_ring(who, noon, told_at=yes - timedelta(days=1)) == NoRing.NOT_TOLD
    assert why_not_ring(who, noon, told_at=yes + timedelta(days=1)) is None
    asleep = replace(who, their_side=replace(side, ring_hours=nights))
    assert why_not_ring(asleep, night, told_at=yes) is None
    assert why_not_ring(asleep, noon, told_at=yes) == rules.Refusal.OUTSIDE_HOURS
    assert why_not_ring(asleep, noon, told_at=None) == NoRing.NOT_TOLD
    ended = replace(who, their_side=replace(side, agreed=False))
    assert why_not_ring(ended, noon, told_at=yes) == rules.Refusal.NO_CONSENT


@pytest.mark.parametrize("zone", ["Pacific/Auckland", "America/New_York", "Asia/Kolkata"])
def test_another_time_zone_gives_no_second_try(out, client, database, zone):  # noqa: F811
    """The date is another one there, so the database alone would allow it."""
    now = datetime.now(UTC)
    out["latest"] = rings.Ring(uuid4(), now - timedelta(minutes=30), "no_answer", "attempt-1")
    database["person"] = person(phone_ending="1234", timezone=zone)
    assert press(client).json()["detail"] == "rang_today"
    assert client.get(PATH).json()["state"] == "no_answer"
    assert not out["placed"]


def test_two_tries_are_twelve_hours_apart():
    who = person()
    evening = datetime(2026, 12, 26, 14, 29, tzinfo=UTC)  # 7:59 PM in India
    morning = datetime(2026, 12, 27, 3, 30, tzinfo=UTC)  # 9 AM
    assert not api.used_today(who, evening, morning)
    assert api.used_today(who, evening, evening + timedelta(hours=11))


def test_a_call_that_was_placed_counts_after_the_switch_is_off(taken, client, monkeypatch):  # noqa: F811
    """What they said may be a stop or a call for help."""
    press(client)
    monkeypatch.delenv("RING_OUT")
    assert rang(client, taken) == 204
    assert len(taken["taken"]) == 1


def test_an_emergency_and_a_stop_on_our_own_call_both_count(after, monkeypatch):  # noqa: F811
    after["events"] = {Event.STOP, Event.EMERGENCY}
    alerted = []

    async def alert_after(call, user, who, _alert):
        alerted.append((call.id, user.id, who.id))

    monkeypatch.setattr(phone_line, "_alert_after", alert_after)
    call = incoming.Finished(uuid4(), "1234", NOW, [(True, "...")], by_us=True)
    asyncio.run(phone_line.take(call, store.User(1, "रोहन"), person()))
    assert alerted == [(call.id, 1, 1)] and after["saved"]["stop_calls"][0] == (1,)


def test_nothing_about_a_call_is_logged(taken, client, caplog):  # noqa: F811
    with caplog.at_level(logging.DEBUG):
        press(client)
        rang(client, taken, said="मेरा राज़")
    for secret in (NUMBER, NUMBER[-10:], "राज़", str(taken["ring"]), SETTINGS["RING_OUT_NUMBER"]):
        assert secret not in caplog.text
