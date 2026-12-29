"""Test users on the admin page: a name, a password and a last day, for the way in at /judges."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from .. import store
from ..core import judges
from ..stores import admin, test_users
from .access import TheOwner, sent_as

router = APIRouter(prefix="/api/admin/test-users")

IN_THE_LOG = "test_user"
LONGEST = timedelta(days=90)


class Wanted(BaseModel, extra="forbid"):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9._-]+$", max_length=40
        ),
    ]
    password: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=judges.SHORTEST_PASSWORD, max_length=100
        ),
    ]
    ends_on: date


class TestUserView(BaseModel):
    __test__ = False

    id: int
    name: str
    ends_on: date
    over: bool


class JudgesView(BaseModel):
    """The name that all judges share. It is set on the server, so nothing here can change it."""

    name: str
    ends_on: date


class TestUsers(BaseModel):
    __test__ = False

    ready: bool  # False before the migration
    judges: JudgesView | None = None  # None: not set up, or over
    test_users: list[TestUserView] = []


@router.get("")
async def read_test_users(_owner: TheOwner) -> TestUsers:
    door = judges.door(datetime.now(UTC))
    shared = JudgesView(name=door.name, ends_on=door.last_day) if door else None
    try:
        found = await test_users.all_of_them()
    except store.Missing:
        return TestUsers(ready=False, judges=shared)
    today = datetime.now(judges.INDIA).date()
    views = [
        TestUserView(
            id=one.id,
            name=one.name,
            ends_on=date.fromisoformat(one.ends_on),
            over=date.fromisoformat(one.ends_on) < today,
        )
        for one in found
    ]
    return TestUsers(ready=True, judges=shared, test_users=views)


@router.post("", status_code=204)
async def add_test_user(owner: TheOwner, request: Request) -> None:
    wanted = await sent_as(Wanted, request)
    today = datetime.now(judges.INDIA).date()
    if len(wanted.name) < 2 or not today <= wanted.ends_on <= today + LONGEST:
        raise HTTPException(422, "Not what this needs")
    there = await _all()
    door = judges.door(datetime.now(UTC))
    if wanted.name in {one.name for one in there} | ({door.name.lower()} if door else set()):
        raise HTTPException(409, "taken")
    if len(there) >= test_users.MOST:
        raise HTTPException(409, "too_many")
    until = f"until {wanted.ends_on.isoformat()}"  # never the name: a log can't forget one
    async with admin.written_down(owner.id, IN_THE_LOG, None, until):
        await test_users.add(wanted.name, wanted.password, wanted.ends_on)


@router.delete("/{number}", status_code=204)
async def remove_test_user(owner: TheOwner, number: int) -> None:
    """Nobody gets in with it from now on. Spaces that were opened with it go on until their end."""
    if number not in {one.id for one in await _all()}:
        raise HTTPException(404, "Not Found")
    async with admin.written_down(owner.id, IN_THE_LOG, number, "removed"):
        await test_users.remove(number)


async def _all() -> list[test_users.TestUser]:
    try:
        return await test_users.all_of_them()
    except store.Missing:
        raise HTTPException(409, "not_ready") from None
