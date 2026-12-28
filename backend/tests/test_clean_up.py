"""Expired spaces go as fast as they come, also after a day with thousands."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from elefonto import store
from elefonto.api import app as module

from .test_networks import visit

CHILDREN = ("people", "calls", "memories")


@pytest.fixture
def timer(world, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "secret")
    monkeypatch.setenv("SARVAM_API_KEY", "x")

    async def forget(_sarvam, voice_id):
        world.db.rows("gone_at_sarvam").append({"id": voice_id})

    monkeypatch.setattr(module.voice, "forget", forget)
    return lambda: (
        world.browser().get("/api/clean-up", headers={"Authorization": "Bearer secret"}).json()
    )


def spaces(world, how_many: int, ends: datetime, **values) -> list[dict]:
    """Rows as after a visit."""
    made = []
    for n in range(how_many):
        row = {"key": f"{ends}-{n}", "name": "रोहन", "expires_at": ends.isoformat()} | values
        user = world.db._add("users", row, "", {})
        person = world.db._add("people", {"user_id": user["id"], "name": "मम्मी"}, "", {})
        call = world.db._add("calls", {"person_id": person["id"]}, "", {})
        note = {"person_id": person["id"], "call_id": call["id"], "kind": "fact", "text": "x"}
        world.db._add("memories", note, "", {})
        made.append(user)
    return made


PAST, LATER = datetime.now(UTC) - timedelta(minutes=5), datetime.now(UTC) + timedelta(days=1)


def test_one_night_deletes_a_whole_busy_day(world, timer):
    """Fifty a night were too few for two hundred a day, and 5,000 would have stayed for weeks."""
    spaces(world, 1200, PAST)
    [stays] = spaces(world, 1, LATER)
    [kept] = spaces(world, 1, PAST, auth_user_id="an-account", expires_at=None)
    world.db.asked.clear()
    assert timer() == {"deleted": 1200}
    assert [row["id"] for row in world.db.rows("users")] == [stays["id"], kept["id"]]
    assert all(len(world.db.rows(table)) == 2 for table in CHILDREN)
    longest = max(len(params.get("id", "")) for _, params in world.db.asked)
    assert longest < 5_000  # it is part of an address


def test_a_voice_is_deleted_at_sarvam_before_its_space(world, timer):
    _plain, spoken = spaces(world, 2, PAST)
    voice = {"user_id": spoken["id"], "style": "warm", "voice_id": "v1"}
    world.db._add("voices", voice, "", {})
    assert asyncio.run(store.forget_plain_spaces()) == (1, spoken["id"])
    assert [row["id"] for row in world.db.rows("users")] == [spoken["id"]]
    assert timer() == {"deleted": 1}
    assert world.db.rows("gone_at_sarvam") == [{"id": "v1"}] and not world.db.rows("users")


def test_many_voices_do_not_hold_up_the_spaces_after_them(world, timer, monkeypatch):
    monkeypatch.setattr(module, "SPACES_TAKE", 0)  # no time for the ones that go one by one
    for user in spaces(world, store.SPACES_AT_ONCE, PAST):
        world.db._add("voices", {"user_id": user["id"], "style": "warm", "voice_id": "v"}, "", {})
    spaces(world, 5, PAST)
    assert timer() == {"deleted": 5}


def test_a_plan_at_sarvam_is_not_left_there(world):
    [user] = spaces(world, 1, PAST)
    circle = world.db._add("circles", {"user_id": user["id"], "name": "Family"}, "", {})
    world.db._add("week_plans", {"circle_id": circle["id"], "session_id": "s1"}, "", {})
    assert asyncio.run(store.forget_plain_spaces())[0] == 0
    world.db.rows("week_plans")[0]["session_id"] = None
    assert asyncio.run(store.forget_plain_spaces())[0] == 1


def test_a_space_that_is_kept_at_that_very_moment_stays(world, monkeypatch):
    [user] = spaces(world, 1, PAST)
    send = world.db.send

    async def meanwhile(method, table, **request):
        if method == "DELETE":
            user.update(auth_user_id="an-account", expires_at=None)
        return await send(method, table, **request)

    monkeypatch.setattr(store, "_send", meanwhile)
    assert asyncio.run(store.forget_plain_spaces())[0] == 0
    assert world.db.rows("users") == [user]


def test_each_new_visitor_takes_hundreds_of_old_ones_along(world):
    spaces(world, 400, PAST)
    assert visit(world)[1].status_code == 204
    assert len(world.db.rows("users")) == 1


def test_counts_of_long_ago_go(world, timer):
    visit(world)
    visit(world)
    old, new = world.db.rows("usage")
    old["created_at"] = (datetime.now(UTC) - store.USAGE_KEPT - timedelta(minutes=1)).isoformat()
    timer()
    assert world.db.rows("usage") == [new]
