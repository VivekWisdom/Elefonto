"""Who is in a group: only the user's own people, who can be changed later."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from elefonto.core import family, week
from elefonto.core.hours import RingHours
from elefonto.sarvam import planner

from .test_planner import DAILY, FREE, YES, ZONE, Cowork, change, cowork, says  # noqa: F401
from .world import NEVER, connect

EVENING = [{"days": DAILY, "from": "18:00", "to": "20:00"}]
ANY_TIME = {"usual": FREE, "once": [], "away": []}


class Home:
    """Six people, of whom two said yes to calls."""

    def __init__(self, world):
        self.world, self.me = world, world.account("Rohan")
        yes = {"consent_at": YES, "availability": ANY_TIME, "every_days": 2}
        self.nani = self.person("Nani", relation="grandmother", **yes)
        self.kavya = self.person("Kavya", relation="sister", **yes)
        self.others = [self.person(name) for name in ("Asha", "Dev", "Gopal", "Imran")]
        self.everyone = [one["id"] for one in (self.nani, self.kavya, *self.others)]

    def person(self, name, **values):
        return self.world.person(self.me, name, **values)

    def new(self, people=None, *, kind="family", **more):
        return {"kind": kind, "name": "Home", "timezone": ZONE, "people": people} | more

    def make(self, people=None, **more):
        answer = self.me.post("/api/circles", json=self.new(people, **more))
        assert answer.status_code == 201, answer.text
        return answer.json()

    def edit(self, circle, status=204, **more):
        json = {"name": circle["name"], "about": circle["about"], "timezone": ZONE}
        json |= {"people": None if circle["everyone"] else circle["people"]}
        json["callers"] = [
            {"person_id": one["person_id"], "free": one["free"]}
            if one["person_id"]
            else {"key": one["key"]}
            for one in circle["callers"]
        ]
        answer = self.me.put(f"/api/circles/{circle['id']}", json=json | more)
        assert answer.status_code == status, answer.text

    def look(self, circle):
        return next(one for one in self.me.get("/api/circles").json() if one["id"] == circle["id"])

    def plan(self, circle, **more):
        path = f"/api/circles/{circle['id']}/plan"
        answer = self.me.post(path, json={"timezone": ZONE, "fresh": True} | more)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def plans(self, circle):
        return self.me.get(f"/api/circles/{circle['id']}/plan").json()

    def use(self, circle, plan):
        path = f"/api/circles/{circle['id']}/plan/use"
        assert self.me.post(path, json={"id": plan["id"]}).status_code == 200


@pytest.fixture
def home(world):
    made = Home(world)
    world.own_hours(made.me, "08:00", "22:00")
    return made


def names(plan):
    return {one["name"] for one in plan["lines"]}


# --- who is in it


def test_a_family_has_the_people_chosen_and_plans_only_those_with_a_yes(home):
    everyone = home.make(home.everyone)
    assert (everyone["people"], everyone["everyone"]) == (home.everyone, False)
    assert names(home.plan(everyone)) == {"Nani", "Kavya"}
    without = home.make([one for one in home.everyone if one != home.kavya["id"]])
    assert names(home.plan(without)) == {"Nani"}
    # Whoever is added to People later isn't in it by themselves.
    home.person("Tara", consent_at=YES, availability=ANY_TIME, every_days=2)
    assert "Tara" not in names(home.plan(everyone))


def test_a_family_without_a_list_is_everyone_until_the_user_changes_it(home):
    old = home.make()
    for row in home.world.db.rows("circles")[0]["callers"]:
        del row["has_list"]  # as they were saved before
    assert home.look(old)["everyone"] and home.look(old)["people"] == []
    home.person("Tara", consent_at=YES, availability=ANY_TIME, every_days=2)
    assert names(home.plan(old)) == {"Nani", "Kavya", "Tara"}
    home.edit(old, name="Our home")
    assert home.look(old)["everyone"]
    home.edit(old, people=[home.nani["id"]])
    assert (home.look(old)["everyone"], home.look(old)["people"]) == (False, [home.nani["id"]])
    assert names(home.plan(old)) == {"Nani"}


def test_a_family_whose_last_person_is_deleted_is_not_everyone(home):
    circle = home.make([home.nani["id"]])
    assert home.me.delete(f"/api/people/{home.nani['id']}").status_code == 204
    assert (home.look(circle)["everyone"], home.look(circle)["people"]) == (False, [])
    assert home.plan(circle)["lines"] == []


def test_nobody_chosen_is_a_mistake_and_never_everyone(home):
    for kind in ("family", "friends", "club"):
        assert home.me.post("/api/circles", json=home.new([], kind=kind)).status_code == 422
    for kind in ("friends", "club"):
        assert home.me.post("/api/circles", json=home.new(None, kind=kind)).status_code == 422
    home.edit(home.make([home.nani["id"]]), people=[], status=422)


def twelve(home) -> list[int]:
    return [*home.everyone, *(home.person(f"Friend {n}")["id"] for n in range(6))]


@pytest.mark.parametrize("kind", list(week.Kind))
def test_eleven_others_at_most_so_that_all_fit_into_one_call(home, kind):
    assert week.MOST_PEOPLE == 11 == family.LARGEST - 1
    many = twelve(home)
    answer = home.me.post("/api/circles", json=home.new(many, kind=kind))
    assert (answer.status_code, answer.json()["detail"]) == (422, "Too many people")
    assert len(home.make(many[:11], kind=kind)["people"]) == 11


def test_everyone_is_too_many_too_once_there_are_twelve(home):
    circle = home.make()
    twelve(home)
    home.edit(circle, status=422, name="Family")
    assert home.look(circle)["everyone"], "nobody was taken out"
    assert home.plan(circle)["lines"], "and the week goes on"


def test_a_larger_circle_from_before_keeps_everyone_until_the_user_chooses(home):
    many = twelve(home)
    circle = home.make(many[:11])
    home.world.db.rows("circle_people").append({"circle_id": circle["id"], "person_id": many[11]})
    before = home.look(circle)
    assert len(before["people"]) == 12 and home.plan(circle)["lines"]
    home.edit(before, status=422, name="Family")
    home.edit(before, name="Family", people=many[1:])
    assert len(home.look(circle)["people"]) == 11


@pytest.mark.parametrize(
    "values", [{"is_adult": False}, {"is_practice": True}, {"stopped_at": YES}, {"user_id": 999}]
)
def test_who_cannot_be_in_a_group(home, values):
    one = home.person("Tara", **values)["id"]
    for people, callers in (([one], []), (None, [{"person_id": one}])):
        sent = home.new(people, callers=callers)
        assert home.me.post("/api/circles", json=sent).status_code == 404


# --- who makes calls


def test_a_caller_is_someone_in_the_group_and_no_name_can_be_typed(home):
    mine = home.nani["id"]
    for caller, status in (
        ({"person_id": home.kavya["id"]}, 404),  # not in this one
        ({"name": "Dev", "timezone": ZONE}, 422),
        ({"key": "c1"}, 422),  # nobody was there before
        ({"person_id": mine, "key": "c1"}, 422),
        ({"person_id": mine, "name": "Dev"}, 422),
    ):
        answer = home.me.post("/api/circles", json=home.new([mine], callers=[caller]))
        assert answer.status_code == status, caller


def test_a_caller_has_the_name_and_zone_from_people_and_no_copy_is_kept(home):
    kavya = {"person_id": home.kavya["id"], "free": EVENING}
    circle = home.make(home.everyone, callers=[kavya])
    [caller] = circle["callers"]
    assert caller == {"key": "c1", "person_id": home.kavya["id"], "name": "Kavya", "free": EVENING}
    home.kavya |= {"name": "Kavi", "timezone": "Asia/Dubai"}
    assert home.look(circle)["callers"][0]["name"] == "Kavi"
    saved = home.world.db.rows("circles")[0]["callers"][1]
    assert set(saved) == {"key", "person_id", "free"}
    # 18:00 in Dubai is 19:30 in India.
    home.world.own_hours(home.me, "03:00", "04:00")
    lines = home.plan(circle)["lines"]
    assert lines and {(one["caller_name"], one["time"]) for one in lines} == {("Kavi", "18:00")}


def test_nobody_is_planned_to_call_themselves(home):
    home.me.put("/api/me/hours", json={"hours": NEVER, "timezone": ZONE})
    callers = [{"person_id": home.kavya["id"], "free": FREE}]
    lines = home.plan(home.make(home.everyone, callers=callers))
    assert names(lines) == {"Nani"} and lines["left_out"] == ["Kavya"]
    both = [*callers, {"person_id": home.nani["id"], "free": FREE}]
    shared = home.plan(home.make(home.everyone, callers=both))["lines"]
    assert shared and all(one["name"] != one["caller_name"] for one in shared)


def test_someone_typed_before_stays_or_goes_but_never_changes(home):
    circle = home.make(home.everyone)
    home.world.typed_callers(circle["id"], "Ravi", "Leela", free=FREE)
    old = home.look(circle)
    assert [(one["name"], one["person_id"]) for one in old["callers"]] == [
        ("Ravi", None),
        ("Leela", None),
    ]
    home.edit(old, callers=[{"key": "c2", "free": []}, {"person_id": home.kavya["id"]}])
    left = home.look(circle)["callers"]
    assert [(one["key"], one["name"]) for one in left] == [("c2", "Leela"), ("c3", "Kavya")]
    assert left[0]["free"] == FREE


def test_a_new_caller_never_gets_the_calls_of_one_who_left(home):
    """Both would be c1, and the plan in use would then say that Dev makes Kavya's calls."""
    home.me.put("/api/me/hours", json={"hours": NEVER, "timezone": ZONE})
    circle = home.make(home.everyone, callers=[{"person_id": home.kavya["id"], "free": FREE}])
    home.use(circle, home.plan(circle))
    home.edit(circle, callers=[])
    home.edit(circle, callers=[{"person_id": home.others[1]["id"]}])
    assert home.look(circle)["callers"][0]["key"] == "c2"
    assert home.plans(circle)["in_use"]["lines"] == []


