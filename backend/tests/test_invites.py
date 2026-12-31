"""Many people added at once, only to be invited, and hearing when they accept. Names are made up."""

import asyncio
import json
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from elefonto import push, rings, store
from elefonto.config import app_name
from elefonto.core import details, limits, today
from elefonto.core.language import Language
from elefonto.core.rules import Person, Refusal, why_not_call

from .world import ALWAYS, NEVER, YES, ZONE, accept, connect, invite

ONLY_NAME = {"name": "Didi", "timezone": ZONE, "language": "hi", "adult": True}
DETAILS = {"relation": "sister", "age_group": "40_59", "timezone": "Asia/Dubai"}


def add(client, **values) -> dict:
    answer = client.post("/api/people", json=ONLY_NAME | values)
    assert answer.status_code == 201, answer.text
    return answer.json()


def row_of(world, person: dict) -> dict:
    return next(row for row in world.db.rows("people") if row["id"] == person["id"])


def test_what_nobody_asked_stays_unknown(world):
    made = add(world.account("Meera"))
    assert (made["relation"], made["age_group"], made["is_adult"]) == ("", None, True)
    assert made["details_missing"] is True
    assert made["consent_at"] is None
    assert made["cannot_ring"] == "no_consent"
    assert row_of(world, made)["relation"] == ""  # not the column's own "relative"


@pytest.mark.parametrize(
    "values",
    [
        {"adult": None},
        {"adult": False},
        {"adult": None, "relation": "sister"},
        {"adult": None, "age_group": "40_59"},
        {"relation": "sister"},  # half known would pass as known
        {"age_group": "13_17"},  # an adult by one, a child by the other
        {"timezone": None},
    ],
)
def test_somebody_has_to_say_that_they_are_adults(world, values):
    one = world.account("Meera")
    sent = {key: value for key, value in (ONLY_NAME | values).items() if value is not None}
    assert one.post("/api/people", json=sent).status_code == 422
    assert [row for row in world.db.rows("people") if not row["is_practice"]] == []


def test_the_form_adds_someone_as_before(world):
    one = world.account("Meera")
    made = one.post("/api/people", json={"name": "Mammi", "language": "hi"} | DETAILS).json()
    assert made["details_missing"] is False
    assert one.post(f"/api/people/{made['id']}/consent", json={"agreed": True}).status_code == 204


def test_a_yes_cant_be_noted_before_the_rest_is_known(world):
    one = world.account("Meera")
    made = add(one)
    path = f"/api/people/{made['id']}"
    for way in ("consent", "app-invite"):  # agreeing in the phone app is a yes too
        refused = one.post(f"{path}/{way}", json={"agreed": True})
        assert (refused.status_code, refused.json()["detail"]) == (409, "details_missing"), way
    assert row_of(world, made)["consent_at"] is None

    for left_out in DETAILS:
        part = {key: value for key, value in DETAILS.items() if key != left_out}
        assert one.patch(path, json=part).status_code == 422, left_out
    assert row_of(world, made)["relation"] == ""

    assert one.patch(path, json=DETAILS).status_code == 204
    assert one.post(f"{path}/consent", json={"agreed": True}).status_code == 204
    found = one.get(path).json()
    assert (found["timezone"], found["details_missing"]) == ("Asia/Dubai", False)


def test_other_changes_dont_need_the_rest(world):
    one = world.account("Meera")
    path = f"/api/people/{add(one)['id']}"
    assert one.patch(path, json={"name": "Chhoti"}).status_code == 204


def test_someone_very_old_starts_slower_once_their_age_is_known(world):
    one = world.account("Meera")
    made = add(one)
    one.patch(f"/api/people/{made['id']}", json=DETAILS | {"age_group": "75_plus"})
    row = row_of(world, made)
    assert row["speak_slower"] and row["wait_longer"]


def test_a_child_after_all_cant_accept(world):
    one, other = world.account("Meera"), world.account("Tara")
    made = add(one)
    code = invite(one, made)
    one.patch(f"/api/people/{made['id']}", json=DETAILS | {"age_group": "13_17"})
    assert accept(other, code).status_code == 404


