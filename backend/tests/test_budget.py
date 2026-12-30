"""The most that the service may cost in a day: what stops, what never does, and who is told.

All people, emails and numbers are made up. The database is `fake_db.py`: the functions of the
migration were never run here."""

import ast
import asyncio
import re
from datetime import UTC, date, datetime, timedelta

import pytest

from elefonto import budget, notify, store, usage
from elefonto.api import admin as admin_page
from elefonto.api import direct as direct_routes
from elefonto.config import ROOT
from elefonto.core.flow import Event, Flow, Outcome, State
from elefonto.core.limits import GOES_ON, Kind, TooMany
from elefonto.core.prices import LATEST_PRICE, Feature, Service, Unit, without_price
from elefonto.sarvam import tell as listener
from elefonto.sarvam import voice
from elefonto.stores import budget as kept
from elefonto.stores.budget import Kept

from .fake_costs import today
from .test_admin import breaks, just_finished, log, rounds, send  # noqa: F401
from .test_admin import home as admin_home  # noqa: F401
from .test_chat import home  # noqa: F401  for `texts`
from .test_costs import use
from .test_help import need_help
from .test_live import NUMBER, OTHER, house, ring, shared  # noqa: F401
from .test_phone_line import deliver, finished
from .test_slow_database import Jumping
from .test_texts import answer as write_back
from .test_texts import opened, texts  # noqa: F401
from .test_texts import send as send_text
from .test_usage import wav
from .world import accept, invite

SRC = ROOT / "backend/src/elefonto"
MIGRATION = (ROOT / "supabase/migrations/20261228160000_daily_limit.sql").read_text("utf-8")
STOPS = {
    *(Kind.CALL, Kind.CLONE, Kind.LISTEN, Kind.TRANSLATE, Kind.DICTATE, Kind.MONTH, Kind.LETTER),
    *(
        Kind.NOTE,
        Kind.MESSAGE,
        Kind.CHANGE,
        Kind.LINE,
        Kind.RING_OUT,
        Kind.TIMED_MESSAGE,
        Kind.TOGETHER,
        Kind.WHATSAPP_ASK,
        Kind.TELL,
        Kind.SPEAK,
        Kind.LIVE,
    ),
    *(Kind.ASK, Kind.TRIAL_CALL, Kind.FAMILY, Kind.GUARD, Kind.GUARD_TURN),
}
DAY = (429, "day_limit")


def limit(place, **rupees) -> None:
    """As the page saves it, and every server has read it since."""
    for whose, most in rupees.items():
        place.db._add(
            "daily_limits", {"whose": whose, "rupees": most}, "", {"on_conflict": "whose"}
        )
    budget.forget()


def spend(place, who, rupees, **more) -> None:
    """A page of a letter costs ₹0.50."""
    use(place, who, Service.PAGES, Unit.PAGES, rupees * 2, feature=Feature.LETTER, **more)
    budget.forget()


def said(answer) -> tuple[int, str]:
    return answer.status_code, answer.json()["detail"]


@pytest.fixture
def place(admin_home, monkeypatch):  # noqa: F811
    """Meera runs the app, and Tara and Asha have accounts like any other. Today cost ₹10."""
    monkeypatch.setattr(notify, "public_key", lambda: "k")
    admin_home.asha = admin_home.account("Asha", email="asha@example.test")
    spend(admin_home, admin_home.other, 10)
    # Two who may be called at any hour, one of them for Tara and one for the owner.
    now = datetime.now(UTC).isoformat()
    for name, whose in (("aai", admin_home.other), ("nani", admin_home.owner)):
        values = {"consent_at": now, "timezone": zone_at_noon()}
        setattr(admin_home, name, admin_home.person(whose, name.title(), **values))
    return admin_home


def zone_at_noon() -> str:
    """Somewhere it is about noon now, so that nobody is outside their hours."""
    ahead = 12 - datetime.now(UTC).hour
    return f"Etc/GMT{'-' if ahead > 0 else '+'}{abs(ahead)}" if ahead else "Etc/GMT"


def call_link(client, person) -> str:
    made = client.post("/api/calls", json={"person_id": person["id"]})
    assert made.status_code == 200, made.text
    return made.json()["id"]


def pick_up(place, call_id):
    return place.browser().post(f"/api/calls/{call_id}/answer")


# --- every paid way in


def test_every_use_was_looked_at():
    """Whoever adds a kind decides whether it stops when the day's money is used up. Without a
    decision it does."""
    assert set(Kind) - GOES_ON == STOPS


