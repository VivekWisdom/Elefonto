"""Reporting a text: what the admin sees of it, and what stays between the two."""

import asyncio
import json
import logging
import re
from datetime import UTC, datetime, timedelta

import pytest

from elefonto.config import ROOT
from elefonto.core import deactivated, limits
from elefonto.stores import reports as kept

from .test_admin import log, send
from .test_deactivated import closed, delete
from .test_direct_texts import SECRET, entries, on, page, two, write  # noqa: F401
from .test_switches import off

MIGRATION = next((ROOT / "supabase/migrations").glob("*_text_reports.sql")).read_text()
OTHER = "Nobody reads this one"


@pytest.fixture
def sent(world, two):  # noqa: F811
    """Meera wrote two texts to Tara, who reports the first. Asha runs the app."""
    one, other, mine, theirs = two
    world.owner = world.account("Asha", is_owner=True)
    world.user(one)["email"], world.user(other)["email"] = "meera@x.example", "tara@x.example"
    world.meera, world.tara, world.mine, world.theirs = one, other, mine, theirs
    write(one, mine, SECRET)
    write(one, mine, OTHER)
    world.which = entries(other, theirs)[0]["id"]
    world.told.clear()
    return world


def report(world, client=None, person=None, which=None, **more):
    path = f"{page(person or world.theirs)}/texts/{which or world.which}/report"
    wanted = {"reason": "threat", "with_text": False, "end": False} | more
    return (client or world.tara).post(path, json=wanted)


def listed(world) -> list[dict]:
    answer = send(world.owner, "GET", "/reports")
    assert answer.status_code == 200, answer.text
    return answer.json()["reports"]


# --- what is sent


def test_without_the_tick_the_admin_sees_who_why_and_when_and_no_text(sent):
    assert report(sent).status_code == 204
    [found] = listed(sent)
    assert (found["reason"], found["done"], found["text"]) == ("threat", False, None)
    assert found["by"]["email"] == "tara@x.example"
    assert found["about"]["email"] == "meera@x.example"
    assert found["about"]["deactivated"] is False
    [row] = sent.db.rows("text_reports")
    assert row["nonce"] is None and row["ciphertext"] is None
    shown = send(sent.owner, "GET", "/reports").text
    assert SECRET not in shown and OTHER not in shown


def test_with_the_tick_only_that_text_goes_along_as_it_was_written(sent):
    assert report(sent, with_text=True).status_code == 204
    assert listed(sent)[0]["text"] == SECRET
    assert OTHER not in send(sent.owner, "GET", "/reports").text
    [row] = sent.db.rows("text_reports")
    assert SECRET not in json.dumps(row)  # locked


def test_the_page_never_says_what_the_text_was(sent):
    """The server reads it from their own copy, so nobody can put words into somebody's mouth."""
    assert report(sent, text="I never wrote this").status_code == 422


@pytest.mark.parametrize("wrong", [{"reason": "ugly"}, {"with_text": None}, {"end": "maybe"}])
def test_every_field_has_to_be_right(sent, wrong):
    assert report(sent, **wrong).status_code == 422
    assert not sent.db.rows("text_reports")


# --- which texts


def test_only_a_text_that_somebody_else_wrote_to_them(sent):
    own = entries(sent.meera, sent.mine)[0]["id"]
    assert report(sent, sent.meera, sent.mine, own).status_code == 404
    assert report(sent, sent.meera, sent.mine).status_code == 404  # Tara's copy
    assert report(sent, sent.owner).status_code == 404
    assert report(sent, which="00000000-0000-4000-8000-000000000000").status_code == 404
    assert not sent.db.rows("text_reports")


def test_one_that_cant_be_opened_can_be_reported_without_its_text(sent):
    for row in sent.db.rows("direct_texts"):
        row["ciphertext"] = "broken"
    assert report(sent, with_text=True).status_code == 204
    assert [(one["text"], one["broken"]) for one in listed(sent)] == [(None, False)]


def test_a_second_report_of_a_text_takes_the_place_of_the_first(sent):
    report(sent, with_text=True)
    assert report(sent, reason="fraud").status_code == 204
    [found] = listed(sent)
    assert (found["reason"], found["text"]) == ("fraud", None)


def test_also_once_the_two_are_no_longer_connected(sent):
    sent.tara.delete(f"/api/people/{sent.theirs['id']}/connection")
    assert report(sent, with_text=True).status_code == 204
    assert listed(sent)[0]["text"] == SECRET


def test_not_once_the_other_account_is_gone(sent, monkeypatch):
    delete(sent, sent.meera, monkeypatch)
    assert report(sent).status_code in (404, 409)
    assert not sent.db.rows("text_reports")


# --- the other one


def test_whoever_is_reported_learns_nothing(sent):
    before = sent.meera.get(f"/api/people/{sent.mine['id']}").json()
    assert report(sent, with_text=True).status_code == 204
    assert sent.meera.get(f"/api/people/{sent.mine['id']}").json() == before
    assert not [name for name, *_ in sent.told if name == "Meera"]
    assert write(sent.meera, sent.mine, "Still here").status_code == 201


