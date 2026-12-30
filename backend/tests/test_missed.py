"""One missed call to our number: refused at once, and the user is told who rang. All made up."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import quote_plus, urlencode

import pytest

from elefonto import notify, push, rings, store
from elefonto.api import app as module
from elefonto.api import missed as routes
from elefonto.core import incoming, missed
from elefonto.core.language import Language

from .world import ALWAYS, NEVER

SECRET = "m" * 32
HASHING = "p" * 32
OURS = "+915550000001"
MAMMI = "+915550012345"
STRANGER = "+915550099999"
KEY = incoming.phone_key(MAMMI, HASHING)
PATH = "/api/line/missed/"
SETTINGS = {
    "LINE_USER_ID": "1",
    "LINE_HOOK_SECRET": "h" * 32,
    "LINE_WEBHOOK_SECRET": "w" * 32,
    "PHONE_KEY_SECRET": HASHING,
    "MISSED_CALLS": "1",
    "MISSED_NUMBER": OURS,
    "MISSED_SECRET": SECRET,
}


@pytest.fixture
def home(world, monkeypatch):
    """Mammi is on Meera's list. Meera is the owner, and has a phone with the app."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(routes, "gate", missed.Gate())
    world.shown = []

    async def show(phones, notice):
        world.shown.append(notice)
        return [push.Sent.YES] * len(phones)

    monkeypatch.setattr(push, "show", show)
    world.meera = world.account("Meera", is_owner=True)
    world.phone(world.meera)
    world.mammi = on_list(world, world.meera)
    world.told.clear()
    return world


def on_list(world, client, name="Mammi", **values) -> dict:
    return world.person(client, name, phone_key=KEY, phone_ending="2345", **values)


def ring(home, phone=MAMMI, *, secret=SECRET, **sent):
    """As the provider asks. The test client waits for what comes after the answer."""
    body = {"From": phone, "To": OURS, "CallUUID": "a-call", "Direction": "inbound"} | sent
    return refused(home.browser().post(PATH + secret, data=body))


def refused(answer):
    assert answer.status_code == 200 and answer.text == missed.REFUSED
    assert answer.headers["content-type"].startswith("application/xml")
    return answer


def again(home, monkeypatch):
    """As if ten seconds had gone by."""
    monkeypatch.setattr(routes, "gate", missed.Gate())


def rows(home) -> list[dict]:
    return home.db.rows("missed_calls")


def told(home) -> list[tuple[str, str]]:
    return [(name, note["kind"]) for name, note, _ in home.told]


def listed(client) -> list[dict]:
    answer = client.get("/api/missed-calls")
    assert answer.status_code == 200, answer.text
    return answer.json()["calls"]


# --- one ring


def test_the_call_is_refused_before_anyone_picks_up():
    assert "<Response><Hangup reason=" in missed.REFUSED  # first and alone, or it would be answered


def test_the_user_is_told_and_today_has_it(home):
    ring(home)
    [(name, note, _)] = home.told
    page = f"/people/{home.mammi['id']}"
    assert (name, note["kind"], note["name"], note["open"]) == ("Meera", "missed", "Mammi", page)
    [notice] = home.shown
    assert (notice.title, notice.body) == ("Mammi", rings.MISSED[Language.ENGLISH])
    assert notice.opens == page and not home.pushed  # a line on their phone, never a ring
    answer = home.meera.get("/api/missed-calls").json()
    [call] = answer["calls"]
    assert answer["number"] == OURS and set(call) == {"id", "person_id", "name", "at"}
    assert (call["person_id"], call["name"]) == (home.mammi["id"], "Mammi")


def test_the_number_is_kept_nowhere(home, caplog):
    caplog.set_level(logging.DEBUG)
    ring(home)
    ring(home, STRANGER)
    ring(home, "hidden")
    kept = json.dumps([rows(home), home.told, [repr(one) for one in home.shown]])
    for phone in (MAMMI, STRANGER):
        assert phone[-10:] not in kept + caplog.text and phone[-4:] not in kept
    ours = [each.getMessage() for each in caplog.records if each.name.startswith("elefonto")]
    assert SECRET not in "".join(ours)
    assert set(rows(home)[0]) == {"id", "user_id", "person_id", "at", "told_at"}


def test_every_language_has_its_line():
    assert set(rings.MISSED) == set(Language)


@pytest.mark.parametrize(
    "body",
    [
        urlencode({"From": MAMMI, "To": OURS}),
        f"To=1&From={MAMMI}",  # the plus left as it is, which a form reads as a space
        "From=915550012345&CallStatus=ringing",
        "From=05550012345",
        "From=5550012345",
        json.dumps({"From": MAMMI, "To": OURS}),
        json.dumps({"From": 915550012345}),
    ],
)
def test_the_caller_is_known_however_the_number_is_sent(body):
    assert missed.phone_in(body.encode()) == MAMMI


def test_a_number_of_another_country_needs_no_plus():
    assert missed.phone_in(b"From=99955500123") == "+99955500123"


