"""A message that a stranger left on the phone line gets a warning if it may be fraud."""

import asyncio

import pytest

from elefonto import faults, phone_line, store, switches
from elefonto.core import guard
from elefonto.core.flow import Event
from elefonto.core.guard import Caution
from elefonto.sarvam import recap as writer
from elefonto.stores.admin import Kept

from .test_phone_line import USER, after, call  # noqa: F401  (a fixture)
from .test_rules import person


@pytest.fixture
def line(after, monkeypatch, no_database):  # noqa: F811
    """`order` has what was saved, and `scores` what Prism finds. None: it doesn't answer."""
    monkeypatch.setenv("GUARD", "1")
    after |= {"scores": {}, "order": [], "asked": 0, "faults": []}

    async def ask_safely(_seconds, _sarvam, questions, _state):
        after["asked"] += 1
        if after["scores"] is None:
            return None
        return {key: {"noul": after["scores"].get(key, 0.02)} for key in questions}

    async def warn(call_id, warning):
        after["order"].append(warning)

    async def finish_other(*_, **more):
        after["order"].append("urgent" if more.get("urgent") else "message")

    async def note(fault, *_):
        after["faults"].append(fault)

    monkeypatch.setattr(phone_line.stranger.prism, "ask_safely", ask_safely)
    monkeypatch.setattr(store, "warn_of_other", warn)
    monkeypatch.setattr(store, "finish_other", finish_other)
    monkeypatch.setattr(faults, "note", note)
    return after


def take(who=None):
    asyncio.run(phone_line.take(call(), USER, who))


def test_a_message_that_may_be_fraud_has_its_warning_before_it_can_be_read(line):
    line["scores"] = {"code": 0.9, "threat": 0.9}
    take()
    assert line["order"] == [Caution.FRAUD, "message"]


def test_a_harmless_one_has_none(line):
    take()
    assert line["order"] == ["message"]


def test_prisms_silence_is_said_and_never_taken_for_all_right(line):
    line["scores"] = None
    take()
    assert line["order"] == [Caution.UNCHECKED, "message"]


def test_a_call_for_help_is_saved_first_and_may_still_be_fraud(line):
    line["events"] = {Event.EMERGENCY}
    line["scores"] = {"money": 0.9, "secrecy": 0.9}
    take()
    assert line["order"] == ["urgent", Caution.FRAUD]


@pytest.mark.parametrize("broken", [store.StoreError("down"), KeyError("strange")])
def test_whatever_breaks_there_the_message_is_kept(line, monkeypatch, broken):
    async def warn(*_):
        raise broken

    monkeypatch.setattr(store, "warn_of_other", warn)
    line["scores"] = {"code": 0.9, "threat": 0.9}
    take()
    assert line["order"] == ["message"]
    assert line["faults"] == [faults.Fault.SAVE]


def test_a_message_that_couldnt_be_written_down_keeps_its_warning(line, monkeypatch):
    async def write(*_):
        raise writer.RecapError("no")

    monkeypatch.setattr(writer, "write", write)
    line["scores"] = {"code": 0.9, "threat": 0.9}
    take()
    assert line["order"] == [Caution.FRAUD]
    assert "other_failed" in line["saved"]


def test_people_on_the_list_are_never_looked_at_like_that(line):
    take(person())
    assert line["asked"] == 0


def test_without_the_guard_nothing_is_asked_and_nothing_changes(line, monkeypatch):
    monkeypatch.delenv("GUARD")
    line["scores"] = {"code": 0.9, "threat": 0.9}
    take()
    assert (line["asked"], line["order"]) == (0, ["message"])


def test_the_column_is_asked_for_only_while_it_is_on(world, monkeypatch):
    user = world.user(world.account("Kamla"))
    row = {"user_id": user["id"], "phone_ending": "0001", "warning": Caution.FRAUD}
    world.db._add("other_calls", row, "", {})
    [found] = asyncio.run(store.other_calls_of(user["id"]))
    assert "warning" not in found  # the migration may not be there yet
    monkeypatch.setenv("GUARD", "1")
    [found] = asyncio.run(store.other_calls_of(user["id"]))
    assert found["warning"] == guard.Caution.FRAUD


def test_switched_off_on_the_admin_page_nothing_is_looked_at_and_the_message_is_kept(line):
    switches._heard(Kept(off=frozenset({"guard"})))
    line["scores"] = {"code": 0.9, "threat": 0.9}
    take()
    assert line["order"] == ["message"]
