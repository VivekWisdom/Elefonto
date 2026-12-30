"""What can go wrong when a number is linked to another account: a call that is going on, an alert
that reaches nobody, Join, and the way back. And what the log says when a change fails.

All people, emails and numbers are made up."""

import asyncio
import logging
import re
import time
from datetime import UTC, datetime, timedelta

import pytest

from elefonto import faults, notify, phone_line, store, switches
from elefonto.api import live as going_on
from elefonto.core import incoming
from elefonto.core.flow import Event
from elefonto.stores import admin as kept
from elefonto.stores import live

from .test_admin import (
    CODE,
    LOOKS,
    MEERA,
    TABLES,
    TARA,
    breaks,
    delete,
    first,
    just_finished,
    link,
    log,
    overview,
    send,
    wakes_up,
)
from .test_admin import home as admin_home  # noqa: F401
from .test_help import need_help
from .test_live import KEY, OTHER, ago, house, on_the_phone, press, rows, says  # noqa: F401
from .test_notify import HERE
from .test_phone_line import NUMBER, ask, deliver


@pytest.fixture
def home(admin_home, monkeypatch):  # noqa: F811
    """`heard` is what the check after a call finds in it."""
    admin_home.heard = set()

    async def said(_sarvam, _talk):
        if isinstance(admin_home.heard, Exception):
            raise admin_home.heard
        return admin_home.heard

    admin_home.ringing = {admin_home.kamla["id"]}
    monkeypatch.setattr(phone_line, "_said", said)
    monkeypatch.setattr(phone_line.voice, "client", lambda: None)
    return admin_home


def alerts(home) -> list[tuple[str, str]]:
    return [(name, sent["name"]) for name, sent, _ in home.told if sent["kind"] == "emergency"]


def counted(home) -> list[str]:
    return [row["kind"] for row in home.db.rows("faults")]


def long_ago(home) -> None:
    """The line was linked an hour ago."""
    for row in home.db.rows("service_settings"):
        row["changed_at"] = ago(hours=1)
    for row in log(home):
        row["at"] = ago(hours=1, seconds=1)
    switches.forget()


@pytest.fixture
def under_way(home):
    """Kamla rang while the line was Meera's, and is on Tara's list too. Now it is Tara's."""
    home.aai = home.person(home.other, "Aai", phone_key=KEY, phone_ending="1234")
    home.ringing.add(home.aai["id"])
    home.live_id = on_the_phone(home)
    home.greeted = {"mode": "chat", "user_name": "Meera"}  # what `on_the_phone` was told
    home.began = datetime.now(UTC).isoformat()
    assert link(home).status_code == 204
    home.told.clear()
    return home


def ends(home, **more) -> int:
    values = {"start_datetime": home.began, "final_agent_variables": home.greeted} | more
    return deliver(home.sarvam, just_finished(**values))


# --- a call that is going on while the line is linked


def nothing_saved(home) -> bool:
    real = [row for row in home.db.rows("calls") if row["person_id"] in home.ringing]
    return not (home.taken or home.db.rows("other_calls") or real)


def test_nothing_of_a_call_goes_to_an_account_that_got_the_line_during_it(under_way):
    assert ends(under_way) == 204
    assert nothing_saved(under_way) and not alerts(under_way)
    assert counted(under_way) == [faults.Fault.LINE]  # the owner hears that a message was lost
    # The next call is Tara's.
    began = {"start_datetime": datetime.now(UTC).isoformat()}
    told = {"final_agent_variables": ask(under_way.sarvam, NUMBER).json()}
    assert ends(under_way, interaction_id="call-2", **(began | told)) == 204
    assert under_way.taken == [("Tara", "Aai")]


@pytest.mark.parametrize(
    "less",
    [
        {"final_agent_variables": None},  # only the time is left
        {"start_datetime": None},  # only the name
        {"start_datetime": None, "final_agent_variables": None},
    ],
)
def test_also_when_the_finished_call_says_less(under_way, less):
    assert ends(under_way, **less) == 204
    assert nothing_saved(under_way)


