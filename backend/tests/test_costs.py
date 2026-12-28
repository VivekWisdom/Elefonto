"""What the admin page says about costs: sums, prices, and whose they are. All made up."""

from datetime import date, timedelta

import pytest

from elefonto.api import costs as page
from elefonto.config import ROOT
from elefonto.core.prices import LATEST_PRICE, Feature, Service, Unit
from elefonto.stores import costs

from .fake_costs import today
from .test_admin import TARA, home, send  # noqa: F401
from .test_live import house  # noqa: F401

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
