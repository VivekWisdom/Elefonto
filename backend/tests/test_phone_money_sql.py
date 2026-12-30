"""The functions of the migration `phone_money` on a real Postgres, against those of `fake_money.py`.

By hand, with an empty database that may be thrown away (never one that anybody uses):

    PHONE_MONEY_PG="host=/tmp/pg dbname=try user=postgres" uv run pytest tests/test_phone_money_sql.py
"""

import asyncio
import json
import os
import random
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest

from elefonto.core import phone_money as rules
from elefonto.stores import phone_money as kept

from .fake_db import FakeDb

WHERE = os.environ.get("PHONE_MONEY_PG")
pytestmark = pytest.mark.skipif(not WHERE, reason="needs a Postgres that may be thrown away")
MIGRATION = Path(__file__).parents[2] / "supabase/migrations/20261230130000_phone_money.sql"
# As much of the older migrations as this one touches.
BEFORE = """
drop schema public cascade;
create schema public;
do $$ begin
  create role anon; create role authenticated; create role service_role;
exception when duplicate_object then null; end $$;
alter role service_role bypassrls; -- as at Supabase
grant usage on schema public to service_role;
create table public.users (id bigint primary key, is_owner boolean not null default false);
create table public.people (
  id bigint primary key, name text not null,
  user_id bigint not null references public.users (id) on delete cascade
);
grant select, insert, update, delete on public.users, public.people to service_role;
create function public.day_in_india() returns date language sql stable set search_path = ''
  as $$ select (now() at time zone 'Asia/Kolkata')::date; $$;
"""
OWNER, USERS, PEOPLE = 9, (1, 2, 9), range(100, 112)
AS_SERVICE = "set role service_role;\n"
COLUMNS = {
    "phone_costs": "id,user_id,person_id,way,held,is_open,agent_seconds,talk_seconds,agent_counts,"
    "talk_counts,agent_paise,talk_paise,used,over",
    "phone_payments": "id,user_id,link_id,payment_id,problem",
    "phone_refunds": "id,paise,seconds",
    "phone_minutes": "user_id,payment,seconds,used,taken",
}
TIMES = {
    "phone_costs": ("started_at", "held_until", "settled_at"),
    "phone_minutes": ("starts_at", "ends_at"),
    "phone_payments": ("made_at", "paid_at"),
    "phone_refunds": ("at",),
}