def test_also_when_both_accounts_have_the_same_name(under_way):
    under_way.user(under_way.other)["name"] = "Meera"
    assert ends(under_way) == 204
    assert nothing_saved(under_way)


def test_also_when_the_time_seems_right_but_another_name_was_said(under_way):
    """The agent didn't hear from us and said the name it has, or our server knew an older link."""
    for told in ({"user_name": "Meera"}, {"user_name": "meera joshi", "mode": "chat"}):
        long_ago(under_way)
        now = datetime.now(UTC).isoformat()
        assert ends(under_way, start_datetime=now, final_agent_variables=told) == 204
        assert nothing_saved(under_way)


def test_an_emergency_in_such_a_call_alerts_the_one_it_was_for(under_way):
    under_way.heard = {Event.EMERGENCY}
    assert ends(under_way) == ends(under_way) == 204
    assert alerts(under_way) == [("Meera", "Kamla")]  # once, and nothing to Tara
    assert nothing_saved(under_way)


def test_a_stop_in_such_a_call_counts_for_the_one_it_was_for(under_way):
    under_way.heard = {Event.STOP}
    assert ends(under_way) == 204
    assert under_way.kamla["stop_heard_at"] and not under_way.aai.get("stop_heard_at")
    assert nothing_saved(under_way)


@pytest.mark.parametrize("heard", [{Event.EMERGENCY}, {Event.STOP}, phone_line.Unchecked()])
def test_if_that_account_is_gone_the_owner_hears_that_something_went_wrong(
    under_way, monkeypatch, caplog, heard
):
    caplog.set_level(logging.DEBUG)
    link(under_way)
    user_id = under_way.user(under_way.owner)["id"]
    real = store.find_user_by_id

    async def find(wanted):
        return None if wanted == user_id else await real(wanted)

    monkeypatch.setattr(store, "find_user_by_id", find)
    under_way.heard = heard
    assert ends(under_way) == 204
    assert counted(under_way) == [faults.Fault.LINE]
    assert not alerts(under_way) and nothing_saved(under_way) and NUMBER not in caplog.text


def test_a_call_for_help_during_it_alerts_both(under_way):
    """During the call nobody can tell when it began. A false alarm costs less than a miss."""
    assert need_help(under_way.sarvam).json() == {"ok": True}
    assert sorted(alerts(under_way)) == [("Meera", "Kamla"), ("Tara", "Aai")]
    under_way.heard = {Event.EMERGENCY}
    assert ends(under_way) == 204
    assert len(alerts(under_way)) == 2  # the check after the call finds that Meera knows


def test_later_a_call_for_help_alerts_only_the_one_with_the_line(under_way):
    long_ago(under_way)
    before = len([table for _, table in under_way.db.log if table == "admin_log"])
    assert need_help(under_way.sarvam).json() == {"ok": True}
    assert alerts(under_way) == [("Tara", "Aai")]
    # And nothing more is asked for it than before.
    assert len([table for _, table in under_way.db.log if table == "admin_log"]) == before


def test_a_log_that_cant_be_read_holds_up_no_call_for_help(under_way, monkeypatch):
    breaks(under_way, monkeypatch, "admin_log")
    assert need_help(under_way.sarvam).json() == {"ok": True}
    assert alerts(under_way) == [("Tara", "Aai"), ("Meera", "Kamla")]
    # A finished call waits until it is sure.
    assert ends(under_way) == 503 and nothing_saved(under_way)


def test_the_end_of_such_a_call_is_shown_to_the_one_who_saw_it_begin(under_way):
    assert ends(under_way) == 204
    [row] = [row for row in rows(under_way) if row["id"] == under_way.live_id]
    assert row["ended_at"]


def test_someone_who_changes_their_name_during_a_call_still_gets_it(home):
    """Nobody else had this line, on the page or on the server."""
    link(home)
    link(home, MEERA)
    long_ago(home)
    greeted = ask(home.sarvam, NUMBER).json()
    home.user(home.owner)["name"] = "Meenakshi"
    assert deliver(home.sarvam, just_finished(final_agent_variables=greeted)) == 204
    assert home.taken == [("Meenakshi", "Kamla")]


