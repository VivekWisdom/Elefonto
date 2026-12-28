"""People who only try the app never use up what signed-in families need: a day's calls, and the AI's
few places."""

import asyncio
import random

import pytest
from fastapi import HTTPException
from livekit import api as livekit

from elefonto import store
from elefonto.api import places
from elefonto.core import limits
from elefonto.core.flow import State
from elefonto.core.limits import Kind, TooMany
from elefonto.rooms import WAITING, CallStatus

from .test_networks import visit
from .world import ALWAYS

AGREED = "2026-12-01T10:00:00+00:00"


@pytest.fixture(autouse=True)
def rooms(world, monkeypatch):
    monkeypatch.setattr(places, "TRY_AGAIN", (0.01, 0.05))
    monkeypatch.setattr("elefonto.core.rules.in_calling_hours", lambda *_: True)
    return world.livekit


def family(world, n: int = 0):
    """Someone with an account and a mother who agreed."""
    client = world.account(f"Meera {n}", ring_hours=ALWAYS)
    return client, world.person(client, "Amma", consent_at=AGREED)["id"]


def link(client, person_id: int | None = None):
    return client.post("/api/calls", json={"person_id": person_id})


def rings(world, client, person_id: int | None = None):
    """Makes the link and opens it. The practice person's side opens in the same browser."""
    made = link(client, person_id)
    if made.status_code != 200:
        return made
    page = world.browser() if person_id else client
    return page.post(f"/api/calls/{made.json()['id']}/answer")


def try_the_app(world, rooms, calls: int) -> list[str]:
    """Visitors from everywhere, each with a few calls that are soon over."""
    got = []
    for n in range(calls):
        if n % 5 == 0:
            client, _ = visit(world, f"49.{n // 250}.{n % 250}.4")
        answer = rings(world, client)
        got.append("ok" if answer.status_code == 200 else answer.json()["detail"])
        rooms.rooms.clear()
    return got


def test_a_day_of_people_who_try_the_app_leaves_the_families_theirs(world, rooms):
    got = try_the_app(world, rooms, 100)
    assert (got.count("ok"), got[60:]) == (60, ["everyone_limit"] * 40)
    answers = []
    for n in range(4):
        client, mother = family(world, n)
        for _ in range(10):
            answers.append(rings(world, client, mother).status_code)
            rooms.rooms.clear()
        assert rings(world, client, mother).json()["detail"] == "visitor_limit"
    assert answers == [200] * 40
    # The total for a day is what it was, so the costs are too.
    client, mother = family(world, 5)
    assert rings(world, client, mother).json()["detail"] == "everyone_limit"


def test_families_may_use_all_that_is_free(world, rooms):
    for n in range(10):
        client, mother = family(world, n)
        for _ in range(10):
            assert rings(world, client, mother).status_code == 200
            rooms.rooms.clear()
    assert try_the_app(world, rooms, 1) == ["everyone_limit"]


def test_the_practice_of_an_account_counts_as_a_trial_and_not_for_their_family(world, rooms):
    client, mother = family(world)
    for _ in range(10):
        assert rings(world, client).status_code == 200
        rooms.rooms.clear()
    assert {row["kind"] for row in world.db.rows("usage")} == {"visit", "trial_call"}
    assert rings(world, client).json()["detail"] == "visitor_limit"
    assert rings(world, client, mother).status_code == 200


def test_someone_without_an_account_tries_the_app_whoever_they_call(world, rooms):
    client, _ = visit(world)
    row = {"user_id": world.db.rows("users")[-1]["id"], "name": "Nani", "consent_at": AGREED}
    real = world.db._add("people", row, "", {})
    assert rings(world, client, real["id"]).status_code == 200
    assert [sent.metadata for sent in rooms.sent_for] == ["trial"]


def test_a_message_after_a_call_that_nobody_took_is_a_familys(world, two, rooms):
    one, other, mine, _ = two
    try_the_app(world, rooms, 60)
    rooms.sent_for.clear()
    for n in range(2):
        rooms.put(f"call-t{n}", "companion", trial=True)
    path = f"/api/direct/{one.post('/api/direct', json={'person_id': mine['id']}).json()['id']}"
    other.post(f"{path}/decline")
    assert one.post(f"{path}/jumbo").status_code == 200
    assert [sent.metadata for sent in rooms.sent_for] == [""]


