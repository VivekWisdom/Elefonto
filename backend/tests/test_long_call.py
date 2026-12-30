"""The long-call alert: who hears of it, how often, and what never leaves the phone."""

import json
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import push, rings, store, switches
from elefonto.config import ROOT
from elefonto.core import long_call
from elefonto.core.language import Language
from elefonto.stores.admin import Kept

from .world import NEVER, accept, connect, invite

PATH = "/api/long-calls"
ON_LONG = "/long-call#"


@pytest.fixture(autouse=True)
def lines(world, monkeypatch):
    """The feature is on. Returns the plain lines that Android phones were sent."""
    monkeypatch.setenv("LONG_CALLS", "1")
    shown = []

    async def show(tokens, notice):
        shown.append((tokens, notice))
        return [push.Sent.YES] * len(tokens)

    monkeypatch.setattr(push, "show", show)
    return shown


class Phone:
    """The phone of whoever is on the call, as the native part speaks."""

    def __init__(self, world, client, *people):
        answer = client.put(PATH, json={"people": [one["id"] for one in people]})
        assert answer.status_code == 200, answer.text
        self.browser = world.browser()  # without any cookie: the app is closed
        self.key = {"Authorization": f"Bearer {answer.json()['key']}"}

    def say(self, call, minutes, *, over=False, **more):
        word = {"call": str(call), "minutes": minutes, "over": over} | more
        return self.browser.post(f"{PATH}/word", json=word, headers=self.key)

    def fine(self, call):
        return self.browser.post(f"{PATH}/{call}/fine", headers=self.key)


@pytest.fixture
def parent(world, two):
    """Meera's phone watches, and Tara is told."""
    one, _, mine, _ = two
    return Phone(world, one, mine)


def kinds(world) -> list[tuple[str, str]]:
    return [(name, note["kind"]) for name, note, _ in world.told]


def ago(**since) -> str:
    return (datetime.now(UTC) - timedelta(**since)).isoformat()


def test_nothing_is_there_while_it_is_off(world, two, monkeypatch):
    one, _, mine, _ = two
    assert one.get("/api/me").json()["can_watch_calls"] is True
    monkeypatch.delenv("LONG_CALLS")
    assert one.get("/api/me").json()["can_watch_calls"] is False
    world.db.missing |= {"long_calls", "long_call_people", "long_call_watches", "long_calls_told"}
    for method, path in (
        ("GET", ""),
        ("PUT", ""),
        ("DELETE", ""),
        ("PUT", "/people"),
        ("POST", "/word"),
        ("POST", f"/{uuid4()}/fine"),
        ("GET", "/told"),
        ("GET", f"/told/{uuid4()}"),
    ):
        assert one.request(method, PATH + path, json={"people": [mine["id"]]}).status_code == 404


def test_one_alert_for_each_call_and_one_more(world, two, parent, lines):
    _, other, _, theirs = two
    world.phone(other)
    call = uuid4()
    first = parent.say(call, 20)
    assert first.json() == {"told": ["Didi"], "alerts": 1, "fine": False}
    # What Tara gets: the name she gave Meera, and nothing else about the call.
    [(name, note, waits)] = world.told
    assert name == "Tara" and waits == rings.LONG_CALL_WAITS
    assert note == {
        "kind": "long_call",
        "name": theirs["name"],
        "language": "en",
        "open": f"{ON_LONG}{call}",
        "tag": str(call),
    }
    [(_, line)] = lines
    assert (line.title, line.body) == (theirs["name"], rings.LONG_CALL[Language.ENGLISH])
    assert line.opens == f"{ON_LONG}{call}" and line.urgent

    # The phone didn't hear our answer, and says it again. Its owner still has to see the alert.
    assert parent.say(call, 21).json() == first.json()
    assert parent.say(call, 30).json()["alerts"] == 1
    assert len(world.told) == 1
    assert parent.say(call, 45).json()["alerts"] == 2
    assert parent.say(call, 46).json()["alerts"] == 2
    for minutes in (75, 105, 300):
        assert parent.say(call, minutes).json()["alerts"] == 2
    assert kinds(world) == [("Tara", "long_call")] * 2
    assert parent.say(call, 301, over=True).status_code == 200
    assert parent.say(call, 301, over=True).status_code == 200
    assert kinds(world)[2:] == [("Tara", "long_call_over")]
    assert len(world.db.rows("long_calls")) == 1
    assert not world.pushed  # nothing ever rings