def test_nobody_can_be_called_before_they_accept(world):
    one, other = world.account("Meera"), world.account("Tara", ring_hours=ALWAYS)
    made = add(one)
    code = invite(one, made)
    person = store._pick(Person, row_of(world, made))
    assert why_not_call(person, datetime.now(UTC)) is Refusal.NO_CONSENT
    assert accept(other, code).status_code == 200
    assert one.get(f"/api/people/{made['id']}").json()["cannot_ring"] is None


def test_an_open_invitation_shows_until_it_is_used_or_over(world):
    one, other = world.account("Meera"), world.account("Tara")
    made = add(one)

    def invited():
        listed = next(p for p in one.get("/api/people").json() if p["id"] == made["id"])
        shown = one.get(f"/api/people/{made['id']}").json()
        assert listed["invited"] == shown["invited"]
        return listed["invited"]

    assert invited() is False
    code = invite(one, made)
    assert invited() is True
    assert one.get("/api/today").json()["suggestion"]["person"]["invited"] is True
    # Only the user's own invitations count.
    stranger = world.account("Ravi")
    assert not any(person["invited"] for person in stranger.get("/api/people").json())
    row = world.db.rows("account_invites")[0]
    ends, row["expires_at"] = row["expires_at"], datetime.now(UTC).isoformat()
    assert invited() is False
    row["expires_at"] = ends
    assert accept(other, code).status_code == 200
    assert invited() is False


def test_the_sender_hears_who_is_ready_and_nothing_else(world):
    one = world.account("Meera", language="ta")
    other = world.account("Tara", timezone="Asia/Tokyo", ring_hours=ALWAYS)
    made = add(one)
    code = invite(one, made)
    assert world.told == []
    assert accept(other, code, relation="secret cousin").status_code == 200
    [(who, note, _)] = world.told  # the one who accepted knows it already
    assert who == "Meera"
    assert note == {
        "kind": "ready",
        "name": "Didi",  # what the user calls them, not the name of the account
        "language": "ta",
        "open": f"/people/{made['id']}",
        "tag": f"ready:{made['id']}",
    }
    assert accept(world.account("Ravi"), code).status_code == 404
    assert len(world.told) == 1
    shown = one.get("/api/today").text + one.get(f"/api/people/{made['id']}").text
    for secret in ("secret cousin", "Asia/Tokyo", "Tara"):
        assert secret not in shown


def test_their_android_phone_shows_a_line_and_never_rings(world, monkeypatch):
    shown = []

    async def show(tokens, notice):
        shown.append((tokens, notice))
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    one, other = world.account("Meera", language="bn"), world.account("Tara")
    world.phone(one)
    world.phone(other, "made-up:another-token")
    assert accept(other, invite(one, add(one))).status_code == 200
    body = rings.READY[Language.BENGALI]
    ((tokens, notice),) = shown
    assert tokens == ["made-up:android-token"]
    assert notice == push.Notice("Didi", body, opens=notice.opens)
    assert re.fullmatch(r"/people/\d+", notice.opens)
    assert world.pushed == []  # no ring


def test_an_iphone_gets_no_plain_line(world, monkeypatch):
    """There every push by this way has to show a call."""

    async def show(*_):
        raise AssertionError

    monkeypatch.setattr(push, "show", show)
    one, other = world.account("Meera"), world.account("Tara")
    world.phone(one)
    world.db.rows("user_devices")[0]["platform"] = "ios"
    assert accept(other, invite(one, add(one))).status_code == 200


