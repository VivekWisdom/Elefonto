"""What the admin page says about costs: sums, prices, and whose they are. All made up."""

import asyncio
import re
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from elefonto import store, usage
from elefonto.api import app, health
from elefonto.api import costs as page
from elefonto.config import ROOT
from elefonto.core.prices import LATEST_PRICE, Feature, Service, Unit
from elefonto.stores import costs, feedback

from .fake_costs import today
from .test_admin import TARA, home, send  # noqa: F401
from .test_live import house  # noqa: F401
from .test_texts import at_noon

MIGRATION = (ROOT / "supabase/migrations/20261228140000_costs.sql").read_text(encoding="utf-8")


def use(home, who, service, unit, amount, *, feature=Feature.RECAP, ago=0, requests=1):  # noqa: F811
    home.db.rows("costs").append(
        {
            "day": (today() - timedelta(days=ago)).isoformat(),
            "user_id": who and home.user(who)["id"],
            "service": service,
            "feature": feature,
            "unit": unit,
            "amount": amount,
            "requests": requests,
        }
    )


def read(home) -> dict:  # noqa: F811
    answer = send(home.owner, "GET", "/costs")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_sums_are_by_day_by_service_and_by_feature(home):  # noqa: F811
    use(home, home.other, Service.CHAT, Unit.TOKENS_IN, 1_000_000)  # ₹10
    use(home, home.other, Service.CHAT, Unit.TOKENS_OUT, 200_000, requests=0)  # ₹5
    use(home, home.owner, Service.PAGES, Unit.PAGES, 4, feature=Feature.LETTER, ago=3)  # ₹2
    use(home, None, Service.CHAT, Unit.TOKENS_IN, 100_000, ago=27)  # ₹1
    use(home, None, Service.CHAT, Unit.TOKENS_IN, 9_000_000, ago=28)  # too long ago
    found = read(home)
    assert found["today"] == pytest.approx(15)
    assert found["lately"] == pytest.approx(18) and found["nobodys"] == pytest.approx(1)
    assert found["since"] == (today() - timedelta(days=28)).isoformat()
    assert [(one["name"], round(one["rupees"], 6)) for one in found["services"]] == [
        (Service.CHAT, 16),
        (Service.PAGES, 2),
    ]
    assert found["services"][0]["requests"] == 2
    assert {one["unit"]: one["amount"] for one in found["services"][0]["used"]} == {
        Unit.TOKENS_IN: 1_100_000,
        Unit.TOKENS_OUT: 200_000,
    }
    assert [one["name"] for one in found["features"]] == [Feature.RECAP, Feature.LETTER]
    assert [(one["email"], round(one["rupees"], 6)) for one in found["most"]] == [
        (TARA, 15),
        ("meera@example.test", 2),
    ]


def test_every_day_is_there_also_one_without_a_cost(home):  # noqa: F811
    use(home, None, Service.PAGES, Unit.PAGES, 2, ago=5)
    days = read(home)["days"]
    assert len(days) == 28 and days[-1]["day"] == today().isoformat()
    assert [one["rupees"] for one in days if one["rupees"]] == [1] == [days[-6]["rupees"]]


def test_a_corrected_price_corrects_the_past(home, monkeypatch):  # noqa: F811
    use(home, None, Service.LATEST_SPEECH, Unit.CHARACTERS, 2000, ago=9)
    monkeypatch.delenv(LATEST_PRICE, raising=False)
    (before,) = read(home)["services"]
    assert before["rupees"] is None and before["used"] == [{"unit": "characters", "amount": 2000}]
    monkeypatch.setenv(LATEST_PRICE, "3")
    (after,) = read(home)["services"]
    assert after["rupees"] == pytest.approx(6)


def test_before_the_migration_the_page_says_so(home):  # noqa: F811
    home.db.missing |= {"rpc/read_costs", "rpc/list_accounts"}
    found = read(home)
    assert found["ready"] is False and found["days"] == found["most"] == []


def test_old_ones_go_in_the_daily_clean_up(home, monkeypatch):  # noqa: F811
    use(home, None, Service.PAGES, Unit.PAGES, 1, ago=400)
    use(home, None, Service.PAGES, Unit.PAGES, 1, ago=300)
    monkeypatch.setenv("CRON_SECRET", "timer")
    headers = {"Authorization": "Bearer timer"}
    assert home.browser().get("/api/clean-up", headers=headers).status_code == 200
    assert len(home.db.rows("costs")) == 1
    home.db.missing.add("rpc/forget_old_costs")
    home.browser().get("/api/clean-up", headers=headers)
    assert not home.db.rows("faults")


