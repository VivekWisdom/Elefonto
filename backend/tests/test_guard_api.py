"""The guard's page, who is told of a call, and a phone that rings for a stranger."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from elefonto import guarding, notify, rings, switches, usage
from elefonto.api import app as module
from elefonto.api import guard as page
from elefonto.core.guard import Heard, Outcome, Sign
from elefonto.core.language import Language
from elefonto.sarvam import guard as checker
from elefonto.stores import guard as calls
from elefonto.stores.admin import Kept

from .world import ALWAYS, NEVER, connect

STRANGER = "I've brought a parcel."


@pytest.fixture
def home(world, monkeypatch):
    """The parent has the guard, and a daughter with an account."""
    monkeypatch.setenv("GUARD", "1")
    home = world
    home.parent = world.account("Kamla", is_owner=True, ring_hours=ALWAYS, language="hi")
    home.daughter = world.account("Meera", ring_hours=ALWAYS)
    home.her, home.mother = connect(world, home.parent, home.daughter)
    home.mother["name"] = "Mammi"
    home.sent = []

    async def tell_the_ai(call_id, message):
        home.sent.append((call_id, message))

    async def show(tokens, notice):
        home.shown.append(notice)
        return [rings.push.Sent.YES] * len(tokens)

    home.shown = []
    monkeypatch.setattr(module, "tell_the_ai", tell_the_ai)
    monkeypatch.setattr(rings.push, "show", show)
    return home


def ring_it(home, **more) -> UUID:
    answer = home.parent.post("/api/guard/calls", json=more)
    assert answer.status_code == 200, answer.text
    return UUID(answer.json()["id"])


def tell_her(home, told=True):
    return home.parent.put(f"/api/guard/told/{home.her['id']}", json={"told": told})


def finish(home, call_id, **values):
    """As the worker does it."""
    report = {
        "outcome": Outcome.TURNED_AWAY,
        "signs": [Sign.CODE, Sign.THREAT],
        "worrying": True,
        "unchecked": False,
        "message": None,
    } | values

    async def work():
        found = await calls.find(call_id)
        await calls.save(call_id, ended_at=datetime.now(UTC).isoformat(), **report)
        await guarding.tell(found, report)

    asyncio.run(work())


# --- off


def test_without_its_setting_nothing_of_it_is_there(home, monkeypatch):
    monkeypatch.delenv("GUARD")
    home.db.missing = {"guard_calls"}  # and its table may be missing
    me = home.parent.get("/api/me").json()
    assert (me["can_guard"], me["sees_guard"]) == (False, False)
    for method, path, body in (
        ("GET", "", None),
        ("POST", "/calls", {}),
        ("POST", "/try", {"language": "en"}),
        ("GET", f"/calls/{uuid4()}", None),
        ("DELETE", f"/calls/{uuid4()}", None),
        ("PUT", f"/told/{home.her['id']}", {"told": True}),
    ):
        answer = home.parent.request(method, f"/api/guard{path}", json=body)
        assert answer.status_code == 404, path
    assert home.parent.get("/api/direct").json() == {"connected": True, "call": None}
    assert home.parent.get(f"/api/direct/{uuid4()}").status_code == 404
    assert not [table for table, _ in home.db.asked if table == "guard_calls"]


def test_only_the_owner_has_strangers_answered_for_now(home):
    assert home.parent.get("/api/me").json()["can_guard"] is True
    me = home.daughter.get("/api/me").json()
    assert (me["can_guard"], me["sees_guard"]) == (False, True)
    assert home.daughter.post("/api/guard/calls", json={}).status_code == 404
    assert home.daughter.post("/api/guard/try", json={"language": "en"}).status_code == 404
    told = {"told": True}
    assert home.daughter.put(f"/api/guard/told/{home.mother['id']}", json=told).status_code == 404
    assert home.browser().get("/api/guard").status_code == 401


# --- who is told


def test_nobody_is_told_until_the_parent_says_so(home):
    finish(home, ring_it(home))
    assert [name for name, *_ in home.told] == ["Kamla"]
    assert home.daughter.get("/api/guard").json()["calls"] == []


def test_the_family_is_told_with_the_name_they_use_and_has_a_copy_of_its_own(home):
    assert tell_her(home).status_code == 204
    finish(home, ring_it(home))
    told = {name: note for name, note, _ in home.told}
    assert set(told) == {"Kamla", "Meera"}
    assert (told["Kamla"]["name"], told["Meera"]["name"]) == (None, "Mammi")
    assert {note["kind"] for note in told.values()} == {"guard_away"}
    assert {note["open"] for note in told.values()} == {"/guard"}
    [hers] = home.daughter.get("/api/guard").json()["calls"]
    [mine] = home.parent.get("/api/guard").json()["calls"]
    assert (hers["name"], mine["name"]) == ("Mammi", None)
    assert hers["signs"] == mine["signs"] == ["code", "threat"]
    # Each deletes only their own.
    assert home.daughter.delete(f"/api/guard/calls/{mine['id']}").status_code == 204
    assert len(home.parent.get("/api/guard").json()["calls"]) == 1
    home.daughter.delete(f"/api/guard/calls/{hers['id']}")
    assert home.daughter.get("/api/guard").json()["calls"] == []


@pytest.mark.parametrize("how", ["no", "ended", "stopped", "child"])
def test_a_yes_that_no_longer_counts_tells_nobody(home, how):
    tell_her(home)
    if how == "no":
        tell_her(home, told=False)
    if how == "ended":  # and connected again: that is a new connection
        home.her["consent_at"] = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    if how == "stopped":
        home.mother["stopped_at"] = datetime.now(UTC).isoformat()
    if how == "child":
        home.her["is_adult"] = False
    finish(home, ring_it(home))
    assert [name for name, *_ in home.told] == ["Kamla"]


def test_only_someone_with_an_account_can_be_told(home):
    other = home.person(home.parent, "Geeta")
    assert home.parent.put(f"/api/guard/told/{other['id']}", json={"told": True}).status_code == 409
    assert [one["name"] for one in home.parent.get("/api/guard").json()["family"]] == ["Didi"]


@pytest.mark.parametrize(
    ("report", "kind"),
    [
        ({"outcome": Outcome.EMERGENCY}, "guard_danger"),
        ({"outcome": Outcome.TURNED_AWAY}, "guard_away"),
        ({"outcome": Outcome.MESSAGE, "worrying": True}, "guard_worry"),
        ({"outcome": Outcome.MESSAGE, "worrying": False}, "guard_message"),
        ({"outcome": Outcome.DONT_CALL, "worrying": False}, "guard_message"),
        ({"outcome": Outcome.HUNG_UP, "worrying": True}, "guard_worry"),
        ({"outcome": Outcome.HUNG_UP, "worrying": False}, None),
        ({"outcome": Outcome.PUT_THROUGH, "worrying": False}, None),
        ({"outcome": Outcome.WRONG_NUMBER, "worrying": False}, None),
    ],
)
def test_what_is_worth_a_notification(home, report, kind):
    tell_her(home)
    finish(home, ring_it(home), **report)
    assert {note["kind"] for _, note, _ in home.told} == ({kind} if kind else set())
    if kind is None:
        assert home.daughter.get("/api/guard").json()["calls"] == []


def test_no_phone_rings_for_what_a_stranger_says(home):
    """A line on the screen, in their language. Never a ring: numbers can be faked."""
    tell_her(home)
    home.phone(home.daughter)
    finish(home, ring_it(home), outcome=Outcome.EMERGENCY)
    assert home.pushed == []
    [notice] = home.shown
    assert notice.title == "Mammi"
    assert notice.body == rings.GUARD["guard_danger"][Language.ENGLISH]


def test_the_texts_for_phones_are_there_for_every_kind_and_language():
    assert set(rings.GUARD) == set(notify.FROM_GUARD)
    for texts in (rings.STRANGER, *rings.GUARD.values()):
        assert set(texts) == set(Language)


# --- the parent's phone rings


def ringing(home, message=STRANGER) -> UUID:
    call_id = ring_it(home)

    async def work():
        return await guarding.ring(await calls.find(call_id), message)

    assert asyncio.run(work()) is True
    return call_id


def test_the_parents_phone_rings_and_answering_leads_into_the_room(home):
    phone = home.phone(home.parent)
    call_id = ringing(home)
    [(_, ring)] = home.pushed
    assert (ring["kind"], ring["user_name"]) == ("direct", rings.STRANGER[Language.HINDI])
    assert STRANGER not in str(ring) + str(home.told)  # it shows on a locked screen
    shown = home.parent.get("/api/direct").json()["call"]
    assert shown == {
        "id": str(call_id),
        "name": rings.STRANGER[Language.HINDI],
        "person_id": None,
        "says": STRANGER,
    }
    at = f"/api/direct/{call_id}"
    client = home.browser()
    assert client.get(at, headers=phone).json() == {"state": "ringing"}
    assert client.post(f"{at}/answer", headers=phone).status_code == 200
    assert client.get(at, headers=phone).json() == {"state": "talking"}
    assert client.post(f"{at}/answer", headers=phone).status_code == 409  # another of their phones
    assert home.parent.get("/api/direct").json()["call"] is None


def test_nobody_else_can_answer_or_see_that_it_rings(home):
    call_id = ringing(home)
    assert home.daughter.get("/api/direct").json()["call"] is None
    for how in ("answer", "decline", "end", "join", "jumbo"):
        assert home.daughter.post(f"/api/direct/{call_id}/{how}").status_code == 404
    assert home.daughter.get(f"/api/guard/calls/{call_id}").status_code == 404


def test_not_now_goes_to_the_guard(home):
    call_id = ringing(home)
    assert home.parent.post(f"/api/direct/{call_id}/decline").status_code == 204
    assert home.sent == [(call_id, b"decline")]


def test_it_rings_only_in_the_hours_the_parent_chose(home):
    home.user(home.parent)["ring_hours"] = NEVER
    call_id = ring_it(home)

    async def work():
        return await guarding.ring(await calls.find(call_id), STRANGER)

    assert asyncio.run(work()) is False
    assert home.pushed == home.told == []
    assert home.parent.get("/api/direct").json()["call"] is None


def test_a_call_that_doesnt_ring_cant_be_answered(home):
    call_id = ring_it(home)
    assert home.parent.post(f"/api/direct/{call_id}/answer").status_code == 409


def test_how_a_call_goes_is_for_its_owner_only(home):
    call_id = ring_it(home, language="ta")
    found = home.parent.get(f"/api/guard/calls/{call_id}").json()
    assert (found["state"], found["rings"], found["steps"]) == ("waiting", False, [])
    [row] = home.db.rows("guard_calls")
    assert (row["language"], row["finds_language"]) == ("ta", False)
    ring_it(home)
    assert home.db.rows("guard_calls")[1]["finds_language"] is True


def test_old_calls_go(home):
    ring_it(home)
    home.db.rows("guard_calls")[0]["created_at"] = "2026-01-01T00:00:00+00:00"
    asyncio.run(calls.forget_old())
    assert home.db.rows("guard_calls") == []
    home.db.missing = {"guard_calls"}
    asyncio.run(calls.forget_old())  # before the migration


# --- typed


@pytest.fixture
def typed(home, monkeypatch):
    """What Prism finds is up to the test."""
    home.found = {}
    home.asked = []

    async def hear(_sarvam, said, language, **more):
        home.asked.append((said, more))
        usage.note(usage.Service.PRISM, {usage.Unit.TOKENS_IN: 1000})
        return Heard(said, **home.found)

    monkeypatch.setattr(checker, "hear", hear)
    monkeypatch.setattr(page.voice, "client", lambda: None)
    return home


def turn(home, call=None, **more):
    return home.parent.post("/api/guard/try", json={"language": "en", "call": call} | more)


def test_a_typed_call_shows_each_step_and_saves_nothing(typed):
    first = turn(typed).json()
    assert [one["line"] for one in first["says"]] == ["hello", "who_and_why"]
    typed.found = {"signs": {Sign.CODE: 0.9}, "rest": {"why": 0.9}}
    second = turn(typed, first["call"], said="Read me the code.").json()
    assert (second["why"], second["signs"]) == ("check_first", ["code"])
    typed.found = {"signs": {Sign.THREAT: 0.9, Sign.NO_CHECK: 0.9}}
    third = turn(typed, second["call"], said="No time for that.").json()
    assert (third["outcome"], third["message"]) == ("turned_away", None)
    assert typed.asked[1][1]["asked_to_check"] is True
    assert turn(typed, third["call"], said="Hello?").status_code == 409
    assert not typed.db.rows("guard_calls")
    assert typed.told == typed.pushed == []
    [cost] = [row for row in typed.db.rows("costs") if row["service"] == "prism"]
    assert (cost["feature"], cost["requests"]) == ("guard", 2)


def test_nobody_picks_up_in_a_typed_call(typed):
    typed.found = {"rest": {"why": 0.9, "errand": 0.9}}
    asked = turn(typed, turn(typed).json()["call"], said=STRANGER).json()
    assert [one["line"] for one in asked["says"]] == ["what_they_need"]
    rings_now = turn(typed, asked["call"], said="Only the gate opened.").json()
    assert rings_now["state"] == "ringing"
    after = turn(typed, rings_now["call"], nobody_came=True).json()
    assert (after["state"], after["why"]) == ("message", "nobody_came")


def test_nobody_can_change_what_was_found(typed):
    sealed = turn(typed).json()["call"]
    text, _, seal = sealed.partition(".")
    other_end = "1" if seal[-1] == "0" else "0"
    for wrong in (f"{text}x.{seal}", f"{text}.{seal[:-1]}{other_end}", "", "a.b"):
        assert turn(typed, wrong, said="Hello").status_code == 409, wrong
    other = typed.user(typed.daughter)
    other["is_owner"] = True  # and nobody can take up somebody else's
    sent = {"language": "en", "call": sealed, "said": "Hello"}
    assert typed.daughter.post("/api/guard/try", json=sent).status_code == 409


def test_a_typed_call_ends_after_an_hour(typed, monkeypatch):
    monkeypatch.setattr(page, "SEAL_LASTS", -1)
    assert turn(typed, turn(typed).json()["call"], said="Hello").status_code == 409


def test_both_ways_to_try_it_count(typed, monkeypatch):
    asked = []

    async def allow(kind, user, **_):
        asked.append(kind)

    monkeypatch.setattr(module, "allow", allow)
    turn(typed, turn(typed).json()["call"], said="Hello")
    ring_it(typed)
    assert asked == ["guard_turn", "guard"]


# --- switched off on the admin page


def test_switched_off_it_answers_nobody_new_and_what_it_did_stays(home):
    call_id = ring_it(home)
    finish(home, call_id)
    switches._heard(Kept(off=frozenset({"guard"})))
    assert home.parent.post("/api/guard/calls", json={}).status_code == 404
    assert home.parent.post("/api/guard/try", json={"language": "en"}).status_code == 404
    page = home.parent.get("/api/guard").json()
    assert page["may_try"] is False and [one["id"] for one in page["calls"]] == [str(call_id)]
    assert home.parent.get(f"/api/guard/calls/{call_id}").status_code == 200
    # Who is told stays the parent's own choice.
    assert page["family"] and tell_her(home, False).status_code == 204
    assert home.parent.delete(f"/api/guard/calls/{call_id}").status_code == 204
