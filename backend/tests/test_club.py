"""A club: nobody gets a call during its training or a match. The rest is as in any circle."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from elefonto.core import week
from elefonto.core.week import Busy, Caller, Change, Kind, Line, Problem

from .test_planner import DAILY, FREE, YES, ZONE, Cowork, change, cowork, says  # noqa: F401
from .test_week import KAMLA, SUNDAY, YOU, about, at, every_line_passes, free, times

ALL_DAY = replace(YOU, free=(free("06:00", "23:00"),))
ANY_TIME = replace(KAMLA, relation="friend", availability=times("09:00", "20:00"))


def busy(start, end, days=DAILY):
    return Busy(**{"days": days, "from": start, "to": end})


def club(*matches, **changed):
    values = {"kind": Kind.CLUB, "people": (ANY_TIME,), "callers": (ALL_DAY,), "busy": matches}
    return about(**(values | changed))


def during(match: Busy, when: datetime, zone: str = ZONE) -> bool:
    """Written without the code it checks: any minute of the last two days that starts one."""
    here = when.astimezone(ZoneInfo(zone))
    for back in (0, 1):
        day = here.date() - timedelta(days=back)
        ends = day if match.end > match.start else day + timedelta(days=1)
        start, end = (
            datetime.fromisoformat(f"{on}T{clock}").replace(tzinfo=ZoneInfo(zone))
            for on, clock in ((day, match.start), (ends, match.end))
        )
        if day.weekday() in match.days and start <= here < end:
            return True
    return False


def test_a_call_waits_until_training_is_over():
    found = club(busy("08:00", "10:15"))
    [line] = week.make(found).lines
    assert line.at == at(27, 10, 15)
    assert week.why_not(found, replace(line, at=at(27, 9, 30))) is Problem.NOT_FREE
    assert week.why_not(found, replace(line, at=at(27, 10, 0))) is Problem.NOT_FREE
    assert week.why_not(replace(found, busy=()), replace(line, at=at(27, 9, 30))) is None


def test_a_call_never_runs_into_training():
    """Half an hour, as between two calls of one caller."""
    found = club(busy("11:00", "19:55"))
    for minute, reason in ((0, None), (30, None), (31, Problem.NOT_FREE), (59, Problem.NOT_FREE)):
        assert week.why_not(found, Line(1, "you", SUNDAY, at(27, 10, minute))) is reason, minute
    # From 10:20 to 10:55 there is time, but not from a quarter of an hour on.
    tight = replace(ANY_TIME, availability=times("10:20", "20:00", days=[6]), every_days=7)
    found = club(busy("10:55", "19:45"), people=(tight,))
    assert not [one for one in week.make(found).lines if one.at]
    # Training that starts after the last hour for calls still keeps the end of the day free.
    late = Line(1, "you", SUNDAY, at(27, 19, 45))
    assert week.why_not(club(busy("20:00", "22:00")), late) is Problem.NOT_FREE
    assert week.why_not(club(), late) is None


def test_two_calls_of_one_caller_also_end_before_training():
    people = tuple(replace(ANY_TIME, id=n, every_days=7) for n in (1, 2, 3))
    found = club(busy("10:00", "20:30"), people=people)
    for line in week.make(found).lines:
        assert "09:00" <= f"{line.at.astimezone(ZoneInfo(ZONE)):%H:%M}" <= "09:30"


def test_only_on_the_days_it_takes_place():
    found = club(busy("06:00", "21:00", [6]))  # Sundays
    [line] = week.make(found).lines
    assert (line.day, line.at) == (date(2026, 12, 28), at(28, 9))


def test_one_that_goes_on_past_midnight_belongs_to_the_day_it_starts():
    """Saturday from 22:00 to 09:45 in the morning."""
    late = busy("22:00", "09:45", [5])
    [line] = week.make(club(late)).lines
    assert line.at == at(27, 9, 45)
    # Not on Saturday morning, when it hasn't begun.
    saturday = date(2027, 1, 2)
    morning = Line(1, "you", saturday, at(27, 9) + timedelta(days=6))
    assert week.why_not(club(late), morning) is None
    # One that ends at midnight takes nothing from the next day.
    [line] = week.make(club(busy("22:00", "00:00", [5]))).lines
    assert line.at == at(27, 9)


def test_it_is_on_the_users_clock_wherever_the_others_live():
    """Training in New York from 21:00 to 01:00 is 07:30 to 11:30 the next morning in India."""
    you = replace(YOU, timezone="America/New_York", free=(free("00:00", "23:59"),))
    asha = Caller("c1", "Asha", "Asia/Dubai", (free("00:00", "23:59"),))
    training = busy("21:00", "01:00", [5])
    for caller in (you, asha):  # nobody else calls then either
        found = club(training, callers=(you, asha))
        early = Line(1, caller.key, SUNDAY, at(27, 11))
        assert week.why_not(found, early) is Problem.NOT_FREE
        assert week.why_not(found, replace(early, at=at(27, 11, 30))) is None
    assert week.make(club(training, callers=(you,))).lines[0].at == at(27, 11, 30)
    # The same clock times in India take nothing from an Indian day.
    assert week.make(club(training)).lines[0].at == at(27, 9)


def test_it_keeps_its_hour_when_the_clocks_change():
    """London goes back an hour on 25 October 2026: 10:00 there was 14:30 in India, then 15:30."""
    now = datetime(2026, 10, 23, 6, tzinfo=UTC)
    you = replace(YOU, timezone="Europe/London", free=(free("00:00", "23:59"),))
    person = replace(ANY_TIME, availability=times("14:30", "17:00"), every_days=1)
    found = club(
        busy("10:00", "11:00"), callers=(you,), people=(person,), now=now, starts=date(2026, 10, 24)
    )
    clocks = [
        line.at.astimezone(ZoneInfo(ZONE)).strftime("%H:%M") for line in week.make(found).lines
    ]
    assert clocks == ["15:30"] + ["14:30"] * 6


@pytest.mark.parametrize(
    "person", [ANY_TIME, replace(ANY_TIME, availability=times("09:00", "09:30"))]
)
def test_with_no_time_left_nobody_is_called(person):
    always = club(busy("08:00", "20:15"), people=(person,))
    plan = week.make(always)
    assert (plan.lines, plan.left_out) == ((), (1,))


def test_a_day_without_a_time_is_given_only_if_some_of_it_is_left():
    unknown = replace(ANY_TIME, availability={"usual": [], "once": [], "away": []})
    nobody_said = replace(YOU, free=())
    for people, callers in (((unknown,), (ALL_DAY,)), ((ANY_TIME,), (nobody_said,))):
        found = club(busy("08:00", "20:00", [6]), people=people, callers=callers)
        [line] = week.make(found).lines
        assert (line.day, line.at) == (date(2026, 12, 28), None)


@pytest.mark.parametrize("zone", [ZONE, "America/Los_Angeles", "Pacific/Auckland"])
def test_no_line_of_any_plan_is_during_a_match(zone):
    you = replace(YOU, timezone=zone, free=(free("00:00", "23:59"),))
    asha = Caller("c1", "Asha", "Asia/Dubai", (free("05:00", "23:00"),))
    matches = (
        busy("09:00", "12:00", [0, 3]),
        busy("17:00", "19:30", [1, 5]),
        busy("21:30", "02:00", [2, 4, 6]),
        busy("23:00", "11:00", [6]),
    )
    people = tuple(
        replace(ANY_TIME, id=n, every_days=n, availability=times(*hours))
        for n, hours in enumerate((("09:00", "12:00"), ("16:00", "20:00"), ("09:00", "20:00")), 1)
    )
    found = club(*matches, people=people, callers=(you, asha))
    changes = (Change(SUNDAY + timedelta(days=2), caller="c1"),)
    for one in (found, replace(found, changes=changes)):
        plan = week.make(one, week.make(found).lines)
        assert plan.lines and every_line_passes(one, plan)
        minutes = [line.at + timedelta(minutes=n) for line in plan.lines for n in range(30)]
        assert not [one for one in minutes for each in matches if during(each, one, zone)]


@pytest.mark.parametrize(("start", "end"), [("18:00", "18:00"), ("24:00", "01:00"), ("6", "7")])
def test_a_time_that_makes_no_sense_is_refused(start, end):
    with pytest.raises(ValueError, match="validation error"):
        busy(start, end)


# --- the API


class Club:
    """Three on the list, and a club with two of them."""

    def __init__(self, world):
        self.world, self.me = world, world.account("Rohan")
        good = {"availability": {"usual": FREE, "once": [], "away": []}, "consent_at": YES}
        self.team = [
            world.person(self.me, name, relation="friend", every_days=2, **good)
            for name in ("Gopal", "Kamla", "Imran")
        ]
        self.training = [{"days": DAILY, "from": "08:00", "to": "17:30"}]
        self.new = {
            "kind": "club",
            "name": "River Cricket Club",
            "timezone": ZONE,
            "free": [{"days": DAILY, "from": "08:00", "to": "22:00"}],
            "callers": [{"name": "Kavya", "timezone": ZONE, "free": FREE}],
            "people": [one["id"] for one in self.team[:2]],
            "busy": self.training,
        }
        answer = self.me.post("/api/circles", json=self.new)
        assert answer.status_code == 201, answer.text
        self.circle = answer.json()
        self.path = f"/api/circles/{self.circle['id']}"

    def plan(self):
        answer = self.me.post(f"{self.path}/plan", json={"timezone": ZONE})
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture
def team(world):
    return Club(world)


def test_a_club_has_its_chosen_people_and_its_times(team):
    assert (team.circle["kind"], team.circle["busy"]) == ("club", team.training)
    assert team.me.get("/api/circles").json() == [team.circle]
    lines = team.plan()["lines"]
    assert {one["name"] for one in lines} == {"Gopal", "Kamla"}
    assert all("17:30" <= one["time"] < "20:00" for one in lines)
    assert {one["ask"] for one in lines} <= set(week.FRIENDS_ASKS)  # none of its own
    edit = {key: value for key, value in team.new.items() if key != "kind"} | {"busy": []}
    assert team.me.put(team.path, json=edit).status_code == 204
    assert team.me.get("/api/circles").json()[0]["busy"] == []
    assert any(one["time"] < "17:30" for one in team.plan()["lines"])


def edited(team, **more):
    same = {"callers": team.circle["callers"]}  # with their keys
    edit = {key: value for key, value in team.new.items() if key != "kind"} | same | more
    assert team.me.put(team.path, json=edit).status_code == 204


def test_new_training_times_take_away_a_plan_that_was_not_chosen_yet(team):
    old = team.plan()
    look = lambda: team.me.get(f"{team.path}/plan").json()
    use = lambda plan: team.me.post(f"{team.path}/plan/use", json={"id": plan["id"]}).status_code
    edited(team, name="Lake Cricket Club")
    assert look()["draft"]["id"] == old["id"]  # its times are as they were
    edited(team, busy=[{"days": DAILY, "from": "17:00", "to": "20:00"}])
    assert look()["draft"] is None
    assert use(old) == 404
    # On another clock the same times are at another hour.
    fresh = team.plan()
    edited(team, busy=[{"days": DAILY, "from": "17:00", "to": "20:00"}], timezone="Asia/Dubai")
    assert look()["draft"] is None and use(fresh) == 404


def test_a_plan_in_use_stays_until_the_user_makes_a_new_one(team):
    """As when the callers' times change."""
    plan = team.plan()
    assert team.me.post(f"{team.path}/plan/use", json={"id": plan["id"]}).status_code == 200
    evening = [{"days": DAILY, "from": "17:00", "to": "20:00"}]
    edited(team, busy=evening)
    assert team.me.get(f"{team.path}/plan").json()["in_use"]["lines"] == plan["lines"]
    assert all(one["time"] <= "16:30" for one in team.plan()["lines"])


