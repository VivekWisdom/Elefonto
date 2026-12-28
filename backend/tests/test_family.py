"""One call for a whole family: who gets in, who stays out, and when the AI comes."""

import asyncio
import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from livekit import api as livekit

from elefonto import budget, store
from elefonto.api import family as routes
from elefonto.core import family, limits
from elefonto.rooms import FamilyNote, FamilyStatus, family_room
from elefonto.stores import family as calls

from .test_switches import off

YES = {"agreed": True, "adult": True}


@pytest.fixture
def home(world, monkeypatch):
    monkeypatch.setenv("FAMILY_CALL", "1")
    world.host = world.account("Asha")
    world.anyone = world.browser()  # without a space, as most who get the link
    return world


def starts(home, **values) -> dict:
    answer = home.host.post("/api/family", json={"language": "hi"} | values)
    assert answer.status_code == 201, answer.text
    return answer.json()


def joins(home, call: dict, name="Ravi", language="ta", *, comes=True, **values) -> dict:
    sent = YES | {"code": call["code"], "name": name, "language": language} | values
    answer = home.anyone.post("/api/family/join", json=sent)
    assert answer.status_code == 200, answer.text
    if comes:
        home.livekit.comes(answer.json()["token"])
    return answer.json()


def refused(home, call: dict, **values) -> tuple[int, object]:
    sent = YES | {"code": call["code"], "name": "Ravi", "language": "ta"} | values
    answer = home.anyone.post("/api/family/join", json=sent)
    return answer.status_code, answer.json()["detail"]


def looks(home, **given) -> dict:
    answer = home.anyone.post("/api/family/look", json=given)
    assert answer.status_code == 200, answer.text
    return answer.json()


def as_host(call: dict) -> dict:
    return {"X-Host-Key": call["host_key"]}


def status(home, call: dict) -> FamilyStatus:
    return FamilyStatus.load(home.livekit.rooms[family_room(call["id"])].metadata)


# --- the switch, and who may start one


def test_without_the_switch_there_is_nothing(home, monkeypatch):
    call = starts(home)
    monkeypatch.delenv("FAMILY_CALL")
    assert home.host.post("/api/family", json={"language": "hi"}).status_code == 404
    assert home.anyone.post("/api/family/look", json={"code": call["code"]}).status_code == 404
    assert home.host.get("/api/me").json()["can_family_call"] is False


