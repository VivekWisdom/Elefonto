"""Who runs the app, and whom they let use the phone line. Nobody else learns that this exists."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints, ValidationError

from .. import store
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


async def the_owner(space: Annotated[str | None, Cookie()] = None) -> store.User:
    """Anyone else gets the answer of a page that isn't there, also without a space."""
    from .app import my_user, user_key  # they import this file

    try:
        key = user_key(space)
        user = await my_user(key)
    except HTTPException:
        raise HTTPException(404, "Not Found") from None
    if not may_enter(user, key):
        raise HTTPException(404, "Not Found")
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
        found = await admin.the_one_with(sent.email)
    except store.Missing:
        pass  # before the migration there is no log either, and this worked without one
    else:
        if found is None:
            raise HTTPException(404, "unknown")
        old, new = ("on" if each else "off" for each in (found.phone_access, sent.allowed))
        await admin.write_down(owner.id, PHONE_ACCESS, old, new, found.id)
    if not await access.change(sent.email, allowed=sent.allowed):
        raise HTTPException(404, "unknown")


@router.api_route("/access", methods=["GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"])
async def nothing_else() -> None:
    """Or "method not allowed" would tell that there is something here."""
    raise HTTPException(404, "Not Found")