# Functions that ask Sarvam without asking for the day's money first, and why.
NEVER_ASK = {
    "phone_line.py": {
        "count_length",  # the call is over
        "only_safety",  # a stop and an emergency, after a call
        "_write",  # what comes of a call that was answered
    },
    "api/ring_out.py": {
        "it_rang",  # how a call went that was allowed
        "look_again",  # a stop and an emergency, after such a call
    },
    "api/bring_in.py": {"_listen"},  # in the middle of such a call: a stop, an emergency, their yes
    # The same. `_note_costs` asks for nothing: it only adds up a call that is over.
    "api/together.py": {"_note_costs"},
    "api/messages.py": {
        "spoken",  # for `hear`, which asks, and for `listen`: that message was sent already
        "answer",  # it may be a stop or a call for help
        "_safety",
        "_translate",
    },
    "api/app.py": {"forget_voices", "delete_voice"},  # which is free
    "api/asks.py": {"write"},  # after `make` has asked
    "api/elephant.py": {"hear", "read_typed"},  # only for the owner, whom the limit never stops
}
ASKS_SARVAM = re.compile(
    r"voice\.client\(\)|dictate\.write_down\(|planner\.understand\(|ring_out\.place\("
    r"|usage\.on_the_phone\("
)
ASKS_FIRST = re.compile(r"\ballow\(|budget\.use\(|may_translate\(|over_the_limit\(")


def functions_in(path):
    text = path.read_text(encoding="utf-8")
    for node in ast.parse(text).body:
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
            yield node.name, ast.get_source_segment(text, node)


def test_every_way_to_sarvam_asks_for_the_days_money_first():
    """A new one that doesn't has to be added above, with a reason."""
    found = {}
    for path in [*(SRC / "api").glob("*.py"), SRC / "phone_line.py"]:
        for name, source in functions_in(path):
            if ASKS_SARVAM.search(source) and not ASKS_FIRST.search(source):
                found.setdefault(str(path.relative_to(SRC)), set()).add(name)
    assert found == NEVER_ASK


def test_only_one_place_decides():
    """Nothing else counts a use, except a new space, which costs nothing."""
    counting = {
        str(path.relative_to(SRC)): re.findall(r"store\.use\((.*)\)", text)
        for path in SRC.rglob("*.py")
        if "store.use(" in (text := path.read_text(encoding="utf-8")) and path.name != "budget.py"
    }
    assert set(counting) == {"api/app.py", "api/judges.py"}
    uses = [each for found in counting.values() for each in found]
    assert all(each.startswith("limits.Kind.VISIT") for each in uses)
    # What `goes_on` from something that has begun is never stopped.
    going_on = {
        (path.name, name)
        for path in SRC.rglob("*.py")
        for name, source in functions_in(path)
        if re.search(r"goes_on=(?!goes_on\b)", source)
    }
    assert going_on == {
        ("places.py", "bring_in"),  # for a link, and for a message after a direct call
        ("family.py", "_bring"),  # the AI comes back to a talk that it was translating
        ("answers.py", "hear_yes"),
        ("phone_line.py", "answer_shared"),  # it looked at the money just before
    }


def test_the_worker_never_asks_so_a_call_that_goes_on_is_never_stopped():
    for path in (SRC / "worker").glob("*.py"):
        assert "budget" not in path.read_text(encoding="utf-8"), path.name
    # Nor does what checks an answer or helps in an emergency.
    for name in ("help.py", "help_ring.py", "live.py", "phone.py", "chat.py", "words.py"):
        text = (SRC / "api" / name).read_text(encoding="utf-8")
        assert "budget" not in text and "allow(" not in text.replace("switches.allows(", ""), name


@pytest.mark.parametrize("kind", Kind)
@pytest.mark.parametrize("known", [False, True], ids=["asks first", "knows it"])
def test_each_kind_stops_or_goes_on(place, kind, known):
    limit(place, everyone=10)

    async def ask():
        if known:
            await budget.fresh()
        user = await store.find_user_by_id(place.user(place.asha)["id"])
        return await budget.used_up(kind, user), await budget.use(kind, user)

    counted = len(place.db.rows("usage"))
    stops = kind in STOPS
    assert asyncio.run(ask()) == ((TooMany.TODAY,) * 2 if stops else (None, None))
    assert len(place.db.rows("usage")) == counted + (not stops)  # refused, so nothing is used up


def test_the_screens_that_cost_money_say_that_the_day_is_over(place, monkeypatch):
    for name in ("TELL", "TELL_SPEAKS"):
        monkeypatch.setenv(name, "1")

    class Nobody:
        def __getattr__(self, name):
            raise AssertionError(f"Sarvam was asked for {name}")

    monkeypatch.setattr(voice, "client", Nobody)
    limit(place, everyone=10)
    tara, clip = place.other, {"content": wav(3)}
    zone = "timezone=Asia/Kolkata"
    for answer in (
        tara.post("/api/calls", json={"person_id": place.aai["id"]}),
        tara.get("/api/me/opening"),
        tara.post(f"/api/reminders/hear?{zone}", **clip),
        tara.post(f"/api/people/{place.aai['id']}/moments/hear", **clip),
        tara.post(
            f"/api/people/{place.aai['id']}/letters/read", content=b"\xff\xd8\xff" + b"x" * 9
        ),
        tara.post(f"/api/tell?{zone}", **clip),
        tara.post("/api/tell/speak", json={"line": "unknown"}),
    ):
        assert said(answer) == DAY, answer.text


