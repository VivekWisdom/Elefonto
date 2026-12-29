"""A practice call can be answered only by the user who made it. The practice person never agreed to
anything, and can be given any name, so its link must be worth nothing to anyone else."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto.api import practice

from .test_networks import visit


@pytest.fixture
def user(world):
    client, _ = visit(world)
    return client


def ring(client) -> dict:
    answer = client.post("/api/calls")
    assert answer.status_code == 200, answer.text
    return answer.json()


def side(client, call, ticket=None):
    return client.post(f"/api/calls/{call['id']}/side", json={"ticket": ticket})


def answer(client, call):
    return client.post(f"/api/calls/{call['id']}/answer")


def ticket(client, call, key=None):
    key = key or call["host_key"]
    return client.post(f"/api/calls/{call['id']}/ticket", headers={"X-Host-Key": key})


def refused(got) -> bool:
    return (got.status_code, got.json()["detail"]) == (403, "practice_only")


def nothing_happened(world) -> bool:
    used = [row for row in world.db.rows("usage") if row["kind"] != "visit"]
    answers = [row["answers"] for row in world.db.rows("calls")]
    return not (used or any(answers))


def test_a_second_tab_of_the_same_browser_works(world, user):
    call = ring(user)
    assert side(user, call).status_code == 204
    assert answer(user, call).status_code == 200
    assert answer(user, call).status_code == 200  # after a blocked microphone


def test_someone_who_got_the_link_never_meets_the_ai(world, user):
    """Whatever name the practice person was given."""
    person = user.get("/api/people").json()[0]
    user.patch(f"/api/people/{person['id']}", json={"name": "Priya"})
    call = ring(user)
    for page in (world.browser(), visit(world, "103.21.4.5")[0], world.account("Priya")):
        assert refused(side(page, call))
        assert refused(answer(page, call))
    assert nothing_happened(world)
    assert answer(user, call).status_code == 200


def test_a_signed_in_user_answers_wherever_they_are_signed_in(world):
    account, one, other = uuid4(), world.browser(), world.browser()
    world.sign_in(one, account)
    world.sign_in(other, account)
    assert answer(other, ring(one)).status_code == 200


def test_a_real_person_needs_no_space_to_answer(world, user, monkeypatch):
    monkeypatch.setattr("elefonto.core.rules.in_calling_hours", lambda *_: True)
    row = {"user_id": world.db.rows("users")[-1]["id"], "name": "Nani"}
    real = world.db._add("people", row | {"consent_at": "2026-12-01T10:00:00+00:00"}, "", {})
    call = user.post("/api/calls", json={"person_id": real["id"]}).json()
    assert side(world.browser(), call).status_code == 404  # only for practice calls
    assert ticket(user, call).status_code == 404
    assert answer(world.browser(), call).status_code == 200


# --- from the phone app, whose page opens their side in another browser


def test_the_phones_browser_opens_with_a_ticket_which_works_once(world, user):
    call, browser = ring(user), world.browser()
    sent = ticket(user, call).json()["ticket"]
    assert side(browser, call, sent).status_code == 204
    # Whoever copies the address afterwards has nothing.
    friend = world.browser()
    assert refused(side(friend, call, sent)) and refused(answer(friend, call))
    assert side(browser, call).status_code == 204  # loaded again
    assert answer(browser, call).status_code == 200


def test_its_cookie_is_for_this_call_only_and_for_no_script(world, user):
    call, browser = ring(user), world.browser()
    got = side(browser, call, ticket(user, call).json()["ticket"])
    cookie = got.headers["set-cookie"]
    for part in (f"Path=/api/calls/{call['id']}", "HttpOnly", "SameSite=strict", "Secure"):
        assert part in cookie
    another = ring(user)
    assert refused(side(browser, another)) and refused(answer(browser, another))
    value = browser.cookies["side"]
    stolen = {"Cookie": f"side={value}"}
    assert refused(world.browser().post(f"/api/calls/{another['id']}/answer", headers=stolen))


def test_a_ticket_is_over_after_a_minute(world, user):
    call = ring(user)
    sent = ticket(user, call).json()["ticket"]
    [row] = [row for row in world.db.rows("sessions") if row["key"].startswith("side:")]
    ends = datetime.fromisoformat(row["expires_at"]) - datetime.now(UTC)
    assert timedelta(seconds=50) < ends <= timedelta(minutes=1)
    assert sent not in str(world.db.tables)  # only its hash is saved
    row["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    assert refused(side(world.browser(), call, sent))


def test_a_ticket_opens_no_other_call_and_no_space(world, user):
    call, another = ring(user), ring(user)
    sent = ticket(user, call).json()["ticket"]
    browser = world.browser()
    assert refused(side(browser, another, sent))
    for value in (sent, f"side:{sent}", f"s.{sent}"):
        assert browser.get("/api/me", headers={"Cookie": f"space={value}"}).status_code == 401
    assert side(browser, call, sent).status_code == 204  # still good for its own


def test_only_the_user_who_made_the_call_gets_a_ticket(world, user):
    call = ring(user)
    stranger = visit(world, "103.21.4.5")[0]
    assert ticket(user, call, "wrong").status_code == 403
    assert refused(ticket(world.browser(), call))
    assert refused(ticket(stranger, call))
    assert not [row for row in world.db.rows("sessions") if row["key"].startswith("side:")]


def test_an_old_link_is_over_for_the_user_too(world, user):
    call = ring(user)
    row = next(row for row in world.db.rows("calls") if row["id"] == call["id"])
    row["created_at"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    assert [side(user, call).status_code, ticket(user, call).status_code] == [404, 404]
    assert practice.TICKET_LASTS == timedelta(minutes=1)