def test_the_one_who_is_told_sees_how_long_and_no_more(world, two, parent):
    one, other, _, theirs = two
    call = uuid4()
    parent.say(call, 32)
    seen = {
        "id": str(call),
        "person_id": theirs["id"],
        "name": theirs["name"],
        "minutes": 32,
        "state": "on",
    }
    assert other.get(f"{PATH}/told/{call}").json() == seen
    assert other.get(f"{PATH}/told").json() == [seen]
    # Nobody else, and not even the one who is on the call by that way.
    stranger = world.account("Neha")
    for client in (stranger, one):
        assert client.get(f"{PATH}/told/{call}").status_code == 404
        assert client.get(f"{PATH}/told").json() == []
    parent.say(call, 39, over=True)
    assert other.get(f"{PATH}/told/{call}").json() == seen | {"minutes": 39, "state": "over"}
    assert other.get(f"{PATH}/told").json() == []


def test_a_phone_that_fell_silent_is_not_counted_on(world, two, parent):
    _, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    [row] = world.db.rows("long_calls")
    row |= {"started_at": ago(minutes=90), "heard_at": ago(minutes=60)}
    found = other.get(f"{PATH}/told/{call}").json()
    assert (found["state"], found["minutes"]) == ("unknown", 30)
    assert other.get(f"{PATH}/told").json() == []


def test_the_call_goes_on_after_a_short_break(world, two, parent):
    _, other, _, _ = two
    call = uuid4()
    parent.say(call, 25)
    parent.say(call, 26, over=True)
    parent.say(call, 28)
    assert other.get(f"{PATH}/told/{call}").json()["state"] == "on"
    assert kinds(world) == [("Tara", "long_call"), ("Tara", "long_call_over")]


def test_nothing_else_about_a_call_is_taken_or_kept(world, two, parent):
    call = uuid4()
    for more in ({"number": "+999000000001"}, {"app": "WhatsApp"}, {"name": "Someone"}):
        assert parent.say(call, 20, **more).status_code == 422
    for minutes in (0, 5, 18, 24 * 60 + 1):  # a short call is nobody's business
        assert parent.say(call, minutes).status_code == 422
    assert not world.db.rows("long_calls") and not world.told
    parent.say(call, 20)
    columns = {"id", "user_id", "started_at", "created_at", "heard_at"}
    assert set(world.db.rows("long_calls")[0]) == columns | {"again_at", "ended_at", "fine_at"}
    assert set(world.db.rows("long_calls_told")[0]) - {"id"} == {"call_id", "person_id"}
    # The rows in `usage` stay for good, so none may say that there was such a call.
    assert "long" not in json.dumps(world.db.rows("usage"))


@pytest.mark.parametrize("by", ["phone", "page"])
def test_i_am_fine_ends_it(world, two, parent, by):
    one, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    say = (lambda: parent.fine(call)) if by == "phone" else lambda: one.post(f"{PATH}/{call}/fine")
    assert say().status_code == 204
    assert say().status_code == 204
    assert parent.say(call, 45).json() == {"told": ["Didi"], "alerts": 1, "fine": True}
    parent.say(call, 50, over=True)
    assert kinds(world) == [("Tara", "long_call"), ("Tara", "long_call_fine")]
    assert other.get(f"{PATH}/told/{call}").json()["state"] == "fine"
    # From then on we hear nothing, so it isn't counted on.
    [row] = world.db.rows("long_calls")
    row |= {"started_at": ago(minutes=60), "heard_at": ago(minutes=40), "fine_at": ago(minutes=35)}
    assert other.get(f"{PATH}/told/{call}").json()["minutes"] == 25
    # The next call is another one.
    parent.say(uuid4(), 20)
    assert kinds(world)[-1] == ("Tara", "long_call")