def test_a_link_that_is_opened_after_that_says_no_more_than_that(place):
    link = call_link(place.other, place.aai)
    limit(place, everyone=10)
    answer = pick_up(place, link)
    assert said(answer) == DAY
    assert not re.search(r"money|rupee|₹|cost|Tara", answer.text)


# --- whom it is for


def test_nothing_is_limited_until_something_is_set(place):
    spend(place, place.other, 100_000)
    place.db.log.clear()
    assert pick_up(place, call_link(place.other, place.aai)).status_code == 200


def test_the_amount_for_each_stops_only_that_account(place):
    limit(place, each=10)
    link = call_link(place.owner, place.nani)
    assert said(place.other.post("/api/calls", json={"person_id": place.aai["id"]})) == DAY
    aai = place.person(
        place.asha, "Aai", consent_at=place.aai["consent_at"], timezone=zone_at_noon()
    )
    assert pick_up(place, call_link(place.asha, aai)).status_code == 200
    assert pick_up(place, link).status_code == 200
    # What visitors use is nobody's, so only the amount for everyone stops them.
    visitor = place.browser()
    visitor.post("/api/visit")
    spend(place, None, 500)
    assert visitor.post("/api/calls").status_code == 200


def test_the_owner_counts_and_is_never_stopped(place):
    limit(place, everyone=30, each=5)
    spend(place, place.owner, 25)
    assert pick_up(place, call_link(place.owner, place.nani)).status_code == 200
    assert said(place.asha.post("/api/calls")) == DAY  # Asha used nothing herself
    shown = {one["name"]: one["spent_today"] for one in accounts(place)}
    assert shown == {"Meera": False, "Tara": True, "Asha": False}


# --- what goes on


def test_somebody_whose_line_dropped_gets_back_into_their_call(place):
    link = call_link(place.other, place.aai)
    assert pick_up(place, link).status_code == 200
    limit(place, everyone=10, each=10)
    assert pick_up(place, link).status_code == 200
    # As often as any link, and no more.
    assert [pick_up(place, link).status_code for _ in range(2)] == [200, 404]


def test_a_line_that_dropped_is_saved_like_a_chat_that_was_over(place):
    """So the row can't say who may come back after the limit, and whoever may need help does."""
    ended = []
    for last in (Event.HUNG_UP, Event.TIME_LIMIT):
        flow = Flow()
        flow.state = State.COMPANION
        flow.handle(last)
        ended.append((flow.state, flow.outcome))
    assert ended == [(State.ENDED, Outcome.COMPANION)] * 2
    link = call_link(place.other, place.aai)
    assert pick_up(place, link).status_code == 200
    asyncio.run(store.finish_call(link, Outcome.COMPANION))
    limit(place, everyone=10)
    assert [pick_up(place, link).status_code for _ in range(3)] == [200, 200, 404]


def test_two_accounts_still_ring_each_other_and_only_the_ai_waits(place, monkeypatch):
    mine = place.person(place.other, "Asha", timezone="Asia/Kolkata")
    assert accept(place.asha, invite(place.other, mine)).status_code == 200
    limit(place, everyone=10, each=10)
    rang = place.other.post("/api/direct", json={"person_id": mine["id"]})
    assert rang.status_code == 200, rang.text
    call = rang.json()["id"]
    assert place.asha.post(f"/api/direct/{call}/answer").status_code == 200
    assert place.other.post(f"/api/direct/{call}/join").status_code == 200
    assert place.other.post(f"/api/direct/{call}/end").status_code == 204
    # Nobody answers, and the AI would take a message.
    second = place.other.post("/api/direct", json={"person_id": mine["id"]}).json()["id"]
    monkeypatch.setattr(direct_routes, "may_leave_message", lambda *_: True)
    place.other.post(f"/api/direct/{second}/end")
    assert said(place.other.post(f"/api/direct/{second}/jumbo")) == DAY


def test_a_new_space_and_a_sign_in_go_on(place):
    limit(place, everyone=10)
    assert place.browser().post("/api/visit").status_code == 204
    assert place.account("Nobody yet").get("/api/me").status_code == 200