# --- the places


def test_trials_hold_at_most_half_of_the_places_and_families_all_that_is_free(world, rooms):
    tries = [rings(world, visit(world, f"49.37.{n}.4")[0]) for n in range(3)]
    assert [one.status_code for one in tries] == [200, 200, 429]
    assert tries[2].json()["detail"] == "busy"
    got = [rings(world, *family(world, n)).status_code for n in range(3)]
    assert got == [200, 200, 429]
    rooms.rooms.clear()
    got = [rings(world, *family(world, 10 + n)).status_code for n in range(5)]
    assert got == [200] * 4 + [429]
    assert rings(world, visit(world)[0]).json()["detail"] == "busy"


def test_a_room_says_which_kind_it_is_also_after_the_worker_wrote_to_it(world, rooms):
    from types import SimpleNamespace

    from elefonto.worker.agent import Call

    rings(world, visit(world)[0])
    rings(world, *family(world))
    trial, real = rooms.rooms.values()
    assert (CallStatus.load(trial.metadata).trial, CallStatus.load(real.metadata).trial) == (
        True,
        False,
    )

    async def update_room_metadata(wanted):
        rooms.rooms[wanted.room].metadata = wanted.metadata

    for room, is_trial in ((trial, True), (real, False)):
        call = Call.__new__(Call)
        call.trial = is_trial
        service = SimpleNamespace(update_room_metadata=update_room_metadata)
        call.ctx = SimpleNamespace(
            api=SimpleNamespace(room=service),
            job=SimpleNamespace(room=SimpleNamespace(name=room.name)),
        )
        asyncio.run(call.publish(CallStatus(State.COMPANION)))
        now = CallStatus.load(rooms.rooms[room.name].metadata)
        assert (now.state, now.trial) == ("companion", is_trial)
    assert places.taken(rooms.rooms.values()) == (2, 1)


def test_the_live_mammi_counts_as_a_trial(world, rooms):
    status = CallStatus("connected", acted=True)  # from a worker that doesn't say "trial" yet
    rooms.rooms["call-m"] = livekit.Room(name="call-m", metadata=status.dump(), num_participants=2)
    assert places.taken(rooms.rooms.values()) == (1, 1)


def test_older_and_newer_servers_can_read_each_other():
    """The worker and the website never go online at the same moment."""
    assert "trial" not in CallStatus(State.OPENING).dump()
    assert CallStatus.load('{"state": "opening", "something": "newer"}').state == "opening"


@pytest.mark.parametrize("seed", range(6))
def test_a_burst_of_both_kinds_gives_each_what_is_theirs(world, rooms, seed):
    """40 people who try the app and 2 families, all within a moment. No family is turned away, and
    nobody gets more than there is."""
    rooms.takes = 0.002
    tries = [link(visit(world, f"49.38.{n}.4")[0]).json()["id"] for n in range(40)]
    calls = [("trial", one) for one in tries]
    for n in range(2):
        client, mother = family(world, n)
        calls.append(("family", link(client, mother).json()["id"]))
    random.Random(seed).shuffle(calls)

    async def go():
        found = {"trial": [], "family": []}

        async def one(n, kind, call_id):
            await asyncio.sleep(n * 0.001)
            record = await store.find_call(call_id)
            try:
                await places.bring_in(record, record.user)
                found[kind].append(200)
            except HTTPException as error:
                found[kind].append(error.status_code)

        await asyncio.gather(*(one(n, *call) for n, call in enumerate(calls)))
        return found

    found = asyncio.run(go())
    assert found["family"] == [200, 200]
    assert 1 <= found["trial"].count(200) <= 2
    kinds = [CallStatus.load(room.metadata).trial for room in rooms.rooms.values()]
    assert kinds.count(False) == 2 and kinds.count(True) == found["trial"].count(200)
    used = [row["kind"] for row in world.db.rows("usage")]
    assert (used.count("call"), used.count("trial_call")) == (2, found["trial"].count(200))