def test_a_deleted_person_makes_no_calls_either_and_a_draft_with_them_goes(home):
    kavya = {"person_id": home.kavya["id"], "free": FREE}
    circle = home.make(home.everyone, callers=[kavya])
    other = home.make([home.nani["id"]])
    home.plan(circle)
    home.plan(other)
    assert home.me.delete(f"/api/people/{home.kavya['id']}").status_code == 204
    assert home.look(circle)["callers"] == []
    assert home.kavya["id"] not in home.look(circle)["people"]
    assert str(home.kavya["id"]) not in json.dumps(home.world.db.rows("circles")[0]["callers"])
    assert home.plans(circle)["draft"] is None
    assert home.plans(other)["draft"]  # it has nothing to do with them


@pytest.mark.parametrize("values", [{"stopped_at": YES}, {"is_adult": False}])
def test_a_caller_who_said_stop_or_is_under_18_makes_no_calls(home, values):
    circle = home.make(home.everyone, callers=[{"person_id": home.kavya["id"], "free": FREE}])
    home.kavya |= values
    assert home.look(circle)["callers"] == []
    assert {one["caller"] for one in home.plan(circle)["lines"]} == {"you"}


def test_hours_of_someone_with_an_account_are_never_shown(world):
    """Their own hours and zone are only in their account. The user's row has what the user knows."""
    me, other = world.account("Rohan"), world.account("Meera")
    mine, _ = connect(world, me, other)
    world.own_hours(other, "03:15", "04:45", "Pacific/Auckland")
    new = {"kind": "family", "name": "Home", "timezone": ZONE, "people": [mine["id"]]}
    made = me.post("/api/circles", json=new | {"callers": [{"person_id": mine["id"]}]})
    plan = me.post(f"/api/circles/{made.json()['id']}/plan", json={"timezone": ZONE})
    shown = made.text + plan.text + me.get("/api/circles").text
    for secret in ("03:15", "04:45", "Auckland"):
        assert secret not in shown