def test_nobody_else_can_say_that_they_are_fine(world, two, parent):
    _, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    assert other.post(f"{PATH}/{call}/fine").status_code == 404
    assert world.browser().post(f"{PATH}/{call}/fine").status_code == 401
    wrong = {"Authorization": "Bearer made-up"}
    assert world.browser().post(f"{PATH}/{call}/fine", headers=wrong).status_code == 401
    assert kinds(world) == [("Tara", "long_call")]


def test_they_see_every_alert_themselves(world, two, parent):
    one, _, mine, _ = two
    call = uuid4()
    parent.say(call, 45)
    found = one.get(PATH).json()
    assert found["on"] is True
    assert found["people"] == [{"id": mine["id"], "name": "Didi", "told": True}]
    [alert] = found["alerts"]
    assert alert["told"] == ["Didi"] and alert["id"] == str(call)
    assert (alert["state"], alert["minutes"], alert["twice"]) == ("on", 45, False)


def test_at_night_it_is_a_line_and_never_a_ring(world, two, parent, lines):
    _, other, _, _ = two
    world.phone(other)
    day = parent.say(uuid4(), 20)
    world.user(other)["ring_hours"] = NEVER
    night = parent.say(uuid4(), 20)
    assert night.json() == day.json()  # nothing says that somebody's hours are over
    assert len(lines) == 2 and len(world.told) == 2
    assert not world.pushed


def end_it(world, two):
    one, _, mine, _ = two
    assert one.delete(f"/api/people/{mine['id']}/connection").status_code == 204


def they_end_it(world, two):
    _, other, _, theirs = two
    assert other.delete(f"/api/people/{theirs['id']}/connection").status_code == 204


def stop_heard(world, two):
    two[3]["stop_heard_at"] = store._now()


def a_child(world, two):
    two[2]["is_adult"] = False


def the_parent_is_a_child(world, two):
    two[3]["is_adult"] = False


def never_said_adult(world, two):
    world.user(two[0])["adult_said_at"] = None


@pytest.mark.parametrize(
    "ended", [end_it, they_end_it, stop_heard, a_child, the_parent_is_a_child, never_said_adult]
)
def test_an_ended_connection_a_stop_or_a_child_ends_it(world, two, parent, ended):
    call = uuid4()
    ended(world, two)
    assert parent.say(call, 20).json() == {"told": [], "alerts": 0, "fine": False}
    assert not world.told and not world.db.rows("long_calls")


def test_an_ended_connection_takes_an_open_alert_away(world, two, parent):
    _, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    end_it(world, two)
    assert other.get(f"{PATH}/told/{call}").status_code == 404
    parent.say(call, 45)
    parent.say(call, 50, over=True)
    parent.fine(call)
    assert kinds(world) == [("Tara", "long_call")]


def test_connecting_again_brings_no_old_choice_back(world, two, parent):
    one, other, mine, _ = two
    end_it(world, two)
    assert accept(other, invite(one, mine)).status_code == 200
    world.told.clear()
    assert one.get(PATH).json()["people"] == [{"id": mine["id"], "name": "Didi", "told": False}]
    assert parent.say(uuid4(), 20).json()["told"] == []
    assert one.put(f"{PATH}/people", json={"people": [mine["id"]]}).status_code == 204
    assert parent.say(uuid4(), 20).json()["told"] == ["Didi"]


def test_only_connected_people_can_be_chosen(world, two):
    one, other, mine, theirs = two
    alone = world.person(one, "Kamla", consent_at=store._now())
    for people in ([alone["id"]], [mine["id"], alone["id"]], [theirs["id"]], [], [1] * 6):
        assert one.put(PATH, json={"people": people}).status_code in (409, 422)
    assert not world.db.rows("long_call_watches")
    assert world.browser().put(PATH, json={"people": [mine["id"]]}).status_code == 401
    # Being told is somebody else's choice: nobody can make it for them.
    assert other.get(PATH).json()["on"] is False


