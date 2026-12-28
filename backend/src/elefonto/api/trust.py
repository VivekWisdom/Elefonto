"""How the app is doing, as counts. Only the owner may see them."""

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel

from ..core import success
from ..stores import trust
from .access import TheOwner

router = APIRouter(prefix="/api")


class Period(BaseModel):
    days: int
    real: success.Counts
    practice: success.Counts  # the user played the other person
    rang: int  # calls that the AI took on a phone number
    faults: dict[str, int]  # how often something broke, by kind


async def period(days: int) -> Period:
    rows, faults = await asyncio.gather(trust.how_calls_ended(days), trust.count_faults(days))
    return Period(
        days=days,
        real=success.counts(rows, practice=False),
        practice=success.counts(rows, practice=True),
        rang=success.rang(rows),
        faults=faults,
    )


@router.get("/numbers")
async def read_numbers(_owner: TheOwner) -> list[Period]:
    """The newest period first."""
    return list(await asyncio.gather(*(period(days) for days in success.PERIODS)))
