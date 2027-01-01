"""The admin page: who gets in, what it may show, whose a line is, and what is written down first.

All people, emails and numbers are made up. The switches for features are in `test_switches.py`."""

import asyncio
import json
import logging
import os
import re
from datetime import UTC, datetime
from typing import get_args

import pytest
from fastapi.routing import APIRoute

from elefonto import phone_line, sign_in, store, switches
from elefonto.api import (
    access,
    admin,
    budget,
    costs,
    health,
    reports,
    test_steps,
    test_users,
    trust,
)
from elefonto.api import app as module
from elefonto.api import overview as first_numbers
from elefonto.config import ROOT
from elefonto.stores import admin as kept
from elefonto.stores import feedback

from .test_help import need_help
from .test_live import KEY, house, on_the_phone, press, says  # noqa: F401
from .test_phone_line import HOOK, NUMBER, SIGNING, ask, deliver, finished
from .test_two_lines import FIRST, HOOK_2, SECOND, SHARED, both, rung  # noqa: F401

MEERA, TARA = "meera@example.test", "tara@example.test"
# Of this page's migration.
TABLES = {"service_settings", "admin_log", "rpc/find_accounts", "rpc/forget_old_changes"}
# Of the one for costs, which is later. Without the first the second isn't there either.
LATER = {
    *("rpc/read_costs", "rpc/list_accounts", "rpc/read_account", "rpc/used_today"),
    "rpc/read_overview",
    *("rpc/read_feedback", "rpc/write_feedback", "rpc/answer_feedback"),
    *("rpc/my_replies", "rpc/read_replies"),
    "last_runs",
    *("daily_limits", "rpc/read_daily_limits", "rpc/news_of_daily_limit"),
}
MIGRATION = (ROOT / "supabase/migrations/20261228130000_admin.sql").read_text(encoding="utf-8")
CODE = "c" * 32

LOOKS = [
    ("GET", "", None),
    ("GET", "/accounts", None),
    ("GET", "/accounts?sort=cost&page=1", None),
    ("GET", "/accounts/2", None),
    ("GET", "/log", None),
    ("GET", "/costs", None),
    ("GET", "/overview", None),
    ("GET", "/health", None),
    ("GET", "/budget", None),
    ("GET", "/test-users", None),
    ("GET", "/testing", None),
    ("POST", "/accounts", {"email": TARA}),
    ("POST", "/line/look", {"email": TARA}),
]
CHANGES = [
    ("PUT", "/line", {"email": TARA, "id": 2}),
    ("PUT", "/feature", {"feature": "chat", "on": False}),
    ("PUT", "/accounts/2/deactivated", {"deactivated": True}),
    ("GET", "/reports", None),
    ("PUT", "/reports/1", {"done": True}),
    ("PUT", "/budget", {"everyone": 500, "each": 20}),
    ("POST", "/test-users", {"name": "ravi"}),
    ("DELETE", "/test-users/1", None),
    ("PUT", "/feedback/1", {"done": True, "reply": "Thank you"}),
]
NOTHING = [
    ("PUT", "/line", None),
    ("PUT", "/line", "{broken"),
    ("PUT", "/feature", {}),
    ("GET", "/feedback/1", None),
    ("GET", "/line", None),
    ("DELETE", "/budget", None),
    ("DELETE", "/log", None),
    ("PATCH", "/accounts", {"is_owner": True}),
    ("OPTIONS", "", None),
    ("POST", "", {}),
    ("GET", "/", None),
    ("GET", "/anything/else", None),
]


@pytest.fixture
def home(house):  # noqa: F811
    """Meera runs the app and has the line. Tara has an account like any other."""
    house.user(house.owner)["email"] = MEERA
    house.user(house.other)["email"] = TARA
    return house


def send(client, method, path, sent=None):
    body = {"content": sent} if isinstance(sent, str) else {"json": sent}
    return client.request(method, f"/api/admin{path}", **body)


def overview(home) -> dict:
    answer = send(home.owner, "GET", "")
    assert answer.status_code == 200, answer.text
    return answer.json()


def first(home) -> dict:
    return overview(home)["lines"][0]


def just_finished(**more) -> dict:
    """A call that began now, so after everything that was linked before."""
    return finished() | {"start_datetime": datetime.now(UTC).isoformat()} | more


def link(home, email=TARA, **more) -> int:
    found = send(home.owner, "POST", "/line/look", {"email": email})
    assert found.status_code == 200, found.text
    return send(home.owner, "PUT", "/line", {"email": email, "id": found.json()["id"]} | more)


def log(home) -> list[dict]:
    return home.db.rows("admin_log")


def wakes_up() -> None:
    """A server that has just started, and knows nothing yet."""
    switches.forget_everything()