def test_only_those_chosen_are_told(world, two):
    one, _, mine, _ = two
    third = world.account("Ravi")
    also, _ = connect(world, one, third)
    also["name"] = "Bhaiya"
    phone = Phone(world, one, mine)
    phone.say(uuid4(), 20)
    assert kinds(world) == [("Tara", "long_call")]
    one.put(f"{PATH}/people", json={"people": [also["id"], mine["id"]]})
    assert phone.say(uuid4(), 20).json()["told"] == ["Bhaiya", "Didi"]
    assert sorted(kinds(world)[1:]) == [("Ravi", "long_call"), ("Tara", "long_call")]


def test_a_broken_phone_cannot_flood_anyone(world, two, parent):
    world.user(two[0])["is_owner"] = True  # who has no other limits
    for _ in range(30):
        parent.say(uuid4(), 20)
    assert len(world.told) == long_call.MOST_A_DAY
    assert len(world.db.rows("long_calls")) == long_call.MOST_A_DAY
    for row in world.db.rows("long_calls"):
        row["created_at"] = ago(hours=25)
    assert parent.say(uuid4(), 20).json()["alerts"] == 1


def test_two_words_at_once_begin_one_call(world, two, parent, monkeypatch):
    """The second comes while the first is still being saved, so it finds no call yet."""
    call, find, once = uuid4(), long_call_store().find, []

    async def not_yet(user_id, call_id):
        if not once:
            once.append(1)
            parent.say(call, 20)
            return None
        return await find(user_id, call_id)

    monkeypatch.setattr(long_call_store(), "find", not_yet)
    parent.say(call, 20)
    assert len(world.db.rows("long_calls")) == 1
    assert kinds(world) == [("Tara", "long_call")]


def long_call_store():
    from elefonto.stores import long_call as kept

    return kept


def test_an_alert_that_broke_off_is_made_up_for(world, two, parent, monkeypatch):
    call, note = uuid4(), long_call_store().note_told

    async def down(*_):
        raise store.StoreError("down")

    monkeypatch.setattr(long_call_store(), "note_told", down)
    assert parent.say(call, 20).status_code >= 500  # so the phone says it again
    assert not world.told
    monkeypatch.setattr(long_call_store(), "note_told", note)
    assert parent.say(call, 21).json()["alerts"] == 1
    assert kinds(world) == [("Tara", "long_call")]


def test_an_alert_that_comes_after_the_call_says_so(world, two, parent):
    """Some networks have no internet during a call."""
    _, other, _, _ = two
    call = uuid4()
    assert parent.say(call, 55, over=True).json()["alerts"] == 1
    assert kinds(world) == [("Tara", "long_call_over")]
    assert other.get(f"{PATH}/told/{call}").json()["state"] == "over"


def test_switching_off_ends_it_at_once(world, two, parent):
    one, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    assert one.delete(PATH).status_code == 204
    assert one.get(PATH).json()["on"] is False
    assert parent.say(call, 45).status_code == 401
    assert parent.fine(call).status_code == 401
    assert other.get(f"{PATH}/told/{call}").status_code == 404
    assert not world.db.rows("long_calls") and not world.db.rows("long_calls_told")


def test_signing_out_on_that_phone_ends_it(world, parent):
    world.db._remove("sessions", world.db.rows("sessions")[:1])
    assert not world.db.rows("long_call_watches")
    assert parent.say(uuid4(), 20).status_code == 401


def test_a_new_phone_takes_over(world, two, parent):
    one, _, mine, _ = two
    newer = Phone(world, one, mine)
    assert parent.say(uuid4(), 20).status_code == 401
    assert newer.say(uuid4(), 20).json()["alerts"] == 1


def test_the_key_opens_nothing_else(world, two, parent):
    for path in ("/api/me", "/api/people", PATH, f"{PATH}/told", "/api/direct"):
        assert parent.browser.get(path, headers=parent.key).status_code == 401, path


