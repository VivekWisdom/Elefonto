"""No message reaches anyone through the practice person, whom nobody asked for a yes."""

from datetime import UTC, datetime

import pytest

from .test_budget import zone_at_noon
from .world import LOCK, ZONE


@pytest.fixture
def practice(world, monkeypatch):
    monkeypatch.setenv("CHAT", "1")
    monkeypatch.setenv("OWN_VOICE_MESSAGES", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)
    client = world.account("Meera")
    values = {"timezone": ZONE, "age_group": "60_74", "relation": "mother"}
    person = world.person(client, "Sunita Aunty", is_practice=True, **values)
    return client, person


@pytest.mark.parametrize(
    ("path", "sent"),
    [
        ("texts", {"text": "Come on Sunday"}),
        ("messages/draft", {"text": "Come on Sunday"}),
        ("messages/hear", {"wrote": "Come", "says": "Come"}),
        ("messages", {"wrote": "Come", "says": "Come", "approval": "x"}),
    ],
)
def test_nothing_can_be_made_for_them_whatever_their_name(world, practice, path, sent):
    client, person = practice
    answer = client.post(f"/api/people/{person['id']}/{path}", json=sent)
    assert (answer.status_code, answer.json()["detail"]) == (409, "real_people_only")
    assert not world.db.rows("messages")


def test_a_link_from_before_is_over_but_stop_still_works(world, practice):
    client, person = practice
    person["timezone"] = zone_at_noon()  # or it would fail at night in India
    person["is_practice"], person["consent_at"] = False, datetime.now(UTC).isoformat()
    answer = client.post(f"/api/people/{person['id']}/texts", json={"text": "Come on Sunday"})
    assert answer.status_code == 201, answer.text
    code, stranger = answer.json()["code"], world.browser()
    person["is_practice"] = True
    assert stranger.post("/api/messages/open", json={"code": code}).status_code == 404
    write = stranger.post("/api/messages/write-back", json={"code": code, "text": "Who is this?"})
    assert write.status_code == 404
    assert stranger.post("/api/messages/stop", json={"code": code}).status_code == 204
    assert person["stopped_at"]
