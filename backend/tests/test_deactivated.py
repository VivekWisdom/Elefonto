"""An account that the owner deactivated: what stops, what goes on, and who may do it."""

import asyncio
import json
import re
from uuid import UUID

import pytest

from elefonto import notify, push, rings, store
from elefonto.api import app as module
from elefonto.core import deactivated, limits

from .test_admin import (  # noqa: F401
    MEERA,
    TARA,
    delete,
    home,
    log,
    send,
)
from .test_direct import ring, rung
from .test_family import home as family_home  # noqa: F401
from .test_family import looks, refused, starts
from .test_live import house  # noqa: F401
from .test_timed_calls import due, set_one, tick, told
from .test_timed_calls import home as timed_home  # noqa: F401
from .world import accept, invite


def deactivate(home, who, on=True, by=None):  # noqa: F811
    user_id = home.user(who)["id"]
    path = f"/accounts/{user_id}/deactivated"
    return send(by or home.owner, "PUT", path, {"deactivated": on})


def closed(world, client) -> None:
    world.user(client)["deactivated_at"] = store._now()


# --- who may do it


def test_the_owner_deactivates_an_account_and_activates_it_again(home):  # noqa: F811
    user = home.user(home.other)
    assert home.other.get("/api/me").json()["deactivated"] is False
    for _ in range(2):  # twice is one change
        assert deactivate(home, home.other).status_code == 204
    assert user["deactivated_at"] and home.other.get("/api/me").json()["deactivated"] is True
    shown = send(home.owner, "GET", f"/accounts/{user['id']}").json()
    assert shown["deactivated"] is True
    listed = send(home.owner, "GET", "/accounts").json()["accounts"]
    assert {one["name"]: one["deactivated"] for one in listed} == {"Meera": False, "Tara": True}
    assert deactivate(home, home.other, on=False).status_code == 204
    assert user["deactivated_at"] is None
    assert home.other.get("/api/me").json()["deactivated"] is False
    lines = [(row["what"], row["about_user"], row["new_value"]) for row in log(home)]
    assert lines == [("deactivated", user["id"], "yes"), ("deactivated", user["id"], "no")]
    [last, first] = send(home.owner, "GET", "/log").json()
    assert (first["by"], first["about"], first["old"], first["new"]) == (MEERA, TARA, "no", "yes")
    assert last["new"] == "no"


def test_it_is_written_down_before_it_is_done(home, monkeypatch):  # noqa: F811
    async def down(*_, **__):
        raise store.StoreError("down")

    monkeypatch.setattr("elefonto.stores.admin.write_down", down)
    assert deactivate(home, home.other).status_code == 503
    assert home.user(home.other)["deactivated_at"] is None


def test_never_an_admin_or_somebody_who_isnt_there(home):  # noqa: F811
    assert deactivate(home, home.owner).status_code == 409
    assert (
        send(home.owner, "PUT", "/accounts/999999/deactivated", {"deactivated": True}).status_code
        == 404
    )
    assert not log(home)


def test_nobody_else_can_do_it(home):  # noqa: F811
    assert deactivate(home, home.owner, by=home.other).status_code == 404
    assert deactivate(home, home.other, on=False, by=home.other).status_code == 404
    assert not log(home)


# --- what they can still do


def routes() -> set[tuple[str, str]]:
    paths = module.app.openapi()["paths"]
    found = {(method.upper(), path) for path, ways in paths.items() for method in ways}
    return {one for one in found if one[0] not in deactivated.READS | {"DELETE"}}


def test_everything_that_goes_on_is_a_route_that_exists():
    assert deactivated.GOES_ON <= routes()


@pytest.mark.parametrize(("method", "path"), sorted(deactivated.GOES_ON))
def test_none_of_it_is_refused_because_of_that(world, monkeypatch, method, path):
    """With made-up IDs, so most of them find nothing."""
    for name in ("KEEP_WORDS", "TOGETHER", "LONG_CALLS", "CHAT", "UNUSED_SPACES"):
        monkeypatch.setenv(name, "1")
    one = world.account("Meera")
    closed(world, one)
    there = re.sub(r"\{person_id\}", "1", path)
    there = re.sub(r"\{\w+\}", "00000000-0000-4000-8000-000000000000", there)
    answer = one.request(method, there, json={})
    assert "deactivated" not in answer.text


