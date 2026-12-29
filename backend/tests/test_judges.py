"""The judges' way in: one password, a filled space for each browser, and nobody in it who could be
called but the practice person."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from elefonto import store
from elefonto.api import phone
from elefonto.core import judges, limits
from elefonto.core.recap import Kind
from elefonto.core.rules import Person, Refusal, may_ring, why_not_call, why_not_reach

from .fake_db import DEFAULTS
from .world import world  # noqa: F401

ENTRY = {"name": "judge", "password": "made-up-for-tests-only"}
OTHERS = {"Papa", "Nani", "Didi", "Ravi", "Meera", "Arjun"}


@pytest.fixture
def place(world, monkeypatch):  # noqa: F811
    phone._wrong.clear()
    monkeypatch.setenv("JUDGE_NAME", ENTRY["name"])
    monkeypatch.setenv("JUDGE_PASSWORD", ENTRY["password"])
    monkeypatch.setenv("JUDGES_UNTIL", (datetime.now(UTC) + timedelta(days=30)).date().isoformat())
    return world


def judge(place):
    client = place.browser()
    answer = client.post("/api/judges", json=ENTRY)
    assert answer.status_code == 200, answer.text
    return client


def people(client) -> dict[str, dict]:
    return {one["name"]: one for one in client.get("/api/people").json()}


@pytest.mark.parametrize("wrong", [{"name": "someone"}, {"password": "made-up-for-tests-onlx"}])
def test_only_the_right_name_and_password_open_it(place, wrong):
    client = place.browser()
    assert client.post("/api/judges", json=ENTRY | wrong).status_code == 403
    assert "space" not in client.cookies and place.db.rows("users") == []


def test_the_name_may_be_written_with_capitals_and_spaces(place):
    typed = {"name": " Judge ", "password": ENTRY["password"] + " "}
    assert place.browser().post("/api/judges", json=typed).status_code == 200


def test_guessing_is_stopped(place):
    client = place.browser()
    codes = {
        client.post("/api/judges", json=ENTRY | {"password": str(n)}).status_code for n in range(25)
    }
    assert codes == {403, 429}
    assert client.post("/api/judges", json=ENTRY).status_code == 429


@pytest.mark.parametrize(
    "values", [{"JUDGE_PASSWORD": ""}, {"JUDGE_PASSWORD": "short"}, {"JUDGES_UNTIL": "2026-12-01"}]
)
def test_it_is_closed_without_a_good_password_and_after_the_last_day(place, monkeypatch, values):
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    typed = ENTRY | {"password": values.get("JUDGE_PASSWORD") or ENTRY["password"]}
    assert place.browser().post("/api/judges", json=typed).status_code == 404


def test_each_judge_gets_a_space_of_their_own(place):
    one, two = judge(place), judge(place)
    assert one.get("/api/me").json()["is_judge"] is True
    ravi = people(one)["Ravi"]["id"]
    assert one.delete(f"/api/people/{ravi}").status_code == 204
    assert "Ravi" not in people(one) and "Ravi" in people(two)
    assert two.get(f"/api/people/{people(one)['Papa']['id']}").status_code == 404


def test_the_space_lasts_until_the_judging_ends(place):
    client = judge(place)
    ends = datetime.fromisoformat(place.db.rows("users")[0]["expires_at"])
    assert timedelta(days=29) < ends - datetime.now(UTC) < timedelta(days=32)
    me = client.get("/api/me").json()
    assert me["is_visitor"]


def test_a_judge_begins_with_the_setup_like_everyone(place):
    everyone = place.browser()
    everyone.post("/api/visit")
    first = everyone.get("/api/me").json()["setup_step"]
    client = judge(place)
    assert client.get("/api/me").json()["setup_step"] == first != "done"
    assert client.get("/api/today").json()["setup"] == everyone.get("/api/today").json()["setup"]


def test_signing_in_twice_or_after_closing_gives_the_same_space(place):
    client = judge(place)
    key = client.cookies["space"]
    client.post("/api/judges", json=ENTRY)
    assert client.cookies["space"] == key
    client.post("/api/sign-out")
    client.post("/api/judges", json=ENTRY)
    assert client.cookies["space"] == key and len(place.db.rows("users")) == 1


def test_a_space_that_was_open_here_can_be_opened_again(place):
    client = place.browser()
    client.post("/api/visit")
    mine = client.cookies["space"]
    assert client.post("/api/judges", json=ENTRY).json()["again_until"]
    assert client.cookies["closed"] == mine != client.cookies["space"]


def test_nobody_but_the_practice_person_can_be_reached(place):
    client = judge(place)
    found = people(client)
    assert set(found) - OTHERS == {next(n for n, one in found.items() if one["is_practice"])}
    for name in OTHERS:
        one, path = found[name], f"/api/people/{found[name]['id']}"
        assert one["is_sample"] and one["consent_at"] is None and one["cannot_ring"] == "sample"
        assert client.post(f"{path}/consent", json={"agreed": True}).json()["detail"] == "sample"
        assert client.patch(path, json={"phone": "+919999999999"}).json()["detail"] == "sample"
        assert client.post("/api/calls", json={"person_id": one["id"]}).status_code in (409, 422)
    practice = found["Mammi"]
    assert practice["cannot_ring"] is None and not practice["is_sample"]
    assert all(row["consent_at"] is None for row in place.db.rows("people"))


def test_the_rules_refuse_a_sample_whatever_else_their_row_says():
    row = DEFAULTS["people"]() | {"id": 1, "name": "Nani", "is_sample": True}
    row |= {"consent_at": store._now(), "created_at": store._now()}
    for practice in (False, True):
        person, now = store._pick(Person, row | {"is_practice": practice}), datetime.now(UTC)
        assert why_not_call(person, now) is Refusal.SAMPLE
        assert why_not_reach(person, now) is Refusal.SAMPLE
        assert not may_ring(person, now)


def test_today_suggests_the_one_who_can_be_called(place):
    today = judge(place).get("/api/today").json()
    assert today["suggestion"]["person"]["is_practice"] is True


def test_there_are_two_circles_and_a_plan_for_the_family(place):
    client = judge(place)
    circles = {one["kind"]: one for one in client.get("/api/circles").json()}
    assert len(circles["family"]["people"]) == len(circles["friends"]["people"]) == 3
    assert [one["name"] for one in circles["family"]["callers"]] == ["Didi"]
    [plan] = place.db.rows("week_plans")
    callers = {line["caller"] for line in plan["lines"]["calls"]}
    assert plan["in_use"] and callers == {"you", "c1"}
    assert all(line["at"] for line in plan["lines"]["calls"])
    assert plan["lines"]["left_out"] == []


def test_every_chat_is_labelled_and_nothing_private_or_bad_is_in_them(place):
    judge(place)
    assert all(call["is_sample"] for call in place.db.rows("calls"))
    chats = [chat for one in (*judges.FAMILY, *judges.FRIENDS) for chat in one.chats]
    assert chats and all(kind is not Kind.AVOID for chat in chats for kind, _ in chat.notes)


def test_they_get_more_a_day_but_not_more_than_all_judges_share():
    each, everyone = limits.a_day(limits.Kind.CALL)
    times = limits.JUDGES_GET
    assert limits.too_many(limits.Kind.CALL, each, 0, times=times) is None
    assert limits.too_many(limits.Kind.CALL, each * times, 0, times=times) == "visitor_limit"
    assert limits.too_many(limits.Kind.CALL, 0, everyone, times=times) == "everyone_limit"


def test_visitors_and_judges_cannot_use_up_each_others_day(place, monkeypatch):
    monkeypatch.setitem(limits._A_DAY, limits.Kind.LIVE, (2, 3))
    ends = store._now()
    visitors = [store.User(n, "V", auth_user_id="a") for n in (1, 2, 3)]
    judge_users = [store.User(n, "J", expires_at=ends, is_judge=True) for n in (4, 5)]

    def use(user):
        return asyncio.run(store.use(limits.Kind.LIVE, user))

    def used_up(user):
        return asyncio.run(store.used_up(limits.Kind.LIVE, user))

    assert [use(one) for one in visitors] == [None] * 3
    assert use(visitors[0]) == "everyone_limit"
    assert used_up(judge_users[0]) is None
    assert [use(judge_users[0]) for _ in range(3)] == [None] * 3  # no limit for a connection
    assert use(judge_users[1]) == used_up(judge_users[1]) == "everyone_limit"
    assert len([one for one in place.db.rows("usage") if one["network"] == limits.JUDGES]) == 3


def test_what_judges_used_counts_for_nobody_else(place, monkeypatch):
    monkeypatch.setitem(limits._A_DAY, limits.Kind.LIVE, (2, 3))
    ends = store._now()
    judge_user = store.User(4, "J", expires_at=ends, is_judge=True)
    users = [judge_user] * 3 + [store.User(1, "V", auth_user_id="a")]
    assert [asyncio.run(store.use(limits.Kind.LIVE, one)) for one in users] == [None] * 4


def test_a_space_kept_with_google_has_the_usual_limits():
    judge = store.User(1, "Aarav", is_judge=True, expires_at=store._now())
    assert judge.times == limits.JUDGES_GET
    assert store.User(1, "Aarav", is_judge=True).times == 1


def test_a_space_that_could_not_be_filled_is_not_left_behind(place, monkeypatch):
    async def fails(*_args):
        raise store.StoreError("down")

    monkeypatch.setattr("elefonto.stores.circles.add_circle", fails)
    client = place.browser()
    assert client.post("/api/judges", json=ENTRY).status_code >= 500
    assert "space" not in client.cookies and place.db.rows("users") == []


def test_they_are_greeted_by_the_name_they_signed_in_with_until_they_type_another(place):
    client = judge(place)
    me = client.get("/api/me").json()
    assert (me["name"], me["name_is_made_up"]) == ("Judge", False)
    client.patch("/api/me", json={"name": "Asha"})
    client.post("/api/judges", json=ENTRY)
    client.post("/api/sign-out")
    client.post("/api/judges", json=ENTRY)
    assert client.get("/api/me").json()["name"] == "Asha"


def test_a_space_from_before_gets_that_name_at_the_next_sign_in(place):
    client = judge(place)
    client.patch("/api/me", json={"name": "Rohan"})
    client.post("/api/judges", json=ENTRY)
    assert client.get("/api/me").json()["name"] == "Judge"
