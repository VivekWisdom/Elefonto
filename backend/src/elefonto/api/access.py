"""Who runs the app, and whom they let use the phone line. Nobody else learns that this exists."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints, ValidationError

from .. import store, switches
from ..stores import access, admin

router = APIRouter(prefix="/api")

PHONE_ACCESS = "phone_access"  # in the log
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=320)
]


def may_enter(user: store.User, key: str) -> bool:
    """An owner who signed in with Google, or the owner's own space, which only their code opens.
    `is_owner` is set in the database by hand: nothing in the app gives it to anyone."""
    from .app import OWNER

    return user.is_owner and (user.auth_user_id is not None or key == OWNER)


async def the_owner(request: Request, space: Annotated[str | None, Cookie()] = None) -> store.User:
    """Anyone else gets the answer of a page that isn't there, also without a space. Nothing is read for
    them but who they are."""
    from .app import OWNER, my_user, user_key  # they import this file

    try:
        key = user_key(space)
        # The first space is made when it is first opened.
        user = await store.find_user(key) or (await my_user(key, request) if key == OWNER else None)
    except HTTPException:
        raise HTTPException(404, "Not Found") from None
    if user is None or not may_enter(user, key):
        raise HTTPException(404, "Not Found")
    await switches.fresh()
    return user


TheOwner = Annotated[store.User, Depends(the_owner)]


async def sent_as[Sent: BaseModel](kind: type[Sent], request: Request) -> Sent:
    """The body is read here and not by FastAPI, which would tell anyone that it is broken."""
    try:
        return kind.model_validate_json(await request.body())
    except ValidationError:
        raise HTTPException(422, "Not what this needs") from None


class Access(BaseModel, extra="forbid"):
    email: Email  # in the body, so that it stays out of every log
    allowed: bool


@router.put("/access", status_code=204)
async def change(owner: TheOwner, request: Request) -> None:
    sent = await sent_as(Access, request)
    try:
        found = await admin.all_with(sent.email)
    except store.Missing:
        found = None  # before the migration there is no log either, and this worked without one
    if found is None:
        await _change(sent)
        return
    if not found:
        raise HTTPException(404, "unknown")
    if sent.allowed and len(found) > 1:
        raise HTTPException(409, "two")  # nobody could tell which is meant. Taking it back is safe
    old, new = "off" if sent.allowed else "on", "on" if sent.allowed else "off"
    about = [one.id for one in found if one.phone_access is not sent.allowed]
    if not about:
        return
    async with admin.written_down(owner.id, PHONE_ACCESS, old, new, about):
        await _change(sent)


async def _change(sent: Access) -> None:
    if not await access.change(sent.email, allowed=sent.allowed):
        raise HTTPException(404, "unknown")


@router.api_route("/access", methods=["GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"])
async def nothing_else() -> None:
    """Or "method not allowed" would tell that there is something here."""
    raise HTTPException(404, "Not Found")