@pytest.mark.parametrize(
    ("scores", "found"),
    [
        ({}, (False, False)),
        ({"stop": 0.99}, (False, True)),
        ({"emergency": 0.99}, (True, False)),
        ({"stop": 0.99, "emergency": 0.99}, (True, True)),
    ],
)
def test_an_answer_with_a_stop_or_an_emergency_always_gets_through(texts, scores, found):  # noqa: F811
    limit(texts, everyone=1, each=1)
    texts.db.rows("costs").append(
        {
            "day": today().isoformat(),
            "user_id": texts.user(texts.me)["id"],
            "service": Service.PAGES,
            "feature": Feature.LETTER,
            "unit": Unit.PAGES,
            "amount": 100,
            "requests": 1,
        }
    )
    made = send_text(texts)
    assert made.status_code == 201
    code = made.json()["code"]
    assert opened(texts, code).json()["text"]
    texts.scores.update(scores)
    got = write_back(texts, code)
    assert got.status_code == 200, got.text
    assert (got.json()["emergency"], got.json()["stopped"]) == found
    assert ("emergency" in [sent["kind"] for _, sent, _ in texts.told]) is found[0]


def test_what_is_said_after_his_question_is_still_checked(place, monkeypatch):
    for name in ("TELL", "TELL_SPEAKS"):
        monkeypatch.setenv(name, "1")

    async def hear_yes(*_given):
        return listener.Reply(said=True, danger=True)

    monkeypatch.setattr(listener, "hear_yes", hear_yes)
    monkeypatch.setattr(voice, "client", lambda: None)
    limit(place, everyone=10)
    path = f"/api/tell/yes?person_id={place.aai['id']}"
    answer = place.other.post(path, content=wav(3))
    assert answer.json() == {"answer": "danger", "checked": True}


# --- the phone lines


def on_taras_list_too(shared) -> None:  # noqa: F811
    shared.user(shared.other)["phone_access"] = True
    shared.person(shared.other, "Kamla", phone_key=shared.kamla["phone_key"])


def test_the_shared_number_says_that_the_day_is_over_and_112(shared):  # noqa: F811
    limit(shared, everyone=10)
    spend(shared, None, 10)
    shared.user(shared.owner)["line_on"] = False
    on_taras_list_too(shared)
    counted = len(shared.db.rows("usage"))
    found = ring(shared)
    assert (found["mode"], found["user_name"]) == ("full", "")
    assert "Please try again tomorrow." in found["says_en"] and "one one two" in found["says_en"]
    assert "एक एक दो" in found["says_hi"]
    assert len(shared.db.rows("usage")) == counted and not shared.told
    # Someone who needs help is still heard, and so is what was said after an earlier answer.
    need_help(shared.sarvam)
    assert [(name, sent["kind"]) for name, sent, _ in shared.told] == [("Tara", "emergency")]
    before = {"mode": "chat", "user_name": "Tara"}
    assert deliver(shared.sarvam, finished() | {"final_agent_variables": before}) == 204
    assert shared.taken == [("Tara", "Kamla")]
    # On nobody's list it is as before.
    assert ring(shared, OTHER)["mode"] == "closed"


def test_the_shared_number_goes_on_for_the_owner_and_for_accounts_below_their_amount(shared):  # noqa: F811
    assert ring(shared)["mode"] == "chat"  # only the owner has them on a list
    limit(shared, everyone=10, each=5)
    spend(shared, shared.owner, 10)
    assert ring(shared)["mode"] == "chat"
    shared.db.rows("daily_limits").pop(0)
    on_taras_list_too(shared)
    budget.forget()
    assert ring(shared)["mode"] == "choose"
    spend(shared, shared.other, 5)
    assert ring(shared)["mode"] == "full"  # nobody knows yet for whom of them it is


def test_the_owners_own_line_goes_on(place):
    limit(place, everyone=10, each=1)
    assert ring(place) == {"mode": "chat", "user_name": "Meera"}
    # Also when it was linked to an account that has reached its amount.
    place.db._add("service_settings", linked_to(place, place.other), "", {})
    assert ring(place)["user_name"] == "Tara"
    assert deliver(place.sarvam, just_finished()) == 204
    assert place.taken == [("Tara", None)]  # she doesn't have Kamla on her list


def linked_to(place, client) -> dict:
    at = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    return {"key": "line:first", "user_id": place.user(client)["id"], "changed_at": at}


def test_a_caller_never_waits_longer_for_it(shared, rounds):  # noqa: F811
    """The agent waits 5 seconds. It is read beside the lists, and not after them."""
    from elefonto import switches

    shared.user(shared.owner)["line_on"] = False
    switches.forget_everything()
    budget.forget_everything()
    rounds |= {"deepest": 0, "done": 0, "asked": []}
    assert ring(shared)["mode"] == "closed"
    assert rounds["deepest"] == 1 and "rpc/read_daily_limits" in rounds["asked"]


