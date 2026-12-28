"""One internet connection gets only a part of what all visitors share in a day."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import store
from elefonto.core.limits import Kind, TooMany, a_day, for_a_network, network_of, too_many

HOME, ELSEWHERE = "49.36.10.20", "103.21.4.5"
SIX = "2405:201:1:2"


def visit(world, address=HOME):
    client = world.browser()
    client.headers["x-forwarded-for"] = address
    return client, client.post("/api/visit")


def user(world) -> store.User:
    """The newest space."""
    return asyncio.run(store.find_user_by_id(world.db.rows("users")[-1]["id"]))


@pytest.mark.parametrize("kind", Kind)
def test_a_connection_gets_a_quarter_but_never_less_than_one_visitor(kind):
    each, everyone = a_day(kind)
    share = for_a_network(kind)
    assert share >= each and (share == each or share <= everyone / 4)
    assert too_many(kind, 0, share, share - 1) is None
    assert too_many(kind, 0, share, share) is TooMany.NETWORK


def test_no_connection_can_use_more_than_a_quarter_of_the_calls(monkeypatch):
    monkeypatch.delenv("VISITOR_CALLS_A_DAY", raising=False)
    assert for_a_network(Kind.CALL) == 25


def test_a_whole_college_gets_in_but_it_takes_many_connections_to_close_the_site(monkeypatch):
    assert a_day(Kind.VISIT) == (1, 25_000)
    assert for_a_network(Kind.VISIT) == 1000
    monkeypatch.setenv("VISITORS_A_DAY", "1000")
    assert (a_day(Kind.VISIT)[1], for_a_network(Kind.VISIT)) == (1000, 250)  # an office still does


def test_the_address_is_never_readable_and_needs_the_secret():
    made = network_of(HOME, "secret")
    assert HOME not in made and made == network_of(HOME, "secret")
    assert made != network_of(HOME, "another") and made != network_of(ELSEWHERE, "secret")


def test_addresses_of_one_connection_count_as_one():
    assert network_of(f"{SIX}::1", "s") == network_of(f"{SIX}:aaaa:bbbb:cccc:dddd", "s")
    assert network_of(f"{SIX}::1", "s") != network_of("2405:201:1:3::1", "s")
    assert network_of(f"::ffff:{HOME}", "s") == network_of(HOME, "s")


@pytest.mark.parametrize("address", ["", "testclient", "127.0.0.1", "::1", "10.0.0.4", "a, b"])
def test_what_is_not_on_the_internet_has_no_limit_of_its_own(address):
    assert network_of(address, "s") is None


def test_free_ipv6_lines_do_not_bring_more_spaces(world, monkeypatch):
    """Anyone can have 65,536 of these for nothing. Two hundred requests from four closed the site."""
    monkeypatch.setenv("VISITORS_A_DAY", "1000")
    lines = [f"2405:201:1:{line:x}::1" for line in range(260)]
    opened = [visit(world, line)[1].status_code for line in lines]
    assert (opened.count(204), opened[250:]) == (250, [429] * 10)
    assert visit(world, "2405:201:2::1")[1].status_code == 204
    assert visit(world, ELSEWHERE)[1].status_code == 204
    # Calls still count for one line: a mobile company's phones share the longer part.
    assert user(world).network == network_of(ELSEWHERE, "test")
    networks = {one["network"] for one in world.db.rows("users")}
    assert network_of(lines[0], "test") in networks and len(networks) == 252


def test_opening_one_space_after_another_ends_and_others_can_still_come(world, monkeypatch):
    monkeypatch.setenv("VISITORS_A_DAY", "1000")
    share = for_a_network(Kind.VISIT)
    assert all(visit(world)[1].status_code == 204 for _ in range(share))
    refused = visit(world)[1]
    assert (refused.status_code, refused.json()["detail"]) == (429, "network_limit")
    assert len(world.db.rows("users")) == share  # nothing is made for the one refused
    assert visit(world, ELSEWHERE)[1].status_code == 204


def test_new_spaces_do_not_bring_more_calls(world):
    """The hole this closes: ten calls for each space, and any number of spaces."""
    answers = []
    for _ in range(4):
        visit(world)
        answers += [asyncio.run(store.use(Kind.CALL, user(world))) for _ in range(10)]
    assert answers.count(None) == 25
    assert answers[25:] == [TooMany.NETWORK] * 15
    assert asyncio.run(store.used_up(Kind.CALL, user(world))) is TooMany.NETWORK
    visit(world, ELSEWHERE)
    assert asyncio.run(store.use(Kind.CALL, user(world))) is None


def test_deleting_a_space_does_not_give_the_connection_more(world):
    for _ in range(3):
        visit(world)
        for _ in range(10):
            asyncio.run(store.use(Kind.CALL, user(world)))
        world.db.tables["users"].clear()  # as "Delete everything" does
        for one in world.db.rows("usage"):
            one["user_id"] = None
    visit(world)
    assert asyncio.run(store.use(Kind.CALL, user(world))) is TooMany.NETWORK


def test_signing_in_works_when_the_day_is_used_up(world, monkeypatch):
    monkeypatch.setenv("VISITORS_A_DAY", "1")
    visit(world)
    client, refused = visit(world, ELSEWHERE)
    assert (refused.status_code, refused.json()["detail"]) == (429, "everyone_limit")
    world.sign_in(client, uuid4())
    assert client.get("/api/me").json()["signed_in"]


def test_signing_in_is_the_way_on_for_people_who_share_a_connection(world, monkeypatch):
    monkeypatch.setenv("VISITORS_A_DAY", "1000")
    for _ in range(for_a_network(Kind.VISIT)):
        visit(world)
    client, refused = visit(world)
    assert refused.status_code == 429
    world.sign_in(client, uuid4())
    assert user(world).network is None
    for _ in range(3):
        assert asyncio.run(store.use(Kind.CALL, user(world))) is None


def test_a_space_that_is_kept_forgets_its_connection(world):
    client, _ = visit(world)
    assert user(world).network == network_of(HOME, "test")
    world.sign_in(client, uuid4())
    assert user(world).auth_user_id and user(world).network is None


def test_no_address_is_ever_written(world):
    visit(world)
    asyncio.run(store.use(Kind.CALL, user(world)))
    assert HOME not in str(world.db.tables)


def test_the_connection_is_forgotten_after_a_day_and_the_count_stays(world):
    visit(world)
    visit(world)
    old, new = world.db.rows("usage")
    old["created_at"] = (datetime.now(UTC) - timedelta(days=1, minutes=1)).isoformat()
    asyncio.run(store.forget_old_networks())
    assert (old["network"], len(world.db.rows("usage"))) == (None, 2)
    assert new["network"]


def test_the_visitor_is_the_first_address_of_a_list(world):
    visit(world, f"{HOME}, 10.0.0.1")
    assert user(world).network == network_of(HOME, "test")