def test_the_agent_forgets_a_plan_that_was_taken_away(team, monkeypatch):
    from elefonto.sarvam import planner

    team.plan()
    [draft] = team.world.db.rows("week_plans")
    draft["session_id"], gone = "s1", []

    async def forget(session):
        gone.append(session)
        return True

    monkeypatch.setattr(planner, "forget", forget)
    edited(team, busy=[])
    assert gone == ["s1"] and team.world.db.rows("week_plans") == []


def test_ten_times_at_most_and_only_for_a_club(team):
    post = lambda **more: team.me.post("/api/circles", json=team.new | more)
    assert post(busy=team.training * 11).status_code == 422
    assert post(busy=team.training * 10).status_code == 201
    assert post(kind="friends").json()["busy"] == []
    assert post(kind="family").json()["busy"] == post(kind="family").json()["people"] == []


def test_the_agent_works_for_a_club_and_gets_labels_only(team, cowork):  # noqa: F811
    first = team.plan()
    away = change(who="C2", until=first["ends"])
    talks = cowork(Cowork({"try": {"changes": [away]}}, says(away)))
    body = {"timezone": ZONE, "said": "Kavya has no time this week, and Imran isn't in it."}
    answer = team.me.post(f"{team.path}/plan/say", json=body)
    assert answer.json()["outcome"] == "plan", answer.text
    draft = team.me.get(f"{team.path}/plan").json()["draft"]
    assert draft["lines"] and {one["caller"] for one in draft["lines"]} == {"you"}
    assert all("17:30" <= one["time"] < "20:00" for one in draft["lines"])
    sent = json.dumps(talks.asked, ensure_ascii=False)
    for secret in ("Kavya", "Gopal", "Kamla", "Rohan", "River", "Cricket", "club", "busy", "17:30"):
        assert secret not in sent, secret
    [told] = talks.sent()
    assert set(told) == {"today", "week", "plan", "changes", "sentence"}
    assert {one["person"] for one in told["plan"]} == {"P1", "P2"}  # not the third on the list