@pytest.mark.parametrize("before", [False, True], ids=["never known", "known"])
def test_a_limit_that_cant_be_read_holds_up_no_call(shared, monkeypatch, before):  # noqa: F811
    shared.user(shared.owner)["line_on"] = False
    on_taras_list_too(shared)
    limit(shared, everyone=10)
    spend(shared, None, 10)
    if before:
        assert ring(shared)["mode"] == "full"
        budget.forget()
    else:
        budget.forget_everything()
    real, ask_again = shared.db.send, []

    async def hangs(method, table, **request):
        if table == "rpc/read_daily_limits":
            ask_again.append(table)
            await asyncio.sleep(60)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", hangs)
    shared.sarvam.async_backend["backend_options"] = {"loop_factory": Jumping}
    began = Jumping.ahead
    assert ring(shared)["mode"] == ("full" if before else "chat")
    assert 0.4 < Jumping.ahead - began < 0.6 and len(ask_again) == 1


def test_a_database_that_hangs_is_given_up_within_two_seconds(monkeypatch):
    async def hangs():
        await asyncio.sleep(60)

    monkeypatch.setattr(kept, "read", hangs)
    monkeypatch.setattr(budget, "READ_WITHIN", 0.01)
    budget.forget_everything()
    asyncio.run(budget.fresh())
    assert not budget.is_reached(store.User(2, "Tara", auth_user_id="a"))


def test_the_wait_is_short():
    assert budget.READ_WITHIN <= 2 and budget.LASTS <= 10


# --- how it is read


TARA = store.User(2, "Tara", auth_user_id="a")


@pytest.fixture
def clock(monkeypatch):
    now = {"at": 100.0, "day": date(2026, 12, 28)}
    monkeypatch.setattr(budget.time, "monotonic", lambda: now["at"])
    monkeypatch.setattr(budget, "today", lambda: now["day"])
    budget.forget_everything()
    return now


@pytest.fixture
def saved(monkeypatch):
    """`kept` is what it answers, or an error."""
    seen = {"kept": Kept(), "asked": 0}

    async def read():
        seen["asked"] += 1
        if isinstance(seen["kept"], Exception):
            raise seen["kept"]
        return seen["kept"]

    monkeypatch.setattr(kept, "read", read)
    return seen


DOWN = store.StoreError("no")
FULL = Kept(everyone=10, day=date(2026, 12, 28), spent=10)


def reached(user=TARA) -> bool:
    asyncio.run(budget.fresh())
    return budget.is_reached(user)


@pytest.mark.parametrize(
    ("spent", "over", "is_so"),
    [(9.999, (), False), (10, (), True), (10.5, (), True), (3, (2,), True), (3, (7,), False)],
)
def test_the_amount_itself_is_the_end(clock, saved, spent, over, is_so):
    saved["kept"] = Kept(10, 4, clock["day"], spent, frozenset(over))
    assert reached() is is_so
    assert not reached(store.User(2, "Meera", is_owner=True))


def test_if_it_cant_be_read_the_last_answer_counts(clock, saved):
    saved["kept"] = FULL
    assert reached()
    for error in (DOWN, store.Missing("gone")):
        saved["kept"] = error
        clock["at"] += 3600
        assert reached()
        asked = saved["asked"]
        assert reached() and saved["asked"] == asked  # nor asked again at once
    saved["kept"] = Kept()
    clock["at"] += budget.LASTS
    assert not reached()


GOOD = {"day": "2026-12-28", "everyone": 10, "each": None, "spent": 10, "over": []}


@pytest.mark.parametrize(
    "answer",
    [
        *([], {}, None, "x", 3),
        *(GOOD | {"day": None}, GOOD | {"day": "today"}, GOOD | {"over": None}),
        *(GOOD | {"over": ["x"]}, GOOD | {"spent": None}, GOOD | {"spent": "a lot"}),
        GOOD | {"everyone": "none"},
    ],
    ids=repr,
)
def test_a_strange_answer_is_no_answer(clock, monkeypatch, answer):
    now = GOOD

    async def says(*_given, **_more):
        return now

    monkeypatch.setattr(store, "_send", says)
    now = answer
    assert not reached()
    now, clock["at"] = GOOD, clock["at"] + 60
    assert reached()
    now, clock["at"] = answer, clock["at"] + 60
    assert reached()  # the last one that could be read


@pytest.mark.parametrize("error", [DOWN, store.Missing("not yet")])
def test_a_server_that_never_had_an_answer_stops_nothing(clock, saved, error, caplog):
    saved["kept"] = error
    assert not reached()
    assert bool(caplog.records) is (error is DOWN)  # before the migration nothing is wrong


