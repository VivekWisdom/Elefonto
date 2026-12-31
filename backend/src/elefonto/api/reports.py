"""What the admin sees of texts that were reported. The one place on the admin page where something from
inside a space can stand, and only if whoever got that text sent it along (`api/direct_texts.py`)."""

import asyncio
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .. import store
from ..stores import admin, reports
from .access import TheOwner, sent_as

router = APIRouter(prefix="/api/admin")

REPORT = "report:"  # in the log, with its number


class Side(BaseModel):
    id: int
    name: str
    email: str | None
    deactivated: bool


class ReportView(BaseModel):
    id: int
    by: Side
    about: Side
    reason: reports.Reason
    at: datetime
    done: bool
    text: str | None
    broken: bool


class Reports(BaseModel):
    ready: bool  # False before the migration
    reports: list[ReportView]


class Close(BaseModel, extra="forbid"):
    done: Literal[True]  # its text is deleted then, so it can't be opened again


@router.get("/reports")
async def read_reports(_owner: TheOwner) -> Reports:
    try:
        found = await reports.newest()
    except store.Missing:
        return Reports(ready=False, reports=[])
    ids = {user_id for one in found for user_id in (one.by_user, one.about_user)}
    there, closed = await asyncio.gather(admin.by_id(ids), admin.deactivated_among(ids))

    def side(user_id: int) -> Side:
        one = there[user_id]
        return Side(id=one.id, name=one.name, email=one.email, deactivated=one.id in closed)

    shown = [
        ReportView(
            id=one.id,
            by=side(one.by_user),
            about=side(one.about_user),
            reason=one.reason,
            at=one.created_at,
            done=one.done,
            text=one.text,
            broken=one.broken,
        )
        for one in found
        if one.by_user in there and one.about_user in there  # deleted a moment ago
    ]
    return Reports(ready=True, reports=shown)


@router.put("/reports/{which}", status_code=204)
async def close(owner: TheOwner, which: int, request: Request) -> None:
    """The log has the number of the report, and never whom it was about."""
    await sent_as(Close, request)
    try:
        is_open = await reports.find_open(which)
    except store.Missing:
        is_open = None
    if is_open is None:
        raise HTTPException(404, "Not Found")
    if is_open:
        async with admin.written_down(owner.id, f"{REPORT}{which}", "open", "done"):
            await reports.close(which)
