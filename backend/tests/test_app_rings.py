"""Whose phone rings in our app without an account of their own, so that Call can say so and ring it. A phone
that was paired was once offered only "make a link", or asked for its number."""

import pytest

from elefonto import push, store


@pytest.fixture
def family(world):
    meera = world.account("Meera")
    mammi = world.person(meera, "Mammi", consent_at=store._now())
    nani = world.person(meera, "Nani", consent_at=store._now())
    pair(world, meera, mammi)
    return meera, mammi, nani


def pair(world, user, person, name="mammis-phone"):
    code = user.post(f"/api/people/{person['id']}/app-invite").json()["code"]
    sent = {"code": code, "platform": "android", "push_token": f"made-up:{name}", "agreed": True}
    phone = world.browser()
    token = phone.post("/api/app/pair", json=sent).json()["device_token"]
    return phone, {"Authorization": f"Bearer {token}"}


def listed(user) -> dict[str, bool]:
    return {one["name"]: one["has_app"] for one in user.get("/api/people").json()}


def test_the_people_say_whose_phone_rings_in_the_app(family):
    meera, mammi, nani = family
    found = listed(meera)
    assert found["Mammi"] is True and found["Nani"] is False
    assert sum(found.values()) == 1
    assert meera.get(f"/api/people/{mammi['id']}").json()["has_app"] is True
    assert meera.get(f"/api/people/{nani['id']}").json()["has_app"] is False


def test_today_knows_it_too(family, world):
    meera, _, nani = family
    pair(world, meera, nani, "nanis-phone")
    suggested = meera.get("/api/today").json()["suggestion"]["person"]
    assert suggested["has_app"] is True


def test_nobody_learns_it_of_someone_elses_people(family, world):
    other = world.account("Asha")
    world.person(other, "Mammi", consent_at=store._now())
    assert not any(listed(other).values())


def test_a_phone_that_was_taken_off_does_not_count(family, world):
    meera, _, nani = family
    phone, key = pair(world, meera, nani, "nanis-phone")
    assert listed(meera)["Nani"] is True
    assert phone.delete("/api/app/device", headers=key).status_code == 204
    assert listed(meera)["Nani"] is False


def test_someone_with_an_account_is_rung_there_instead(family):
    meera, mammi, _ = family
    mammi["linked_user_id"] = 999
    assert listed(meera)["Mammi"] is False
    assert meera.get(f"/api/people/{mammi['id']}").json()["has_app"] is False


def test_a_practice_call_never_rings_a_phone(family, world):
    meera, _, _ = family
    practice = next(one for one in meera.get("/api/people").json() if one["is_practice"])
    pair(world, meera, practice, "practice-phone")
    assert listed(meera)[practice["name"]] is False


def test_without_a_way_to_ring_phones_nobody_is_asked_for(family, monkeypatch):
    meera, _, _ = family
    monkeypatch.setattr(push, "services", dict)
    assert not any(listed(meera).values())