def test_at_midnight_in_india_the_day_begins_anew_also_without_the_database(clock, saved):
    saved["kept"] = FULL
    assert reached()
    clock["day"] += timedelta(days=1)
    assert not reached() and saved["asked"] == 1  # the answer from just before midnight
    saved["kept"] = DOWN
    clock["at"] += 3600
    assert not reached()


@pytest.mark.parametrize(("utc", "day"), [("2026-12-28T18:29:59", 28), ("2026-12-28T18:30:00", 29)])
def test_the_day_is_one_in_india(monkeypatch, utc, day):
    at = datetime.fromisoformat(utc).replace(tzinfo=UTC)

    class Then(datetime):
        @classmethod
        def now(cls, tz=None):
            return at.astimezone(tz)

    monkeypatch.setattr(budget, "datetime", Then)
    assert budget.today() == date(2026, 12, day)


def test_yesterdays_costs_are_no_part_of_today(place):
    spend(place, place.other, 500, ago=1)
    limit(place, everyone=11)
    assert pick_up(place, call_link(place.other, place.aai)).status_code == 200


def test_a_failing_database_stops_no_call_that_it_wouldnt_have_stopped_before(place, monkeypatch):
    limit(place, everyone=10)
    budget.forget_everything()  # a server that never knew
    breaks(place, monkeypatch, "rpc/read_daily_limits")
    assert pick_up(place, call_link(place.other, place.aai)).status_code == 200


def test_it_is_read_while_the_use_is_counted(place, rounds):  # noqa: F811
    async def go():
        user = await store.find_user_by_id(place.user(place.asha)["id"])
        budget.forget()
        rounds.update({"deepest": 0, "done": 0, "asked": []})
        assert await budget.use(Kind.LETTER, user) is None

    asyncio.run(go())
    assert rounds["asked"] == [
        "usage",
        "rpc/read_daily_limits",
        *["usage"] * 4,
    ]  # by all, judges, triers, them
    assert rounds["deepest"] == 2  # as many as without it


def test_with_nothing_set_a_use_asks_no_more_than_before(place):
    asyncio.run(budget.fresh())
    place.db.log.clear()
    user = asyncio.run(store.find_user_by_id(place.user(place.asha)["id"]))
    asyncio.run(budget.use(Kind.LETTER, user))
    asyncio.run(budget.after_use())
    assert not [table for _, table in place.db.log if "limit" in table]


# --- telling the owner


def used_now(rupees) -> None:
    """A request that cost this much, up to the end."""
    meter = usage.Meter()
    meter.add(Service.PAGES, {Unit.PAGES: rupees * 2})
    asyncio.run(usage.save(meter))


def news(place) -> list[tuple[str, str]]:
    return [(name, sent["kind"]) for name, sent, _ in place.told]


def test_the_owner_is_told_at_80_and_at_100_percent_once_each(place):
    limit(place, everyone=100)
    used_now(69.5)
    assert news(place) == []
    for _ in range(3):
        used_now(0.5)
    assert news(place) == [("Meera", "nearly_spent")]
    for _ in range(3):
        used_now(20)
    assert news(place) == [("Meera", "nearly_spent"), ("Meera", "spent")]
    sent = place.told[-1][1]
    assert sent["open"] == "/admin" and sent["tag"] == place.told[0][1]["tag"] == "daily_limit"
    assert "Tara" not in str(place.told) and "₹" not in str(place.told)


def test_one_jump_past_both_is_told_once_and_the_next_day_again(place):
    limit(place, everyone=100)
    used_now(500)
    assert news(place) == [("Meera", "spent")]
    (row,) = place.db.rows("daily_limits")
    row["told_on"] = (today() - timedelta(days=1)).isoformat()
    used_now(1)
    assert news(place) == [("Meera", "spent")] * 2


def test_a_new_amount_is_news_again(place):
    limit(place, everyone=20)
    used_now(10)
    assert news(place) == [("Meera", "spent")]
    assert change(place, everyone=100, each=None).status_code == 204
    used_now(1)
    assert len(place.told) == 1
    used_now(60)
    assert news(place)[1:] == [("Meera", "nearly_spent")]


def test_two_that_end_at_the_same_moment_tell_once(place):
    limit(place, everyone=20)

    async def both():
        meters = [usage.Meter(), usage.Meter()]
        for meter in meters:
            meter.add(Service.PAGES, {Unit.PAGES: 40})
        await asyncio.gather(*(usage.save(meter) for meter in meters))

    asyncio.run(both())
    assert news(place) == [("Meera", "spent")]