# --- changing it later


def test_another_list_or_caller_takes_away_a_plan_that_was_not_chosen_yet(home):
    kavya = {"person_id": home.kavya["id"], "free": FREE}
    circle = home.make(home.everyone, callers=[kavya])
    home.plan(circle)
    home.edit(circle, name="Our home", about="All of us", people=home.everyone[::-1])
    assert home.plans(circle)["draft"]  # the same people
    home.edit(circle, people=home.everyone[:2])
    assert home.plans(circle)["draft"] is None
    home.plan(circle)
    home.edit(circle, callers=[])
    assert home.plans(circle)["draft"] is None
    plan = home.plan(circle)
    home.use(circle, plan)
    home.edit(circle, people=[home.kavya["id"]])
    assert home.plans(circle)["in_use"]["lines"] == plan["lines"]  # until there is a new one


# --- the user's own hours


def times_of(plan):
    return {one["time"] for one in plan["lines"]}


def test_new_hours_in_settings_change_the_next_plan(home):
    circle = home.make([home.nani["id"]])
    assert times_of(home.plan(circle)) == {"09:00"}
    home.world.own_hours(home.me, "17:00", "19:00")
    assert times_of(home.plan(circle)) == {"17:00"}
    assert home.plans(circle)["draft"]["lines"][0]["caller"] == "you"


def test_hours_never_chosen_give_a_day_and_no_time(home):
    home.me.put("/api/me/hours", json={"hours": None, "timezone": ZONE})
    # What an older page sends, or an older group has, doesn't count.
    circle = home.make([home.nani["id"]], free=FREE)
    home.world.db.rows("circles")[0]["callers"][0]["free"] = FREE
    plan = home.plan(circle)
    assert plan["lines"] and times_of(plan) == {None}


