"""Who gets one of the AI's few places, and what the open pages may ask LiveKit."""

import asyncio
from uuid import UUID

import httpx
import pytest
from livekit import api as livekit

from elefonto import store
from elefonto.api import app as module
from elefonto.api import places
from elefonto.config import agent_name
from elefonto.core import limits
from elefonto.rooms import CallStatus, room_name

from .test_networks import visit

really_send = store._send  # `world` puts a made-up database there


@pytest.fixture(autouse=True)
def rooms(world, monkeypatch):
    monkeypatch.setattr(places, "TRY_AGAIN", (0.01, 0.05))
    return world.livekit


def links(world, how_many: int) -> list[str]:
    """Practice calls, each of a visitor of their own, who alone can answer it."""
    world.whose = {}
    for n in range(how_many):
        client, _ = visit(world, f"49.37.{n}.4")
        world.whose[client.post("/api/calls").json()["id"]] = client
    return list(world.whose)


def answer(world, call_id: str):
    return world.whose[call_id].post(f"/api/calls/{call_id}/answer")


def used(world) -> int:
    return sum(row["kind"] in ("call", "trial_call") for row in world.db.rows("usage"))


def answers(world, call_id: str) -> int:
    return next(row["answers"] for row in world.db.rows("calls") if row["id"] == call_id)


def without_ai(rooms, how_many: int) -> None:
    for n in range(how_many):
        rooms.put(f"call-{n}", (None, "connected", "help", "ended")[n % 4])


def with_ai(rooms, how_many: int) -> None:
    states = ("waiting", "opening", "checking_them", "checking_me", "companion", "translating")
    for n in range(how_many):
        rooms.put(f"call-ai-{n}", states[n % len(states)], people=0 if n % 6 == 0 else 1)


def test_people_who_talk_without_the_ai_take_no_place(world, rooms):
    without_ai(rooms, 40)
    [call_id] = links(world, 1)
    assert answer(world, call_id).status_code == 200
    [sent] = rooms.sent_for
    assert (sent.agent_name, sent.room, sent.metadata) == (agent_name(), f"call-{call_id}", "trial")


@pytest.mark.parametrize("places_there_are", [None, "1", "6"])
def test_the_ai_takes_a_place_from_the_moment_it_is_sent_for(
    world, rooms, monkeypatch, places_there_are
):
    if places_there_are:
        monkeypatch.setenv("AI_CALLS_AT_ONCE", places_there_are)
    assert limits.ai_places() == int(places_there_are or 4)
    with_ai(rooms, limits.ai_places() - 1)
    first, second = links(world, 2)
    assert answer(world, first).status_code == 200
    refused = answer(world, second)
    assert (refused.status_code, refused.json()["detail"]) == (429, "busy")


def test_whoever_is_refused_loses_neither_a_call_nor_an_answer(world, rooms):
    [call_id] = links(world, 1)
    with_ai(rooms, 4)
    for _ in range(5):
        assert answer(world, call_id).status_code == 429
    assert (used(world), answers(world, call_id)) == (0, 0)
    rooms.rooms.clear()
    assert answer(world, call_id).status_code == 200
    assert (used(world), answers(world, call_id)) == (1, 1)


def test_a_place_that_went_in_the_same_moment_costs_nothing(world, rooms, monkeypatch):
    """The first look finds a place. It is gone once the room is there."""
    [call_id] = links(world, 1)
    create = rooms.create_room

    async def others_were_first(wanted):
        with_ai(rooms, 4)
        return await create(wanted)

    monkeypatch.setattr(livekit.LiveKitAPI.room, "create_room", others_were_first)
    assert answer(world, call_id).json()["detail"] == "busy"
    assert (used(world), answers(world, call_id), rooms.sent_for) == (0, 0, [])
    assert f"call-{call_id}" not in rooms.rooms


def test_a_day_that_is_used_up_leaves_no_room_and_takes_no_answer(world, rooms, monkeypatch):
    [call_id] = links(world, 1)
    monkeypatch.setenv("VISITOR_CALLS_A_DAY", "0")
    assert answer(world, call_id).json()["detail"] == "everyone_limit"
    assert (used(world), answers(world, call_id), rooms.rooms) == (0, 0, {})


def test_when_livekit_fails_halfway_nothing_is_lost(world, rooms, monkeypatch):
    [call_id] = links(world, 1)

    async def fails(_wanted):
        raise livekit.ServerError("unavailable", "no", status=503)

    monkeypatch.setattr(livekit.LiveKitAPI.agent_dispatch, "create_dispatch", fails)
    assert answer(world, call_id).status_code == 502
    assert (used(world), answers(world, call_id), rooms.rooms) == (0, 0, {})


@pytest.mark.parametrize("apart", [0.1, 0.0])
def test_a_burst_gets_no_more_than_the_places(world, rooms, apart):
    """30 answers in 3 seconds, or all at once. Each browser joins only 1.5 seconds later, so
    counting the people in rooms let 19 in."""
    ids, speed = links(world, 30), 20
    rooms.takes = 0.05 / speed

    async def go():
        transport = httpx.ASGITransport(app=module.app)
        async with httpx.AsyncClient(transport=transport, base_url="https://example.test") as http:

            async def one(n, call_id):
                await asyncio.sleep(n * apart / speed)
                space = {"Cookie": f"space={world.whose[call_id].cookies['space']}"}
                got = await http.post(f"/api/calls/{call_id}/answer", headers=space)
                if got.status_code == 200:
                    await asyncio.sleep(1.5 / speed)
                    rooms.put(f"call-{call_id}", "opening", people=1, trial=True)
                return got.status_code

            return await asyncio.gather(*(one(n, call_id) for n, call_id in enumerate(ids)))

    got = asyncio.run(go())
    most = limits.trial_places()  # they all only try the app
    assert 1 <= got.count(200) <= most and got.count(200) + got.count(429) == 30
    if apart:
        assert got.count(200) == most == 2
    assert len(rooms.sent_for) == len(rooms.rooms) == got.count(200) == used(world)
    assert sum(answers(world, call_id) for call_id in ids) == got.count(200)