# --- who gets in


@pytest.mark.parametrize(("method", "path", "sent"), LOOKS + CHANGES + NOTHING)
def test_everyone_else_gets_the_answer_of_a_missing_page(home, method, path, sent):
    visitor, marked = home.browser(), home.browser()
    visitor.post("/api/visit")
    # Marked as an owner by mistake, in a space without a sign-in that anyone can open.
    marked.post("/api/visit")
    home.db.rows("users")[-1]["is_owner"] = True
    for client in (home.other, visitor, marked, home.browser()):
        missing = client.request(method, "/api/no-such-page")
        answer = send(client, method, path, sent)
        assert (answer.status_code, answer.content) == (missing.status_code, missing.content)
        assert client.get("/api/me").json().get("sees_numbers") is not True
    assert not log(home) and not home.db.rows("service_settings")


@pytest.mark.parametrize(("method", "path", "sent"), NOTHING[3:])
def test_what_isnt_there_isnt_there_for_the_owner_either(home, method, path, sent):
    assert send(home.owner, method, path, sent).status_code == 404


def test_the_owner_gets_in_signed_in_or_with_their_code(home, monkeypatch):
    monkeypatch.setenv("OWNER_CODE", CODE)
    space = home.browser()
    assert space.post("/api/visit", json={"code": CODE}).status_code == 204
    for client in (home.owner, space):
        assert client.get("/api/me").json()["sees_numbers"] is True
        for method, path, sent in LOOKS:
            assert send(client, method, path, sent).status_code == 200


def test_nobody_can_make_anyone_an_admin_here(home):
    tara = home.user(home.other)["id"]
    for method, path, sent in (
        ("PUT", "/line", {"email": TARA, "id": tara, "is_owner": True}),
        ("PUT", "/feature", {"feature": "chat", "on": True, "is_owner": True}),
        ("PUT", "/feature", {"feature": "is_owner", "on": True}),
        ("POST", "/accounts", {"email": TARA, "is_owner": True}),
    ):
        assert send(home.owner, method, path, sent).status_code == 422
    link(home)
    home.owner.put("/api/access", json={"email": TARA, "allowed": True})
    assert home.user(home.other)["is_owner"] is False
    for path in (ROOT / "backend/src/elefonto").rglob("*.py"):
        found = re.findall(r"is_owner\W{1,4}(?:=|:) ?True", path.read_text(encoding="utf-8"))
        assert len(found) == (path.name == "store.py"), path  # the first space, with the code


# --- what it may show