def test_two_at_the_same_moment_pass_it_by_a_little_and_the_next_one_waits(place):
    """Costs are known only afterwards, and the page says so."""
    limit(place, everyone=11)
    user = asyncio.run(store.find_user_by_id(place.user(place.asha)["id"]))

    async def both():
        return await asyncio.gather(*(budget.use(Kind.LETTER, user) for _ in range(2)))

    assert asyncio.run(both()) == [None, None]
    used_now(0.5)
    used_now(0.5)
    assert asyncio.run(budget.use(Kind.LETTER, user)) is TooMany.TODAY


@pytest.mark.parametrize("breaking", ["rpc/news_of_daily_limit", "rpc/read_daily_limits", "users"])
def test_a_failure_to_tell_breaks_nothing_and_is_no_lost_cost(place, monkeypatch, breaking):
    limit(place, everyone=20)
    breaks(place, monkeypatch, breaking)
    used_now(10)
    assert not place.told and not place.db.rows("faults")


@pytest.fixture
def unreachable(place, monkeypatch):
    """`answers` is what the owner's browsers say, one for each try. Then they are reached."""
    tries = {"answers": [], "sent": []}

    async def tell(_user, note, *, only=None):
        tries["sent"].append(note.kind)
        return tries["answers"].pop(0) if tries["answers"] else True

    monkeypatch.setattr(notify, "tell", tell)
    return tries


