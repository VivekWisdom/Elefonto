"""A slow or failing database loses no call that it wouldn't have lost before there were links.

`as_before` looks up a call the way it was done until then. Every case runs both ways, on a clock
that jumps over each wait: so 3 seconds are 3 seconds, and take none.

All people, emails and numbers are made up."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from elefonto import phone_line, store, switches

from .test_admin import TABLES, breaks, link, wakes_up
from .test_admin import home as admin_home  # noqa: F401
from .test_help import need_help
from .test_linked_line import alerts, counted, home, just_finished, long_ago  # noqa: F401
from .test_live import house  # noqa: F401
from .test_phone_line import NUMBER, ask, deliver

AGENT_WAITS = 5  # seconds, for the start of a call
READS = ("service_settings", "users", "people")


class Jumping(asyncio.SelectorEventLoop):
    """Nobody sits through a wait: when nothing else is left to do, the clock moves on to its end."""

    ahead = 0.0

    def time(self) -> float:
        return super().time() + Jumping.ahead

    def _run_once(self) -> None:
        if self._scheduled and not self._ready:
            Jumping.ahead += max(0.0, self._scheduled[0].when() - self.time())
        super()._run_once()


async def as_before(phone, line, **_):
    """The two reads that a call waited for before a line could be linked."""
    return await asyncio.gather(
        store.find_user_by_id(line.user_id), phone_line.who_rang(phone, line)
    )


@pytest.fixture
def quick(home, monkeypatch):  # noqa: F811
    home.sarvam.async_backend["backend_options"] = {"loop_factory": Jumping}
    return home


def database(home, monkeypatch, *, seconds=0.0, failing=(), times=99) -> None:  # noqa: F811
    """Every look-up of a call takes that long, and the first `times` of each in `failing` fail."""
    real, left = home.db.send, dict.fromkeys(failing, times)

    async def send(method, table, **request):
        if table in READS and method == "GET":
            await asyncio.sleep(seconds)
            if left.get(table):
                left[table] -= 1
                raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", send)


def four_moments(home, monkeypatch, *, new: bool, **how) -> dict:  # noqa: F811
    """What comes of a call: its start and the alert, a call for help, and its message."""
    came, name = {}, str(uuid4())

    def next_one():
        home.told.clear()
        wakes_up() if new else switches.forget()
        database(home, monkeypatch, **how)

    next_one()
    began = Jumping.ahead
    answer = ask(home.sarvam, NUMBER)
    in_time = Jumping.ahead - began < AGENT_WAITS
    came["start"] = answer.json() if answer.status_code == 200 and in_time else "lost"
    came["alert"] = [(who, sent["kind"], sent["name"]) for who, sent, _ in home.told]
    next_one()
    began = Jumping.ahead
    answer = need_help(home.sarvam, interaction=name)
    assert Jumping.ahead - began < AGENT_WAITS
    came["help"] = (answer.status_code, alerts(home))
    next_one()
    home.taken.clear()
    came["message"] = (deliver(home.sarvam, just_finished(interaction_id=name)), [*home.taken])
    return came


KEPT = {
    "start": {"mode": "chat", "user_name": "Meera"},
    "alert": [("Meera", "on_line", "Kamla")],
    "help": (200, [("Meera", "Kamla")]),
    "message": (204, [("Meera", "Kamla")]),
}
HOWS = {
    "2.2 seconds": {"seconds": 2.2},
    "3 seconds": {"seconds": 3.0},
    "the link fails once": {"failing": ["service_settings"], "times": 1},
    "the account fails once": {"failing": ["users"], "times": 1},
    "the caller fails once": {"failing": ["people"], "times": 1},
}


def compared(home, monkeypatch, *, migrated, new, how) -> tuple[dict, dict]:  # noqa: F811
    if not migrated:
        home.db.missing |= TABLES
    wakes_up()
    ask(home.sarvam, NUMBER)  # a server that isn't new has answered a call before
    with monkeypatch.context() as was:
        was.setattr(phone_line, "reach", as_before)
        before = four_moments(home, was, new=new, **how)
    for table in ("help_alerts", "faults"):
        home.db.rows(table).clear()
    wakes_up()
    ask(home.sarvam, NUMBER)
    with monkeypatch.context() as now:
        return before, four_moments(home, now, new=new, **how)


@pytest.mark.parametrize("new", [False, True], ids=["warm", "new"])
@pytest.mark.parametrize("migrated", [False, True], ids=["before", "after"])
@pytest.mark.parametrize("how", HOWS.values(), ids=HOWS)
def test_with_nothing_linked_each_call_comes_out_as_before(quick, monkeypatch, how, migrated, new):
    before, now = compared(quick, monkeypatch, migrated=migrated, new=new, how=how)
    assert now == before
    if not {"users", "people"} & set(how.get("failing", ())):
        assert now == KEPT and not counted(quick)


@pytest.mark.parametrize("migrated", [False, True], ids=["before", "after"])
def test_a_server_that_knows_loses_nothing_when_the_link_cant_be_read_at_all(
    quick, monkeypatch, migrated
):
    for how in ({"failing": ["service_settings"]}, {"seconds": 1, "failing": ["service_settings"]}):
        before, now = compared(quick, monkeypatch, migrated=migrated, new=False, how=how)
        assert now == before == KEPT


@pytest.mark.parametrize("migrated", [False, True], ids=["before", "after"])
def test_what_a_new_server_still_loses(quick, monkeypatch, migrated):
    """It can't tell whether there is a link, and the call must not reach the wrong account."""
    how = {"failing": ["service_settings"]}
    before, now = compared(quick, monkeypatch, migrated=migrated, new=True, how=how)
    assert before == KEPT
    assert now == {"start": "lost", "alert": [], "help": (503, []), "message": (503, [])}
    # Over 4 seconds, or with no time left for the second try, only what the agent waits for is lost.
    # A finished call has time.
    for how in ({"seconds": 4.5}, {"seconds": 2.2, "failing": ["service_settings"], "times": 1}):
        now = four_moments(quick, monkeypatch, new=True, **how)
        assert now == {"start": "lost", "alert": [], "help": (503, []), "message": KEPT["message"]}


