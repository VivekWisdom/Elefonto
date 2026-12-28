"""The first numbers of the admin page: how the service is doing, and nothing about anyone."""

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel

from .. import store
from ..stores import budget, costs
from .access import TheOwner

router = APIRouter(prefix="/api/admin")


class Numbers(BaseModel):
    """A day is one in India, and today is the first of the 7 and of the 28."""

    accounts: int
    new_week: int
    active_today: int  # only the last day of each account is kept, so not "in the last 24 hours"
    active_7: int
    active_28: int
    calls_today: int  # that somebody started: no samples, and no practice
    rupees_today: float
    rupees_month: float
    rupees_a_day: int | None = None  # the most for everyone together. None: no limit
    open_feedback: int
    faults_today: int


class Overview(BaseModel):
    numbers: Numbers | None  # None before the migration for costs


@router.get("/overview")
async def read_overview(_owner: TheOwner) -> Overview:
    try:
        found, most = await asyncio.gather(costs.read_overview(), _a_day())
    except store.Missing:
        return Overview(numbers=None)
    return Overview(numbers=found | {"rupees_a_day": most})


async def _a_day() -> int | None:
    try:
        return (await budget.limits())[budget.EVERYONE]
    except store.Missing:  # its migration is a later one
        return None
