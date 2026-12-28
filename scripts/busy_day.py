"""A day with thousands of new visitors, against the real API with a made-up database and LiveKit.

    uv run --project backend scripts/busy_day.py [--visitors 5000] [--calls 100] [--families 20]

It reaches no service and costs nothing. Who is refused comes from the code. How people behave is a
guess: 70 of 100 come around the same time, half ring the practice person after four minutes, half
of those calls are joined after a minute with the AI, and then the two talk for about eight minutes.
200 of the visitors are in one college, behind one address.

Families have an account and call a real person, twice in the same day, at the same times as the
others. Nobody who only tries the app should keep one of them out: "families turned away" says so.
"""

import argparse
import heapq
import logging
import os
import random
import re
import sys
from collections import Counter
from itertools import count
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from elefonto.api import places
from elefonto.core import limits, rules
from tests import conftest
from tests import world as accounts

A_DAY = 24 * 60  # minutes
COLLEGE, ITS_ADDRESS = 200, "103.21.4.5"
TO_ANSWER, ON_SCREEN = 4, 1.5 / 60
WITH_AI = 1


def quicker(world) -> None:
    """The made-up database reads every row for each question. Here the uses are counted as they
    come, or 20,000 visitors would take hours."""
    send, used, added = world.db.send, Counter(), []

    def kinds(row):
        return [(row["kind"], c, row[c]) for c in ("user_id", "network")] + [(row["kind"],)]

    async def counted(method, table, *, params=None, **request):
        if table != "usage" or method in ("PATCH", "GET"):
            return await send(method, table, params=params, **request)
        if method == "POST":
            [row] = await send(method, table, params=params, **request)
            used.update(kinds(row))
            added.append(row)
            return [row]
        if method == "DELETE" and params["id"].startswith("eq."):
            row = added.pop()
            assert params["id"] == f"eq.{row['id']}"
            used.subtract(kinds(row))
            world.db.rows("usage").remove(row)
            return [row]
        if method == "HEAD":
            [column] = [c for c in ("user_id", "network") if c in params] or [None]
            kind = params["kind"].removeprefix("eq.")
            value = column and params[column].removeprefix("eq.")
            key = (
                (kind, column, int(value) if column == "user_id" else value) if column else (kind,)
            )
            last = added[-1] if added and params.get("id") == f"lt.{added[-1]['id']}" else None
            return [{"count": used[key] - (last is not None and key in kinds(last))}]
        return await send(method, table, params=params, **request)

    world.quicker = counted


