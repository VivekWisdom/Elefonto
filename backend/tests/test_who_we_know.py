"""The name and email of an account, how messages speak of the user, feedback, and who may use the
phone line."""

import logging
import re
from pathlib import Path
from uuid import uuid4

import pytest

from elefonto import sign_in, store
from elefonto.api import app as module
from elefonto.api import feedback as thoughts
from elefonto.config import ROOT
from elefonto.core import limits

from .world import world  # noqa: F401

ASHA = sign_in.Known("Asha", "Asha Rao", "asha@example.test")
EMAIL = "tara@example.test"


def owner_of(world):  # noqa: F811
    owner = world.account("Meera")
    world.user(owner)["is_owner"] = True
    return owner


# --- the name and email of an account


def test_each_sign_in_keeps_the_name_and_email_as_they_are_now(world):  # noqa: F811
    account, phone, laptop = uuid4(), world.browser(), world.browser()
    world.known[account] = ASHA
    world.sign_in(phone, account)
    row = world.user(phone)
    assert (row["email"], row["full_name"], row["name"]) == (
        "asha@example.test",
        "Asha Rao",
        "Asha",
    )
    world.known[account] = sign_in.Known("Usha", "Usha Rao", "usha@example.test")
    world.sign_in(laptop, account)
    assert world.user(laptop) is row
    assert (row["email"], row["full_name"], row["name"]) == (
        "usha@example.test",
        "Usha Rao",
        "Asha",
    )


def test_what_google_does_not_say_stays_as_it_was(world):  # noqa: F811
    account, visitor = uuid4(), world.browser()
    world.known[account] = ASHA
    world.sign_in(visitor, account)
    world.known[account] = sign_in.Known()
    world.sign_in(visitor, account)
    assert world.user(visitor)["email"] == "asha@example.test"


def test_they_get_in_when_it_cannot_be_saved_and_nothing_is_logged(world, monkeypatch, caplog):  # noqa: F811
    async def change_user(_user_id, **_values):
        raise store.StoreError("PATCH users: HTTP 500")

    monkeypatch.setattr(store, "change_user", change_user)
    account, visitor = uuid4(), world.browser()
    world.known[account] = ASHA
    with caplog.at_level(logging.DEBUG):
        world.sign_in(visitor, account)
    assert visitor.get("/api/me").json()["signed_in"]
    assert "asha" not in caplog.text.lower() and "StoreError" in caplog.text


def test_neither_can_get_into_a_log_through_an_object():
    user = store.User(1, "Asha", email="asha@example.test")
    assert "example.test" not in repr(user) and "sha" not in repr(ASHA)


def test_only_the_user_sees_their_email(world):  # noqa: F811
    asha, visitor = world.account("Asha", email="asha@example.test"), world.browser()
    visitor.post("/api/visit")
    assert asha.get("/api/me").json()["email"] == "asha@example.test"
    assert visitor.get("/api/me").json()["email"] is None
    assert all(row["email"] is None for row in world.db.rows("users") if row["expires_at"])


