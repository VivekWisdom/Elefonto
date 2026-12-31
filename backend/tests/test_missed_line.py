"""The line about a call that nobody answered: to whom, when, and when not."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from elefonto import push, rings, store, switches
from elefonto.api import app as module
from elefonto.core.language import Language
from elefonto.switches import Feature

from .test_direct import ring, rows_of, rung
from .world import NEVER


@pytest.fixture
def shown(monkeypatch):
    """Lines on phones: their tokens and what stands there."""
    found = []

    async def show(tokens, notice):
        found.append((tokens, notice))
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    return found


def missed(world) -> list[tuple[str, dict]]:
    return [(who, note) for who, note, _ in world.told if note["kind"] == "direct_missed"]


def rang_long_ago(world, path: str) -> None:
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    for row in rows_of(world, path):
        row["rings_until"] = past


# --- two accounts


def test_whoever_was_rung_is_told_once_the_caller_gives_up(world, two, shown):
    one, other, mine, theirs = two
    world.phone(other)
    path = rung(one, mine)
    [(_, ringing, _)] = world.told
    assert one.post(f"{path}/end").status_code == 204
    [(who, note)] = missed(world)
    page = f"/people/{theirs['id']}"
    assert (who, note["name"], note["open"]) == ("Tara", theirs["name"], page)
    assert note["tag"] == ringing["tag"]  # in place of "is calling you now"
    [(_, notice)] = shown
    assert (notice.title, notice.body) == (theirs["name"], rings.UNANSWERED[Language.ENGLISH])
    assert notice.opens == page
    assert len(world.pushed) == 1  # the ring itself. The line never rings


@pytest.mark.parametrize("who_asks", ["the caller", "the phone that rang"])
def test_or_once_it_has_stopped_ringing_whoever_asks_first(world, two, shown, who_asks):
    one, other, mine, _ = two
    phone = world.phone(other)
    path = rung(one, mine)
    assert one.get(path).json() == {"state": "ringing"} and not shown
    rang_long_ago(world, path)
    asks = {
        "the caller": lambda: one.get(path),
        "the phone that rang": lambda: world.browser().get(path, headers=phone),
    }[who_asks]
    for _ in range(3):
        assert asks().json() == {"state": "ended"}
    assert one.get(path).json() == {"state": "ended"}
    one.post(f"{path}/end")
    assert len(shown) == len(missed(world)) == 1


def test_not_after_they_declined(world, two, shown):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)
    assert other.post(f"{path}/decline").status_code == 204
    rang_long_ago(world, path)
    one.get(path)
    one.post(f"{path}/end")
    assert not shown and not missed(world)


def test_a_late_decline_tells_them_nothing_either(world, two, shown):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)
    rang_long_ago(world, path)
    other.post(f"{path}/decline")
    assert one.get(path).json() == {"state": "ended"}
    assert not shown and not missed(world)


def test_not_after_they_talked(world, two, shown):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)
    assert other.post(f"{path}/answer").status_code == 200
    one.post(f"{path}/end")
    rang_long_ago(world, path)
    one.get(path)
    assert not shown and not missed(world)


def test_not_when_their_phone_couldnt_ring(world, two, shown):
    """Outside their hours only Today has it."""
    one, other, mine, _ = two
    world.phone(other)
    world.user(other)["ring_hours"] = NEVER
    answer = ring(one, mine)
    assert answer.json()["silent"] is True
    path = f"/api/direct/{answer.json()['id']}"
    one.get(path)
    one.post(f"{path}/end")
    assert not shown and not missed(world)


def test_the_caller_never_learns_of_it(world, two, shown):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)
    world.phone(one, "made-up:the-callers-phone")
    answer = one.post(f"{path}/end")
    assert not answer.content
    [(tokens, _)] = shown
    assert tokens == ["made-up:android-token"]
    assert [who for who, _ in missed(world)] == ["Tara"]


def test_a_failing_line_breaks_nothing(world, two, monkeypatch):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)

    async def down(*_):
        raise store.StoreError("down")

    monkeypatch.setattr("elefonto.stores.own_phones.phones_of", down)
    assert one.post(f"{path}/end").status_code == 204


def test_it_can_be_switched_off(world, two, shown):
    one, other, mine, _ = two
    world.phone(other)
    path = rung(one, mine)
    world.db.rows("service_settings").append(
        {
            "key": f"feature:{Feature.MISSED_LINE}",
            "is_on": False,
            "user_id": None,
            "changed_at": store._now(),
        }
    )
    switches.forget()
    one.post(f"{path}/end")
    assert not shown and not missed(world)
    assert other.get("/api/today").status_code == 200


# --- a relative's phone, for a call by link


@pytest.fixture
def paired(world):
    """Mammi has no account, and her phone rings for Meera."""
    meera = world.account("Meera")
    mammi = world.person(meera, "Mammi", consent_at=store._now(), language="ta")
    code = meera.post(f"/api/people/{mammi['id']}/app-invite").json()["code"]
    sent = {"code": code, "platform": "android", "push_token": "made-up:mammis-phone"}
    phone = world.browser()
    assert phone.post("/api/app/pair", json=sent | {"agreed": True}).status_code == 200
    return meera, mammi


def by_link(meera, mammi) -> tuple[str, dict]:
    made = meera.post("/api/calls", json={"person_id": mammi["id"], "confirmed": True}).json()
    assert made["rings"] is True
    return f"/api/calls/{made['id']}/rang-out", {"X-Host-Key": made["host_key"]}


def test_a_relatives_phone_says_who_called(world, paired, shown):
    meera, mammi = paired
    path, key = by_link(meera, mammi)
    for _ in range(2):  # the page may say so twice
        assert meera.post(path, headers=key).status_code == 204
    [(tokens, notice)] = shown
    assert tokens == ["made-up:mammis-phone"]
    assert (notice.title, notice.body) == ("Meera", rings.UNANSWERED[Language.TAMIL])
    assert notice.opens == ""  # nothing there to open


def test_only_the_page_of_the_call_can_say_so(world, paired, shown):
    meera, mammi = paired
    path, _ = by_link(meera, mammi)
    assert meera.post(path, headers={"X-Host-Key": "wrong"}).status_code == 403
    assert not shown


@pytest.mark.parametrize("why", ["answered", "stopped", "too late", "iphone"])
def test_and_when_it_says_nothing(world, paired, shown, why):
    meera, mammi = paired
    path, key = by_link(meera, mammi)
    call = next(row for row in world.db.rows("calls") if row["id"] in path)
    if why == "answered":
        call["answers"] = 1
    if why == "stopped":
        mammi["stopped_at"] = store._now()
    if why == "too late":
        call["created_at"] = (datetime.now(UTC) - timedelta(minutes=20)).isoformat()
    if why == "iphone":
        world.db.rows("app_devices")[0]["platform"] = "ios"
    assert meera.post(path, headers=key).status_code == 204
    assert not shown


def test_a_link_that_rang_no_phone_says_nothing(world, shown):
    meera = world.account("Meera")
    nani = world.person(meera, "Nani", consent_at=store._now())
    made = meera.post("/api/calls", json={"person_id": nani["id"], "confirmed": True}).json()
    key = {"X-Host-Key": module.host_key(UUID(made["id"]))}
    assert meera.post(f"/api/calls/{made['id']}/rang-out", headers=key).status_code == 204
    assert not shown


def test_every_language_has_its_line():
    assert set(rings.UNANSWERED) == set(Language)