def test_the_clean_up_needs_no_migration_while_it_is_off(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s")
    monkeypatch.delenv("FAMILY_CALL")
    home.db.missing.add("family_calls")
    answer = home.anyone.get("/api/clean-up", headers={"Authorization": "Bearer s"})
    assert answer.status_code == 200
    assert ("POST", "faults") not in home.db.log
    assert "family_calls" not in [table for _, table in home.db.log]


def test_only_someone_who_signed_in_can_start_one(home):
    visitor = home.browser()
    visitor.post("/api/visit", json={})
    assert visitor.get("/api/me").json()["can_family_call"] is False
    answer = visitor.post("/api/family", json={"language": "hi"})
    assert (answer.status_code, answer.json()["detail"]) == (403, "sign_in_first")
    assert home.host.get("/api/me").json()["can_family_call"] is True


def test_switched_off_on_the_admin_page_there_is_nothing_new(home):
    call = starts(home)
    joins(home, call, "Asha", "hi")
    off(home.db, "family_call")
    assert home.host.get("/api/me").json()["can_family_call"] is False
    assert home.host.post("/api/family", json={"language": "hi"}).status_code == 404
    # Who has the link can still talk, but no AI comes any more.
    assert joins(home, call)["ai"] is False
    assert home.livekit.sent_for == []


def test_the_limit_of_the_day_is_told_when_the_link_is_made(home, monkeypatch):
    monkeypatch.setitem(limits._A_DAY, limits.Kind.FAMILY, (1, 10))
    call = starts(home)
    joins(home, call, "Asha", "hi")
    assert joins(home, call)["ai"] is True
    answer = home.host.post("/api/family", json={"language": "hi"})
    assert (answer.status_code, answer.json()["detail"]) == (429, "visitor_limit")


def test_a_host_has_only_a_few_links_at_once(home):
    for _ in range(family.LINKS_AT_ONCE):
        call = starts(home)
    assert home.host.post("/api/family", json={"language": "hi"}).status_code == 429
    home.host.delete(f"/api/family/{call['id']}", headers=as_host(call))
    starts(home)


# --- who gets in


@pytest.mark.parametrize(
    "missing", [{"agreed": False}, {"adult": False}, {"agreed": None}, {"adult": None}]
)
def test_nobody_gets_in_without_their_own_yes_and_18(home, missing):
    call = starts(home)
    assert refused(home, call, **missing)[0] == 422
    sent = {"code": call["code"], "name": "Ravi", "language": "ta"}
    assert home.anyone.post("/api/family/join", json=sent).status_code == 422
    # The host too.
    assert refused(home, call, host_key=call["host_key"], **missing)[0] == 422


def test_what_someone_sees_before_they_come_in(home):
    call = starts(home, name="Asha")
    joins(home, call, "Asha", "hi", host_key=call["host_key"])
    joins(home, call, "Ravi", "ta")
    assert looks(home, code=call["code"]) == {
        "host": "Asha",
        "people": 2,
        "room_for": 10,
        "languages": ["hi", "ta"],
        "state": "open",
        "ai": True,
    }


def test_a_code_nobody_knows_is_like_one_that_is_over(home):
    starts(home)
    assert looks(home, code="x" * 43)["state"] == "over"
    assert looks(home, seat="nonsense")["state"] == "over"
    assert refused(home, {"code": "x" * 43}) == (404, "over")


def test_the_code_is_stored_only_as_a_keyed_hash(home):
    call = starts(home)
    [row] = home.db.rows("family_calls")
    for secret in (call["code"], call["host_key"]):
        assert secret not in str(row)
    assert not [asked for table, asked in home.db.asked if call["code"] in str(asked)]


def test_a_link_ends_after_a_day(home):
    call = starts(home)
    [row] = home.db.rows("family_calls")
    row["created_at"] = (datetime.now(UTC) - timedelta(hours=24, seconds=1)).isoformat()
    assert refused(home, call) == (404, "over")
    assert home.host.get(f"/api/family/{call['id']}", headers=as_host(call)).status_code == 404
    asyncio.run(calls.forget_old())
    assert home.db.rows("family_calls") == []


def test_nothing_is_saved_about_who_came(home):
    call = starts(home, name="Asha")
    before = {name: len(rows) for name, rows in home.db.tables.items()}
    joins(home, call, "Ravindran", "ta")
    [row] = home.db.rows("family_calls")
    assert "Ravindran" not in str(home.db.tables) and "'ta'" not in str(row)
    assert {name: len(rows) for name, rows in home.db.tables.items()} == before


def test_the_token_lets_them_speak_and_no_more(home):
    call = starts(home)
    claims = jwt.decode(joins(home, call)["token"], options={"verify_signature": False})
    assert claims["video"]["room"] == family_room(call["id"])
    assert claims["video"]["canPublishSources"] == ["microphone"]
    assert "roomAdmin" not in claims["video"] and "agent" not in claims["video"]
    assert claims["roomConfig"]["maxParticipants"] == 12
    assert claims["exp"] - time.time() <= 2 * 60
    assert claims["attributes"] == {"name": "Ravi", "language": "ta"}


def test_nobody_can_say_that_they_are_the_host(home):
    call, other = starts(home), starts(home)
    assert refused(home, call, host_key=other["host_key"])[0] == 403
    answer = home.anyone.get(f"/api/family/{call['id']}", headers=as_host(other))
    assert answer.status_code == 403
    assert joins(home, call)["identity"] != family.HOST
    mine = joins(home, call, "Asha", "hi", host_key=call["host_key"])
    assert mine["identity"] == family.HOST
    # A page of the host's that has only the ID and the key.
    sent = YES | {"id": call["id"], "host_key": call["host_key"], "name": "Asha", "language": "hi"}
    assert home.anyone.post("/api/family/join", json=sent).json()["identity"] == family.HOST


# --- twelve


def guests(home, call: dict, count: int, *, language="hi") -> list[dict]:
    """They come in at the same moment: all are let in before any of them is there."""
    let_in = [joins(home, call, f"P{n}", language, comes=False) for n in range(count)]
    for one in let_in:
        home.livekit.comes(one["token"])
    return let_in


def in_the_room(home, call: dict) -> set[str]:
    return {one.identity for one in home.livekit.family[family_room(call["id"])]}


def test_a_twelfth_guest_doesnt_get_in(home):
    call = starts(home)
    for n in range(11):
        last = joins(home, call, f"P{n}", "hi")
    assert refused(home, call) == (409, "full")
    seen = looks(home, code=call["code"])
    assert (seen["state"], seen["people"], seen["room_for"]) == ("full", 11, 0)
    # Someone who only lost the connection does: they are one of the eleven.
    again = joins(home, call, "P10", "hi", seat=last["seat"])
    assert again["identity"] == last["identity"]
    # If somebody else took the free place meanwhile, it is full for them too.
    room = family_room(call["id"])
    home.livekit.family[room] = [
        one for one in home.livekit.family[room] if one.identity != last["identity"]
    ]
    joins(home, call, "Late", "hi")
    assert refused(home, call, seat=last["seat"]) == (409, "full")


def test_there_is_always_a_place_for_the_host(home):
    """Once twelve guests could keep them out of their own call."""
    call = starts(home)
    guests(home, call, 11)
    mine = joins(home, call, "Asha", "hi", host_key=call["host_key"])
    assert mine["identity"] == family.HOST and len(in_the_room(home, call)) == 12
    seen = home.host.get(f"/api/family/{call['id']}", headers=as_host(call)).json()
    assert seen["state"] == "full" and len(seen["people"]) == 12
    # While they are away for a moment, nobody takes it.
    room = family_room(call["id"])
    home.livekit.family[room] = [one for one in home.livekit.family[room] if one.identity != "host"]
    assert refused(home, call) == (409, "full")
    joins(home, call, "Asha", "hi", host_key=call["host_key"])


@pytest.mark.parametrize("who", ["host", "guest"])
def test_a_guest_who_slipped_in_goes_out_again(home, who):
    call = starts(home)
    let_in = guests(home, call, 12)
    last = let_in[-1]
    if who == "host":  # LiveKit would refuse them, as the thirteenth
        joins(home, call, "Asha", "hi", host_key=call["host_key"], comes=False)
    else:  # the page looks once after coming in
        seen = looks(home, seat=last["seat"])
        assert (seen["state"], seen["people"]) == ("full", 11)
    assert home.livekit.removed == [last["identity"]]
    assert in_the_room(home, call) == {one["identity"] for one in let_in[:-1]}
    # They weren't taken out by the host, so they may come as soon as there is a place.
    assert refused(home, call, seat=last["seat"]) == (409, "full")
    home.livekit.family[family_room(call["id"])].pop()
    joins(home, call, "P11", "hi", seat=last["seat"])


def test_two_who_look_at_once_dont_fail_over_the_same_guest(home, monkeypatch):
    """Whoever is on their way out already makes LiveKit answer that nobody is there to be asked. Once
    that kept the host out."""
    call = starts(home)
    guests(home, call, 12)

    async def too_late(_wanted):
        raise livekit.ServerError("unavailable", "no response from servers", status=503)

    monkeypatch.setattr(livekit.LiveKitAPI.room, "remove_participant", too_late)
    assert looks(home, code=call["code"])["people"] == 11
    joins(home, call, "Asha", "hi", host_key=call["host_key"], comes=False)


def test_livekit_itself_counts_to_twelve(home):
    call = starts(home)
    joins(home, call, comes=False)
    assert routes._config().max_participants == 12
    assert "create" in home.livekit.asked


# --- who they are is said once, at the door


def test_nobody_can_change_who_they_are_during_the_call(home):
    call = starts(home)
    for one in (joins(home, call), joins(home, call, "Asha", "hi", host_key=call["host_key"])):
        claims = jwt.decode(one["token"], options={"verify_signature": False})
        assert not claims["video"].get("canUpdateOwnMetadata")


def speaks(home, one: dict, language: str):
    sent = {"seat": one["seat"], "language": language}
    return home.anyone.post("/api/family/language", json=sent)


def test_a_language_is_changed_by_the_server_and_nothing_else_is(home):
    call = starts(home)
    joins(home, call, "Asha", "hi", host_key=call["host_key"])
    ravi = joins(home, call, "Ravi", "hi")
    assert home.livekit.sent_for == []
    answer = speaks(home, ravi, "ta")
    assert (answer.status_code, answer.json()) == (200, {"ai": True})
    [room] = home.livekit.family.values()
    [found] = [one for one in room if one.identity == ravi["identity"]]
    assert dict(found.attributes) == {"name": "Ravi", "language": "ta"}
    assert len(home.livekit.sent_for) == 1  # now there are two languages
    assert speaks(home, ravi, "xx").status_code == 422
    sent = {"seat": ravi["seat"], "language": "ta", "host": "1", "name": "Asha"}
    assert home.anyone.post("/api/family/language", json=sent).status_code == 422


def test_only_someone_in_the_call_can_change_theirs(home):
    call = starts(home)
    ravi = joins(home, call, comes=False)
    answer = speaks(home, ravi, "te")
    assert (answer.status_code, answer.json()["detail"]) == (409, "not_in")
    assert speaks(home, {"seat": "nonsense"}, "te").status_code == 404
    home.livekit.comes(ravi["token"])
    path = f"/api/family/{call['id']}/people/{ravi['identity']}"
    home.host.delete(path, headers=as_host(call))
    assert speaks(home, ravi, "te").json()["detail"] == "out"


# --- taken out, and the end


def test_someone_taken_out_stays_out(home):
    call = starts(home)
    ravi, meena = joins(home, call), joins(home, call, "Meena", "te")
    path = f"/api/family/{call['id']}/people/{ravi['identity']}"
    assert home.anyone.delete(path, headers={"X-Host-Key": "x"}).status_code == 403
    answer = home.host.delete(path, headers=as_host(call))
    assert answer.status_code == 200
    assert home.livekit.removed == [ravi["identity"]]
    assert refused(home, call, seat=ravi["seat"]) == (409, "out")
    # Not as somebody new either: the link they know is dead.
    assert refused(home, call) == (404, "over")
    # The others stay, also after a reload, and the host has a link for whoever is missing.
    assert looks(home, seat=meena["seat"])["state"] == "open"
    assert joins(home, call, "Meena", "te", seat=meena["seat"])["identity"] == meena["identity"]
    new = answer.json()["code"]
    assert joins(home, {"code": new}, "Kiran", "kn")["ai"] is True
    seen = home.host.get(f"/api/family/{call['id']}", headers=as_host(call)).json()
    assert seen["code"] == new
    assert [one["name"] for one in seen["people"]] == ["Meena", "Kiran"]


def test_an_old_token_doesnt_help_someone_who_was_taken_out(home):
    call = starts(home)
    ravi = joins(home, call)
    path = f"/api/family/{call['id']}/people/{ravi['identity']}"
    home.host.delete(path, headers=as_host(call))
    home.livekit.comes(ravi["token"])  # LiveKit itself still takes it
    seen = home.host.get(f"/api/family/{call['id']}", headers=as_host(call)).json()
    assert seen["people"] == []
    assert home.livekit.removed == [ravi["identity"]] * 2


def test_two_taken_out_at_once_both_stay_out(home):
    call = starts(home)
    both = [joins(home, call, name)["identity"] for name in ("Ravi", "Meena")]

    async def scenario():
        found = await calls.find_by_code(family.code_key("s" * 32, call["code"]))
        await asyncio.gather(*(routes.take_out(found, one) for one in both))

    asyncio.run(scenario())
    assert sorted(home.db.rows("family_calls")[0]["taken_out"]) == sorted(both)


def test_the_host_cant_take_themselves_out(home):
    call = starts(home)
    path = f"/api/family/{call['id']}/people/{family.HOST}"
    assert home.host.delete(path, headers=as_host(call)).status_code == 422


def test_the_host_ends_it_for_all(home):
    call = starts(home)
    ravi = joins(home, call)
    assert home.host.delete(f"/api/family/{call['id']}", headers=as_host(call)).status_code == 204
    assert home.livekit.rooms == {} and home.db.rows("family_calls") == []
    assert refused(home, call) == (404, "over")
    assert refused(home, call, seat=ravi["seat"]) == (404, "over")


def test_it_goes_with_the_hosts_account(home, monkeypatch):
    starts(home)
    home.db._remove("users", [home.user(home.host)])
    assert home.db.rows("family_calls") == []


# --- the AI


def test_the_ai_comes_once_two_languages_are_spoken(home):
    call = starts(home)
    assert joins(home, call, "Asha", "hi", host_key=call["host_key"])["ai"] is False
    assert joins(home, call, "Mohan", "hi")["ai"] is False
    assert home.livekit.sent_for == [] and "family" not in str(home.db.rows("usage"))
    assert joins(home, call, "Ravi", "ta")["ai"] is True
    assert joins(home, call, "Meena", "te")["ai"] is True
    [sent] = home.livekit.sent_for  # one for the whole family
    assert sent.room == family_room(call["id"])
    assert status(home, call).has_ai
    [used] = [one for one in home.db.rows("usage") if one["kind"] == "family"]
    assert (used["kind"], used["user_id"]) == ("family", home.user(home.host)["id"])


def test_a_burst_brings_only_one(home):
    call = starts(home)
    joins(home, call, "Asha", "hi")
    home.livekit.takes = 0.005

    async def scenario():
        given = [
            routes.Join(code=call["code"], name=f"P{n}", language="ta", agreed=True, adult=True)
            for n in range(8)
        ]
        return await asyncio.gather(*map(routes.join, given))

    assert all(one.ai for one in asyncio.run(scenario()))
    assert len(home.livekit.sent_for) == 1


def test_two_who_come_in_at_the_same_moment_still_get_it(home):
    """Neither was there when the other one asked. Their pages see it and ask."""
    call = starts(home)
    first = joins(home, call, "Asha", "hi", comes=False)
    second = joins(home, call, "Ravi", "ta", comes=False)
    assert not first["ai"] and not second["ai"]
    for one in (first, second):
        home.livekit.comes(one["token"])
    assert home.anyone.post("/api/family/ai", json={"seat": first["seat"]}).json() == {"ai": True}
    assert len(home.livekit.sent_for) == 1


def test_with_one_language_nobody_can_bring_it(home):
    call = starts(home)
    first = joins(home, call, "Asha", "hi")
    joins(home, call, "Mohan", "hi")
    assert home.anyone.post("/api/family/ai", json={"seat": first["seat"]}).json() == {"ai": False}
    assert home.livekit.sent_for == []


def test_without_a_free_place_they_talk_without_it(home):
    for n in range(limits.ACTIVE_CALLS):
        home.livekit.put(f"call-{n}", "companion")
    call = starts(home)
    joins(home, call, "Asha", "hi")
    assert joins(home, call)["ai"] is False
    assert status(home, call).note == FamilyNote.NO_PLACE
    assert home.livekit.sent_for == [] and "family" not in str(home.db.rows("usage"))
    # Whoever comes in later tries again.
    home.livekit.rooms.pop("call-0")
    assert joins(home, call, "Meena", "te")["ai"] is True


def test_people_who_try_the_app_never_stand_in_its_way(home, monkeypatch):
    monkeypatch.setenv("TRIAL_PERCENT_OF_PLACES", "50")
    for n in range(limits.trial_places()):
        home.livekit.put(f"call-{n}", "companion", trial=True)
    call = starts(home)
    joins(home, call, "Asha", "hi")
    assert joins(home, call)["ai"] is True


def test_its_place_counts_for_every_other_call(home):
    call = starts(home)
    joins(home, call, "Asha", "hi")
    joins(home, call)
    room = home.livekit.rooms[family_room(call["id"])]
    from elefonto.api import places

    assert places.has_ai(room) and places.taken([room]) == (1, 0)
    room.metadata = FamilyStatus(note=FamilyNote.REST).dump()
    assert not places.has_ai(room)
    # If the AI breaks down and says nothing, its place is free again after a while.
    room.metadata = FamilyStatus(ai=True, until=time.time() - 1).dump()
    assert not places.has_ai(room)


def test_an_ordinary_call_still_finds_its_place_beside_a_family(world, monkeypatch):
    """The family's metadata has other fields, and once they broke the count for everyone."""
    from uuid import uuid4

    from elefonto.api import places

    until = time.time() + 60
    world.livekit.put("family-1", None, 5)
    world.livekit.rooms["family-1"].metadata = FamilyStatus(ai=True, until=until).dump()
    assert asyncio.run(places.open_room(uuid4())) is True
    monkeypatch.setenv("AI_CALLS_AT_ONCE", "2")
    with pytest.raises(Exception, match="busy"):
        asyncio.run(places.open_room(uuid4()))


def test_an_ai_that_broke_down_is_sent_for_again(home):
    call = starts(home)
    first = joins(home, call, "Asha", "hi")
    joins(home, call)

    def asks():
        return home.anyone.post("/api/family/ai", json={"seat": first["seat"]}).json()["ai"]

    assert asks() and len(home.livekit.sent_for) == 1  # it may be on its way
    row = home.db.rows("family_calls")[0]
    row["ai_since"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    agent = livekit.ParticipantInfo(identity="agent-1", kind=livekit.ParticipantInfo.Kind.AGENT)
    home.livekit.family[family_room(call["id"])].append(agent)
    assert asks() and len(home.livekit.sent_for) == 1
    assert looks(home, code=call["code"])["people"] == 2  # it is none of them
    home.livekit.family[family_room(call["id"])].remove(agent)
    for n in range(limits.ACTIVE_CALLS - 1):  # its own old place doesn't stand in its way
        home.livekit.put(f"call-{n}", "companion")
    assert asks() and len(home.livekit.sent_for) == 2


@pytest.mark.parametrize("note", [FamilyNote.STOPPED, FamilyNote.REST])
def test_sent_away_it_stays_away_until_everyone_has_gone(home, note):
    call = starts(home)
    first = joins(home, call, "Asha", "hi")
    joins(home, call)
    home.livekit.rooms[family_room(call["id"])].metadata = FamilyStatus(note=note).dump()
    assert joins(home, call, "Meena", "te")["ai"] is False
    assert home.anyone.post("/api/family/ai", json={"seat": first["seat"]}).json() == {"ai": False}
    # The same link in the evening, when nobody of them is there any more.
    home.livekit.family.clear()
    joins(home, call, "Asha", "hi")
    assert joins(home, call)["ai"] is True


def test_only_the_host_can_bring_it_back_after_a_stop(home):
    call = starts(home)
    host = joins(home, call, "Asha", "hi", host_key=call["host_key"])
    ravi = joins(home, call)
    room = home.livekit.rooms[family_room(call["id"])]
    room.metadata = FamilyStatus(note=FamilyNote.STOPPED).dump()

    def asks(one, **more):
        return home.anyone.post("/api/family/ai", json={"seat": one["seat"]} | more).json()["ai"]

    assert not asks(ravi) and not asks(ravi, again=True) and not asks(host)
    assert asks(host, again=True)
    assert len(home.livekit.sent_for) == 2
    room.metadata = FamilyStatus(
        note=FamilyNote.REST
    ).dump()  # its time is used up, for the host too
    assert not asks(host, again=True)


def test_the_ai_can_come_back_after_everyone_spoke_the_same(home):
    call = starts(home)
    joins(home, call, "Asha", "hi")
    joins(home, call)
    room = home.livekit.rooms[family_room(call["id"])]
    room.metadata = FamilyStatus(note=FamilyNote.ONE_LANGUAGE).dump()
    assert joins(home, call, "Meena", "te")["ai"] is True
    assert len(home.livekit.sent_for) == 2


def day_is_used_up(home) -> None:
    home.db._add("daily_limits", {"whose": "everyone", "rupees": 0}, "", {"on_conflict": "whose"})
    budget.forget()


def test_when_the_days_money_is_used_up_they_talk_without_it(home):
    call = starts(home)
    day_is_used_up(home)
    answer = home.host.post("/api/family", json={"language": "hi"})
    assert (answer.status_code, answer.json()["detail"]) == (429, "day_limit")
    joins(home, call, "Asha", "hi")
    assert joins(home, call)["ai"] is False
    assert not home.livekit.sent_for and status(home, call).note == FamilyNote.NO_PLACE


@pytest.mark.parametrize(("minutes", "comes"), [(20, True), (45, False)])
def test_a_talk_it_was_translating_is_not_cut_off_by_the_days_money(home, minutes, comes):
    call = starts(home)
    joins(home, call, "Asha", "hi")
    joins(home, call)
    room = home.livekit.rooms[family_room(call["id"])]
    room.metadata = FamilyStatus(note=FamilyNote.ONE_LANGUAGE).dump()
    [row] = home.db.rows("family_calls")
    row["ai_since"] = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
    day_is_used_up(home)
    assert joins(home, call, "Meena", "te")["ai"] is comes
    assert len(home.livekit.sent_for) == 1 + comes


def test_if_the_ai_cant_be_sent_for_they_still_get_in(home, monkeypatch):
    call = starts(home)
    joins(home, call, "Asha", "hi")

    async def down(_wanted):
        raise TimeoutError

    monkeypatch.setattr(home.livekit, "create_dispatch", down)
    livekit.LiveKitAPI.agent_dispatch.create_dispatch = down
    assert joins(home, call)["ai"] is False
    assert not status(home, call).has_ai


def test_without_the_database_nobody_gets_in(home, monkeypatch):
    call = starts(home)

    async def down(*_args, **_more):
        raise store.StoreError("down")

    monkeypatch.setattr(store, "_send", down)
    sent = YES | {"code": call["code"], "name": "Ravi", "language": "ta"}
    assert home.anyone.post("/api/family/join", json=sent).status_code == 503