def test_answering_again_goes_back_to_the_ai_that_still_waits(world, rooms):
    """Their microphone was blocked. The place is theirs already, also when all are taken."""
    [call_id] = links(world, 1)
    assert answer(world, call_id).status_code == 200
    with_ai(rooms, 3)
    assert answer(world, call_id).status_code == 200
    assert len(rooms.sent_for) == 1


@pytest.mark.parametrize("state", ["ended", "connected"])
def test_answering_again_after_the_call_brings_the_ai_again(world, rooms, state):
    """The old room stays for a minute, and nobody would talk in it."""
    [call_id] = links(world, 1)
    assert answer(world, call_id).status_code == 200
    rooms.put(f"call-{call_id}", state, people=0)
    assert answer(world, call_id).status_code == 200
    assert len(rooms.sent_for) == 2
    assert CallStatus.load(rooms.rooms[f"call-{call_id}"].metadata).state == "waiting"


def test_someone_who_may_need_help_can_come_back_to_the_open_line(world, rooms):
    [call_id] = links(world, 1)
    assert answer(world, call_id).status_code == 200
    rooms.put(f"call-{call_id}", "help", people=1)
    assert answer(world, call_id).status_code == 200
    assert len(rooms.sent_for) == 1 and f"call-{call_id}" in rooms.rooms


def test_an_actor_is_asked_for_by_name(world, rooms):
    call_id = UUID(links(world, 1)[0])
    assert asyncio.run(places.open_room(call_id, actor=True)) is True
    [sent] = rooms.sent_for
    assert sent.metadata == "actor"
    assert places.room_for_ai(actor=True).agents[0].metadata == "actor"


def test_two_accounts_can_talk_while_every_place_is_taken(world, two, rooms):
    one, other, mine, _ = two
    with_ai(rooms, 4)
    rang = one.post("/api/direct", json={"person_id": mine["id"]})
    assert rang.status_code == 200
    path = f"/api/direct/{rang.json()['id']}"
    other.post(f"{path}/decline")
    refused = one.post(f"{path}/jumbo")  # but this one needs the AI
    assert (refused.status_code, refused.json()["detail"]) == (429, "busy")
    assert used(world) == 0


# --- open pages


def test_three_hundred_open_pages_ask_livekit_about_once_a_second(world, rooms):
    ids = links(world, 1) * 300
    rooms.takes = 0.02
    keys = {"X-Host-Key": module.host_key(UUID(ids[0]))}

    async def go():
        transport = httpx.ASGITransport(app=module.app)
        async with httpx.AsyncClient(transport=transport, base_url="https://example.test") as http:

            async def page(call_id):
                got = await http.get(f"/api/calls/{call_id}", headers=keys)
                return got.json()["state"]

            first = await asyncio.gather(*(page(call_id) for call_id in ids))
            rooms.put(room_name(ids[0]), "checking_me")
            await asyncio.sleep(places.GLANCE_LASTS)
            return first, await asyncio.gather(*(page(call_id) for call_id in ids))

    first, then = asyncio.run(go())
    assert (set(first), set(then)) == ({"waiting"}, {"checking_me"})
    assert rooms.asked == ["list", "list"]


def test_a_look_that_failed_is_not_kept(world, rooms, monkeypatch):
    [call_id] = links(world, 1)
    works = rooms.list_rooms

    async def fails(_wanted):
        raise livekit.ServerError("unavailable", "no", status=503)

    async def go():
        monkeypatch.setattr(livekit.LiveKitAPI.room, "list_rooms", fails)
        with pytest.raises(livekit.ServerError):
            await places.glance()
        monkeypatch.setattr(livekit.LiveKitAPI.room, "list_rooms", works)
        return await module.read_status(None, UUID(call_id))

    assert asyncio.run(go()) is None


# --- counting


def test_a_count_is_right_beyond_a_thousand(world):
    """Supabase sends at most 1,000 rows, so reading them all would stop there."""
    visit(world)
    user = asyncio.run(store.find_user_by_id(world.db.rows("users")[0]["id"]))
    row = {"kind": "visit", "user_id": None, "network": "x"}
    for _ in range(24_998):
        world.db._add("usage", row, "", {})
    assert asyncio.run(store.used_up(limits.Kind.VISIT, user)) is None
    world.db._add("usage", row, "", {})
    assert asyncio.run(store.used_up(limits.Kind.VISIT, user)) is limits.TooMany.EVERYONE
    assert asyncio.run(store.use(limits.Kind.VISIT, None, "x")) is limits.TooMany.NETWORK


def test_a_count_brings_no_rows(monkeypatch):
    """The real request, against a server that answers as Supabase does."""
    asked = []

    def server(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        ranges = "0-999/20001" if "kind=" in str(request.url) else "*/0"
        return httpx.Response(200, headers={"content-range": ranges})

    client = httpx.AsyncClient
    monkeypatch.setattr(store, "_send", really_send)
    monkeypatch.setattr(
        store.httpx,
        "AsyncClient",
        lambda **given: client(transport=httpx.MockTransport(server), **given),
    )
    assert asyncio.run(store._count("usage", {"kind": "eq.visit"})) == 20_001
    assert asyncio.run(store._count("usage", {})) == 0
    assert {(one.method, "count=exact" in one.headers["prefer"]) for one in asked} == {
        ("HEAD", True)
    }