ACCOUNT = {
    *("id", "name", "email", "since", "phone_access", "is_admin", "has_line"),
    "deactivated",
    *("last_used_on", "rupees", "spent_today"),
}
ACCOUNTS = {"total", *(f"accounts.{name}" for name in ACCOUNT)}
COSTS = {
    *("since", "today", "month", "lately", "days.day", "days.rupees"),
    *(
        f"{which}.{name}"
        for which in ("services", "features")
        for name in ("name", "rupees", "requests", "used.unit", "used.amount")
    ),
}
FIELDS = {
    ("GET", "/api/admin/costs"): {
        *COSTS,
        *("ready", "prices_of", "nobodys"),
        *("most.id", "most.name", "most.email", "most.rupees"),
    },
    ("GET", "/api/admin"): {
        "ready",
        "lines.line",
        "lines.shared",
        "lines.missing",
        "lines.account.name",
        "lines.account.email",
        "lines.gone",
        "lines.yours",
        "lines.linked_here",
        "lines.alerts",
        "lines.reaches",
        "lines.join",
        "lines.join_elsewhere",
        "lines.only_my_people",
        "first_space",
        "features.feature",
        "features.state",
        "testing",
        "open_reports",
    },
    # What we wrote about the app ourselves, and nothing about anyone.
    ("GET", "/api/admin/testing"): {
        f"features.{name}"
        for name in test_steps.Shown.model_fields
        if name not in ("thorough", "left")
    }
    | {"features.thorough.do", "features.thorough.then"}
    | {"features.left.do", "features.left.then", "features.left.turn"},
    ("GET", "/api/admin/overview"): {
        *("numbers.accounts", "numbers.new_week", "numbers.calls_today"),
        *("numbers.active_today", "numbers.active_7", "numbers.active_28"),
        *("numbers.rupees_today", "numbers.rupees_month", "numbers.rupees_a_day"),
        *("numbers.open_feedback", "numbers.faults_today"),
    },
    ("GET", "/api/admin/budget"): {"ready", "everyone", "each", "used", "not_counted"},
    ("PUT", "/api/admin/budget"): set(),
    # Names that the owner made up. Never a password, or what one of them does.
    ("GET", "/api/admin/test-users"): {
        "ready",
        *(f"test_users.{name}" for name in ("id", "name", "ends_on", "over")),
        *("judges.name", "judges.ends_on"),
    },
    ("POST", "/api/admin/test-users"): set(),
    ("DELETE", "/api/admin/test-users/{number}"): set(),
    ("GET", "/api/admin/health"): {
        *("database_ms", "faults", "cleaned_at", "clean_up_late", "unused"),
        *("settings.group", "settings.settings.name", "settings.settings.there"),
    },
    ("GET", "/api/admin/accounts"): ACCOUNTS,
    ("POST", "/api/admin/accounts"): ACCOUNTS,
    ("GET", "/api/admin/accounts/{user_id}"): {
        *ACCOUNT,
        *("calls_month", "limits_reached"),
        *(f"costs.{name}" for name in COSTS),
    },
    ("PUT", "/api/admin/accounts/{user_id}/deactivated"): set(),
    # The one exception: `text` is there only if whoever got it sent it along (`test_reports.py`).
    ("GET", "/api/admin/reports"): {
        *("ready", "reports.id", "reports.reason", "reports.at", "reports.done"),
        *("reports.text", "reports.broken"),
        *(
            f"reports.{side}.{name}"
            for side in ("by", "about")
            for name in ("id", "name", "email", "deactivated")
        ),
    },
    ("PUT", "/api/admin/reports/{which}"): set(),
    ("GET", "/api/admin/log"): {"at", "by", "what", "about", "old", "new"},
    ("POST", "/api/admin/line/look"): {"id", "name", "email", "reaches", "join"},
    ("PUT", "/api/admin/line"): set(),
    ("PUT", "/api/admin/feature"): set(),
    ("PUT", "/api/access"): set(),
    ("GET", "/api/numbers"): {
        "days",
        "rang",
        "faults",
        *(
            f"{which}.{name}"
            for which in ("real", "practice")
            for name in ("talked", "answered", "ended.outcome", "ended.calls")
        ),
    },
    ("PUT", "/api/admin/feedback/{which}"): set(),
    # How the elephant does. Counts say nothing about anyone, and a sentence is one that somebody
    # chose to send, without who it was.
    ("GET", "/api/elephant"): {
        *("counts.since", "counts.all", "counts.languages", "counts.tasks"),
        *("counts.days.day", "counts.days.told", "counts.days.understood"),
        *(f"sentences.{name}" for name in ("id", "day", "said", "language", "outcome", "task")),
    },
    ("DELETE", "/api/elephant/sentences/{number}"): set(),
    ("GET", "/api/feedback"): {
        "ready",
        *("written.id", "written.wrote", "written.version", "written.language"),
        *("written.created_at", "written.name", "written.email", "written.done"),
        *("written.reply", "written.replied_at", "written.was_read"),
    },
}


def fields_of(kind, path="") -> set[str]:
    if inner := [found for one in get_args(kind) if (found := fields_of(one, path))]:
        return set().union(*inner)
    names = getattr(kind, "model_fields", None) or getattr(kind, "__dataclass_fields__", None)
    if not names:
        return set()
    hints = {name: getattr(one, "annotation", None) or one.type for name, one in names.items()}
    return set().union(
        *(fields_of(hint, f"{path}{name}.") or {path + name} for name, hint in hints.items())
    )


def test_every_answer_has_only_the_fields_on_this_list():
    """A new column never shows up by itself. Add a field here only if it is about the service, and
    never about what somebody said, whom they know, or how to reach them."""
    found = {
        (method, route.path): fields_of(route.response_model)
        for router in (
            admin.router,
            costs.router,
            budget.router,
            test_users.router,
            test_steps.router,
            first_numbers.router,
            health.router,
            reports.router,
            access.router,
            trust.router,
            module.thoughts.router,
            module.elephant.owners,
        )
        for route in router.routes
        if isinstance(route, APIRoute) and route.endpoint.__name__ != "nothing_else"
        for method in route.methods
    }
    # The bench shows the owner what is in their own space: `test_elephant.py`.
    for bench in ("hear", "read"):
        found.pop(("POST", f"/api/elephant/{bench}"))
    # For everyone. The replies are to what they wrote themselves.
    for theirs in (("POST", ""), ("GET", "/replies"), ("POST", "/replies/read")):
        found.pop((theirs[0], f"/api/feedback{theirs[1]}"))
    assert found == FIELDS