def test_the_phone_says_what_the_browser_says():
    words = Path(__file__).parents[2] / "web/lib/words"
    texts = {"ready": rings.READY, "onLine": rings.ON_LINE, "rang": rings.RANG}
    texts |= {"timed": rings.TIMED, "notReached": rings.NOT_REACHED, "dayFull": rings.DAY_FULL}
    texts = {
        f"notify.{key}": said
        for key, said in (
            texts | {"wrote": rings.WROTE, "missed": rings.MISSED, "unanswered": rings.UNANSWERED}
        ).items()
    }
    for kind, said in rings.BROUGHT.items():
        first, *rest = kind.split("_")
        texts[f"notify.{first}{''.join(word.title() for word in rest)}"] = said
    texts |= {f"notify.{kind.replace('_', '')}": said for kind, said in rings.UNUSED.items()}
    for path, said in (texts | {"texts.ready": rings.READY_TO_WRITE}).items():
        key = path.split(".")[1]
        assert set(said) == set(Language)
        for language, text in said.items():
            if language in (Language.ENGLISH, Language.BENGALI):
                page = (words / f"{language}.ts").read_text().replace("${app.name}", app_name())
                line = f"    {key}: {{}}{text}{{}},\n"
                assert any(line.format(mark, mark) in page for mark in '"`'), language
            else:
                flat = json.loads((words / f"more/{language}.json").read_text())
                assert flat[path] == text, language


def test_today_names_everyone_who_is_ready(world):
    one = world.account("Meera")
    for name in ("Mammi", "Rohan", "Nobody yet"):
        made = add(one, name=name)
        if name != "Nobody yet":
            assert accept(world.account(name), invite(one, made)).status_code == 200
    ready = one.get("/api/today").json()["ready"]
    assert sorted(each["name"] for each in ready) == ["Mammi", "Rohan"]
    assert all(set(each) == {"id", "name"} for each in ready)


@pytest.mark.parametrize(
    ("values", "still"),
    [
        ({}, True),
        ({"consent_at": timedelta(days=2, hours=23)}, True),
        ({"consent_at": timedelta(days=3, minutes=1)}, False),
        ({"last_talked_at": timedelta(0)}, False),
        ({"consent_at": timedelta(hours=2), "last_talked_at": timedelta(hours=1)}, False),
        ({"consent_at": timedelta(hours=2), "last_talked_at": timedelta(days=9)}, True),
        ({"stopped_at": timedelta(0)}, False),
        ({"stop_heard_at": timedelta(0)}, False),
        ({"linked_user_id": None}, False),  # a yes that the user noted
    ],
)
def test_who_is_ready_for_three_days_until_they_talk(world, values, still):
    one, other = world.account("Meera"), world.account("Tara", ring_hours=NEVER)
    mine, _ = connect(world, one, other)
    now = datetime.now(UTC) + timedelta(seconds=1)
    for key, ago in values.items():
        mine[key] = (now - ago).isoformat() if isinstance(ago, timedelta) else ago
    people = asyncio.run(store.people_of(world.user(one)["id"]))
    # Their quiet hours would refuse a call now, and that must not show here either.
    assert bool(today.ready([person for person, _ in people], now)) is still


def test_no_model_is_told_a_guess(world):
    person = store._pick(Person, row_of(world, add(world.account("Meera"))))
    assert details.relation_told(person) == "friend or relative"
    assert details.relation_told(replace(person, relation="aunt")) == "aunt"
    source = Path(rings.__file__).parent
    for name in ("worker/agent.py", "sarvam/translate.py", "core/reminders.py"):
        assert not re.search(r"\b(person|p)\.relation\b", (source / name).read_text()), name


def test_inviting_again_replaces_the_link(world):
    one, other = world.account("Meera"), world.account("Tara")
    made = add(one)
    old, new = invite(one, made), invite(one, made)
    assert other.post("/api/connect/look", json={"code": old}).status_code == 404
    assert accept(other, new).status_code == 200
    assert one.post(f"/api/people/{made['id']}/connect", json=YES).status_code == 409


def test_an_account_can_add_more_people_than_a_visitor(world):
    assert limits.people(signed_in=False) < limits.people(signed_in=True)
    each, _ = limits.a_day(limits.Kind.INVITE)
    assert each >= 50
    one = world.account("Meera")
    for number in range(limits.PEOPLE):
        world.person(one, f"Someone {number}")
    add(one)
    for number in range(limits.PEOPLE_OF_AN_ACCOUNT):
        world.person(one, f"Another {number}")
    assert one.post("/api/people", json=ONLY_NAME).status_code == 429


def test_nobody_is_asked_twice_whether_they_are_an_adult(world):
    one = world.account("Meera")
    assert one.get("/api/me").json()["said_adult"] is False
    invite(one, add(one))
    assert one.get("/api/me").json()["said_adult"] is True