def test_a_week_without_hours_is_not_the_same_as_none_chosen(home):
    home.me.put("/api/me/hours", json={"hours": NEVER, "timezone": ZONE})
    plan = home.plan(home.make([home.nani["id"]]))
    assert (plan["lines"], plan["left_out"]) == ([], ["Nani"])


def test_hours_past_midnight_are_on_the_clock_they_were_chosen_for(home):
    """From 22:00 to 01:00 in New York is 07:30 to 10:30 the next morning in India."""
    span = {"from": "22:00", "to": "01:00"}
    hours = RingHours(**{"mon": span} | {day: NEVER[day] for day in NEVER if day != "mon"})
    you = week.Caller("you", "Rohan", ZONE, week.own_times(hours, "America/New_York"))
    noon = datetime(2030, 7, 2, 6, 30, tzinfo=UTC)  # a Tuesday there and here
    day = week.Slot(noon - timedelta(hours=6), noon + timedelta(hours=6))
    [slot] = week.free(you, day)
    assert (slot.start.hour, slot.end.hour) == (2, 5)
    assert (
        week.free(you, week.Slot(day.start + timedelta(days=1), day.end + timedelta(days=1))) == []
    )
    whole = RingHours(**{day: {"from": "00:00", "to": "00:00"} for day in NEVER})
    always = week.Caller("you", "Rohan", ZONE, week.own_times(whole, ZONE))
    assert week.free(always, day) == [day]


# --- the description, and the agent at Sarvam


def test_the_description_is_short_and_goes_with_the_group(home):
    circle = home.make([home.nani["id"]], about="  Everyone from\n the old house ")
    assert circle["about"] == home.look(circle)["about"] == "Everyone from the old house"
    home.edit(circle, about="")
    assert home.look(circle)["about"] == ""
    assert len(home.make([home.nani["id"]], about="a" * 120)["about"]) == 120
    too_long = home.new([home.nani["id"]], about="a" * 121)
    assert home.me.post("/api/circles", json=too_long).status_code == 422
    assert home.me.delete(f"/api/circles/{circle['id']}").status_code == 204
    assert [one["id"] for one in home.world.db.rows("circles")] != [circle["id"]]


def say(home, circle, said, **more):
    body = {"timezone": ZONE, "said": said} | more
    answer = home.me.post(f"/api/circles/{circle['id']}/plan/say", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def both_ways(home):
    """Kavya is called, and makes calls. The user has said something about the group."""
    callers = [{"person_id": home.kavya["id"], "free": FREE}]
    return home.make(home.everyone, callers=callers, about="Cousins from Pune")


@pytest.mark.parametrize("said", ["Kavya", "काव्या", "Didi"])
def test_someone_who_is_called_and_calls_is_asked_about(home, cowork, said):  # noqa: F811
    """Also when they are only called by what they are to the user."""
    talks = cowork(Cowork())
    circle = both_ways(home)
    answer = say(home, circle, f"{said} has no time this week")
    assert (answer["outcome"], answer["word"]) == ("who", said)
    assert set(answer["could_be"]) == {f"p{home.kavya['id']}", "c1"}
    assert talks.asked == []  # nothing has been sent


@pytest.mark.parametrize("as_caller", [True, False])
def test_the_answer_decides_which_of_the_two_a_change_is_about(
    home,
    cowork,  # noqa: F811
    as_caller,
):
    circle = both_ways(home)
    first = home.plan(circle)
    label = "C2" if as_caller else "P2"
    away = change(who=label, until=first["ends"])
    talks = cowork(Cowork(says(away)))
    key = "c1" if as_caller else f"p{home.kavya['id']}"
    said = "Kavya has no time this week"
    assert say(home, circle, said, meant={"Kavya": key})["outcome"] == "plan"
    [told] = talks.sent()
    assert told["sentence"] == f"{label} has no time this week"
    sent = json.dumps(talks.asked, ensure_ascii=False)
    for secret in ("Kavya", "Nani", "Home", "Cousins", "Pune", "about"):
        assert secret not in sent, secret
    lines = home.plans(circle)["draft"]["lines"]
    if as_caller:
        assert lines and {one["caller"] for one in lines} == {"you"}
    else:
        assert {one["name"] for one in lines} == {"Nani"}


def test_a_caller_who_has_not_said_yes_is_only_a_caller(home, cowork):  # noqa: F811
    dev = home.others[1]
    circle = home.make(home.everyone, callers=[{"person_id": dev["id"], "free": FREE}])
    talks = cowork(Cowork(says(change(who="C2", until=home.plan(circle)["ends"]))))
    assert say(home, circle, "Dev has no time this week")["outcome"] == "plan"
    assert talks.sent()[0]["sentence"] == "C2 has no time this week"
    assert planner.agent_id()