def test_only_what_is_on_the_list_goes_on():
    """A new route is refused by itself. These would reach somebody, so they may never be on it."""
    for path in (
        "/api/calls",
        "/api/direct",
        "/api/people",
        "/api/people/{person_id}/connect",
        "/api/people/{person_id}/consent",
        "/api/people/{person_id}/chat/texts",
        "/api/people/{person_id}/texts",
        "/api/people/{person_id}/messages",
        "/api/people/{person_id}/app-invite",
        "/api/people/{person_id}/timed-calls",
        "/api/people/{person_id}/phone-ring",
        "/api/people/{person_id}/together",
        "/api/people/{person_id}/phone-call",
        "/api/people/{person_id}/whatsapp/ask",
        "/api/connect/accept",
        "/api/family",
        "/api/tell/live",
        "/api/phone-money/buy",
    ):
        assert ("POST", path) in routes(), path
        assert not deactivated.may("POST", path), path
    assert not deactivated.may("POST", "/api/anything/new")
    assert not deactivated.may("PATCH", None)


def test_they_can_reach_nobody(world, two):
    one, other, mine, _ = two
    phone = world.phone(other)
    closed(world, one)
    for path, sent in (
        ("/api/direct", {"person_id": mine["id"]}),
        ("/api/calls", {"person_id": mine["id"], "confirmed": True}),
        ("/api/people", {"name": "Nani"}),
        (f"/api/people/{mine['id']}/connect", {"adult": True, "timezone": "Asia/Kolkata"}),
        (f"/api/people/{mine['id']}/app-invite", None),
    ):
        answer = one.post(path, json=sent)
        assert (answer.status_code, answer.json()["detail"]) == (403, "deactivated"), path
    assert not world.pushed and not world.told
    assert world.browser().get("/api/direct", headers=phone).json()["call"] is None


def test_they_can_still_read_leave_stop_and_delete(world, two, monkeypatch):
    one, _, mine, theirs = two
    closed(world, one)
    assert one.get("/api/people").status_code == 200
    assert one.get(f"/api/people/{mine['id']}").status_code == 200
    assert one.get("/api/today").status_code == 200
    assert one.patch("/api/me", json={"language": "hi"}).status_code == 204
    assert one.post("/api/feedback", json={"wrote": "Why?", "told": True}).status_code == 204
    assert one.delete(f"/api/people/{mine['id']}/connection").status_code == 204
    assert theirs["stopped_at"]
    delete(world, one, monkeypatch)
    assert not [row for row in world.db.rows("users") if row["name"] == "Meera"]


def test_nothing_that_costs_money_runs_for_them(world, two):
    one, *_ = two
    closed(world, one)
    user = store.User(1, "Meera", deactivated_at=store._now())
    for kind in limits.Kind:
        assert deactivated.may_use(kind) is (kind in deactivated.STILL_USES)
    assert limits.Kind.TRANSLATE not in deactivated.STILL_USES
    assert user.is_deactivated and user.links_are_over and not user.expired


def test_a_call_for_help_still_reaches_them(world, two):
    """Answering and declining stay, on the page and on their phone."""
    one, *_ = two
    closed(world, one)
    phone = world.phone(one)
    nobody = "00000000-0000-4000-8000-000000000000"
    for path in (f"/api/direct/{nobody}/answer", f"/api/direct/{nobody}/decline"):
        assert world.browser().post(path, headers=phone).status_code == 404  # not 403
    assert one.post(f"/api/help/{nobody}/join").status_code == 404
    refused_there = world.browser().post("/api/direct", json={"person_id": 1}, headers=phone)
    assert refused_there.status_code in (401, 403)


# --- others


def test_whoever_rings_them_only_reads_that_the_phone_is_silent(world, two):
    one, other, mine, _ = two
    world.phone(other)
    closed(world, other)
    answer = ring(one, mine)
    assert answer.status_code == 200 and answer.json()["silent"] is True
    assert not world.pushed and not world.told
    assert set(answer.json()) == {"id", "name", "silent"}  # as outside somebody's hours


def test_a_call_that_rings_as_it_happens_cant_be_answered(world, two):
    one, other, mine, _ = two
    path = rung(one, mine)
    closed(world, one)
    answer = other.post(f"{path}/answer")
    assert (answer.status_code, answer.json()["detail"]) == (409, "over")


