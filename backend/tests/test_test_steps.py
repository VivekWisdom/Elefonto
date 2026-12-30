"""The list of features with their test steps: for the owner only, never on the live site, and right
about what is on. All made up."""

from elefonto import switches
from elefonto.api import test_steps
from elefonto.config import app_name
from elefonto.stores.admin import Kept

from .test_admin import home, overview  # noqa: F401
from .test_live import house  # noqa: F401

PATH = "/api/admin/testing"


def read(home) -> dict[str, dict]:  # noqa: F811
    return {one["id"]: one for one in home.owner.get(PATH).json()["features"]}


def test_only_the_owner_gets_it(home):  # noqa: F811
    assert home.owner.get(PATH).status_code == 200
    assert home.other.get(PATH).status_code == 404
    home.other.cookies.clear()
    assert home.other.get(PATH).status_code == 404


def test_the_live_site_doesnt_have_it(home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert overview(home)["testing"] is True and home.owner.get(PATH).status_code == 200
    monkeypatch.setenv("VERCEL_ENV", "production")
    assert overview(home)["testing"] is False and home.owner.get(PATH).status_code == 404


def test_a_feature_is_on_only_with_all_that_it_needs(home, monkeypatch):  # noqa: F811
    needs = next(one.needs for one in test_steps.entries() if one.id == "phone-own-line")
    assert len(needs) == 2
    for name in needs:
        monkeypatch.delenv(name, raising=False)
    for name in needs:
        assert read(home)["phone-own-line"]["on"] is False
        monkeypatch.setenv(name, "some secret")
    assert read(home)["phone-own-line"]["on"] is True
    assert "some secret" not in home.owner.get(PATH).text
    for empty in ("", " ", "0"):
        monkeypatch.setenv(needs[0], empty)
        assert read(home)["phone-own-line"]["on"] is False


def test_it_says_what_the_owner_switched_off(home):  # noqa: F811
    assert read(home)["chat"]["switched_off"] == []
    switches._heard(Kept(off=frozenset({"chat"})))
    found = read(home)
    assert found["chat"]["switched_off"] == ["chat"] and found["elephant"]["switched_off"] == []


def test_every_entry_is_whole_and_the_newest_stands_first():
    every = test_steps.entries()
    assert len({one.id for one in every}) == len(every) > 30
    days = [one.since for one in every]
    assert days == sorted(days, reverse=True)
    for one in every:
        assert one.steps and one.good and one.what.endswith("."), one.id
        # What is missing is said only of something that can be off.
        assert bool(one.missing) == bool(one.waits_for), one.id
        assert one.needs or not one.missing, one.id
    text = "".join(one.model_dump_json() for one in every)
    assert "{app}" not in text and app_name() in text