def test_a_call_is_gone_after_a_day(world, two, parent, monkeypatch):
    one, other, _, _ = two
    call = uuid4()
    parent.say(call, 20)
    world.db.rows("long_calls")[0]["created_at"] = ago(hours=25)
    assert other.get(f"{PATH}/told/{call}").status_code == 404
    assert one.get(PATH).json()["alerts"] == []
    assert parent.fine(call).status_code == 404
    monkeypatch.setenv("CRON_SECRET", "made-up")
    answer = one.get("/api/clean-up", headers={"Authorization": "Bearer made-up"})
    assert answer.status_code == 200
    assert not world.db.rows("long_calls") and not world.db.rows("long_calls_told")


def test_the_clean_up_leaves_the_tables_alone_while_it_is_off(world, two, monkeypatch):
    monkeypatch.delenv("LONG_CALLS")
    monkeypatch.setenv("CRON_SECRET", "made-up")
    two[0].get("/api/clean-up", headers={"Authorization": "Bearer made-up"})
    assert not [table for _, table in world.db.log if table.startswith("long_call")]


def test_the_phone_counts_as_the_server_does():
    rule = ROOT / "mobile/modules/long-calls/android/src/main/java/app/longcalls/Rule.kt"
    found = dict(re.findall(r"const val (\w+) = (\d+) \* MINUTE", rule.read_text()))
    for name in ("FIRST", "AGAIN", "THEN"):
        assert int(found[name]) == getattr(long_call, name) / timedelta(minutes=1), name


def test_what_a_phone_shows_is_what_a_browser_shows():
    names = {
        "says": rings.LONG_CALL,
        "saysFine": rings.LONG_CALL_FINE,
        "saysOver": rings.LONG_CALL_OVER,
    }
    words = ROOT / "web/lib/words"
    for language in Language:
        for name, texts in names.items():
            if language in (Language.ENGLISH, Language.BENGALI):
                assert f'"{texts[language]}"' in (words / f"{language}.ts").read_text(), name
            else:
                flat = json.loads((words / "more" / f"{language}.json").read_text())
                assert flat[f"longCalls.{name}"] == texts[language], (language, name)


# --- switched off on the admin page


def paused(on=True):
    switches._heard(Kept(off=frozenset({"long_calls"} if on else ())))


def test_while_it_is_paused_no_new_alert_goes_out_and_nobody_can_switch_it_on(world, two, parent):
    one, _, mine, _ = two
    paused()
    assert parent.say(uuid4(), 20).json() == {"told": [], "alerts": 0, "fine": False}
    assert not world.told and not world.db.rows("long_calls")
    assert one.put(PATH, json={"people": [mine["id"]]}).status_code == 404
    # They read that it is paused, and what they chose stays.
    found = one.get(PATH).json()
    assert found["paused"] and found["on"] and [each["told"] for each in found["people"]] == [True]
    paused(False)
    assert not one.get(PATH).json()["paused"]
    assert parent.say(uuid4(), 20).json()["alerts"] == 1


def test_an_alert_that_went_out_before_the_pause_still_ends(world, parent):
    call = uuid4()
    parent.say(call, 20)
    paused()
    assert parent.say(call, 45).json()["alerts"] == 1  # but not a second one
    parent.say(call, 50, over=True)
    assert kinds(world) == [("Tara", "long_call"), ("Tara", "long_call_over")]


def test_the_phone_that_watches_has_the_switch_read_first(world, parent):
    """It has no sign-in of its own, so nothing else reads the switches for it."""
    world.db._add("service_settings", {"key": "feature:long_calls", "is_on": False}, "", {})
    switches.forget()
    assert parent.say(uuid4(), 20).json()["alerts"] == 0


def test_while_it_is_paused_it_can_still_be_switched_off(world, two, parent):
    paused()
    assert two[0].delete(PATH).status_code == 204
    assert two[0].get(PATH).json()["on"] is False
