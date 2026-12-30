"""Spaces that nobody opens any more: the app says once that they go after three months, and a daily timer
reminds and deletes (`unused.py`). Off without `UNUSED_SPACES=1`."""

import hmac
import os
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from .. import store, unused
from ..stores import unused as kept
from ..usage import INDIA
from .who import MyUser

router = APIRouter(prefix="/api")


def from_timer(authorization: Annotated[str, Header()] = "") -> None:
    """Vercel's own timer shows this secret."""
    secret = os.environ.get("CRON_SECRET") or ""
    if not secret or not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(403, "Not allowed")


async def _meant(user: MyUser) -> store.User:
    if not unused.is_meant(user):
        raise HTTPException(404, "This space stays")
    return user


Meant = Annotated[store.User, Depends(_meant)]


class Told(BaseModel):
    told: bool


@router.get("/unused")
async def read(user: Meant) -> Told:
    return Told(told=await kept.was_told(user.id))


@router.post("/unused", status_code=204)
async def they_read_it(user: Meant) -> None:
    """The page has shown it. From today on the three months count."""
    await kept.tell(user.id, datetime.now(INDIA).date())


@router.get("/unused-spaces", dependencies=[Depends(from_timer)])
async def run() -> dict[str, int]:
    """In the daytime, because it sends notifications."""
    return await unused.run()