def test_one_failed_read_doesnt_undo_that_the_table_was_missing(quick, monkeypatch):
    quick.db.missing |= TABLES
    wakes_up()
    ask(quick.sarvam, NUMBER)
    breaks(quick, monkeypatch, "service_settings")
    for _ in range(3):
        assert ask(quick.sarvam, NUMBER).json() == KEPT["start"]
        assert switches.known()
    assert asyncio.run(switches.surely_allows(switches.Feature.WORDS))


def test_nothing_waits_longer_than_the_agent(quick, monkeypatch):
    """Also when nothing comes at all, on a server that knows whose the line is."""
    link(quick)
    ask(quick.sarvam, NUMBER)
    real = quick.db.send

    async def never(method, table, **request):
        if table == "service_settings":
            await asyncio.sleep(3600)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", never)
    began = Jumping.ahead
    assert ask(quick.sarvam, NUMBER).json()["user_name"] == "Tara"
    assert 3.5 < Jumping.ahead - began < 4.1


def test_a_call_for_help_never_waits_for_who_had_the_line(quick, monkeypatch):
    """Right after a link, when both are alerted."""
    link(quick)
    quick.told.clear()
    real, asked = quick.db.send, []

    async def slow(method, table, **request):
        asked.append(table)
        if table == "admin_log":
            assert alerts(quick) == [("Tara", None)]  # she has her alert by now
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", slow)
    assert need_help(quick.sarvam).json() == {"ok": True}
    assert "admin_log" in asked and alerts(quick) == [("Tara", None), ("Meera", "Kamla")]


def test_help_right_after_a_link_reaches_both_when_the_caller_cant_be_looked_up(quick, monkeypatch):
    link(quick)
    quick.told.clear()
    breaks(quick, monkeypatch, "people")
    assert need_help(quick.sarvam).json() == {"ok": True}
    assert alerts(quick) == [("Tara", None), ("Meera", None)]


@pytest.mark.parametrize("times", [1, 99])
@pytest.mark.parametrize("table", ["admin_log", "users"])
def test_help_right_after_a_link_reaches_both_when_the_earlier_account_cant_be_read(
    quick, monkeypatch, table, times
):
    """Once more, and then the account on the server is alerted. The agent has its "ok" by then."""
    link(quick)
    quick.told.clear()
    real, left = quick.db.send, {table: times}
    ours = quick.user(quick.owner)["id"]

    async def send(method, wanted, **request):
        about = str(request.get("params", {}).get("id", ours))
        if wanted == table and str(ours) in about and left[table]:
            left[table] -= 1
            raise store.StoreError("no")
        return await real(method, wanted, **request)

    monkeypatch.setattr(store, "_send", send)
    assert need_help(quick.sarvam).json() == {"ok": True}
    assert left[table] == (0 if times == 1 else 97)
    told = [sent["name"] for _, sent, _ in quick.told if sent["kind"] == "emergency"]
    assert told == [None, "Kamla"]


def test_a_finished_call_asks_once_more_who_had_the_line(quick, monkeypatch):
    link(quick)
    long_ago(quick)
    ask(quick.sarvam, NUMBER)
    database_fails = {"admin_log": 1}
    real = quick.db.send

    async def send(method, table, **request):
        if database_fails.get(table):
            database_fails[table] -= 1
            raise store.StoreError("no")
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", send)
    told = {"user_name": "the user"}
    now = datetime.now(UTC).isoformat()
    sent = just_finished(start_datetime=now, final_agent_variables=told)
    assert deliver(quick.sarvam, sent) == 204 and quick.taken == [("Tara", None)]