def test_everything_goes_when_they_delete_everything(world, monkeypatch):  # noqa: F811
    async def forget_account(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", forget_account)
    monkeypatch.setattr(module.voice, "client", lambda: None)
    asha = world.account("Asha", email="asha@example.test")
    asha.post("/api/feedback", json={"wrote": "Bigger letters, please"})
    assert world.db.rows("feedback")
    assert asha.delete("/api/me").status_code == 204
    assert "asha@example.test" not in str(world.db.tables) and not world.db.rows("feedback")
    assert "space" not in asha.cookies  # with it, the front page would be one that needs a space


def test_an_owner_who_signed_in_loses_the_cookie_too(world, monkeypatch):  # noqa: F811
    async def forget_account(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", forget_account)
    monkeypatch.setattr(module.voice, "client", lambda: None)
    owner = owner_of(world)
    assert "space" in owner.cookies
    assert owner.delete("/api/me").status_code == 204
    assert "space" not in owner.cookies


# --- how messages speak of them


def test_nothing_is_guessed_and_they_can_take_it_back(world):  # noqa: F811
    asha = world.account("Asha")

    def said():
        return asha.get("/api/me").json()["speaks_as"]

    assert said() is None
    assert asha.patch("/api/me", json={"speaks_as": "woman"}).status_code == 204
    assert said() == "woman"
    asha.patch("/api/me", json={"name": "Usha"})  # says nothing about it
    assert said() == "woman"
    asha.patch("/api/me", json={"speaks_as": None})
    assert said() is None
    assert asha.patch("/api/me", json={"speaks_as": "other"}).status_code == 422


# --- what they think of the app


def test_feedback_reaches_only_the_owner_with_who_wrote_it(world):  # noqa: F811
    owner, asha = owner_of(world), world.account("Asha", email="asha@example.test", language="ta")
    for wrote in ("  First  ", "Second"):
        sent = {"wrote": wrote, "version": "a1b2c3d, 0.4.0", "told": True}
        assert asha.post("/api/feedback", json=sent).status_code == 204
    found = owner.get("/api/feedback").json()
    assert found["ready"] is True
    assert [one["wrote"] for one in found["written"]] == ["Second", "First"]
    first = found["written"][0]
    assert (first["name"], first["email"], first["done"]) == ("Asha", "asha@example.test", False)
    assert (first["version"], first["language"]) == ("a1b2c3d, 0.4.0", "ta")


def test_what_was_written_before_people_were_told_has_no_name(world):  # noqa: F811
    owner, asha = owner_of(world), world.account("Asha", email="asha@example.test")
    world.db.missing |= {"rpc/write_feedback", "rpc/read_feedback", "rpc/answer_feedback"}
    assert asha.post("/api/feedback", json={"wrote": "Bigger", "told": True}).status_code == 204
    before = owner.get("/api/feedback").json()
    assert before["ready"] is False and set(before["written"][0]) == {
        *("id", "wrote", "version", "language", "created_at"),
    }
    path = f"/api/admin/feedback/{before['written'][0]['id']}"
    assert owner.put(path, json={"done": True}).status_code == 409
    world.db.missing.clear()
    (now,) = owner.get("/api/feedback").json()["written"]
    assert now["wrote"] == "Bigger" and now["name"] is now["email"] is None
    # It can still be answered, without knowing whose it is.
    assert owner.put(path, json={"done": True, "reply": "They are bigger now"}).status_code == 204
    assert asha.get("/api/feedback/replies").json()[0]["reply"] == "They are bigger now"
    assert owner.get("/api/feedback").json()["written"][0]["name"] is None


def test_a_page_that_didnt_say_so_sends_no_name(world):  # noqa: F811
    """One that was open before the new texts came online."""
    owner, asha = owner_of(world), world.account("Asha", email="asha@example.test")
    asha.post("/api/feedback", json={"wrote": "Bigger"})
    (found,) = owner.get("/api/feedback").json()["written"]
    assert found["name"] is found["email"] is None
    page = (ROOT / "web/components/about.tsx").read_text(encoding="utf-8")
    assert "told: true" in page and "{t.hint}" in page


def test_an_answer_reaches_only_whoever_wrote_and_is_new_until_read(world):  # noqa: F811
    owner, asha, ravi = owner_of(world), world.account("Asha"), world.account("Ravi")
    for wrote in ("One", "Two"):
        asha.post("/api/feedback", json={"wrote": wrote})
    two, one = (each["id"] for each in owner.get("/api/feedback").json()["written"])
    assert asha.get("/api/feedback/replies").json() == []
    path = f"/api/admin/feedback/{one}"
    assert owner.put(path, json={"done": False, "reply": " Thank you "}).status_code == 204
    (got,) = asha.get("/api/feedback/replies").json()
    assert (got["wrote"], got["reply"], got["was_read"]) == ("One", "Thank you", False)
    assert ravi.get("/api/feedback/replies").json() == []
    ravi.post("/api/feedback/replies/read", json={"up_to": got["replied_at"]})
    assert asha.get("/api/feedback/replies").json()[0]["was_read"] is False
    # Another one comes while the first is on the screen, and stays new.
    owner.put(f"/api/admin/feedback/{two}", json={"done": True, "reply": "Yes"})
    read = asha.post("/api/feedback/replies/read", json={"up_to": got["replied_at"]})
    assert read.status_code == 204
    assert [each["was_read"] for each in asha.get("/api/feedback/replies").json()] == [False, True]
    # An answer closes it. It can be opened again, and the answer stays.
    shown = {each["id"]: each for each in owner.get("/api/feedback").json()["written"]}
    assert shown[one]["done"] is shown[one]["was_read"] is True
    owner.put(path, json={"done": False})
    shown = owner.get("/api/feedback").json()["written"]
    assert [(each["id"], each["done"]) for each in shown] == [(one, False), (two, True)]
    assert shown[0]["reply"] == "Thank you"


def test_an_answer_is_in_no_log_and_sends_nothing(world, monkeypatch, caplog):  # noqa: F811
    caplog.set_level("DEBUG")
    owner, asha = owner_of(world), world.account("Asha", email="asha@example.test")
    asha.post("/api/feedback", json={"wrote": "A mango tree", "told": True})
    which = owner.get("/api/feedback").json()["written"][0]["id"]
    owner.put(f"/api/admin/feedback/{which}", json={"done": True, "reply": "A secret garden"})
    (line,) = world.db.rows("admin_log")
    assert (line["what"], line["new_value"]) == (f"feedback:{which}", "answered")
    assert line["about_user"] is None
    said = str(world.db.rows("admin_log")) + caplog.text + str(world.db.asked)
    for part in ("mango", "garden", "Asha", "asha@"):
        assert part not in said
    source = Path(thoughts.__file__).read_text(encoding="utf-8")
    assert not re.search(r"import .*(sarvam|notify|rings|voice)", source)


def test_an_answer_that_doesnt_fit_changes_nothing(world):  # noqa: F811
    owner, asha = owner_of(world), world.account("Asha")
    asha.post("/api/feedback", json={"wrote": "One"})
    which = owner.get("/api/feedback").json()["written"][0]["id"]
    for wrong in ({}, {"done": True, "reply": " "}, {"done": True, "reply": "a" * 1001}):
        assert owner.put(f"/api/admin/feedback/{which}", json=wrong).status_code == 422
    assert owner.put("/api/admin/feedback/98765", json={"done": True}).status_code == 404
    assert asha.put(f"/api/admin/feedback/{which}", json={"done": True}).status_code == 404
    assert world.browser().get("/api/feedback/replies").status_code == 401
    assert owner.get("/api/feedback").json()["written"][0]["done"] is False


def test_feedback_has_a_length_and_a_daily_limit(world):  # noqa: F811
    asha = world.account("Asha")
    for wrong in ({"wrote": " "}, {"wrote": "a" * 1001}, {"wrote": "a", "version": "<b>"}, {}):
        assert asha.post("/api/feedback", json=wrong).status_code == 422
    assert world.browser().post("/api/feedback", json={"wrote": "a"}).status_code == 401
    each, _ = limits.a_day(limits.Kind.FEEDBACK)
    for _ in range(each):
        assert asha.post("/api/feedback", json={"wrote": "a" * 1000}).status_code == 204
    refused = asha.post("/api/feedback", json={"wrote": "a"})
    assert (refused.status_code, refused.json()["detail"]) == (429, limits.TooMany.YOURS)
    assert len(world.db.rows("feedback")) == each


# --- who may use the phone line


def test_the_owner_gives_access_by_email_and_takes_it_back(world):  # noqa: F811
    owner, tara = owner_of(world), world.account("Tara", email=EMAIL)
    world.account("Asha", email="asha@example.test")
    given = {"email": " Tara@Example.test ", "allowed": True}
    assert owner.put("/api/access", json=given).status_code == 204
    assert world.user(tara)["phone_access"] is True
    assert owner.put("/api/access", json=given | {"allowed": False}).status_code == 204
    assert world.user(tara)["phone_access"] is False


def test_an_email_that_nobody_signed_in_with_is_said_to_be_unknown(world):  # noqa: F811
    owner = owner_of(world)
    for wrong in ({}, {"email": EMAIL}, {"email": EMAIL, "allowed": True, "more": 1}, None):
        assert owner.put("/api/access", json=wrong).status_code == 422
    for email in ("nobody@example.test", "*@example.test", "%" * 3):
        answer = owner.put("/api/access", json={"email": email, "allowed": True})
        assert (answer.status_code, answer.json()["detail"]) == (404, "unknown")


@pytest.mark.parametrize(
    ("method", "path", "sent"),
    [
        ("PUT", "/api/access", {"email": EMAIL, "allowed": True}),
        ("PUT", "/api/access", {}),
        ("PUT", "/api/access", "{broken"),
        ("PUT", "/api/access", None),
        ("POST", "/api/access", {}),
        ("PATCH", "/api/access", {}),
        ("DELETE", "/api/access", None),
        ("OPTIONS", "/api/access", None),
        ("GET", "/api/numbers", None),
        ("GET", "/api/feedback", None),
    ],
)
def test_anyone_else_gets_the_answer_of_a_missing_page(world, method, path, sent):  # noqa: F811
    tara, visitor = world.account("Tara", email=EMAIL), world.browser()
    visitor.post("/api/visit")
    for client in (tara, visitor, world.browser()):
        missing = client.get("/api/no-such-page")
        body = {"json": sent}
        if isinstance(sent, str):
            body = {"content": sent, "headers": {"Content-Type": "application/json"}}
        answer = client.request(method, path, **body)
        assert (answer.status_code, answer.json()) == (missing.status_code, missing.json())
    assert not any(row["phone_access"] for row in world.db.rows("users"))


def test_no_email_or_feedback_is_in_the_address_of_a_request_to_the_database(world, monkeypatch):  # noqa: F811
    """Addresses end up in logs, also at Supabase."""

    async def forget_account(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", forget_account)
    monkeypatch.setattr(module.voice, "client", lambda: None)
    owner, tara = owner_of(world), world.account("Tara", email=EMAIL)
    for email in (EMAIL, "nobody@example.test"):
        for allowed in (True, False):
            owner.put("/api/access", json={"email": email, "allowed": allowed})
    owner.get("/api/admin/accounts")
    owner.post("/api/admin/accounts", json={"email": EMAIL})
    owner.post("/api/admin/line/look", json={"email": EMAIL})
    tara.patch("/api/me", json={"speaks_as": "woman", "name": "Tara"})
    assert tara.get("/api/me").json()["email"] == EMAIL
    tara.post("/api/feedback", json={"wrote": f"Write to {EMAIL}"})
    owner.get("/api/feedback")
    world.sign_in(tara, next(iter(world.known)))
    tara.delete("/api/me")
    assert len(world.db.asked) > 20
    assert "example.test" not in str(world.db.asked)
