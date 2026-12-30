"""A family call that starts from a circle: one for each, and only its owner finds it again."""

from datetime import UTC, datetime, timedelta

import pytest

from elefonto import store
from elefonto.api import family as routes
from elefonto.stores import family as calls

from .test_family import as_host, joins, looks
from .test_switches import off

ZONE = "Asia/Kolkata"


@pytest.fixture
def home(world, monkeypatch):
    monkeypatch.setenv("FAMILY_CALL", "1")
    world.host, world.anyone = world.account("Asha"), world.browser()
    world.nani = world.person(world.host, "Nani")
    world.circle = made(world, [world.nani["id"]])
    return world


def made(home, people, who=None, kind="family") -> int:
    new = {"kind": kind, "name": "Home", "timezone": ZONE, "people": people}
    answer = (who or home.host).post("/api/circles", json=new)
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def starts(home, circle=None, who=None):
    sent = {"language": "hi", "circle_id": circle or home.circle}
    return (who or home.host).post("/api/family", json=sent)


def finds(home, circle=None, who=None):
    return (who or home.host).get(f"/api/family/circles/{circle or home.circle}")


def test_its_owner_finds_the_open_call_again_on_any_device(home):
    assert finds(home).json() is None
    call = starts(home).json()
    assert finds(home).json() == call
    assert looks(home, code=call["code"])["state"] == "open"
    joins(home, call, "Kavya", "ta")
    view = home.host.get(f"/api/family/{call['id']}", headers=as_host(finds(home).json())).json()
    assert [one["name"] for one in view["people"]] == ["Kavya"]


def test_a_second_press_opens_the_call_that_is_there(home):
    first = starts(home)
    second = starts(home)
    assert (first.status_code, second.status_code) == (201, 201)
    assert second.json() == first.json() and len(home.db.rows("family_calls")) == 1


def test_two_presses_at_the_same_moment_make_one_call(home, monkeypatch):
    first, look = starts(home).json(), calls.of_circle
    seen = []

    async def too_early(*args):
        seen.append(args)
        return None if len(seen) == 1 else await look(*args)

    monkeypatch.setattr(calls, "of_circle", too_early)
    assert starts(home).json() == first and len(home.db.rows("family_calls")) == 1


def test_nobody_else_sees_or_starts_it(home):
    starts(home)
    ravi = home.account("Ravi")
    for answer in (
        finds(home, who=ravi),
        starts(home, who=ravi),
        home.anyone.get("/api/family/circles/1"),
    ):
        assert answer.status_code in (401, 404) and "host_key" not in answer.text
    assert starts(home, circle=999).status_code == 404


def test_each_circle_has_its_own_and_so_has_a_call_without_one(home):
    other = made(home, [home.nani["id"]], kind="friends")
    found = {starts(home).json()["id"], starts(home, other).json()["id"]}
    alone = [home.host.post("/api/family", json={"language": "hi"}).json()["id"] for _ in "ab"]
    assert len(found | set(alone)) == 4
    assert finds(home).json()["id"] in found


def test_a_new_one_after_the_end_and_after_a_day(home):
    first = starts(home).json()
    home.host.delete(f"/api/family/{first['id']}", headers=as_host(first))
    assert finds(home).json() is None
    second = starts(home).json()
    [row] = home.db.rows("family_calls")
    row["created_at"] = (datetime.now(UTC) - timedelta(days=1, minutes=1)).isoformat()
    assert finds(home).json() is None
    third = starts(home).json()
    assert len({first["code"], second["code"], third["code"]}) == 3, "an old link opens nothing"
    assert [one["id"] for one in home.db.rows("family_calls")] == [third["id"]]


def test_the_link_that_changed_is_the_one_found(home):
    call = starts(home).json()
    ravi = joins(home, call, "Ravi", "ta")
    path = f"/api/family/{call['id']}/people/{ravi['identity']}"
    code = home.host.delete(path, headers=as_host(call)).json()["code"]
    assert finds(home).json()["code"] == code != call["code"]


def test_a_circle_that_is_too_large_is_chosen_from_first(home):
    many = [home.person(home.host, f"Friend {n}")["id"] for n in range(11)]
    rows = [{"circle_id": home.circle, "person_id": one} for one in many]
    home.db.rows("circle_people").extend(rows)
    answer = starts(home)
    assert (answer.status_code, answer.json()["detail"]) == (409, "too_many")
    assert home.db.rows("family_calls") == []
    family = {"name": "Home", "timezone": ZONE, "people": many}
    assert home.host.put(f"/api/circles/{home.circle}", json=family).status_code == 204
    assert starts(home).status_code == 201


def test_a_circle_that_grew_during_its_call_still_finds_it(home):
    call = starts(home).json()
    for n in range(11):
        one = home.person(home.host, f"Friend {n}")["id"]
        home.db.rows("circle_people").append({"circle_id": home.circle, "person_id": one})
    assert finds(home).json() == call == starts(home).json()


def test_a_deleted_circle_ends_no_call(home):
    call = starts(home).json()
    assert home.host.delete(f"/api/circles/{home.circle}").status_code == 204
    [row] = home.db.rows("family_calls")
    assert row["circle_id"] is None
    assert looks(home, code=call["code"])["state"] == "open"
    assert home.host.delete(f"/api/family/{call['id']}", headers=as_host(call)).status_code == 204


def test_switched_off_there_is_nothing_new_but_the_open_one_can_be_ended(home, monkeypatch):
    call = starts(home).json()
    off(home.db, "family_call")
    assert finds(home).json() == call
    home.host.delete(f"/api/family/{call['id']}", headers=as_host(call))
    assert starts(home).status_code == 404
    monkeypatch.delenv("FAMILY_CALL")
    assert finds(home).status_code == 404


def test_only_someone_who_signed_in_can_start_one(home):
    visitor = home.browser()
    visitor.post("/api/visit", json={})
    assert starts(home, who=visitor).status_code in (403, 404)


def test_without_the_database_nobody_is_told_that_there_is_none(home, monkeypatch):
    async def down(*_):
        raise store.StoreError("down")

    monkeypatch.setattr(routes.calls, "of_circle", down)
    assert finds(home).status_code >= 500