def test_the_prices_go_to_the_database_and_no_row_comes_back():
    assert {(one["service"], one["unit"]) for one in costs.priced()} >= {
        (Service.CHAT, Unit.TOKENS_IN)
    }
    assert all(isinstance(one["price"], float) for one in costs.priced())
    assert page.view(
        {
            "since": None,
            "today": "2027-01-01",
            **dict.fromkeys(("rupees_today", "rupees_month", "rupees_lately"), 0),
            "days": [],
            "parts": [],
        }
    )["days"][0].day == date(2026, 12, 5)


def test_the_migration_lets_in_only_the_server_and_keeps_13_months():
    assert "create policy" not in MIGRATION and "security definer" not in MIGRATION
    for table in ("costs", "last_runs"):
        assert f"alter table public.{table} enable row level security;" in MIGRATION
        assert f"revoke all on public.{table} from anon, authenticated, service_role;" in MIGRATION
    assert "interval '13 months'" in MIGRATION
    made = MIGRATION.count("create function public.")
    assert MIGRATION.count("revoke execute on function") == made
    assert MIGRATION.count("set search_path = ''") == made
    # The trigger is the only one that our server doesn't call itself.
    assert MIGRATION.count("grant execute on function") == made - 1


# --- accounts


def listed(home, *sent, path="/accounts") -> dict:  # noqa: F811
    answer = send(home.owner, "POST" if sent else "GET", path, *sent)
    assert answer.status_code == 200, answer.text
    return answer.json()


def names(found: dict) -> list[str]:
    return [one["name"] for one in found["accounts"]]


def test_accounts_are_sorted_and_come_in_pages(home):  # noqa: F811
    for n in range(60):
        home.account(f"Made up {n:02}", email=f"made{n:02}@example.test")
    use(home, home.other, Service.PAGES, Unit.PAGES, 10)
    home.user(home.other)["last_used_on"] = (today() + timedelta(days=1)).isoformat()
    first = listed(home)
    assert (first["total"], len(first["accounts"])) == (62, 50)
    second = listed(home, path="/accounts?page=1")
    assert len(second["accounts"]) == 12 and not set(names(first)) & set(names(second))
    for sort in ("cost", "active"):
        assert names(listed(home, path=f"/accounts?sort={sort}"))[0] == "Tara", sort
    assert listed(home, path="/accounts?sort=cost")["accounts"][0]["rupees"] == pytest.approx(5)
    found = listed(home, {"email": "made", "page": 1})
    assert (found["total"], len(found["accounts"])) == (60, 10)
    for wrong in ("sort=email", "page=-1", "page=x"):
        assert send(home.owner, "GET", f"/accounts?{wrong}").status_code in (404, 422)