def test_only_the_columns_of_an_account_are_asked_for():
    assert set(kept.ACCOUNT.split(",")) == set(kept.Account.__dataclass_fields__)
    given = MIGRATION.split("returns table (")[1].split(")")[0]
    assert re.findall(r"(\w+) (?:bigint|text|timestamptz|boolean)", given) == kept.ACCOUNT.split(
        ","
    )
    assert {f"written.{name}" for name in feedback.Told.__dataclass_fields__} == FIELDS[
        "GET", "/api/feedback"
    ] - {"ready"}


def test_nothing_from_inside_a_space_gets_out(home, monkeypatch):
    monkeypatch.setenv("LINE_NUMBER", NUMBER)
    kamla = home.kamla
    call = home.db._add(
        "calls", {"person_id": kamla["id"], "mood": "low", "mood_reason": "Her knee hurts"}, "", {}
    )
    home.db._add("memories", {"call_id": call["id"], "text": "Went to Pune"}, "", {})
    home.db._add("moments", {"person_id": kamla["id"], "text": "A mango tree"}, "", {})
    home.db._add("messages", {"person_id": kamla["id"], "wrote": "Come on Sunday"}, "", {})
    voice = {"user_id": home.user(home.owner)["id"], "voice_id": "voice-1", "style": "warm"}
    home.db._add("voices", voice, "", {})
    on_the_phone(home)
    link(home)
    home.owner.put("/api/access", json={"email": TARA, "allowed": True})
    # The test steps are a file of ours, with no row of anybody's, and words such as "Sunday".
    looks = [each for each in LOOKS if each[1] != "/testing"]
    shown = "".join(send(home.owner, *each).text for each in looks)
    assert "Tara" in shown and MEERA in shown
    secrets = ("Kamla", "knee", "Pune", "mango", "Sunday", "low", "voice-1", KEY, "1234")
    for part in (*secrets, NUMBER, HOOK, SIGNING):
        assert part not in shown, part


def test_no_email_is_in_an_address_or_a_log(home, caplog):
    caplog.set_level(logging.DEBUG)
    link(home)
    home.owner.put("/api/access", json={"email": TARA, "allowed": True})
    for method, path, sent in LOOKS:
        send(home.owner, method, path, sent)
        assert "@" not in path
    assert len(home.db.asked) > 20
    said = str(home.db.asked) + caplog.text + str(log(home))
    for part in ("@", "%40", MEERA, TARA):
        assert part not in said


# --- whose the line is


def test_with_nothing_in_the_database_it_is_as_the_server_says(home):
    wakes_up()
    assert ask(home.sarvam, NUMBER).json() == {"mode": "chat", "user_name": "Meera"}
    found = first(home)
    assert found["account"] == {"name": "Meera", "email": MEERA}
    assert (found["gone"], found["linked_here"], found["missing"]) == (False, False, [])
    assert found["alerts"] and found["join"] and not found["only_my_people"]


