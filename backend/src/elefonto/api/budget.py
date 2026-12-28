"""The day's money on the admin page: how much everyone together and each account may cost, and how
much of it is used. What stops then is decided in `budget.py`."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .. import budget, store
from ..core.prices import Service, without_price
from ..stores import admin, costs
from ..stores import budget as kept
from .access import TheOwner, sent_as

router = APIRouter(prefix="/api/admin")

IN_THE_LOG = "budget:"  # before "everyone" or "each"
NO_LIMIT = "no limit"
Rupees = Annotated[int, Field(ge=1, le=1_000_000)]  # as in the migration


class Limits(BaseModel, extra="forbid"):
    """None: no limit. Both have to be sent, so that nothing is taken away by leaving it out."""

    everyone: Rupees | None
    each: Rupees | None


class BudgetView(BaseModel):
    ready: bool  # False before the migration: then nothing can be set
    everyone: int | None = None
    each: int | None = None
    used: float = 0  # today, by everyone together, also while no limit is set
    not_counted: list[Service]  # what has no price, so no limit notices it


@router.get("/budget")
async def read_budget(_owner: TheOwner) -> BudgetView:
    try:
        now, sums = await asyncio.gather(kept.limits(), costs.read_overview())
    except store.Missing:
        return BudgetView(ready=False, not_counted=without_price())
    used = sums["rupees_today"]
    return BudgetView(ready=True, **now, used=used, not_counted=without_price())


@router.put("/budget", status_code=204)
async def change_budget(owner: TheOwner, request: Request) -> None:
    """Each of the two is written down before it is changed."""
    sent = await sent_as(Limits, request)
    try:
        before = await kept.limits()  # the log is older than this table, so it is there too
    except store.Missing:
        raise HTTPException(409, "not_ready") from None
    try:
        for whose in kept.WHOSE:
            old, new = before[whose], getattr(sent, whose)
            if old == new:
                continue
            what = IN_THE_LOG + whose
            async with admin.written_down(owner.id, what, old or NO_LIMIT, new or NO_LIMIT):
                await kept.change(whose, new)
    finally:
        budget.forget()  # also when it failed: nobody knows how far it got