@pytest.mark.parametrize(
    "greeted",
    ["Tara", "TARA joshi", "तारा", "the user", "आपके दोस्त", "Tarini", "", None, 7],
)
def test_long_after_the_link_no_other_name_loses_a_message(under_way, greeted):
    """Neutral, in another script, none at all, or the one she had when it began."""
    long_ago(under_way)
    now = datetime.now(UTC).isoformat()
    told = {"user_name": greeted}
    assert ends(under_way, start_datetime=now, final_agent_variables=told) == 204
    assert under_way.taken == [("Tara", "Aai")] and not counted(under_way)


@pytest.mark.parametrize("greeted", ["Meera", "meera joshi", "मीरा"])
def test_only_the_name_of_an_earlier_account_does(under_way, caplog, greeted):
    caplog.set_level(logging.DEBUG)
    long_ago(under_way)
    now = datetime.now(UTC).isoformat()
    told = {"user_name": greeted}
    assert ends(under_way, start_datetime=now, final_agent_variables=told) == 204
    assert nothing_saved(under_way) and counted(under_way) == [faults.Fault.LINE]
    # A time or a random ID can have those four digits by chance.
    of_chance = r"\d{4}-\d\d-\d\dT[\d:.+]+|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|0x[0-9a-f]+"
    kept_of_it = re.sub(of_chance, "", str(under_way.db.rows("faults")) + caplog.text)
    assert not any(each in kept_of_it for each in (NUMBER, NUMBER[-4:], greeted))
    # Unless it is hers too.
    under_way.user(under_way.other)["name"] = "Meera"
    sent = {"start_datetime": now, "final_agent_variables": told, "interaction_id": "call-2"}
    assert ends(under_way, **sent) == 204 and under_way.taken == [("Meera", "Aai")]


def test_two_names_are_one_only_if_they_are_written_alike_or_in_two_alphabets():
    same = [("Meera Joshi", "meera"), ("Meera", "मीरा"), ("மீரா", "मीरा")]
    other = [("Meera", "Mira"), ("Thea", "the user"), ("Meera", ""), ("Meera", "?")]
    assert all(incoming.same_name(*each) for each in same)
    assert not any(incoming.same_name(*each) for each in other)


def test_an_account_that_had_the_line_before_the_last_one_counts_too(under_way):
    ids = [under_way.user(each)["id"] for each in (under_way.owner, under_way.other)]
    asha = under_way.account("Asha")
    under_way.db.rows("service_settings")[0]["user_id"] = under_way.user(asha)["id"]
    row = {"what": "line:first", "old_value": str(ids[1]), "at": ago(minutes=1)}
    under_way.db._add("admin_log", row, "", {})
    long_ago(under_way)
    for name, lost in (("Meera", 1), ("Tara", 2), ("Asha", 2), ("the user", 2)):
        told = {"user_name": name}
        now = datetime.now(UTC).isoformat()
        sent = {"start_datetime": now, "final_agent_variables": told, "interaction_id": name}
        assert ends(under_way, **sent) == 204
        assert len(counted(under_way)) == lost
    assert [who for who, _ in under_way.taken] == ["Asha", "Asha"]


@pytest.mark.parametrize(("minutes", "saved"), [(4, False), (6, True)])
def test_without_a_start_a_call_is_taken_for_the_longest_there_is(under_way, minutes, saved):
    """That is 5 minutes."""
    for row in under_way.db.rows("service_settings") + log(under_way):
        row["changed_at" if "changed_at" in row else "at"] = ago(minutes=minutes)
    switches.forget()
    told = {"user_name": "the user"}
    assert ends(under_way, start_datetime=None, final_agent_variables=told) == 204
    assert bool(under_way.taken) is saved and nothing_saved(under_way) is not saved
    assert counted(under_way) == ([] if saved else [faults.Fault.LINE])


