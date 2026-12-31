"""Whether something they told the AI is still to come. A plan for ten at night was once asked after at half
past five: "Did you call?"."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from elefonto.core import companion
from elefonto.core.companion import Memory
from elefonto.core.language import Language
from elefonto.core.plan_time import When, when
from elefonto.core.recap import Kind

INDIA = ZoneInfo("Asia/Kolkata")
SAID = datetime(2026, 12, 31, 17, 22, tzinfo=INDIA)  # a Thursday
AHEAD, OPEN, OVER = When.AHEAD, When.OPEN, When.OVER


def after(**time) -> datetime:
    return SAID + timedelta(**time)


def on(day: int, hour: int, minute: int = 0, month: int = 1) -> datetime:
    return datetime(2027 if month < 12 else 2026, month, day, hour, minute, tzinfo=INDIA)


@pytest.mark.parametrize(
    ("text", "now", "expected"),
    [
        # A time of the clock
        ("Will call daughter at 10 p.m.", after(minutes=4), AHEAD),
        ("Will call daughter at 10 PM.", on(31, 21, 59, 12), AHEAD),
        ("Will call daughter at ten at night.", after(minutes=4), AHEAD),
        ("Will call daughter at 22:00.", after(minutes=4), AHEAD),
        ("Will call daughter at 10 p.m.", on(31, 22, 20, 12), OPEN),  # it may go on just now
        ("Will call daughter at 10 p.m.", on(31, 23, 30, 12), OVER),
        ("Will call daughter at 10 p.m.", on(1, 9), OVER),
        ("Will call daughter at half past seven in the evening.", on(31, 19, 0, 12), AHEAD),
        ("Will call daughter at 10.", after(minutes=4), AHEAD),  # at night or in the morning
        ("Will call daughter at 10.", on(1, 1), OPEN),
        ("Will call daughter at 10.", on(1, 12), OVER),
        ("Will call daughter at 5 p.m.", after(minutes=4), AHEAD),  # so tomorrow
        # A deadline can be met before it, and "after" says no end
        ("Will call daughter by 10 p.m.", after(minutes=4), OPEN),
        ("Will call daughter before 10 p.m.", on(1, 9), OVER),
        ("Will call daughter after 10 p.m.", after(minutes=4), AHEAD),
        ("Will call daughter after 10 p.m.", on(31, 23, 30, 12), OPEN),
        # A day
        ("Going to the market tomorrow.", after(minutes=4), AHEAD),
        ("Going to the market tomorrow.", on(1, 12), OPEN),
        ("Going to the market tomorrow.", on(2, 9), OVER),
        ("Going to the market tomorrow morning.", on(1, 15), OVER),
        ("Going to the bank at 11 a.m. tomorrow.", on(1, 10), AHEAD),
        ("Going to Pune the day after tomorrow.", on(1, 20), AHEAD),
        ("Going to Pune in three days.", on(2, 20), AHEAD),
        ("Watching a film tonight.", after(minutes=4), AHEAD),
        ("Watching a film tonight.", on(31, 21, 0, 12), OPEN),
        ("Watching a film tonight.", on(1, 9), OVER),
        ("Sister Geeta is coming on Sunday.", on(2, 20), AHEAD),  # Sunday is the 3rd
        ("Sister Geeta is coming on Sunday.", on(4, 9), OVER),
        ("Sister Geeta is coming next Sunday.", on(4, 9), OPEN),  # the 3rd, or the 10th
        ("Sister Geeta is coming next Sunday.", on(11, 9), OVER),
        ("Going to a fair on Thursday.", on(2, 9), OPEN),  # said on a Thursday
        ("Going to Banaras next week.", after(minutes=4), AHEAD),
        ("Going to Banaras next week.", on(6, 9), OPEN),
        ("Going to Banaras next week.", on(12, 9), OVER),
        ("Going to Banaras next month.", on(20, 9), OPEN),
        ("Going to Banaras next month.", on(2, 9, month=2), OVER),
        ("Going to Banaras on 14 January.", on(13, 9), AHEAD),
        ("Going to Banaras on January 14th.", on(15, 9), OVER),
        # Nothing to go by, or something that comes again
        ("Going to Banaras soon.", on(20, 9), OPEN),
        ("Will get three cows.", on(20, 9), OPEN),
        ("Will call daughter every day at 10 p.m.", after(minutes=4), OPEN),
        ("Will call daughter on Sundays.", after(minutes=4), OPEN),
        ("Will go in the May holidays.", after(minutes=4), OPEN),
        ("", after(minutes=4), OPEN),
    ],
)
def test_what_is_still_to_come(text, now, expected):
    assert when(text, SAID, now) is expected


def test_a_time_early_in_the_night_belongs_to_the_evening_before():
    said = datetime(2026, 12, 31, 23, 30, tzinfo=INDIA)
    assert when("Will call daughter at 1 a.m.", said, said + timedelta(minutes=30)) is AHEAD
    assert when("Will call daughter at 1 a.m.", said, said + timedelta(hours=4)) is OVER


# --- what the AI reads of it


def told(text: str, now: datetime, kind: Kind = Kind.PLAN, **given) -> str:
    memories = [Memory(kind, text, SAID)]
    return companion.instructions("Asha", "Kamla", Language.HINDI, memories, now, **given)


COMING = "Still to come"


def test_a_plan_for_tonight_is_not_asked_after_in_the_afternoon():
    text = told("Will call daughter at 10 p.m.", after(minutes=4))
    before, ahead = text.split(COMING)
    assert "- today: Will call daughter at 10 p.m." in ahead
    assert "daughter" not in before
    assert "never ask whether it is done" in ahead
    assert "Thursday 31 December 2026, 5:26 PM" in text


def test_afterwards_it_may_ask_how_it_went():
    text = told("Will call daughter at 10 p.m.", on(1, 9))
    assert COMING not in text
    assert "- yesterday: Will call daughter at 10 p.m. (over by now)" in text


def test_what_could_be_either_is_left_open():
    text = told("Going to the market tomorrow.", on(1, 12))
    assert COMING not in text and "(over by now)" not in text
    assert "- yesterday: Going to the market tomorrow." in text


def test_what_the_recap_called_a_fact_can_be_ahead_too():
    assert COMING in told("Will call daughter at 10 p.m.", after(minutes=4), Kind.FACT)
    assert COMING in told("Is going to call daughter at 10 p.m.", after(minutes=4), Kind.MESSAGE)


def test_a_habit_is_not_a_plan():
    assert COMING not in told("Has tea at 6 p.m. with the neighbour.", after(minutes=4), Kind.FACT)


def test_what_happened_is_never_still_to_come():
    text = told("Went to bed at 10.", after(minutes=4), Kind.STORY)
    assert COMING not in text and "(over by now)" not in text


def test_without_a_known_zone_it_is_told_no_time():
    """People picked from contacts: the zone is only the user's own, so it would be a guess."""
    text = told("Will call daughter at 10 p.m.", after(minutes=4), knows_time=False)
    assert "5:26" not in text and "Now it is" not in text
    assert COMING not in text
    assert "- today: Will call daughter at 10 p.m." in text


def test_a_first_call_knows_the_time_too():
    text = companion.instructions("Asha", "Kamla", Language.HINDI, (), after(minutes=4))
    assert "Thursday 31 December 2026, 5:26 PM" in text
    assert "never say the time" in text
    midnight = companion.instructions("Asha", "Kamla", Language.HINDI, (), on(1, 0, 5))
    assert "Friday 1 January 2027, 12:05 AM" in midnight


def test_what_they_say_they_will_do_is_not_done_yet():
    """Within one call too."""
    text = companion.instructions("Asha", "Kamla", Language.HINDI)
    assert "will do later" in text and "never ask whether they have done it" in text


@pytest.mark.parametrize("language", Language)
def test_the_first_question_of_a_later_call_asks_how_it_went_only_if_it_is_over(language):
    text = companion.recall(language)
    assert "only if it is over" in text
    assert "still to come" in text