def test_a_linked_line_answers_for_that_account_and_moves_nobody(home, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    before = [dict(row) for row in home.db.rows("people")]
    assert link(home).status_code == 204
    assert home.db.rows("people") == before
    assert home.other.get("/api/me").json()["has_line"] is True  # at once, on this server
    # Kamla is on Meera's list, so for Tara she is a stranger.
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Tara"
    assert ask(home.sarvam, NUMBER).json()["mode"] == "closed"  # "Only my people" is on by itself
    home.user(home.other)["only_my_people"] = False
    assert ask(home.sarvam, NUMBER).json()["mode"] == "message"
    home.person(home.other, "Aai", phone_key=KEY, phone_ending="1234")
    assert ask(home.sarvam, NUMBER).json()["mode"] == "chat"
    assert home.told[-1][0] == "Tara" and home.told[-1][1]["name"] == "Aai"
    home.told.clear()
    need_help(home.sarvam)
    # Then Meera, because the call may have begun before the link.
    told = [(name, sent["kind"]) for name, sent, _ in home.told]
    assert told == [("Tara", "emergency"), ("Meera", "emergency")]
    assert deliver(home.sarvam, just_finished()) == 204
    assert home.taken == [("Tara", "Aai")]
    # The screens know it too.
    assert home.other.get("/api/me").json()["has_line"] is True
    assert home.owner.get("/api/me").json()["has_line"] is False
    assert home.other.get("/api/me/line").json()["has_own"] is True
    assert home.owner.get("/api/me/line").json()["has_own"] is False
    found = first(home)
    assert (found["account"]["name"], found["linked_here"]) == ("Tara", True)


@pytest.fixture
def rounds(home, monkeypatch):
    """How many requests to the database had to wait for another one, plus one."""
    seen = {"deepest": 0, "done": 0, "asked": []}
    real = home.db.send

    async def slow(method, table, **request):
        mine = seen["done"] + 1
        seen["asked"].append(table)
        await asyncio.sleep(0.01)
        seen["deepest"] = max(seen["deepest"], mine)
        seen["done"] = max(seen["done"], mine)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", slow)
    return seen


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("migrated", [False, True])
def test_a_server_that_just_woke_up_asks_everything_at_once(
    home, rounds, monkeypatch, linked, migrated
):
    """The agent waits 5 seconds, and waking up takes most of it."""
    monkeypatch.setenv("LINE_ALERTS", "")  # nothing is left to do after the answer
    if linked:
        link(home)
    if not migrated:
        home.db.missing |= TABLES | LATER
    wakes_up()
    rounds |= {"deepest": 0, "done": 0, "asked": []}
    name = ask(home.sarvam, NUMBER).json()["user_name"]
    assert name == ("Tara" if linked and migrated else "Meera")
    assert rounds["deepest"] == 1
    assert len(rounds["asked"]) == 3  # the link with its account, and the two there were before


def test_no_slow_package_comes_along():
    for path in ("switches.py", "budget.py", "stores/admin.py", "api/admin.py"):
        text = (ROOT / "backend/src/elefonto" / path).read_text(encoding="utf-8")
        assert not re.search(
            r"^(import|from) (livekit|sarvam_managed|cryptography)", text, re.MULTILINE
        )


REQUESTS = [
    lambda home: ask(home.sarvam, NUMBER).status_code,
    lambda home: need_help(home.sarvam).status_code,
    lambda home: deliver(home.sarvam, just_finished()),
]


def delete(home, client, monkeypatch) -> None:
    async def forget_account(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", forget_account)
    assert client.delete("/api/me").status_code == 204


@pytest.mark.parametrize("request_for", REQUESTS)
def test_a_line_whose_account_was_deleted_goes_to_nobody_and_the_page_says_so(
    home, monkeypatch, request_for
):
    """Also not back to the account in the server's settings: the callers aren't theirs."""
    link(home)
    delete(home, home.other, monkeypatch)
    for each in (lambda: None, wakes_up):
        each()
        assert request_for(home) == 404
    assert not home.taken
    found = first(home)
    assert found["gone"] is True and found["account"] is None
    assert [row["kind"] for row in home.db.rows("faults")] == ["line"] * 2
    link(home, MEERA)
    assert request_for(home) in (200, 204)


def test_the_account_on_the_server_can_be_gone_too(home, monkeypatch):
    """What happened on 27 December: a new ID, and the number still had the old one."""
    monkeypatch.setenv("LINE_USER_ID", "999")
    assert ask(home.sarvam, NUMBER).status_code == 404
    assert first(home)["gone"] is True
    link(home, MEERA)
    wakes_up()
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Meera"
    assert send(home.owner, "GET", "/log").json()[0]["old"] is None


def test_when_the_link_cant_be_read_the_last_one_known_counts(home, monkeypatch):
    link(home)
    ask(home.sarvam, NUMBER)
    real = home.db.send

    async def broken(method, table, **request):
        if table == "service_settings":
            raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", broken)
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Tara"


# --- a call for help. The agent hears "ok" only if we know whom to alert, or else it says 112 again


def breaks(home, monkeypatch, *tables) -> None:
    """These can't be read any more. None named: nothing can."""
    real = home.db.send

    async def broken(method, table, **request):
        if not tables or table in tables:
            raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", broken)


@pytest.mark.parametrize("linked", [True, False])
@pytest.mark.parametrize("woke_up", [True, False])
@pytest.mark.parametrize("phone", [NUMBER, None])
def test_if_nothing_can_be_looked_up_a_call_for_help_isnt_answered_ok(
    home, monkeypatch, linked, woke_up, phone
):
    if linked:
        link(home)
    ask(home.sarvam, NUMBER)
    if woke_up:
        wakes_up()
    home.told.clear()
    breaks(home, monkeypatch)
    assert need_help(home.sarvam, phone=phone).status_code == 503
    assert not home.told


def test_a_call_for_help_goes_to_the_last_account_known(home, monkeypatch):
    link(home)
    ask(home.sarvam, NUMBER)
    home.told.clear()
    breaks(home, monkeypatch, "service_settings")
    assert need_help(home.sarvam).json() == {"ok": True}
    assert ("Tara", "emergency") in [(name, sent["kind"]) for name, sent, _ in home.told]


def test_a_call_for_help_never_goes_to_an_account_that_may_be_the_wrong_one(home, monkeypatch):
    """A server that just woke up, and can't read what the line is linked to."""
    link(home)
    wakes_up()
    breaks(home, monkeypatch, "service_settings")
    assert need_help(home.sarvam).status_code == 503
    assert not home.told


def test_before_the_migration_a_call_for_help_goes_where_the_server_says(home):
    home.db.missing |= TABLES | LATER
    wakes_up()
    assert need_help(home.sarvam).json() == {"ok": True}
    assert [name for name, *_ in home.told] == ["Meera"]


@pytest.fixture
def in_doubt(home, monkeypatch):
    """The line is linked to Tara, but a server that just woke up can't read that. Meera has the
    line in the server's settings, and Kamla on her list."""
    link(home)
    wakes_up()
    home.db.log.clear()
    breaks(home, monkeypatch, "service_settings")
    return home


def written(home) -> list[str]:
    return [table for method, table in home.db.log if method != "GET"]


@pytest.mark.parametrize("phone", [NUMBER, "+915550009999", ""])
def test_in_doubt_whose_line_it_is_the_start_of_a_call_fails_and_alerts_nobody(in_doubt, phone):
    """The agent then goes by its own settings, and only takes a message."""
    answer = ask(in_doubt.sarvam, phone)
    assert answer.status_code == 503 and "Meera" not in answer.text
    assert not in_doubt.told and not written(in_doubt)


@pytest.mark.parametrize("phone", [NUMBER, "+915550009999"])
def test_in_doubt_whose_line_it_is_a_finished_call_is_saved_nowhere(in_doubt, caplog, phone):
    """Only counted, so that Sarvam can deliver it again."""
    caplog.set_level(logging.DEBUG)
    call = just_finished(user_phone_number=phone)
    assert deliver(in_doubt.sarvam, call) == 503
    assert written(in_doubt) == ["faults"] and not in_doubt.taken
    [fault] = in_doubt.db.rows("faults")
    assert fault["kind"] == "save" and phone[-4:] not in str(fault)
    assert phone not in caplog.text
    assert all(sent["kind"] == "broken" for _, sent, _ in in_doubt.told)


def test_a_finished_call_that_is_sent_again_is_saved_for_the_linked_account(home, monkeypatch):
    link(home)
    home.person(home.other, "Aai", phone_key=KEY, phone_ending="1234")
    wakes_up()
    with monkeypatch.context() as broken:
        breaks(home, broken, "service_settings")
        assert deliver(home.sarvam, just_finished()) == 503
    assert deliver(home.sarvam, just_finished()) == 204
    assert home.taken == [("Tara", "Aai")]


def test_a_finished_call_goes_to_the_last_account_known(home, monkeypatch):
    link(home)
    home.person(home.other, "Aai", phone_key=KEY, phone_ending="1234")
    ask(home.sarvam, NUMBER)
    breaks(home, monkeypatch, "service_settings")
    assert deliver(home.sarvam, just_finished()) == 204
    assert home.taken == [("Tara", "Aai")]


def test_in_doubt_whose_line_it_is_nobody_is_put_through(home, monkeypatch):
    page = on_the_phone(home)
    assert press(home.owner, page) == 204
    link(home)
    wakes_up()
    breaks(home, monkeypatch, "service_settings")
    assert says(home) == "no"


def test_in_doubt_whose_line_it_is_the_end_of_a_call_is_told_to_nobody(home, monkeypatch):
    on_the_phone(home)  # Meera saw it begin, before the line was linked anew
    link(home)
    wakes_up()
    home.told.clear()
    breaks(home, monkeypatch, "service_settings")
    asyncio.run(phone_line.hung_up(NUMBER, None, phone_line.settings(), tell=True))
    assert not home.told


def everything_off(home) -> None:
    for feature in switches.Feature:
        home.db._add("service_settings", {"key": f"feature:{feature}", "is_on": False}, "", {})
    switches.forget()


def test_on_the_shared_line_help_is_looked_up_first_whatever_is_switched_off(both, monkeypatch):  # noqa: F811
    everything_off(both)
    assert need_help(both.sarvam, HOOK_2).json() == {"ok": True}
    assert [(name, sent["kind"]) for name, sent, _ in both.told] == [("Meera", "emergency")]
    both.told.clear()
    breaks(both, monkeypatch, "people")
    assert need_help(both.sarvam, HOOK_2, interaction="call-2").status_code == 503
    assert not both.told


@pytest.mark.parametrize("line", [FIRST, SHARED])
def test_help_on_a_call_that_the_ai_placed_counts_whatever_is_switched_off(rung, line):  # noqa: F811
    rung.user(rung.other)["email"] = TARA
    link(rung)
    everything_off(rung)
    assert need_help(rung.sarvam, line[0], ring=rung.ticket).json() == {"ok": True}
    # For the one whose person was rung, not for the one with the line.
    assert [(name, sent["name"]) for name, sent, _ in rung.told] == [("Meera", "Kamla")]


def test_spaces_around_a_secret_dont_make_it_missing(both, monkeypatch):  # noqa: F811
    for name in ("LINE_HOOK_SECRET", "SHARED_LINE_HOOK_SECRET", "SHARED_LINE_NUMBER"):
        monkeypatch.setenv(name, f" {os.environ[name]}\n")
    assert [line["missing"] for line in overview(both)["lines"]] == [[], []]


def test_a_link_that_takes_too_long_is_not_waited_for(home, monkeypatch):
    real = home.db.send

    async def slow(method, table, **request):
        if table == "service_settings":
            await asyncio.sleep(60)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", slow)
    monkeypatch.setattr(switches, "CALL_WITHIN", 0.05)
    assert ask(home.sarvam, NUMBER).json()["user_name"] == "Meera"
    wakes_up()
    assert ask(home.sarvam, NUMBER).status_code == 503


def test_it_links_only_the_account_that_was_shown(home):
    tara = home.user(home.other)
    for email in ("nobody@example.test", "example.test", "%"):
        answer = send(home.owner, "PUT", "/line", {"email": f"{email}  ", "id": tara["id"]})
        assert answer.status_code in (404, 422)
    answer = send(home.owner, "PUT", "/line", {"email": MEERA, "id": tara["id"]})
    assert (answer.status_code, answer.json()["detail"]) == (409, "look_again")
    home.account("Tara two", email=TARA)
    assert send(home.owner, "POST", "/line/look", {"email": TARA}).status_code == 404
    assert not log(home) and not home.db.rows("service_settings")


def test_looking_changes_nothing(home):
    for method, path, sent in LOOKS:
        send(home.owner, method, path, sent)
    assert not log(home) and not home.db.rows("service_settings")


def test_a_shared_line_belongs_to_nobody(home, monkeypatch):
    monkeypatch.setenv("LINE_CLOSES", "1")
    monkeypatch.setenv("LINE_SHARED", "1")
    (line,) = overview(home)["lines"]
    assert line["shared"] and line["account"] is None and not line["gone"]
    sent = {"email": TARA, "id": home.user(home.other)["id"]}
    assert send(home.owner, "PUT", "/line", sent).json()["detail"] == "not_set_up"
    assert not log(home)


def test_both_lines_are_shown(both):  # noqa: F811
    own, shared = overview(both)["lines"]
    assert (own["line"], own["shared"], own["account"]["name"]) == ("first", False, "Meera")
    assert (shared["line"], shared["shared"], shared["missing"]) == ("second", True, [])
    assert shared["alerts"] and not shared["join"]


def test_what_isnt_set_up_is_named_and_never_shown(home, monkeypatch):
    monkeypatch.setenv("LINE_WEBHOOK_SECRET", "too-short-secret")
    for name, value in SECOND.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("SHARED_LINE_ON", "")
    monkeypatch.setenv("SHARED_LINE_HOOK_SECRET", HOOK)  # the first one's
    own, shared = overview(home)["lines"]
    assert own["missing"] == ["LINE_WEBHOOK_SECRET"] and own["account"] is None
    assert not own["gone"]
    assert shared["missing"] == ["SHARED_LINE_HOOK_SECRET", "SHARED_LINE_ON"]
    answer = send(home.owner, "GET", "").text
    assert "too-short-secret" not in answer and HOOK not in answer
    assert phone_line.settings() is None


# --- the log


def test_every_change_is_written_down_first(home):
    link(home)
    home.owner.put("/api/access", json={"email": TARA, "allowed": True})
    order = [(method, table) for method, table in home.db.log if method == "POST"]
    order = [table for _, table in order if table != "rpc/find_accounts"][-4:]
    assert order == ["admin_log", "service_settings", "admin_log", "rpc/set_phone_access"]
    access_changed, linked = send(home.owner, "GET", "/log").json()
    assert linked | {"at": ""} == {
        "at": "",
        "by": MEERA,
        "what": "line:first",
        "about": None,
        "old": MEERA,
        "new": TARA,
    }
    assert access_changed | {"at": ""} == {
        "at": "",
        "by": MEERA,
        "what": "phone_access",
        "about": TARA,
        "old": "off",
        "new": "on",
    }


CHANGE = [
    lambda home: send(
        home.owner, "PUT", "/line", {"email": TARA, "id": home.user(home.other)["id"]}
    ),
    lambda home: send(home.owner, "PUT", "/feature", {"feature": "phone_alerts", "on": False}),
    lambda home: home.owner.put("/api/access", json={"email": TARA, "allowed": True}),
]


@pytest.mark.parametrize("change", CHANGE)
def test_what_cant_be_written_down_isnt_done(home, monkeypatch, change):
    real = home.db.send

    async def no_log(method, table, **request):
        if (method, table) == ("POST", "admin_log"):
            raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", no_log)
    assert change(home).status_code == 503
    assert not home.db.rows("service_settings")
    assert home.user(home.other)["phone_access"] is False


def test_nobody_can_change_the_log():
    """The database refuses it, also to our server: `service_role` may only read and add."""
    assert "revoke all on public.service_settings, public.admin_log from anon" in MIGRATION
    assert "authenticated, service_role;" in MIGRATION
    grants = re.findall(r"grant ([\w, ]+) on public\.admin_log to (\w+);", MIGRATION)
    assert grants == [("select", "service_role")]
    # Nor choose when a line was written.
    (columns,) = re.findall(
        r"grant insert \((.+?)\) on public\.admin_log to service_role;", MIGRATION
    )
    assert set(columns.split(", ")) == {"by_user", "what", "about_user", "old_value", "new_value"}
    for table in ("service_settings", "admin_log"):
        assert f"alter table public.{table} enable row level security;" in MIGRATION
    assert "create policy" not in MIGRATION


def test_the_log_keeps_no_name_or_email_so_a_deleted_account_is_gone_from_it(home, monkeypatch):
    link(home)
    stored = json.dumps(log(home))
    assert "Tara" not in stored and "@" not in stored
    delete(home, home.other, monkeypatch)
    [line] = send(home.owner, "GET", "/log").json()
    assert (line["by"], line["old"], line["new"]) == (MEERA, MEERA, None)
    assert json.dumps(log(home)) == stored


# --- accounts


def test_accounts_are_found_by_a_part_of_their_email(home):
    home.browser().post("/api/visit")  # a visitor has no account
    everyone = send(home.owner, "GET", "/accounts").json()["accounts"]
    assert {one["name"] for one in everyone} == {"Meera", "Tara"}
    for part in ("tara", " TARA@example.test "):
        [found] = send(home.owner, "POST", "/accounts", {"email": part}).json()["accounts"]
        assert (found["name"], found["email"], found["is_admin"]) == ("Tara", TARA, False)
    assert send(home.owner, "POST", "/accounts", {"email": "%%%"}).json()["accounts"] == []
    home.owner.put("/api/access", json={"email": TARA, "allowed": True})
    listed = send(home.owner, "GET", "/accounts").json()["accounts"]
    assert {one["name"]: one["phone_access"] for one in listed}["Tara"] is True


# --- before the migration


def test_without_the_new_tables_everything_runs_as_today(home, monkeypatch, caplog):
    home.db.missing |= TABLES | LATER
    wakes_up()
    assert ask(home.sarvam, NUMBER).json() == {"mode": "chat", "user_name": "Meera"}
    page = home.told[-1][1]["open"].removeprefix("/live#")
    assert press(home.owner, page) == 204 and says(home) == "yes"
    need_help(home.sarvam)
    assert home.told[-1][1]["kind"] == "emergency"
    wakes_up()  # also on a server that hears of the call only now
    assert deliver(home.sarvam, just_finished()) == 204
    assert home.taken == [("Meera", "Kamla")]
    me = home.owner.get("/api/me").json()
    assert me["has_line"] and me["paused"] == []
    # Who may use the phone line could be changed before, without a log.
    given = {"email": TARA, "allowed": True}
    assert home.owner.put("/api/access", json=given).status_code == 204
    assert home.user(home.other)["phone_access"] is True
    assert "couldn't be read" not in caplog.text


def test_the_page_says_when_its_tables_arent_there(home):
    home.db.missing |= TABLES | LATER
    found = overview(home)
    assert found["ready"] is False and found["lines"][0]["account"]["name"] == "Meera"
    assert len(send(home.owner, "GET", "/accounts").json()["accounts"]) == 2
    assert send(home.owner, "GET", "/log").json() == []
    for change in (
        ("POST", "/line/look", {"email": TARA}),
        ("PUT", "/line", {"email": TARA, "id": home.user(home.other)["id"]}),
        ("PUT", "/feature", {"feature": "phone_alerts", "on": False}),
        ("POST", "/accounts", {"email": TARA}),
    ):
        answer = send(home.owner, *change)
        assert (answer.status_code, answer.json()["detail"]) == (409, "not_ready")


def test_a_missing_table_is_told_apart_from_a_database_that_is_down(monkeypatch):
    import httpx

    codes = iter([404, 503])

    async def request(_self, method, url, **_more):
        return httpx.Response(next(codes), request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    with pytest.raises(store.Missing):
        asyncio.run(kept.read())
    with pytest.raises(store.StoreError) as down:
        asyncio.run(kept.read())
    assert not isinstance(down.value, store.Missing)