@pytest.mark.parametrize("start", ["before", None])
@pytest.mark.parametrize("name", ["Tara", "तारा"])
def test_a_call_greeted_with_the_new_name_is_for_the_new_account(under_way, start, name):
    """Also right after the link, when its start says otherwise or is missing."""
    sent = {"start_datetime": start and under_way.began}
    sent["final_agent_variables"] = {"user_name": name}
    assert ends(under_way, **sent) == 204
    # As any other of its calls: `take` looks for a stop and an emergency.
    assert under_way.taken == [("Tara", "Aai")] and not counted(under_way)
    # Not if an earlier account has the same name: then nobody can tell.
    under_way.user(under_way.owner)["name"] = "Tara"
    under_way.heard = {Event.EMERGENCY}
    assert ends(under_way, interaction_id="call-2", **sent) == 204
    assert len(under_way.taken) == 1 and counted(under_way) == [faults.Fault.LINE]
    assert alerts(under_way) == [("Tara", "Kamla")]


def test_an_emergency_counts_for_the_earlier_account_also_with_a_neutral_name(under_way):
    under_way.heard = {Event.EMERGENCY}
    assert ends(under_way, final_agent_variables={"user_name": "the user"}) == 204
    assert alerts(under_way) == [("Meera", "Kamla")] and nothing_saved(under_way)


def test_a_line_that_was_never_linked_is_as_before(home):
    """Whatever the finished call says, and without asking for anything more."""
    for told in (None, {}, {"user_name": "Someone"}):
        home.taken.clear()
        sent = just_finished(interaction_id=str(told), final_agent_variables=told)
        assert deliver(home.sarvam, sent | {"start_datetime": None}) == 204
        assert home.taken == [("Meera", "Kamla")]
    assert ("GET", "admin_log") not in home.db.log


def test_who_had_the_line_is_read_from_the_log(home):
    at = datetime(2026, 12, 1, 12, tzinfo=UTC)
    changes = [(1, None, 1), (2, 1, 2), (3, 2, 3), (4, 3, 4)]  # minutes later, from, to
    for minutes, old, new in changes:
        row = {"what": "line:first", "old_value": old and str(old), "new_value": str(new)}
        home.db._add(
            "admin_log", row | {"at": (at + timedelta(minutes=minutes)).isoformat()}, "", {}
        )
    row = {"what": "failed:line:first", "old_value": "9", "new_value": "8", "at": at.isoformat()}
    home.db._add("admin_log", row, "", {})

    def had(since, until):
        between = (at + timedelta(minutes=each) for each in (since, until))
        return asyncio.run(kept.had_line("first", *between))

    assert had(1.5, 2.5) == [1, 2]
    assert had(2.5, 2.6) == [2]
    assert had(0, 10) == [1, 2, 3]
    assert had(5, 10) == []


def test_linking_it_again_to_the_same_account_changes_nothing(home):
    link(home)
    before = [dict(row) for row in home.db.rows("service_settings")]
    assert link(home).status_code == 204
    assert home.db.rows("service_settings") == before and len(log(home)) == 1


# --- Join rings a phone that is set at Sarvam


def test_there_is_no_join_for_another_account_than_the_one_on_the_server(home):
    """Or the caller would be put through to the phone of whoever had the line before."""
    assert first(home)["join"] is True and first(home)["join_elsewhere"] is False
    link(home)
    home.person(home.other, "Aai", phone_key=KEY, phone_ending="1234")
    page = on_the_phone(home)
    assert home.other.get(f"/api/live/{page}").json()["can_join"] is False
    for client in (home.owner, home.other):
        assert press(client, page) == 404
    rows(home)[-1]["join_pressed_at"] = live.store._now()  # as if they had
    wakes_up()
    assert says(home) == "no"
    assert first(home)["join"] is False and first(home)["join_elsewhere"] is True
    states = {one["feature"]: one["state"] for one in overview(home)["features"]}
    assert states["join"] == "on"  # it is set up, and has its switch
    link(home, MEERA)
    page = on_the_phone(home)
    assert press(home.owner, page) == 204 and says(home) == "yes"
    assert going_on.ANSWERS_WITHIN < 2


# --- an alert that reaches nobody


def looked(home, **sent) -> dict:
    return send(home.owner, "POST", "/line/look", sent or {"email": TARA}).json()