def test_the_connection_ends_only_with_its_own_tick(sent):
    report(sent)
    assert sent.theirs["stopped_at"] is None
    assert report(sent, end=True).status_code == 204
    assert sent.theirs["stopped_at"] and sent.mine["stopped_at"]
    assert write(sent.meera, sent.mine).status_code == 409


# --- the admin


def test_the_owner_is_told_that_there_is_one_and_nothing_else(sent):
    report(sent, with_text=True)
    [(name, note, _)] = sent.told
    assert (name, note["kind"], note["open"]) == ("Asha", "reported", "/admin")
    assert not re.search("Meera|Tara|Saffron|threat", json.dumps(note))


def test_a_failed_notice_changes_nothing(sent, monkeypatch):
    async def fails(*_, **__):
        raise RuntimeError

    monkeypatch.setattr("elefonto.notify.tell", fails)
    assert report(sent).status_code == 204
    assert len(listed(sent)) == 1


def test_closing_one_deletes_the_text_and_is_written_down_without_a_name(sent):
    report(sent, with_text=True)
    [found] = listed(sent)
    path = f"/reports/{found['id']}"
    for _ in range(2):
        assert send(sent.owner, "PUT", path, {"done": True}).status_code == 204
    [row] = sent.db.rows("text_reports")
    assert row["done_at"] and row["nonce"] is None and row["ciphertext"] is None
    [found] = listed(sent)
    assert found["done"] is True and found["text"] is None
    [line] = log(sent)
    assert (line["what"], line["new_value"]) == (f"report:{found['id']}", "done")
    assert line["about_user"] is None
    assert send(sent.owner, "PUT", "/reports/999", {"done": True}).status_code == 404


def test_the_open_ones_come_first_and_are_counted(sent):
    report(sent)
    second = entries(sent.tara, sent.theirs)[1]["id"]
    send(sent.owner, "PUT", f"/reports/{listed(sent)[0]['id']}", {"done": True})
    report(sent, which=second, reason="other")
    assert [one["done"] for one in listed(sent)] == [False, True]
    assert send(sent.owner, "GET", "").json()["open_reports"] == 1


def test_nobody_else_can_read_or_close_one(sent):
    report(sent)
    for client in (sent.tara, sent.meera, sent.browser()):
        assert send(client, "GET", "/reports").status_code == 404
        assert send(client, "PUT", "/reports/1", {"done": True}).status_code == 404


def test_one_that_cant_be_opened_hides_no_other(sent):
    report(sent, with_text=True)
    sent.db.rows("text_reports")[0]["ciphertext"] = "broken"
    second = entries(sent.tara, sent.theirs)[1]["id"]
    report(sent, which=second, with_text=True)
    found = {one["text"]: one["broken"] for one in listed(sent)}
    assert found == {OTHER: False, None: True}


# --- when it goes on, and when it goes


def test_a_deactivated_account_can_report_too(sent):
    closed(sent, sent.tara)
    assert report(sent, end=True).status_code == 204
    assert limits.Kind.REPORT in deactivated.STILL_USES


def test_the_days_money_never_stops_it_but_a_flood_does(sent, monkeypatch):
    assert limits.Kind.REPORT in limits.GOES_ON
    monkeypatch.setitem(limits._A_DAY, limits.Kind.REPORT, (1, 100))
    assert report(sent).status_code == 204
    assert report(sent).status_code == 429


def test_switched_off_there_is_no_new_one_and_the_old_ones_stay(sent):
    report(sent)
    assert sent.tara.get("/api/me").json()["can_report"] is True
    off(sent.db, "reports")
    assert report(sent).status_code == 404
    assert sent.tara.get("/api/me").json()["can_report"] is False
    assert len(listed(sent)) == 1


def test_it_goes_with_either_account(sent, monkeypatch):
    report(sent, with_text=True)
    delete(sent, sent.meera, monkeypatch)
    assert listed(sent) == []
    assert "about_user bigint not null references public.users (id) on delete cascade" in MIGRATION


def test_a_closed_one_goes_after_90_days_and_an_open_one_never(sent):
    report(sent)
    [row] = sent.db.rows("text_reports")
    long_ago = (datetime.now(UTC) - timedelta(days=91)).isoformat()
    row["created_at"] = long_ago
    asyncio.run(kept.forget_old())
    assert sent.db.rows("text_reports") == [row]
    row["done_at"] = long_ago
    asyncio.run(kept.forget_old())
    assert not sent.db.rows("text_reports")
    assert "reports_kept.forget_old," in (ROOT / "backend/src/elefonto/api/app.py").read_text()


def test_no_text_or_name_is_in_a_log(sent, caplog):
    caplog.set_level(logging.DEBUG)
    report(sent, with_text=True)
    listed(sent)
    for part in (SECRET, "Meera", "meera@", "tara@"):
        assert part not in caplog.text


def test_browsers_never_reach_the_table():
    assert "alter table public.text_reports enable row level security" in MIGRATION
    assert "revoke all on public.text_reports from public, anon, authenticated" in MIGRATION
    assert "create policy" not in MIGRATION
