"""The user's switches for the phone line. What the agent at Sarvam asks for is in `app.py`."""

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import phone_line, store, switches
from ..core import limits
from ..stores import line as lines
from ..switches import Feature
from .help import MyUser

router = APIRouter()


class LineView(BaseModel):
    shared: bool = False  # there is one number for everyone, and this user may use it
    on: bool = False
    number: str | None = None  # to give to their people, once it is on
    calls_a_day: int = 0
    has_own: bool = False  # the line is theirs alone, and can turn others away
    only_my_people: bool = False
    turned_away: int = 0  # today


class TwoNumbers(LineView):
    """For whoever has a number of their own beside the shared one. Nobody else's answer has this."""

    own_number: str | None = None


class LineEdit(BaseModel, extra="forbid"):
    on: bool | None = None
    only_my_people: bool | None = None


def what_is_there(user: store.User) -> LineView:
    every = phone_line.every_line()
    if not every:
        return LineView()
    first, *second = every
    own = not first.shared and first.user_id == user.id
    view = LineView(
        # Only for accounts that the owner named, and never for a space that ends by itself: their
        # people would ring a number that forgot them.
        shared=any(line.shared for line in every)
        and switches.allows(Feature.SHARED_LINE)
        and phone_line.is_named(user)
        and user.expires_at is None,
        has_own=own and first.closes and switches.allows(Feature.ONLY_MY_PEOPLE),
        calls_a_day=limits.a_day(limits.Kind.LINE)[0],
    )
    if own and second:
        return TwoNumbers(**view.model_dump(), own_number=first.number)
    return view


def shared_number() -> str | None:
    return next((line.number for line in phone_line.every_line() if line.shared), None)


@router.get("/api/me/line")
async def read_line(user: MyUser) -> TwoNumbers | LineView:
    view = what_is_there(user)
    if not (view.shared or view.has_own):
        return LineView()
    now, away = await asyncio.gather(
        lines.switches(user.id), lines.turned_away_today(user.id) if view.has_own else _none()
    )
    on = view.shared and now.line_on
    return view.model_copy(
        update={
            "on": on,
            "number": shared_number() if on else None,
            "only_my_people": view.has_own and now.only_my_people,
            "turned_away": away,
        }
    )


async def _none() -> int:
    return 0


@router.patch("/api/me/line", status_code=204)
async def change_line(user: MyUser, edit: LineEdit) -> None:
    view = what_is_there(user)
    if (edit.on is not None and not view.shared) or (
        edit.only_my_people is not None and not view.has_own
    ):
        raise HTTPException(404, "There is no such line")
    values = {"line_on": edit.on, "only_my_people": edit.only_my_people}
    if wanted := {key: value for key, value in values.items() if value is not None}:
        await store.change_user(user.id, **wanted)