def test_before_linking_and_on_the_card_it_says_when_alerts_reach_nobody(home, monkeypatch):
    monkeypatch.setattr(notify, "public_key", lambda: "a key")
    assert looked(home)["reaches"] is False
    link(home)
    assert first(home)["reaches"] is False
    tara = home.user(home.other)["id"]
    home.db._add("browsers", {"user_id": tara} | HERE, "", {})
    assert looked(home)["reaches"] is first(home)["reaches"] is True
    monkeypatch.setattr(notify, "public_key", lambda: None)  # there are no notifications at all
    assert looked(home)["reaches"] is False
    home.phone(home.other)
    assert looked(home)["reaches"] is first(home)["reaches"] is True
    monkeypatch.setattr(notify.push, "services", dict)
    assert looked(home)["reaches"] is False


# --- back to the space without an email


def test_the_line_can_go_back_to_the_first_space(home, monkeypatch):
    assert overview(home)["first_space"] is False
    monkeypatch.setenv("OWNER_CODE", CODE)
    space = home.browser()
    space.post("/api/visit", json={"code": CODE})
    space.get("/api/me")
    [row] = [one for one in home.db.rows("users") if not one.get("auth_user_id")]
    row["name"] = "Baa"
    assert overview(home)["first_space"] is True
    found = looked(home, first_space=True)
    assert (found["id"], found["name"], found["email"]) == (row["id"], "Baa", None)
    sent = {"first_space": True, "id": found["id"]}
    assert send(home.owner, "PUT", "/line", sent | {"id": 1000}).json()["detail"] == "look_again"
    assert send(home.owner, "PUT", "/line", sent).status_code == 204
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Baa"
    assert overview(home)["first_space"] is False  # it has the line now
    assert send(space, "GET", "").json()["lines"][0]["yours"] is True
    for wrong in ({}, {"email": TARA, "first_space": True}, {"first_space": False}):
        assert send(home.owner, "POST", "/line/look", wrong).status_code == 422


def test_without_a_first_space_there_is_none_to_link(home):
    assert send(home.owner, "POST", "/line/look", {"first_space": True}).status_code == 404


# --- how long the agent waits


def slow(home, monkeypatch, seconds: float, *tables) -> None:
    real = home.db.send

    async def later(method, table, **request):
        if table in tables:
            await asyncio.sleep(seconds)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", later)


def test_once_the_link_has_answered_nobody_waits_for_the_rest(home, monkeypatch):
    link(home)
    wakes_up()
    slow(home, monkeypatch, 5, "users", "people")
    began = time.monotonic()
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Tara"
    assert time.monotonic() - began < 1


def test_a_line_that_was_never_linked_still_waits_for_them(home, monkeypatch):
    slow(home, monkeypatch, 0.05, "users", "people")
    assert ask(home.sarvam, NUMBER).json() == {"mode": "chat", "user_name": "Meera"}
    breaks(home, monkeypatch, "people")
    assert ask(home.sarvam, NUMBER).status_code == 503


# --- whose it is, on the page


def test_the_page_says_whose_the_number_is(home):
    assert first(home)["yours"] is True

    def listed():
        accounts = send(home.owner, "GET", "/accounts").json()["accounts"]
        return {one["name"]: one["has_line"] for one in accounts}

    assert listed() == {"Meera": True, "Tara": False}
    link(home)
    assert first(home)["yours"] is False
    assert listed() == {"Meera": False, "Tara": True}


def test_a_stranger_causes_one_read_and_no_more(home):
    for method, path, sent in LOOKS:
        switches.forget()
        before = len(home.db.log)
        assert send(home.other, method, path, sent).status_code == 404
        assert home.db.log[before:] == [("GET", "sessions")]


# --- two accounts with one email


