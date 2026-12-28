"""One chat for each person: what is in it, and that nothing the AI wrote ever leaves the user."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from itertools import product

import pytest
from fastapi.testclient import TestClient

from elefonto import store
from elefonto.api import app as module
from elefonto.api.phone import fingerprint
from elefonto.core import chat
from elefonto.sarvam import translate
from elefonto.store import StoreError

from .world import LOCK, SITE, ZONE, world  # noqa: F401

NOW = datetime.now(UTC)
AGREED = "2026-12-01T10:00:00+00:00"
# Each of these is only for the user, and the last one is for nobody but the AI.
MOOD = "She sounded lonely today"
QUESTION = "Ask how the tulsi is doing"
NOTE = "Sang an old song on the roof"
AVOID = "Would rather not speak of the wedding"


def ago(**time) -> str:
    return (NOW - timedelta(**time)).isoformat()


@pytest.fixture
def home(world, monkeypatch):  # noqa: F811
    """The chat is on, and the user has one person who agreed."""
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)

    async def into(_sarvam, _language, _person, lines, said):
        return {}

    monkeypatch.setattr(translate, "into", into)
    world.me = world.account("Rohan")
    world.mother = world.person(world.me, "Mammi", consent_at=AGREED)
    return world


def read(world, client=None, **query):  # noqa: F811
    path = f"/api/people/{world.mother['id']}/chat"
    return (client or world.me).get(path, params={"timezone": ZONE} | query)


def help_of(world) -> str:  # noqa: F811
    return f"/api/people/{world.mother['id']}/chat/help"


def needs_help(world) -> dict | None:  # noqa: F811
    return world.me.get(help_of(world)).json()


def add(world, table, **values):  # noqa: F811
    return world.db._add(table, {"person_id": world.mother["id"]} | values, "", {})


def message(world, wrote="Laddoos tomorrow", code="code", **values):  # noqa: F811
    row = {"voice_id": "voice-1", "language": "hi", "says": wrote, "approved": "x"}
    if values.get("urgent"):
        row["urgent_at"] = values["answered_at"]
    return add(world, "messages", wrote=wrote, code_key=fingerprint(code), **row | values)


def recap(world, **values):  # noqa: F811
    row = {"recap": "ready", "mood": "low", "mood_reason": MOOD, "question": QUESTION}
    call = add(world, "calls", outcome="companion", **row | values)
    for kind, text in (("story", NOTE), ("avoid", AVOID)):
        add(world, "memories", call_id=call["id"], kind=kind, text=text)
    return call


def everything(world):  # noqa: F811
    add(world, "talks", talked_at=ago(days=5))
    recap(world, created_at=ago(days=4))
    message(world, created_at=ago(days=3), opened_at=ago(days=2), answer="Yes!")
    world.db.rows("messages")[-1].update(answered_at=ago(days=2), answer_shown="Oh yes!")


def kinds(answer) -> list[str]:
    return [one["kind"] for one in answer.json()["entries"]]


# --- the switch


def test_without_the_switch_there_is_no_chat_and_nothing_is_asked(home, monkeypatch):
    everything(home)
    page = f"/api/people/{home.mother['id']}"
    on = home.me.get(page).json()
    assert home.me.get("/api/me").json()["can_chat"] is True
    for value in ("", "0", None):
        monkeypatch.setenv("CHAT", value) if value is not None else monkeypatch.delenv("CHAT")
        home.db.log.clear()
        assert read(home).status_code == home.me.get(help_of(home)).status_code == 404
        assert ("GET", "messages") not in home.db.log
        assert home.me.get("/api/me").json()["can_chat"] is False
        off = home.me.get(page).json()
        assert {**off, "next_good": 0} == {**on, "next_good": 0}


# --- what is in it


def test_it_has_all_four_kinds_oldest_first(home):
    everything(home)
    found = read(home).json()
    assert [one["kind"] for one in found["entries"]] == ["talked", "recap", "message", "answer"]
    talked, card, sent, answer = found["entries"]
    assert set(talked) == {"kind", "at"}
    assert card["recap"]["mood_reason"] == MOOD
    assert [note["text"] for note in card["recap"]["notes"]] == [NOTE]
    assert (sent["text"], sent["says"], sent["opened"]) == ("Laddoos tomorrow", None, True)
    assert (answer["text"], answer["shown"], answer["urgent"]) == ("Yes!", "Oh yes!", False)
    assert answer["id"] == sent["id"]
    assert found["more"] is False and needs_help(home) is None


def test_a_subject_to_avoid_is_not_even_shown_to_the_user(home):
    everything(home)
    assert AVOID not in read(home).text


def test_a_translated_message_shows_what_the_voice_said_too(home):
    message(home, wrote="Laddoos tomorrow", says="कल लड्डू")
    [sent] = read(home).json()["entries"]
    assert (sent["text"], sent["says"], sent["language"]) == ("Laddoos tomorrow", "कल लड्डू", "hi")


def test_a_day_with_two_talks_is_there_once_on_the_users_clock(home):
    for when in ("2026-12-10T05:00:00+00:00", "2026-12-10T18:00:00+00:00"):
        add(home, "talks", talked_at=when)
    add(home, "talks", talked_at="2026-12-10T19:00:00+00:00")  # after midnight in India
    found = [one["at"][:16] for one in read(home).json()["entries"]]
    assert found == ["2026-12-10T18:00", "2026-12-10T19:00"]


def test_a_recap_that_is_not_ready_is_not_there(home):
    recap(home, recap="writing")
    recap(home, recap="failed")
    assert read(home).json()["entries"] == []


def test_a_sample_stays_labelled_and_the_practice_person_was_never_talked_to(home):
    home.mother["is_practice"] = True
    recap(home, is_sample=True, created_at=ago(days=1))
    add(home, "talks", talked_at=ago(days=1))
    [card] = read(home).json()["entries"]
    assert card["recap"]["is_sample"] is True


def test_older_parts_come_one_after_the_other_and_nothing_is_lost_or_twice(home):
    for day in range(1, 31):
        message(home, wrote=f"m{day}", code=f"c{day}", created_at=ago(days=day))
        recap(home, created_at=ago(days=day, hours=1), question=f"q{day}")
        add(home, "talks", talked_at=ago(days=day, hours=2))
    seen, before = [], {}
    for _ in range(9):
        found = read(home, **before).json()
        assert len(found["entries"]) <= chat.PAGE
        seen = [one["at"] for one in found["entries"]] + seen
        if not found["more"]:
            break
        before = {"before": found["entries"][0]["at"]}
    assert seen == sorted(seen) and len(seen) == len(set(seen)) == 90


def test_what_happened_at_one_moment_is_not_cut_in_two():
    at = [chat.Entry(chat.Kind.TALKED, NOW - timedelta(days=n), {}) for n in (3, 1, 1, 1, 0)]
    shown, more = chat.newest(at, 2)
    assert len(shown) == 4 and more is True
    assert chat.newest(at, 5) == (sorted(at, key=lambda one: one.at), False)


def test_someone_who_may_need_help_stands_above_it_until_the_two_have_talked(home):
    row = {"answer": "I fell", "answered_at": ago(hours=2), "urgent": True}
    message(home, created_at=ago(days=2), **row)
    for n in range(30):  # so that it is no longer in the newest part
        message(home, code=f"c{n}", created_at=ago(minutes=n))
    found = read(home).json()
    assert "answer" not in [one["kind"] for one in found["entries"]]
    assert (needs_help(home)["text"], needs_help(home)["urgent"]) == ("I fell", True)
    home.mother["last_talked_at"] = ago(hours=3)
    assert needs_help(home)
    home.mother["last_talked_at"] = ago(hours=1)
    assert needs_help(home) is None


def test_the_red_words_in_the_chat_go_with_it_but_deleting_is_still_asked_twice(home):
    message(home, created_at=ago(days=2), answer="I fell", answered_at=ago(hours=2), urgent=True)
    for talked, red in ((None, True), (ago(hours=3), True), (ago(hours=1), False)):
        home.mother["last_talked_at"] = talked
        sent, answer = read(home).json()["entries"]
        assert (sent["urgent"], answer["urgent"]) == (True, red)


def test_the_call_for_help_waits_for_nothing_else_and_outlives_it(home, monkeypatch):
    recap(home)
    message(home, answer="I fell", answered_at=ago(hours=2), urgent=True)
    home.me.patch("/api/me", json={"language": "ta"})

    async def broken(*_given, **_more):
        raise StoreError("x")

    async def not_asked(*_given):
        raise AssertionError("it may not wait for a translation")

    monkeypatch.setattr(store, "past_recaps", broken)
    monkeypatch.setattr(store, "every_talk_of", broken)
    monkeypatch.setattr(translate, "into", not_asked)
    assert read(home).status_code == 503
    assert needs_help(home)["text"] == "I fell"
    assert home.browser().get(help_of(home)).status_code == 401
    assert home.account("Someone else").get(help_of(home)).status_code == 404


def test_one_page_asks_for_the_translations_once(home, monkeypatch):
    recap(home)
    home.me.patch("/api/me", json={"language": "ta"})
    asked = []

    async def into(_sarvam, _language, _person, lines, _said):
        asked.append(lines)
        return {}

    monkeypatch.setattr(translate, "into", into)
    page = f"/api/people/{home.mother['id']}"
    beside = f"{page}?beside_chat=true"
    assert home.me.get(beside).is_success and asked == []
    assert read(home).is_success and len(asked) == 1
    assert home.me.get(page).is_success and len(asked) == 2  # "last time" on Today has no chat
    monkeypatch.delenv("CHAT")
    assert home.me.get(beside).is_success and len(asked) == 3  # there it is the only place


def test_the_page_stores_nothing(home):
    everything(home)
    read(home)  # the first request of the day writes down the day
    home.db.log.clear()
    read(home)
    assert {method for method, _ in home.db.log} == {"GET"}


def test_a_wrong_time_or_zone_is_refused(home):
    assert read(home, timezone="Mars/Base").status_code == 422
    assert read(home, before="yesterday").status_code == 422
    assert read(home, before="2026-12-10T05:00:00").status_code == 422  # whose clock?


# --- who may read it


def test_nobody_else_can_read_it(home):
    everything(home)
    assert read(home, home.account("Someone else")).status_code == 404
    assert read(home, home.browser()).status_code == 401


def theirs(world, codes: list[str]):  # noqa: F811
    """What every route answers to someone without an account, with every code that they have. Each
    one gets the database as it was, or the first deletion would hide the rest."""
    client = TestClient(module.app, base_url=SITE, raise_server_exceptions=False)
    before = deepcopy(world.db.tables)
    calls = [row["id"] for row in before["calls"]]
    for route, methods in module.app.openapi()["paths"].items():
        path = route.replace("{person_id}", str(world.mother["id"]))
        for method in methods:
            for call, code in product(calls, codes):
                world.db.tables = deepcopy(before)
                here = path.replace("{call_id}", call).replace("{message_id}", call)
                headers = {"X-Code": code, "X-Host-Key": code}
                given = {} if method == "get" else {"json": {"code": code}}
                yield here, client.request(method, here, headers=headers, **given)


@pytest.mark.filterwarnings("ignore:Duplicate Operation ID")
def test_nothing_the_ai_wrote_reaches_the_other_person_by_any_route(home, monkeypatch):
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    everything(home)
    answers = list(theirs(home, ["code"]))
    assert len(answers) > 100  # the routes are really found
    assert any(path == "/api/messages/open" and got.is_success for path, got in answers)
    for path, got in answers:
        shown = got.text + str(got.headers)
        for text in (MOOD, QUESTION, NOTE, AVOID, '"mood"', '"recap"'):
            assert text not in shown, (path, text)
