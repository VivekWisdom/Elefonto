"""The report on a week of calls to ordinary phones (`scripts/phone_week.py`). All made up."""

from decimal import Decimal

import pytest

from .scripts import script

week = script("phone_week")


def call(outcome, rang=True, **more) -> dict:
    return {"rang_at": "2027-01-02T10:00:00+00:00" if rang else None, "outcome": outcome} | more


def ring(state="connected", **more) -> dict:
    return {
        "state": state,
        "comes": None,
        "free_at": None,
        "talked": None,
        "talked_at": None,
    } | more


def cost(service, unit, amount) -> dict:
    return {"service": service, "unit": unit, "amount": amount}


def test_it_counts_what_rang_what_became_a_talk_and_what_went_wrong():
    calls = [call("talked"), call("talked"), call("no_answer"), call("failed"), call(None)]
    found = week.summed([*calls, call(None, rang=False)], [], [])
    assert (found.started, found.talked) == (5, 2)  # an opened page isn't a call
    assert found.other == {"no_answer": 1, "failed": 1, "not known": 1}


def test_calls_by_the_ai_are_apart_and_only_those_that_bring_the_user_in_can_be_a_talk():
    rings = [
        ring(),  # took a message
        ring("no_answer"),
        ring(comes="phone", free_at="2027-01-02T10:00:09+00:00", talked=True),
        ring(comes="page", free_at="2027-01-02T10:00:09+00:00"),
        # On the page we see it ourselves. On the user's own phone only they can say.
        ring(
            comes="page", free_at="2027-01-02T10:00:09+00:00", talked_at="2027-01-02T10:00:20+00:00"
        ),
        ring("busy", comes="page"),
    ]
    found = week.summed([], rings, [])
    assert (found.messages, found.message_failures) == (2, 1)
    assert (found.set_started, found.set_free, found.set_talked) == (4, 3, 2)


def test_a_talked_minute_costs_all_that_the_calls_used_also_those_that_came_to_nothing():
    costs = [
        cost("phone_agent", "minutes", 4),
        cost("telephony", "pulses", 4),
        cost("put_through", "pulses", 10),
        cost("something_new", "minutes", 1),
    ]
    found = week.summed([call("talked")], [], costs)
    assert found.rupees == Decimal("18.30")  # 4 × 3.50, 4 × 0.20, 10 × 0.35
    assert found.minutes == 5
    assert found.for_a_minute == Decimal("3.66")
    assert found.unpriced == {"something_new"}
    assert week.summed([], [], costs[:1]).for_a_minute is None  # nobody talked


def test_it_says_nothing_about_anybody():
    text = week.told(week.summed([call("talked", person_id=97, code="123")], [ring()], []))
    assert "97" not in text and "123" not in text
    assert "1 of 1" in text


@pytest.mark.parametrize("words", [[], ["--account", "1"], ["--env", "x"]])
def test_the_database_and_the_account_have_to_be_named(words, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["phone_week.py", *words])
    with pytest.raises(SystemExit):
        week.asked()