def test_access_can_be_taken_from_both_accounts_with_one_email(home):
    two = home.account("Tara two", email=TARA)
    home.user(two)["email"] = TARA
    for client in (two, home.other):
        home.user(client)["phone_access"] = True
    sent = {"email": TARA, "allowed": False}
    assert home.owner.put("/api/access", json=sent).status_code == 204
    assert not home.user(two)["phone_access"] and not home.user(home.other)["phone_access"]
    written = [(row["about_user"], row["old_value"], row["new_value"]) for row in log(home)]
    ids = {home.user(client)["id"] for client in (two, home.other)}
    assert {each for each, *_ in written} == ids and len(written) == 2
    assert {tuple(rest) for _, *rest in written} == {("on", "off")}
    # Nobody could tell which one is meant to have it.
    answer = home.owner.put("/api/access", json=sent | {"allowed": True})
    assert (answer.status_code, answer.json()["detail"]) == (409, "two")
    assert not home.user(two)["phone_access"] and len(log(home)) == 2
    assert home.owner.put("/api/access", json=sent).status_code == 204  # nothing to take
    assert len(log(home)) == 2


# --- the log


FAILS = [
    ("line:first", "service_settings", lambda home: link(home)),
    (
        "feature:join",
        "service_settings",
        lambda home: send(home.owner, "PUT", "/feature", {"feature": "join", "on": False}),
    ),
    (
        "phone_access",
        "rpc/set_phone_access",
        lambda home: home.owner.put("/api/access", json={"email": TARA, "allowed": True}),
    ),
]


@pytest.mark.parametrize(("what", "table", "change"), FAILS)
def test_a_change_that_fails_after_its_line_gets_a_second_line(
    home, monkeypatch, what, table, change
):
    real = home.db.send

    async def broken(method, wanted, **request):
        if (method, wanted) == ("POST", table):
            raise store.StoreError("no")
        return await real(method, wanted, **request)

    monkeypatch.setattr(store, "_send", broken)
    assert change(home).status_code == 503
    first_, second = log(home)
    assert (first_["what"], second["what"]) == (what, f"failed:{what}")
    same = ("by_user", "about_user", "old_value", "new_value")
    assert [first_[each] for each in same] == [second[each] for each in same]
    shown = send(home.owner, "GET", "/log").json()
    assert [one["what"] for one in shown] == [f"failed:{what}", what]
    emails = {one[key] for one in shown for key in ("about", "new") if one[key]}
    assert TARA in emails or what == "feature:join"


def clean_up(home) -> None:
    headers = {"Authorization": "Bearer made-up"}
    assert home.browser().get("/api/clean-up", headers=headers).status_code == 200


def test_the_daily_clean_up_deletes_what_is_older_than_a_year(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "made-up")
    link(home)
    link(home, MEERA)
    log(home)[0]["at"] = ago(days=366)
    clean_up(home)
    [left] = log(home)
    assert left["new_value"] == str(home.user(home.owner)["id"])
    assert ("DELETE", "admin_log") not in home.db.log  # only by the function in the database


def test_before_the_migration_the_clean_up_finds_no_fault(home, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "made-up")
    home.db.missing |= TABLES
    clean_up(home)
    assert not counted(home)


def test_the_database_gives_no_way_to_delete_a_younger_line():
    from .test_admin import MIGRATION

    body = MIGRATION.split("create function public.forget_old_changes()")[1].split("$$;")[0]
    assert "security definer" in body and "set search_path = ''" in body
    assert body.count("delete from") == 1
    assert "where at < now() - interval '1 year';" in body
    function = "function public.forget_old_changes()"
    assert f"revoke execute on {function} from public, anon, authenticated;" in MIGRATION
    assert f"grant execute on {function} to service_role;" in MIGRATION


def test_after_the_linked_account_was_deleted_nothing_goes_back(home, monkeypatch):
    link(home)
    delete(home, home.other, monkeypatch)
    wakes_up()
    breaks(home, monkeypatch, "service_settings")
    assert ask(home.sarvam, NUMBER).status_code == 503
    assert deliver(home.sarvam, just_finished()) == 503
    assert nothing_saved(home) and need_help(home.sarvam).status_code == 503


def test_a_stranger_in_such_a_call_is_checked_too(under_way):
    under_way.heard = {Event.EMERGENCY}
    assert ends(under_way, user_phone_number=OTHER) == 204
    assert alerts(under_way) == [("Meera", None)] and nothing_saved(under_way)
