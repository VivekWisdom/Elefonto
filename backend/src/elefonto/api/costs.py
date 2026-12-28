"""What the service costs, as an estimate of our own: in rupees, before GST. Sarvam's bill is what
counts. Only sums: by day, by service and by feature, for everything or for one account."""

import asyncio
from collections.abc import Iterable
from datetime import date, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from .. import store
from ..core.prices import READ_ON
from ..stores import admin, costs
from .access import TheOwner

router = APIRouter(prefix="/api/admin")

DAYS = 28  # as in the functions of the migration
MOST = 10  # accounts


class Used(BaseModel):
    unit: str
    amount: float


class Spent(BaseModel):
    """On one service, or for one feature."""

    name: str
    rupees: float | None  # None: nothing in it has a price
    requests: int
    used: list[Used] = []


class Day(BaseModel):
    day: date
    rupees: float


class Costs(BaseModel):
    since: date | None  # the first day that was measured. None: nothing yet
    today: float
    month: float
    lately: float  # the last 28 days, as everything below
    days: list[Day]  # the oldest first
    services: list[Spent]  # the dearest first
    features: list[Spent]


class Spender(BaseModel):
    id: int
    name: str
    email: str | None
    rupees: float


class AllCosts(Costs):
    ready: bool  # False before the migration
    prices_of: date  # when they were read
    nobodys: float = 0  # of the last 28 days: visitors, deleted accounts, and calls for nobody
    most: list[Spender] = []


def _sums(parts: Iterable[dict], by: str) -> list[Spent]:
    found: dict[str, Spent] = {}
    for part in parts:
        one = found.setdefault(part[by], Spent(name=part[by], rupees=None, requests=0))
        one.requests += part["requests"]
        if part["rupees"] is not None:
            one.rupees = (one.rupees or 0) + part["rupees"]
        if by == "service":
            same = next((each for each in one.used if each.unit == part["unit"]), None)
            if same:
                same.amount += part["amount"]
            else:
                one.used.append(Used(unit=part["unit"], amount=part["amount"]))
    return sorted(
        found.values(), key=lambda one: (one.rupees is None, -(one.rupees or 0), one.name)
    )


def view(found: dict) -> dict:
    """The sums of the database, for `Costs`."""
    today = date.fromisoformat(found["today"])
    spent = {date.fromisoformat(one["day"]): one["rupees"] for one in found["days"]}
    each = [today - timedelta(days=ago) for ago in reversed(range(DAYS))]
    return {
        "since": found["since"],
        "today": found["rupees_today"],
        "month": found["rupees_month"],
        "lately": found["rupees_lately"],
        "days": [Day(day=day, rupees=spent.get(day, 0)) for day in each],
        "services": _sums(found["parts"], "service"),
        "features": _sums(found["parts"], "feature"),
    }


NOTHING = {"since": None, "days": [], "services": [], "features": []}
NOTHING |= dict.fromkeys(("today", "month", "lately"), 0)


@router.get("/costs")
async def read_costs(_owner: TheOwner) -> AllCosts:
    try:
        found, first = await asyncio.gather(costs.read(), admin.page_of_accounts("cost", 0))
    except store.Missing:
        return AllCosts(ready=False, prices_of=READ_ON, **NOTHING)
    most = [
        Spender(id=one.id, name=one.name, email=one.email, rupees=one.rupees)
        for one in first.accounts[:MOST]
        if one.rupees
    ]
    return AllCosts(
        ready=True, prices_of=READ_ON, nobodys=found["rupees_nobody"], most=most, **view(found)
    )