# --- whatever goes wrong, the answer is the same


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"\xff\xfe",
        b"{",
        b"[]",
        b"{" * 5000,
        b'{"a":' * 1500,
        b'{"From": null}',
        b'{"From": {"a": 1}}',
        b"From=anonymous",
        b"From=" + quote_plus(MAMMI).encode() + b"&x=" + b"y" * missed.LARGEST,
    ],
)
def test_nonsense_is_refused_like_every_call(home, body):
    home.db.log.clear()
    refused(home.browser().post(PATH + SECRET, content=body))
    assert not home.db.log and not home.told


@pytest.mark.parametrize("secret", ["m" * 31, "M" * 32, "é", "x"])
def test_with_a_wrong_secret_nothing_is_done(home, secret):
    home.db.log.clear()
    ring(home, secret=secret)
    assert not home.db.log and not rows(home) and not home.told


def test_with_get_the_number_in_the_address_is_never_read(home):
    home.db.log.clear()
    refused(home.browser().get(f"{PATH}{SECRET}", params={"From": MAMMI}))
    assert not home.db.log and not home.told


@pytest.mark.parametrize(
    "off",
    [
        {"MISSED_CALLS": ""},
        {"MISSED_NUMBER": ""},
        {"MISSED_SECRET": ""},
        {"MISSED_SECRET": "short"},
        {"PHONE_KEY_SECRET": ""},
    ],
)
def test_without_the_settings_nothing_is_there(home, monkeypatch, off):
    ring(home)
    home.told.clear()
    for name, value in off.items():
        monkeypatch.setenv(name, value)
    again(home, monkeypatch)
    home.db.log.clear()
    ring(home, secret=off.get("MISSED_SECRET") or SECRET)
    assert home.meera.get("/api/missed-calls").json() == {"number": None, "calls": []}
    assert home.meera.delete(f"/api/missed-calls/{rows(home)[0]['id']}").status_code == 404
    assert not home.told and not [one for one in home.db.log if "missed" in one[1]]


def test_before_the_migration_it_is_off(home):
    home.db.missing.add("missed_calls")
    ring(home)
    assert listed(home.meera) == [] and not home.told
    assert not home.db.rows("faults")


def test_the_call_is_refused_without_a_database(home, monkeypatch, caplog):
    async def down(method, table, **_):
        raise store.StoreError(f"{method} {table}")

    monkeypatch.setattr(store, "_send", down)
    ring(home)
    assert "a missed call wasn't noted" in caplog.text and not home.told