def a_minute_later(place) -> None:
    (row,) = place.db.rows("daily_limits")
    assert row["told_on"] is None and row["tell_after"]
    row["tell_after"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()


def test_when_nobody_was_reached_it_is_tried_again_a_minute_later(place, unreachable):
    unreachable["answers"] = [False, False]
    limit(place, everyone=20)
    used_now(10)
    for _ in range(3):
        used_now(1)
    assert unreachable["sent"] == ["spent"]  # not at once, however much is used
    a_minute_later(place)
    used_now(1)
    used_now(1)
    assert unreachable["sent"] == ["spent"] * 2
    a_minute_later(place)
    for _ in range(3):
        used_now(1)
    assert unreachable["sent"] == ["spent"] * 3  # and then they knew


def test_a_mark_that_somebody_else_made_since_is_left_alone(place, monkeypatch):
    """The 80 reached nobody, and meanwhile the 100 did."""
    limit(place, everyone=20)
    sent = []

    async def tell(_user, note, *, only=None):
        sent.append(note.kind)
        if note.kind != "nearly_spent":
            return True
        (row,) = place.db.rows("daily_limits")
        row["told_percent"] = 100
        return False

    monkeypatch.setattr(notify, "tell", tell)
    used_now(6)
    used_now(10)
    assert sent == ["nearly_spent"]
    (row,) = place.db.rows("daily_limits")
    assert (row["told_percent"], row["tell_after"]) == (100, None)


def test_a_mark_of_the_day_before_stays(place, monkeypatch, unreachable):
    unreachable["answers"] = [False]
    limit(place, everyone=20)
    monkeypatch.setattr(budget, "today", lambda: today() + timedelta(days=1))  # midnight passed
    used_now(10)
    (row,) = place.db.rows("daily_limits")
    assert row["told_on"] == today().isoformat() and row["tell_after"] is None


def test_a_new_amount_doesnt_wait_for_the_minute(place, unreachable):
    unreachable["answers"] = [False]
    limit(place, everyone=20)
    used_now(10)
    assert change(place, everyone=15, each=None).status_code == 204
    used_now(1)
    assert unreachable["sent"] == ["spent"] * 2


def test_without_notifications_nothing_is_marked_as_told(place, monkeypatch):
    monkeypatch.setattr(notify, "public_key", lambda: None)
    limit(place, everyone=20)
    used_now(10)
    (row,) = place.db.rows("daily_limits")
    assert row["told_on"] is None and not place.told


# --- the admin page


def change(place, by=None, **sent):
    return send(by or place.owner, "PUT", "/budget", sent)


def read(place) -> dict:
    answer = send(place.owner, "GET", "/budget")
    assert answer.status_code == 200, answer.text
    return answer.json()


def accounts(place) -> list[dict]:
    return send(place.owner, "GET", "/accounts").json()["accounts"]


def test_it_starts_without_a_limit(place):
    found = read(place)
    assert (found["ready"], found["everyone"], found["each"]) == (True, None, None)
    assert found["used"] == 10
    assert place.owner.get("/api/admin/overview").json()["numbers"]["rupees_a_day"] is None


def test_a_change_counts_at_once_and_each_is_written_down_before_it(place):
    asyncio.run(budget.fresh())
    place.db.log.clear()
    assert change(place, everyone=500, each=20).status_code == 204
    assert [table for method, table in place.db.log if method == "POST"] == [
        *("admin_log", "daily_limits") * 2,
    ]
    assert change(place, everyone=500, each=20).status_code == 204  # pressed twice
    assert change(place, everyone=5, each=None).status_code == 204
    changed = [(one["what"], one["old_value"], one["new_value"]) for one in log(place)]
    assert changed == [
        ("budget:everyone", "no limit", "500"),
        ("budget:each", "no limit", "20"),
        ("budget:everyone", "500", "5"),
        ("budget:each", "20", "no limit"),
    ]
    assert (read(place)["everyone"], read(place)["each"]) == (5, None)
    assert place.owner.get("/api/admin/overview").json()["numbers"]["rupees_a_day"] == 5
    assert said(place.asha.post("/api/calls")) == DAY
    assert change(place, everyone=None, each=None).status_code == 204
    assert not place.db.rows("daily_limits")
    assert place.asha.post("/api/calls").status_code == 200


def test_without_a_line_in_the_log_nothing_is_changed(place, monkeypatch):
    with monkeypatch.context() as patched:
        breaks(place, patched, "admin_log")
        assert change(place, everyone=5, each=5).status_code == 503
    assert not place.db.rows("daily_limits")
    with monkeypatch.context() as patched:

        async def fails(*_given):
            raise store.StoreError("no")

        patched.setattr(kept, "change", fails)
        assert change(place, everyone=5, each=None).status_code == 503
    assert [one["what"] for one in log(place)] == ["budget:everyone", "failed:budget:everyone"]


@pytest.mark.parametrize(
    "sent",
    [
        {"everyone": 5},  # what isn't said is never taken away
        *(
            {"everyone": wrong, "each": None}
            for wrong in (0, -5, 1.5, "a lot", 1_000_001, float("1e9"))
        ),
        {"everyone": 5, "each": 5, "is_owner": True},
    ],
)
def test_strange_amounts_change_nothing(place, sent):
    assert change(place, **sent).status_code == 422
    assert not place.db.rows("daily_limits") and not log(place)


def test_only_the_owner_sets_it(place):
    assert change(place, place.other, everyone=5, each=5).status_code == 404
    assert not place.db.rows("daily_limits")


def test_the_page_says_what_no_limit_notices(place, monkeypatch):
    monkeypatch.delenv(LATEST_PRICE, raising=False)
    expected = {Service.LATEST_SPEECH, Service.VOICE_COPY, Service.PLAN_AGENT, Service.LIVEKIT}
    assert set(read(place)["not_counted"]) == expected
    monkeypatch.setenv(LATEST_PRICE, "3")
    assert set(without_price()) == expected - {Service.LATEST_SPEECH}


def test_the_list_says_who_reached_their_amount_and_not_with_what(place):
    limit(place, each=10)
    assert {one["name"]: one["spent_today"] for one in accounts(place)} == {
        "Meera": False,
        "Tara": True,
        "Asha": False,
    }
    one = send(place.owner, "GET", f"/accounts/{place.user(place.other)['id']}")
    assert one.json()["spent_today"] is True
    assert "spent_today" in admin_page.AccountView.model_fields


def test_before_the_migration_everything_is_as_it_was(place, monkeypatch):
    place.db.missing |= {"daily_limits", "rpc/read_daily_limits", "rpc/news_of_daily_limit"}
    budget.forget_everything()
    assert read(place)["ready"] is False
    assert said(change(place, everyone=5, each=5)) == (409, "not_ready") and not log(place)
    assert pick_up(place, call_link(place.other, place.aai)).status_code == 200
    assert not [one for one in accounts(place) if one["spent_today"]]
    numbers = place.owner.get("/api/admin/overview").json()["numbers"]
    assert numbers["rupees_a_day"] is None and numbers["rupees_today"] == 10
    used_now(1)
    assert not place.db.rows("faults")


def test_the_migration_only_adds_and_lets_in_only_the_server():
    code = re.sub(r"--.*", "", MIGRATION)
    assert "create policy" not in code and "security definer" not in code
    for word in ("drop ", "alter column", "rename", "references", "truncate"):
        assert word not in code, word
    assert "alter table public.daily_limits enable row level security;" in code
    assert "revoke all on public.daily_limits from anon, authenticated, service_role;" in code
    made = code.count("create function public.")
    assert made == 2 == code.count("set search_path = ''")
    assert code.count("from public, anon, authenticated;") == made
    assert code.count("grant execute on function") == made
    # Each function of `stores/budget.py` is there, and gives something back.
    called = re.findall(r'"rpc/(\w+)"', (SRC / "stores/budget.py").read_text(encoding="utf-8"))
    assert set(called) == set(re.findall(r"create function public\.(\w+)", code))
    assert "returns void" not in code


def test_the_names_in_the_database_are_the_ones_we_use():
    assert re.search(r"whose in \('everyone', 'each'\)", MIGRATION)
    assert kept.WHOSE == ("everyone", "each")
    assert "between 1 and 1000000" in MIGRATION