def test_their_invitation_is_over(world):
    one, other = world.account("Meera"), world.account("Tara")
    code = invite(one, world.person(one, "Didi", timezone="Asia/Kolkata"))
    closed(world, one)
    assert other.post("/api/connect/look", json={"code": code}).status_code == 404
    assert accept(other, code).status_code == 404


def test_their_call_links_and_app_links_are_over(world):
    one = world.account("Meera")
    nani = world.person(one, "Nani", consent_at=store._now())
    call = one.post("/api/calls", json={"person_id": nani["id"], "confirmed": True}).json()
    code = one.post(f"/api/people/{nani['id']}/app-invite").json()["code"]
    closed(world, one)
    assert world.browser().post(f"/api/calls/{call['id']}/answer").status_code == 404
    assert world.browser().get("/api/app/invite", params={"code": code}).status_code == 404


def test_their_family_link_is_over(family_home):  # noqa: F811
    call = starts(family_home)
    closed(family_home, family_home.host)
    assert looks(family_home, code=call["code"])["state"] == "over"
    assert refused(family_home, call)[0] == 404
    assert refused(family_home, call, host_key=call["host_key"])[0] == 404


def test_a_call_at_a_set_time_isnt_made_and_nobody_is_told(timed_home):  # noqa: F811
    row = set_one(timed_home)
    closed(timed_home, timed_home.meera)
    due(row, notice=True)
    assert tick(timed_home) == 0
    due(row)
    assert tick(timed_home) == 0
    assert told(timed_home) == []
    assert not timed_home.db.rows("phone_rings")


def test_nothing_of_theirs_is_deleted(home):  # noqa: F811
    before = json.dumps(home.db.rows("people"), default=str)
    deactivate(home, home.other)
    deactivate(home, home.other, on=False)
    assert json.dumps(home.db.rows("people"), default=str) == before


@pytest.mark.parametrize(
    "path", ["/api/me", "/api/people", "/api/today", "/api/calendar?timezone=Asia/Kolkata"]
)
def test_every_screen_still_opens(world, path):
    one = world.account("Meera")
    closed(world, one)
    assert one.get(path).status_code == 200


# --- what they are still told. Their pages are closed, so a line about a text would lead nowhere


def test_nobody_disturbs_them_about_something_they_cant_open(monkeypatch):
    asked = []

    async def nobody(user_id):
        asked.append(user_id)
        return []

    monkeypatch.setattr(notify, "public_key", lambda: "key")
    monkeypatch.setattr(store, "browsers_of", nobody)
    kind = notify.Kind
    goes_on = {kind.EMERGENCY, kind.GUARD_DANGER, kind.TEST, kind.UNUSED_15, kind.UNUSED_7}
    goes_on |= {*notify.LONG_CALLS, kind.CALL_OVER, kind.WAS_FREE}
    for each in kind:
        for when, hears in ((None, True), (store._now(), each in goes_on)):
            asked.clear()
            user = store.User(7, "Meera", deactivated_at=when)
            asyncio.run(notify.send(user, notify.Note(each)))
            assert asked == ([7] if hears else []), (each, when)


def test_a_text_is_shown_on_no_phone_of_theirs_but_an_alert_is(world, two, monkeypatch):
    _, other, _, theirs = two
    world.phone(other)
    shown = []

    async def show(tokens, notice):
        shown.append(notice.opens)
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    person = asyncio.run(store.find_person(world.user(other)["id"], theirs["id"]))
    call = UUID("00000000-0000-4000-8000-000000000000")

    def tell(**values):
        shown.clear()
        user = store.User(world.user(other)["id"], "Tara", **values)
        asyncio.run(rings.say_wrote(user, person))
        asyncio.run(rings.say_long_call(user, person, call, "long_call"))
        asyncio.run(rings.say_unused(user, "unused_7"))
        asyncio.run(rings.say_brought(user, person, "call_over", "tag"))
        return list(shown)

    page = f"/people/{theirs['id']}"
    assert tell() == [page, f"/long-call#{call}", "", page]
    assert tell(deactivated_at=store._now()) == [f"/long-call#{call}", "", page]