def waiting(name: str, at: int, trial: bool) -> livekit.Room:
    status = CallStatus(WAITING, trial=trial).dump()
    return livekit.Room(name=name, metadata=status, creation_time_ms=at)


def test_a_crowd_that_is_about_to_be_refused_keeps_nobody_out():
    crowd = [waiting(f"call-{n}", n, True) for n in range(30)]
    assert places.taken(crowd) == (2, 2)
    assert places.taken([*crowd, waiting("call-f", 40, False)]) == (3, 2)


# --- how large the parts are


@pytest.mark.parametrize(
    ("there_are", "percent", "for_trials"),
    [
        ("4", None, 2),
        ("10", None, 5),
        ("3", None, 1),
        ("1", None, 1),  # or nobody could ever try the app
        ("1", "0", 0),
        ("10", "0", 0),
        ("10", "30", 3),
        ("10", "100", 9),  # something is always left for families
        ("10", "-5", 0),
        ("10", "half", 5),
        ("0", None, 0),
    ],
)
def test_the_part_of_the_places(monkeypatch, there_are, percent, for_trials):
    monkeypatch.setenv("AI_CALLS_AT_ONCE", there_are)
    if percent is not None:
        monkeypatch.setenv("TRIAL_PERCENT_OF_PLACES", percent)
    assert limits.trial_places() == for_trials


@pytest.mark.parametrize(
    ("calls", "percent", "for_trials"),
    [("100", None, 60), ("1000", None, 600), ("0", None, 0), ("50", "100", 45), ("100", "0", 0)],
)
def test_the_part_of_the_day(monkeypatch, calls, percent, for_trials):
    monkeypatch.setenv("VISITOR_CALLS_A_DAY", calls)
    if percent is not None:
        monkeypatch.setenv("TRIAL_PERCENT_OF_DAY", percent)
    assert limits.for_trials(Kind.CALL) == for_trials
    assert limits.a_day(Kind.TRIAL_CALL) == limits.a_day(Kind.CALL) == (10, int(calls))


def test_a_burst_of_trials_never_counts_for_more_than_their_part():
    """Each is counted before it is refused, so for a moment there are more of them."""
    assert limits.too_many(Kind.CALL, 0, 39, trials=500) is None
    assert limits.too_many(Kind.CALL, 0, 40, trials=500) is TooMany.EVERYONE
    assert limits.too_many(Kind.CALL, 0, 0, trials=59, trial=True) is None
    assert limits.too_many(Kind.CALL, 0, 0, trials=60, trial=True) is TooMany.EVERYONE
    assert limits.too_many(Kind.CALL, 0, 100, trials=0, trial=True) is TooMany.EVERYONE


# --- everything else that all share in a day


@pytest.mark.parametrize(
    "kind", [Kind.CLONE, Kind.LISTEN, Kind.DICTATE, Kind.LETTER, Kind.MESSAGE, Kind.CHANGE]
)
def test_visitors_cannot_use_up_the_day_of_the_accounts(world, kind):
    each, everyone = limits.a_day(kind)

    def user(n, **values):
        return store.User(n, "Rohan", expires_at="2027-01-01T00:00:00+00:00", **values)

    async def uses(who, times):
        return [await store.use(kind, who) for _ in range(times)]

    async def go():
        tried = [x for n in range(100, 100 + everyone) for x in await uses(user(n), 1)]
        kept = []
        for n in range(everyone // each + 1):
            kept += await uses(user(9000 + n, auth_user_id="x"), each)
        return tried.count(None), kept.count(None)

    tried, kept = asyncio.run(go())
    assert (tried, kept) == (everyone * 60 // 100, everyone - everyone * 60 // 100)


def test_what_only_accounts_use_is_not_divided():
    for kind in (Kind.VISIT, Kind.INVITE, Kind.DIRECT, Kind.LINE, Kind.RING_OUT):
        assert limits.for_trials(kind) == limits.a_day(kind)[1]
        assert limits.counted_as(kind, kept=False) == (kind, False)