def test_the_answer_waits_for_nothing(home, monkeypatch):
    """The database is asked only once the answer is out."""
    order = []

    async def note(_key):
        order.append("looked up")

    monkeypatch.setattr(routes, "note", note)
    body = urlencode({"From": MAMMI}).encode()
    scope = {
        "type": "http",
        "method": "POST",
        "path": PATH + SECRET,
        "raw_path": (PATH + SECRET).encode(),
        "query_string": b"",
        "headers": [],
        "http_version": "1.1",
        "scheme": "https",
        "server": ("example.test", 443),
        "client": ("127.0.0.1", 1),
        "root_path": "",
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        order.append(message["type"])

    asyncio.run(module.app(scope, receive, send))
    assert order == ["http.response.start", "http.response.body", "looked up"]


def test_a_body_that_never_ends_holds_up_nobody(monkeypatch):
    monkeypatch.setattr(routes, "READ_WITHIN", 0.01)

    class Slow:
        async def stream(self):
            yield b"From="
            await asyncio.sleep(60)

    assert asyncio.run(routes._who(Slow())) is None


# --- whose list


def test_someone_on_no_list_leaves_no_trace(home):
    before = {name: len(found) for name, found in home.db.tables.items()}
    ring(home, STRANGER)
    after = {name: len(found) for name, found in home.db.tables.items() if found}
    assert after == {name: count for name, count in before.items() if count}
    assert not home.told and not home.shown


def test_someone_on_two_lists_is_told_to_both(home):
    tara = home.account("Tara", phone_access=True, language="hi")
    aai = on_list(home, tara, "Aai")
    ring(home)
    assert sorted(told(home)) == [("Meera", "missed"), ("Tara", "missed")]
    assert [each["name"] for each in listed(home.meera)] == ["Mammi"]
    assert [(each["name"], each["person_id"]) for each in listed(tara)] == [("Aai", aai["id"])]


def test_only_accounts_that_the_owner_named_are_told(home):
    on_list(home, other := home.account("Tara"))
    ending = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    on_list(home, home.account("Judge", phone_access=True, expires_at=ending))
    ring(home)
    assert told(home) == [("Meera", "missed")] and len(rows(home)) == 1
    assert other.get("/api/missed-calls").json() == {"number": None, "calls": []}


def test_one_list_that_fails_keeps_nothing_from_the_other(home, monkeypatch):
    on_list(home, home.account("Tara", phone_access=True), "Aai")
    read, first = routes.my_hours.read, home.user(home.meera)["id"]

    async def sometimes(user_id):
        if user_id == first:
            raise store.StoreError("down")
        return await read(user_id)

    monkeypatch.setattr(routes.my_hours, "read", sometimes)
    ring(home)
    assert told(home) == [("Tara", "missed")] and len(listed(home.meera)) == 1


def test_another_account_can_neither_read_nor_delete_it(home):
    tara = home.account("Tara", phone_access=True)
    ring(home)
    [call] = listed(home.meera)
    assert listed(tara) == []
    assert tara.delete(f"/api/missed-calls/{call['id']}").status_code == 204
    assert listed(home.meera) == [call]


# --- when the user is told


def test_outside_their_hours_it_is_only_on_today(home, monkeypatch):
    home.user(home.meera)["ring_hours"] = NEVER
    ring(home)
    assert not home.told and not home.shown and len(listed(home.meera)) == 1
    # And what came at night takes nothing from the first call of the morning.
    home.user(home.meera)["ring_hours"] = ALWAYS
    again(home, monkeypatch)
    ring(home)
    assert told(home) == [("Meera", "missed")]


def test_they_are_told_once_in_ten_minutes(home, monkeypatch):
    ring(home)
    first = rows(home)[0]["at"]
    for _ in range(3):
        again(home, monkeypatch)
        ring(home)
    assert len(home.told) == 1 and len(rows(home)) == 1
    assert rows(home)[0]["at"] > first  # its time moves on
    rows(home)[0]["told_at"] = (datetime.now(UTC) - timedelta(minutes=11)).isoformat()
    again(home, monkeypatch)
    ring(home)
    assert len(home.told) == 2
    assert home.told[0][1]["tag"] == home.told[1][1]["tag"]  # and takes the place of the first


def test_someone_who_asked_not_to_be_called_may_still_ring(home):
    home.mammi["stopped_at"] = datetime.now(UTC).isoformat()
    ring(home)
    assert told(home) == [("Meera", "missed")] and len(listed(home.meera)) == 1
    assert home.mammi["stopped_at"]  # it lifts nothing


def test_nothing_rings_back(home):
    before = len(home.db.rows("calls"))  # the samples
    ring(home)
    assert len(home.db.rows("calls")) == before and not home.pushed
    assert not home.db.rows("phone_rings")


# --- how long it stays


def test_it_goes_once_they_have_talked(home):
    ring(home)
    asyncio.run(store.they_talked(home.mammi["id"]))
    assert listed(home.meera) == []


def test_it_goes_when_the_user_presses_it_away(home):
    ring(home)
    [call] = listed(home.meera)
    assert home.meera.delete(f"/api/missed-calls/{call['id']}").status_code == 204
    assert not rows(home)


def test_it_goes_after_two_days(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "secret")
    ring(home)
    rows(home)[0]["at"] = (datetime.now(UTC) - timedelta(days=2, minutes=1)).isoformat()
    assert listed(home.meera) == []
    clean = {"Authorization": "Bearer secret"}
    assert home.browser().get("/api/clean-up", headers=clean).status_code == 200
    assert not rows(home)


def test_the_clean_up_gets_by_without_the_migration(home):
    home.db.missing.add("missed_calls")
    asyncio.run(routes.missed.forget_old())


def test_it_goes_with_the_person(home):
    ring(home)
    assert home.meera.delete(f"/api/people/{home.mammi['id']}").status_code == 204
    assert not rows(home)


def test_switched_off_by_the_owner_nothing_new_comes(home, monkeypatch):
    ring(home)
    home.told.clear()
    sent = {"feature": "missed_calls", "on": False}
    assert home.meera.put("/api/admin/feature", json=sent).status_code < 300
    again(home, monkeypatch)
    at = rows(home)[0]["at"]
    ring(home)
    assert not home.told and rows(home)[0]["at"] == at
    answer = home.meera.get("/api/missed-calls").json()
    assert answer["number"] is None and len(answer["calls"]) == 1  # what came can still be read
    home.meera.delete(f"/api/missed-calls/{answer['calls'][0]['id']}")
    assert not rows(home)


# --- a flood


def test_a_number_that_rings_a_hundred_times_costs_one_look(home):
    home.db.log.clear()
    for _ in range(100):
        ring(home)
    looks = [table for method, table in home.db.log if method == "GET" and table == "people"]
    assert len(looks) == 1 and len(rows(home)) == 1 and len(home.told) == 1


def test_thousands_of_numbers_are_looked_up_only_up_to_a_limit(home):
    home.db.log.clear()
    for n in range(300):
        ring(home, f"+91555001{n:04}")
    assert len([one for one in home.db.log if one[1] == "people"]) == missed.A_MINUTE
    assert not rows(home)


def test_the_gate_opens_again():
    gate = missed.Gate()
    assert gate.lets_in("a", 0) and not gate.lets_in("a", 9.9) and gate.lets_in("a", 10)
    assert sum(gate.lets_in(str(n), 11) for n in range(100)) == missed.A_MINUTE - 2
    assert not gate.lets_in("new", 59) and gate.lets_in("new", 71)
    assert len(gate._lately) == 1  # and it keeps nothing for longer


def test_the_kind_has_its_own_name():
    assert notify.Kind.MISSED == "missed"