def psql(sql: str) -> list[str]:
    command = ["psql", WHERE, "-AtqX", "-v", "ON_ERROR_STOP=1"]
    done = subprocess.run(command, input=sql, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def quoted(value) -> str:
    if value is None or isinstance(value, bool | int):
        return json.dumps(value)
    return "'" + str(value).replace("'", "''") + "'"


@pytest.fixture
def fresh():
    people = ",".join(f"({p}, 'P{p}', {USERS[p % 3]})" for p in PEOPLE)
    psql(BEFORE + MIGRATION.read_text())
    psql(
        f"insert into users values (1, false), (2, false), (9, true); insert into people (id, name, user_id) values {people};"
    )


class Both:
    """Runs everything on the made-up database, and writes the same down for Postgres."""

    def __init__(self) -> None:
        self.db, self.sql, self.found = FakeDb(), [AS_SERVICE], []
        for user in USERS:
            self.db._add("users", {"id": user, "is_owner": user == OWNER}, "", {})
        for person in PEOPLE:
            row = {"id": person, "name": f"P{person}", "user_id": USERS[person % 3]}
            self.db._add("people", row, "", {})

    def ask(self, name: str, **given) -> object:
        answer = getattr(self.db, name)(**given)
        sent = ", ".join(f"{key} => {quoted(value)}" for key, value in given.items())
        self.sql.append(f"select to_jsonb(public.{name}({sent}));")
        self.found.append(answer)
        return answer

    def both(self, sql: str) -> None:
        self.sql.append(sql)

    def age(self, by: timedelta) -> None:
        """Everything was so much longer ago."""
        seconds = int(by.total_seconds())
        for table, columns in TIMES.items():
            changes = ", ".join(f"{c} = {c} - interval '{seconds} seconds'" for c in columns)
            self.both(f"update {table} set {changes};")
            for row in self.db.rows(table):
                for column in columns:
                    if row[column]:
                        row[column] = (datetime.fromisoformat(row[column]) - by).isoformat()

    def tables(self) -> None:
        for table, columns in COLUMNS.items():
            self.both(
                f"select coalesce(jsonb_agg(r order by r::text collate \"C\"), '[]') from "
                f"(select to_jsonb(x) as r from (select {columns} from {table}) x) y;"
            )
            names = columns.split(",")
            self.found.append([{n: row[n] for n in names} for row in self.db.rows(table)])


def same(value):
    """Without the exact times, and in an order of its own."""
    if isinstance(value, dict):
        return {k: same(v) for k, v in value.items() if k not in ("at", "until")}
    if isinstance(value, list):
        return sorted((same(one) for one in value), key=lambda one: json.dumps(one, sort_keys=True))
    return value


def test_a_random_life_is_the_same_on_both(fresh):
    guess = random.Random(7)
    uuid = lambda: UUID(int=guess.getrandbits(128), version=4)
    both, calls, ours, paid = Both(), [], [], []
    for step in range(1500):
        who = guess.choice(USERS)
        what = guess.random()
        if what < 0.3:
            calls.append(call := str(uuid())) if guess.random() < 0.85 or not calls else None
            call = calls[-1]
            person = guess.choice([None, *PEOPLE])
            both.ask(
                "phone_money_facts",
                who=who,
                person=person,
                call=call,
                free=600,
                short=15,
                open_paise=1950,
            )
            both.ask(
                "hold_phone_money", who=who, person=person, call=call, way="agent",
                most=guess.choice([600, 3600]), enough=300, spare=600, free=600,
            )  # fmt: skip
        elif what < 0.6 and calls:
            agent = rules.with_agent(guess.choice([0, 5, 61, guess.randrange(300)]))
            talk = rules.the_two(guess.choice([0, 9, guess.randrange(4000)]))
            both.ask(
                "settle_phone_money", call=guess.choice(calls[-4:]), agent_s=agent.seconds,
                talk_s=talk.seconds, agent_c=agent.counts, talk_c=talk.counts, agent_p=agent.paise,
                talk_p=talk.paise,
            )  # fmt: skip
        elif what < 0.65 and calls:
            call = guess.choice(calls[-3:])
            both.both(
                f"update phone_costs set is_open = false where id = '{call}' and is_open "
                "and settled_at is null;"
            )
            if (row := both.db._phone_call(call)) and row["is_open"]:
                row["is_open"] = False
        elif what < 0.72:
            plan = guess.choice(rules.PLANS)
            ours.append((str(uuid()), plan.paise))
            row = {
                "id": ours[-1][0], "user_id": who, "plan": plan.key, "seconds": plan.seconds,
                "days": plan.days, "paise": plan.paise, "link_id": guess.choice([None, "plink_1"]),
            }  # fmt: skip
            if row["link_id"]:
                row["link_id"] = f"plink_{step}"
            both.db._add("phone_payments", dict(row), "", {})
            names, values = ",".join(row), ",".join(quoted(v) for v in row.values())
            both.both(f"insert into phone_payments ({names}) values ({values});")
        elif what < 0.82 and ours:
            one, paise = guess.choice(ours[-4:])
            row = both.db._payment(id=one)
            pay = guess.choice([f"pay_{one}", f"pay_{one}", f"pay_{step}"])
            paid.append((pay, paise))
            both.ask(
                "pay_phone_money", ours=guess.choice([one] * 9 + [str(uuid())]),
                link=guess.choice([row["link_id"] or f"plink_{one}"] * 9 + ["plink_other"]),
                pay=pay, amount=guess.choice([paise] * 9 + [1]),
                currency=guess.choice(["INR"] * 9 + ["USD"]),
            )  # fmt: skip
        elif what < 0.88 and ours:
            pay, paise = guess.choice([*paid[-4:], (f"pay_{ours[-1][0]}", ours[-1][1])])
            amount = guess.choice([paise, paise // 3, 1])
            both.ask(
                "refund_phone_money", refund=f"rfnd_{guess.randrange(200)}", pay=pay, amount=amount
            )
        elif what < 0.94:
            both.age(timedelta(minutes=guess.choice([1, 20, 90, 60 * 30, 60 * 24 * 20])))
        else:
            both.ask("read_phone_money", who=who, free=600)
    both.tables()
    got = [json.loads(line) for line in psql("\n".join(both.sql))]
    assert len(got) == len(both.found)
    for number, (real, made_up) in enumerate(zip(got, both.found, strict=True)):
        assert same(real) == same(made_up), number
    assert {"held", "over", "busy", "no_minutes", "new", "again", "added", "wrong", "twice"} <= {
        one for one in both.found if isinstance(one, str)
    }


def at_once(scripts: list[str]) -> list[list[str]]:
    async def run() -> list[list[str]]:
        async def one(sql: str) -> list[str]:
            process = await asyncio.create_subprocess_exec(
                "psql", WHERE, "-AtqX", "-v", "ON_ERROR_STOP=1",
                stdin=-1, stdout=-1, stderr=-1,
            )  # fmt: skip
            out, wrong = await process.communicate(sql.encode())
            assert process.returncode == 0, wrong.decode()
            return out.decode().splitlines()

        return await asyncio.gather(*map(one, scripts))

    return asyncio.run(run())


def _hold(call: UUID, who: int = 1) -> str:
    return (
        f"select hold_phone_money({who}, 102, '{call}', 'agent', {rules.MOST}, {rules.LEAST}, "
        f"{rules.SPARE}, {kept.FREE});"
    )


def test_two_calls_at_once_never_get_the_same_minutes(fresh):
    """Twelve connections ring as fast as they can, for the same account, and end each call twice."""
    psql(
        "insert into phone_payments (id, user_id, plan, seconds, days, paise) values "
        "('00000000-0000-4000-8000-000000000001', 1, 'huge', 72000, 30, 1);"
        "select pay_phone_money('00000000-0000-4000-8000-000000000001', 'l', 'p', 1, 'INR');"
    )
    guess, scripts = random.Random(3), []
    for _ in range(12):
        lines = [AS_SERVICE]
        for _ in range(60):
            call = UUID(int=guess.getrandbits(128), version=4)
            agent, talk = rules.with_agent(guess.randrange(20)), rules.the_two(guess.randrange(20))
            end = (
                f"select settle_phone_money('{call}', {agent.seconds}, {talk.seconds}, "
                f"{agent.counts}, {talk.counts}, {agent.paise}, {talk.paise});"
            )
            lines += [_hold(call), end, end]
        scripts.append("\n".join(lines))
    answers = [line for each in at_once(scripts) for line in each]
    assert answers.count("busy") > 0 and answers.count("held") > 0
    assert answers.count("new") == answers.count("held")  # each second one was "again"
    # At every moment at most one was open, so nothing was used that wasn't there.
    assert psql("select sum(over), count(*) filter (where is_open) from phone_costs;") == ["0|0"]
    assert psql(
        "select (select sum(used) from phone_minutes) = (select sum(used) from phone_costs);"
    ) == ["t"]


def test_of_forty_calls_at_the_same_moment_one_gets_the_last_minutes(fresh):
    answers = at_once([AS_SERVICE + _hold(UUID(int=n)) for n in range(1, 41)])
    assert sorted(line for [line] in answers) == ["busy"] * 39 + ["held"]


def test_news_of_one_payment_at_once_counts_once_and_nothing_waits_for_ever(fresh):
    psql(
        "insert into phone_payments (id, user_id, plan, seconds, days, paise) values "
        "('00000000-0000-4000-8000-000000000001', 1, 'small', 1800, 30, 19900), "
        "('00000000-0000-4000-8000-000000000002', 2, 'small', 1800, 30, 19900);"
    )
    pay = (
        "select pay_phone_money('00000000-0000-4000-8000-00000000000{0}', 'l{0}', 'p{0}', 19900, 'INR');"
        "select refund_phone_money('r{0}', 'p{0}', 9950);"
        "select read_phone_money({0}, 600) is null;"
    )
    scripts = [AS_SERVICE + (pay.format(1) + pay.format(2)) * 5 for _ in range(10)]
    # And one of the two is deleted in between.
    answers = at_once(
        [*scripts, AS_SERVICE + "select pg_sleep(0.05); delete from users where id = 2;"]
    )
    assert [line for each in answers for line in each].count("added") in (1, 2)
    assert psql("select seconds, taken, used from phone_minutes where payment is not null;") == [
        "1800|900|0"
    ]
    assert psql(
        "select count(*), count(user_id) from phone_payments where paid_at is not null;"
    ) == ["2|1"]


def test_a_browser_reaches_nothing(fresh):
    for role in ("anon", "authenticated"):
        rights = psql(
            f"select count(*) from pg_class c where relname like 'phone_%' and relkind = 'r' "
            f"and has_table_privilege('{role}', c.oid, 'select,insert,update,delete');"
            f"select count(*) from pg_proc p join pg_namespace n on n.oid = pronamespace "
            f"where nspname = 'public' and (proname like '%phone_%' or proname like '%minutes') "
            f"and has_function_privilege('{role}', p.oid, 'execute');"
        )
        assert rights == ["0", "0"]


def test_old_rows_go(fresh):
    psql(_hold(UUID(int=1)) + _hold(UUID(int=2), who=2) + "delete from users where id = 2;")
    ago = "update phone_costs set started_at = now() - interval '{} days';"
    assert psql(ago.format(41) + "select forget_old_phone_money();") == ["1"]
    assert psql(ago.format(400) + "select forget_old_phone_money();") == ["1"]