def day(visitors: int, families: int = 20, seed: int = 1) -> dict:
    patch = pytest.MonkeyPatch()
    calls = os.environ.get("VISITOR_CALLS_A_DAY")
    conftest.nothing_real.__wrapped__(patch)
    if calls is not None:
        patch.setenv("VISITOR_CALLS_A_DAY", calls)
    world = accounts.world.__wrapped__(patch)
    quicker(world)
    patch.setattr("elefonto.store._send", world.quicker)
    guess, clock, order = random.Random(seed), [0.0], count()
    world.livekit.clock = lambda: 1.8e9 + clock[0] * 60
    got, todo, ai, most_ai = Counter(), [], {}, Counter()
    patch.setattr(rules, "in_calling_hours", lambda *_: True)  # the clock here is made up
    patch.setattr(places, "TRY_AGAIN", (0, 0))

    def at(minutes: float, step, *args) -> None:
        heapq.heappush(todo, (minutes, next(order), step, args))

    def arrive(n: int) -> None:
        address = ITS_ADDRESS if n < COLLEGE else f"49.{n >> 12 & 255}.{n >> 4 & 255}.7"
        client = world.browser()
        client.headers["x-forwarded-for"] = address
        college = n < COLLEGE
        answer = client.post("/api/visit")
        if answer.status_code != 204:
            got["locked out"] += 1
            got["locked out, college"] += college
            return
        got["got in"] += 1
        got["got in, college"] += college
        if guess.random() < 0.5:
            made = client.post("/api/calls")
            got["wanted a call"] += 1
            if made.status_code == 200:
                user = world.db.rows("users")[-1]["id"]
                return at(clock[0] + TO_ANSWER, answered, client, user, made.json()["id"])
            got[made.json()["detail"]] += 1
        leaves(world.db.rows("users")[-1]["id"])

    def leaves(user: int) -> None:
        """Nobody asks for these rows again today, and reading them all takes time."""
        people = {row["id"] for row in world.db.rows("people") if row["user_id"] == user}
        for table, column, whose in (
            ("calls", "person_id", people),
            ("memories", "person_id", people),
            ("people", "id", people),
            ("users", "id", {user}),
        ):
            rows = world.db.rows(table)
            stay = [row for row in rows if row[column] not in whose]
            got[f"rows {table}"] += len(rows) - len(stay)
            world.db.tables[table] = stay

    def answered(client, user: int, call_id: str) -> None:
        answer = client.post(f"/api/calls/{call_id}/answer")
        if answer.status_code != 200:
            got[answer.json()["detail"]] += 1
            return leaves(user)
        got["calls"] += 1
        talk(f"call-{call_id}", "trial")
        leaves(user)

    def talk(name: str, kind: str) -> None:
        joined = guess.random() < 0.5
        at(clock[0] + ON_SCREEN, now_is, name, "opening")
        stays = WITH_AI if joined else WITH_AI + min(limits.CHAT_MINUTES, guess.expovariate(1 / 3))
        together = guess.expovariate(1 / 8) if joined else 0
        ai[name] = kind
        if joined:
            at(clock[0] + stays, now_is, name, "connected")
        at(clock[0] + stays + together, now_is, name, "ended")

    def family_calls(client, mother: int) -> None:
        """The link goes to the mother, who opens it four minutes later on her own phone."""
        got["families wanted a call"] += 1
        made = client.post("/api/calls", json={"person_id": mother})
        if made.status_code != 200:
            got["families turned away"] += 1
            got[f"families: {made.json()['detail']}"] += 1
            return
        at(clock[0] + TO_ANSWER, mother_answers, made.json()["id"])

    def mother_answers(call_id: str) -> None:
        answer = world.browser().post(f"/api/calls/{call_id}/answer")
        if answer.status_code != 200:
            got["families turned away"] += 1
            got[f"families: {answer.json()['detail']}"] += 1
            return
        got["families' calls"] += 1
        talk(f"call-{call_id}", "family")

    def now_is(name: str, state: str) -> None:
        if state in ("connected", "ended"):
            kind = ai.pop(name, "")
        else:
            kind = ai[name]
        people = 0 if state == "ended" else 2
        world.livekit.put(name, state, people=people, trial=kind == "trial")
        if state == "ended":
            world.livekit.rooms.pop(name)

    def some_time() -> float:
        minute = guess.gauss(780, 150) if guess.random() < 0.7 else guess.uniform(0, A_DAY)
        return min(A_DAY - 1, max(0, minute))

    for n in range(visitors):
        at(some_time(), arrive, n)
    for n in range(families):
        client = world.account(f"Family {n}")
        mother = world.person(client, "Amma", consent_at="2026-12-01T10:00:00+00:00")["id"]
        for _ in range(2):
            at(some_time(), family_calls, client, mother)
    while todo:
        clock[0], _, step, args = heapq.heappop(todo)
        step(*args)
        now = Counter(ai.values())
        for kind, many in [*now.items(), ("all", now.total())]:
            most_ai[kind] = max(most_ai[kind], many)
    got["rows usage"] = len(world.db.rows("usage"))
    patch.undo()
    at_once = {f"most with the AI at once, {kind}": many for kind, many in most_ai.items()}
    return {"families turned away": 0} | dict(got) | at_once


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__)
    asked.add_argument("--visitors", type=int, default=5000)
    asked.add_argument("--calls", help="VISITOR_CALLS_A_DAY for this run")
    asked.add_argument("--families", type=int, default=20, help="each calls twice")
    given = asked.parse_args()
    if given.calls:
        os.environ["VISITOR_CALLS_A_DAY"] = given.calls
    logging.disable(logging.WARNING)
    found = day(given.visitors, given.families)
    for name in sorted(found, key=lambda one: re.sub("^rows", "~", one)):
        print(f"{name:36} {found[name]:>7}")


if __name__ == "__main__":
    main()
