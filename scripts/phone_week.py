"""How a week of calls to ordinary phones went for one account: started, talked, failed, and the cost.

Usage: uv run --project backend scripts/phone_week.py --env .env.staging --account 29 [--days 7]
It only reads, and calls nobody. The file with the database has to be named, so that the live one is
never read by mistake. It prints only sums: never who, a number or what was said.
"""

import argparse
import asyncio
import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values

PAISA = Decimal("0.01")
MOST = 1000  # rows that the database gives at once. More than that, and the sums would be wrong


@dataclass(frozen=True)
class Week:
    started: int = 0  # Call was pressed, and their phone rang
    talked: int = 0
    other: dict[str, int] = field(default_factory=dict)
    messages: int = 0  # the AI rang to ask or to take a message, and nobody was to come
    message_failures: int = 0
    set_started: int = 0  # at a set time, to bring the user in
    set_free: int = 0
    set_talked: int = 0
    rupees: Decimal = Decimal(0)
    minutes: Decimal = Decimal(0)  # in which two people were connected, as billed in half minutes
    unpriced: frozenset[str] = frozenset()

    @property
    def for_a_minute(self) -> Decimal | None:
        return (self.rupees / self.minutes).quantize(PAISA) if self.minutes else None


def summed(calls: list[dict], rings: list[dict], costs: list[dict]) -> Week:
    from elefonto.core.prices import Service, Unit, prices

    rang = [one for one in calls if one["rang_at"]]
    how = Counter(one["outcome"] or "not known" for one in rang)
    coming = [one for one in rings if one["comes"]]
    plain = [one for one in rings if not one["comes"]]
    known, rupees, minutes, unpriced = prices(), Decimal(0), Decimal(0), set()
    for one in costs:
        amount = Decimal(str(one["amount"]))
        price = next(
            (
                each
                for (service, unit), each in known.items()
                if (service, unit) == (one["service"], one["unit"])
            ),
            None,
        )
        if price is None:
            unpriced.add(one["service"])
        else:
            rupees += price * amount
        if (one["service"], one["unit"]) == (Service.PUT_THROUGH, Unit.PULSES):
            minutes += amount / 2
    return Week(
        started=len(rang),
        talked=how.pop("talked", 0),
        other=dict(how),
        messages=len(plain),
        message_failures=sum(one["state"] != "connected" for one in plain),
        set_started=len(coming),
        set_free=sum(bool(one["free_at"]) for one in coming),
        set_talked=sum(bool(one["talked"] or one["talked_at"]) for one in coming),
        rupees=rupees.quantize(PAISA),
        minutes=minutes,
        unpriced=frozenset(unpriced),
    )


def told(week: Week) -> str:
    lines = [
        f"Call pressed, and their phone rang: the two talked in {week.talked} of {week.started}",
        *(f"  {name.replace('_', ' ')}: {count}" for name, count in sorted(week.other.items())),
        f"Set time, to bring the user in: {week.set_started}, free {week.set_free}, known to have talked {week.set_talked}",
        f"The AI rang for a message: {week.messages}, of which {week.message_failures} came to nothing",
        f"Minutes of talk, as billed: {week.minutes}",
        f"Cost, our own estimate before GST: ₹{week.rupees}",
        f"For each talked minute: {'nobody talked' if week.for_a_minute is None else f'₹{week.for_a_minute}'}",
    ]
    if week.unpriced:
        lines.append(f"Without a price, so not in it: {', '.join(sorted(week.unpriced))}")
    return "\n".join(lines)


def asked() -> argparse.Namespace:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--env", type=Path, required=True, help="the file that names the database")
    ask.add_argument("--account", type=int, required=True)
    ask.add_argument("--days", type=int, default=7)
    return ask.parse_args()


async def main() -> None:
    how = asked()
    named = dotenv_values(how.env)
    # Before anything of ours is loaded: `.env` holds the live ones, and never wins over these.
    for name in ("SUPABASE_URL", "SUPABASE_SECRET_KEY"):
        if not named.get(name):
            raise SystemExit(f"{name} isn't in that file.")
        os.environ[name] = named[name]
    from elefonto import store
    from elefonto.core.prices import Feature

    since = datetime.now(UTC) - timedelta(days=how.days)
    of_account = {"people.user_id": f"eq.{how.account}", "created_at": f"gte.{since.isoformat()}"}
    calls, rings, costs = await asyncio.gather(
        store._send(
            "GET",
            "together_calls",
            params=of_account | {"select": "rang_at,outcome,people!inner()"},
        ),
        store._send(
            "GET",
            "phone_rings",
            params=of_account | {"select": "state,comes,free_at,talked,talked_at,people!inner()"},
        ),
        store._send(
            "GET",
            "costs",
            params={
                "user_id": f"eq.{how.account}",
                "day": f"gte.{since.date().isoformat()}",
                "feature": f"in.({Feature.RING_OUT},{Feature.TOGETHER})",
                "select": "service,unit,amount",
            },
        ),
    )
    if max(len(calls), len(rings), len(costs)) >= MOST:
        raise SystemExit("Too many rows for these sums. Take fewer days.")
    print(told(summed(calls, rings, costs)))


if __name__ == "__main__":
    asyncio.run(main())
