"""The way in for the judges of a contest: one name and password for all, and a space of their own,
filled with made-up people, for each browser. So nobody can change or delete what another one sees.

Off without JUDGE_NAME and JUDGE_PASSWORD, and after the last day.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import store
from ..core import judges, limits
from ..stores import judges as filled
from . import circles, phone

router = APIRouter(prefix="/api/judges")


class Entry(BaseModel, extra="forbid"):
    name: Annotated[str, Field(max_length=100)]
    password: Annotated[str, Field(max_length=200)]


class Opened(BaseModel):
    again_until: datetime | None = None  # another space was open here. It can be opened again


@router.post("")
async def open_space(
    request: Request,
    response: Response,
    entry: Entry,
    space: Annotated[str | None, Cookie()] = None,
    closed: Annotated[str | None, Cookie()] = None,
) -> Opened:
    from . import app

    door = judges.door(datetime.now(UTC))
    if door is None:
        raise HTTPException(404, "Closed")
    phone.refuse_guesses(request)
    if not door.opens_with(entry.name, entry.password):
        phone.count_a_guess(request)
        raise HTTPException(403, "Wrong name or password")
    here = await store.find_user(app.key_of(space)) if space else None
    if here and here.is_judge:
        return Opened()  # pressed twice: keep the space they have
    before = await store.find_user(app.key_of(closed)) if closed else None
    if closed and before and before.is_judge:
        token, user = closed, before  # the one they closed here
        response.delete_cookie(app.CLOSED_COOKIE)
    else:
        # Not by their internet connection: several judges may sit in one room.
        if reason := await store.use(limits.Kind.VISIT, None):
            raise HTTPException(429, reason)
        token, user = await new_space(door)
    opened = Opened()
    if space and here and here.expires_at and not here.auth_user_id:
        app.give_cookie(request, response, app.CLOSED_COOKIE, space, app.left_of(here))
        opened.again_until = datetime.fromisoformat(here.expires_at)
    app.give_cookie(request, response, app.COOKIE, token, app.left_of(user))
    return opened


async def new_space(door: judges.Door) -> tuple[str, store.User]:
    from . import app

    now = datetime.now(UTC)
    token, _, user = await app.new_space(lasts=door.ends - now)
    try:
        family = await filled.fill(user, now)
        await _plan(user, family)
    except Exception:
        await store.forget_user(user.id)  # half a space would only confuse them
        raise
    return token, await store.find_user(app.key_of(token)) or user


async def _plan(user: store.User, circle_id: int) -> None:
    """This week's calls, shared with Didi, made and put in use as the user would do it."""
    zone = str(judges.INDIA)
    circle = await circles.my_circle(circle_id, user)
    plan = await circles.plan_our_week(user, circle, circles.Wanted(timezone=zone))
    await circles.use_this_plan(user, circle, circles.Use(id=plan.id))
