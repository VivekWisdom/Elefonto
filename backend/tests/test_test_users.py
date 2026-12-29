"""Names that the owner makes on the admin page for people who try the app."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from elefonto import store
from elefonto.api import phone
from elefonto.config import ROOT
from elefonto.core.judges import INDIA

from .test_admin import home, house, log, send  # noqa: F401

PASSWORD = "made-up-for-tests-only"
[MIGRATION] = (ROOT / "supabase/migrations").glob("*_test_users.sql")


def day(ahead: int) -> str:
    return (datetime.now(INDIA).date() + timedelta(days=ahead)).isoformat()


@pytest.fixture
def owner(home, monkeypatch):  # noqa: F811
    phone._wrong.clear()
    for name in ("JUDGE_NAME", "JUDGE_PASSWORD", "JUDGES_UNTIL"):
        monkeypatch.delenv(name, raising=False)
    return home


def make(owner, name="asha", **more):
    sent = {"name": name, "password": PASSWORD, "ends_on": day(7)} | more
    return send(owner.owner, "POST", "/test-users", sent)


def sign_in(client, name="asha", password=PASSWORD):
    return client.post("/api/judges", json={"name": name, "password": password})


def test_a_name_made_there_opens_a_filled_space_until_its_last_day(owner):
    assert make(owner, " Asha ").status_code == 204
    client = owner.browser()
    assert sign_in(client, "Asha").status_code == 200
    me = client.get("/api/me").json()
    assert me["is_judge"] and me["setup_step"] == "how"
    assert "Nani" in {one["name"] for one in client.get("/api/people").json()}
    [row] = [one for one in owner.db.rows("users") if one["is_judge"]]
    left = datetime.fromisoformat(row["expires_at"]) - datetime.now(UTC)
    assert timedelta(days=7) - timedelta(hours=1) < left <= timedelta(days=8)


def test_the_password_stands_nowhere(owner):
    make(owner)
    assert PASSWORD not in json.dumps([owner.db.rows("test_users"), log(owner)])
    shown = send(owner.owner, "GET", "/test-users").text
    assert "asha" in shown and "hash" not in shown
    assert "asha" not in json.dumps(log(owner))  # the log can't forget a name


def test_the_judges_name_is_shown_without_its_password(owner, monkeypatch):
    assert send(owner.owner, "GET", "/test-users").json()["judges"] is None
    monkeypatch.setenv("JUDGE_NAME", "Made Up Judges")
    monkeypatch.setenv("JUDGE_PASSWORD", PASSWORD)
    monkeypatch.setenv("JUDGES_UNTIL", day(5))
    shown = send(owner.owner, "GET", "/test-users")
    assert shown.json()["judges"] == {"name": "Made Up Judges", "ends_on": day(5)}
    assert PASSWORD not in shown.text


def test_a_wrong_password_or_name_opens_nothing(owner):
    make(owner)
    assert sign_in(owner.browser(), password=PASSWORD + "x").status_code == 403
    assert sign_in(owner.browser(), "someone").status_code == 403
    assert not [one for one in owner.db.rows("users") if one["is_judge"]]


def test_two_names_in_one_browser_get_two_spaces(owner):
    make(owner), make(owner, "bela")
    client = owner.browser()
    sign_in(client)
    first = client.cookies["space"]
    sign_in(client, "bela")
    second = client.cookies["space"]
    assert first != second
    client.post("/api/sign-out")
    sign_in(client)
    assert client.cookies["space"] != second  # nobody gets into the space of another name
    sign_in(client)
    assert len([one for one in owner.db.rows("users") if one["is_judge"]]) == 3


def test_one_that_is_removed_or_over_opens_nothing(owner):
    make(owner), make(owner, "bela")
    bela, asha = send(owner.owner, "GET", "/test-users").json()["test_users"]
    assert send(owner.owner, "DELETE", f"/test-users/{asha['id']}").status_code == 204
    assert sign_in(owner.browser()).status_code == 403
    owner.db.rows("test_users")[0]["ends_on"] = day(-1)
    assert sign_in(owner.browser(), "bela").status_code == 404  # now there is nobody left
    [shown] = send(owner.owner, "GET", "/test-users").json()["test_users"]
    assert shown["id"] == bela["id"] and shown["over"]
    assert send(owner.owner, "DELETE", "/test-users/999").status_code == 404


@pytest.mark.parametrize(
    "wrong",
    [
        {"password": "short"},
        {"name": "a"},
        {"name": "with space"},
        {"ends_on": day(-1)},
        {"ends_on": day(400)},
        {"is_owner": True},
    ],
)
def test_what_isnt_right_makes_nobody(owner, wrong):
    assert make(owner, **wrong).status_code == 422
    assert owner.db.rows("test_users") == []


def test_a_name_is_there_once_and_never_the_judges(owner, monkeypatch):
    make(owner)
    assert (make(owner).status_code, make(owner, "ASHA").json()["detail"]) == (409, "taken")
    monkeypatch.setenv("JUDGE_NAME", "Judge")
    monkeypatch.setenv("JUDGE_PASSWORD", "another-made-up-one")
    monkeypatch.setenv("JUDGES_UNTIL", day(5))
    assert make(owner, "judge").status_code == 409
    assert sign_in(owner.browser(), "judge", "another-made-up-one").status_code == 200


def test_it_is_written_down_first_or_not_done(owner, monkeypatch):
    make(owner)
    [line] = log(owner)
    assert (line["what"], line["new_value"]) == ("test_user", f"until {day(7)}")
    real = owner.db.send

    async def no_log(method, table, **request):
        if (method, table) == ("POST", "admin_log"):
            raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", no_log)
    assert make(owner, "bela").status_code == 503
    assert len(owner.db.rows("test_users")) == 1


def test_before_the_migration_the_judges_still_get_in(owner, monkeypatch):
    owner.db.missing.add("test_users")
    shown = send(owner.owner, "GET", "/test-users").json()
    assert shown == {"ready": False, "judges": None, "test_users": []}
    assert make(owner).json()["detail"] == "not_ready"
    assert sign_in(owner.browser()).status_code == 404


def test_no_browser_reaches_the_table():
    text = MIGRATION.read_text(encoding="utf-8")
    assert "alter table public.test_users enable row level security;" in text
    assert "revoke all on public.test_users from anon, authenticated, service_role;" in text
    assert "create policy" not in text