def one(home, who) -> dict:  # noqa: F811
    answer = send(home.owner, "GET", f"/accounts/{home.user(who)['id']}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_one_account_shows_its_own_use_and_nobody_elses(home):  # noqa: F811
    use(home, home.other, Service.PAGES, Unit.PAGES, 4, feature=Feature.LETTER)
    use(home, home.owner, Service.PAGES, Unit.PAGES, 100, feature=Feature.LETTER)
    use(home, None, Service.PAGES, Unit.PAGES, 1000)
    found = one(home, home.other)
    assert found["email"] == TARA and found["rupees"] == pytest.approx(2)
    assert found["costs"]["services"][0]["used"] == [{"unit": "pages", "amount": 4}]
    assert [part["name"] for part in found["costs"]["features"]] == [Feature.LETTER]


def test_it_says_which_limits_are_reached_today(home):  # noqa: F811
    tara = home.user(home.other)["id"]
    for kind, times in (("letter", 10), ("dictate", 19), ("clone", 5)):
        for _ in range(times):
            home.db._add("usage", {"kind": kind, "user_id": tara, "network": None}, "", {})
    long_ago = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    for row in home.db.rows("usage"):
        if row["kind"] == "clone":
            row["created_at"] = long_ago
    assert one(home, home.other)["limits_reached"] == ["letter"]
    assert one(home, home.owner)["limits_reached"] == []


def test_an_account_that_isnt_there_is_a_missing_page(home):  # noqa: F811
    home.browser().post("/api/visit")
    visitor = home.db.rows("users")[-1]["id"]
    for who in (visitor, 98765):
        assert send(home.owner, "GET", f"/accounts/{who}").status_code == 404


def test_the_last_day_is_a_day_and_is_written_once(home):  # noqa: F811
    home.db.log.clear()
    for _ in range(3):
        assert home.other.get("/api/people").status_code == 200
    assert [each for each in home.db.log if "used_today" in each[1]] == [("POST", "rpc/used_today")]
    assert one(home, home.other)["last_used_on"] == today().isoformat()
    # The next day it's written again.
    usage._Seen.day = today() - timedelta(days=1)
    home.db.log.clear()
    home.other.get("/api/people")
    assert ("POST", "rpc/used_today") in home.db.log


def test_nobody_without_an_account_gets_a_last_day(home):  # noqa: F811
    visitor = home.browser()
    visitor.post("/api/visit")
    visitor.get("/api/people")
    assert home.db.rows("users")[-1]["last_used_on"] is None


def test_whoever_answers_a_link_doesnt_make_its_owner_active(home, monkeypatch):  # noqa: F811
    kamla = home.person(home.other, "Kamla", consent_at=datetime.now(UTC).isoformat())
    home.db.rows("calls").clear()
    call = str(uuid4())
    home.db._add("calls", {"id": call, "person_id": kamla["id"]}, "", {})
    home.user(home.other)["last_used_on"] = None
    usage._Seen.accounts.clear()
    monkeypatch.setattr(app, "why_not_call", at_noon)  # or it fails after 8 PM
    answered = home.browser().post(f"/api/calls/{call}/answer")
    assert answered.status_code == 200, answered.text
    assert home.user(home.other)["last_used_on"] is None


def test_a_last_day_that_fails_breaks_nothing_and_is_tried_again(home, monkeypatch):  # noqa: F811
    async def broken(_who):
        raise store.StoreError("down")

    with monkeypatch.context() as patched:
        patched.setattr(costs, "seen", broken)
        assert home.other.get("/api/people").status_code == 200
    assert home.user(home.other)["last_used_on"] is None
    home.other.get("/api/people")
    assert home.user(home.other)["last_used_on"] == today().isoformat()


def test_before_the_migration_the_list_is_as_it_was(home):  # noqa: F811
    home.db.missing |= {"rpc/list_accounts", "rpc/read_account", "rpc/read_costs", "rpc/used_today"}
    found = listed(home)
    assert found["total"] is None and set(names(found)) == {"Meera", "Tara"}
    assert {each["rupees"] for each in found["accounts"]} == {None}
    assert names(listed(home, {"email": "tara"})) == ["Tara"]
    assert send(home.owner, "GET", f"/accounts/{home.user(home.other)['id']}").status_code == 409
    assert not home.db.rows("faults")


# --- the first numbers


def test_the_first_numbers_count_accounts_calls_and_costs(home):  # noqa: F811
    home.browser().post("/api/visit")  # a visitor is no account
    old = home.account("Old", created_at=(datetime.now(UTC) - timedelta(days=40)).isoformat())
    for who, ago in ((home.owner, 0), (home.other, 6), (old, 27)):
        home.user(who)["last_used_on"] = (today() - timedelta(days=ago)).isoformat()
    kamla = home.person(home.other, "Kamla")
    home.db.rows("calls").clear()
    home.db._add("calls", {"id": str(uuid4()), "person_id": kamla["id"]}, "", {})
    use(home, home.other, Service.PAGES, Unit.PAGES, 6)
    home.db._add("faults", {"kind": "call"}, "", {})
    assert send(home.owner, "GET", "/overview").json()["numbers"] == {
        "accounts": 3,
        "new_week": 2,
        "active_today": 1,
        "active_7": 2,
        "active_28": 3,
        "calls_today": 1,
        "rupees_today": 3,
        "open_feedback": 0,
        "faults_today": 1,
        "rupees_month": 3,
        "rupees_a_day": None,
    }
    home.db.missing.add("rpc/read_overview")
    answer = send(home.owner, "GET", "/overview")
    assert (answer.status_code, answer.json()) == (200, {"numbers": None})


# --- how the service is


def well(home) -> dict:  # noqa: F811
    answer = send(home.owner, "GET", "/health")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_health_says_what_broke_and_when_the_clean_up_ran(home, monkeypatch):  # noqa: F811
    for kind, ago in (("call", 1), ("call", 2), ("recap", 6), ("save", 8)):
        at = (datetime.now(UTC) - timedelta(days=ago)).isoformat()
        home.db._add("faults", {"kind": kind, "created_at": at}, "", {})
    before = well(home)
    assert before["faults"] == {"call": 2, "recap": 1}
    assert before["cleaned_at"] is None and before["clean_up_late"] is False
    assert before["database_ms"] >= 0
    monkeypatch.setenv("CRON_SECRET", "timer")
    for _ in range(2):
        home.browser().get("/api/clean-up", headers={"Authorization": "Bearer timer"})
    (row,) = home.db.rows("last_runs")
    after = well(home)
    assert after["cleaned_at"] and after["clean_up_late"] is False
    row["at"] = (datetime.now(UTC) - timedelta(hours=30)).isoformat()
    assert well(home)["clean_up_late"] is True


def test_settings_are_yes_or_no_and_never_a_value(home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("WEB_PUSH_KEY", "a-made-up-secret")
    monkeypatch.setenv("CHAT", "0")
    monkeypatch.setenv(LATEST_PRICE, "a lot")
    answer = send(home.owner, "GET", "/health")
    assert "a-made-up-secret" not in answer.text and "a lot" not in answer.text
    there = {
        each["name"]: each["there"] for g in answer.json()["settings"] for each in g["settings"]
    }
    assert there["WEB_PUSH_KEY"] is True
    assert there["CHAT"] is there[LATEST_PRICE] is False
    assert {type(value) for value in there.values()} == {bool}


def test_every_setting_that_we_describe_is_listed():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    described = set(re.findall(r"^#? ?([A-Z][A-Z_]+)=", example, re.MULTILINE))
    listed = {name for names in health.SETTINGS.values() for name in names}
    # Only for our own scripts, for a test of the iPhone app, values that have a default, and what only
    # the worker reads.
    ours = {"SUPABASE_DB_PASSWORD", "APNS_SANDBOX", "PRACTICE_ACTOR", "QUICK_REPLIES"}
    ours |= {"VISITOR_CALLS_A_DAY", "VISITORS_A_DAY", "AI_CALLS_AT_ONCE", "FAMILY_CALLS_A_DAY"}
    ours |= {"TRIAL_PERCENT_OF_DAY", "TRIAL_PERCENT_OF_PLACES", "JUDGES_UNTIL"}
    assert described - listed == ours | {"DEMO_USER_NAME", "DEMO_PERSON_NAME"}
    assert listed <= described


def test_health_calls_nobody_but_the_database(home, monkeypatch):  # noqa: F811
    source = (ROOT / "backend/src/elefonto/api/health.py").read_text(encoding="utf-8")
    assert not re.search(r"import .*(sarvam|livekit|httpx|voice)", source)


def test_health_before_the_migration_and_without_a_database(home, monkeypatch):  # noqa: F811
    home.db.missing.add("last_runs")
    assert well(home)["cleaned_at"] is None
    monkeypatch.setenv("CRON_SECRET", "timer")
    home.browser().get("/api/clean-up", headers={"Authorization": "Bearer timer"})
    assert not home.db.rows("faults")

    async def down(*_args, **_more):
        raise store.StoreError("down")

    monkeypatch.setattr(store, "_send", down)
    found = asyncio.run(health.read_health(None))
    assert found.database_ms is found.faults is found.cleaned_at is None


def test_a_function_that_gives_nothing_back_is_no_failure(monkeypatch):
    """Four of this migration return void, and PostgREST then answers 204 without a body."""

    async def request(_self, method, url, **_more):
        return httpx.Response(204, request=httpx.Request(method, url))

    monkeypatch.setenv("SUPABASE_URL", "http://database")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "made-up")
    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    asyncio.run(costs.add([]))
    asyncio.run(costs.seen(1))
    asyncio.run(feedback.add(1, "Bigger", "", "en", named=True))
    asyncio.run(feedback.were_read(1, datetime.now(UTC)))


def test_the_functions_that_give_nothing_back_are_those_of_the_database():
    made = {}
    for path in sorted((ROOT / "supabase/migrations").glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        for name, gives in re.findall(
            r"create (?:or replace )?function public\.(\w+)\(.*?\breturns (\w+)", sql, re.DOTALL
        ):
            made[f"rpc/{name}"] = gives
        # The database's own timer, which our server may not call.
        for name in re.findall(r"on function public\.(\w+)\(\) from [^;]*service_role;", sql):
            made.pop(f"rpc/{name}", None)
    # A part of other functions, which our server never calls itself.
    made.pop("rpc/take_back_minutes")
    assert not any(
        "take_back_minutes" in path.read_text(encoding="utf-8")
        for path in (ROOT / "backend/src").rglob("*.py")
    )
    assert {name for name, gives in made.items() if gives == "void"} == store.GIVE_NOTHING


@pytest.mark.parametrize(
    ("method", "table"),
    [("GET", "people"), ("POST", "calls"), ("PATCH", "users"), ("POST", "rpc/read_costs")],
)
@pytest.mark.parametrize("body", [b"", b"<html>busy</html>"])
def test_an_empty_answer_to_anything_else_is_a_failure(monkeypatch, method, table, body):
    async def request(_self, method, url, **_more):
        return httpx.Response(200, content=body, request=httpx.Request(method, url))

    monkeypatch.setenv("SUPABASE_URL", "http://database")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "made-up")
    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    with pytest.raises(store.StoreError) as failed:
        asyncio.run(store._send(method, table))
    assert "busy" not in str(failed.value)


def test_a_last_day_before_the_migration_is_written_once_it_is_there(home):  # noqa: F811
    home.db.missing.add("rpc/used_today")
    home.user(home.other)["last_used_on"] = None
    assert home.other.get("/api/me").status_code == 200
    assert home.user(home.other)["last_used_on"] is None
    home.db.missing.clear()
    assert home.other.get("/api/me").status_code == 200
    assert home.user(home.other)["last_used_on"] == today().isoformat()
