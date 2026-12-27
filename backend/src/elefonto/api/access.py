"""Who may use the phone line: accounts that the owner of the app names by their email.

Apart from `trust.py`, whose page holds counts only. Nobody but the owner learns that this exists.
"""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints, ValidationError

from .. import store
from ..stores import access

router = APIRouter(prefix="/api")

Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=320)
]


async def the_owner(space: Annotated[str | None, Cookie()] = None) -> store.User:
    """Anyone else gets the answer of a page that isn't there, also without a space."""
    from .app import my_user, user_key  # they import this file

    try:
        user = await my_user(user_key(space))
    except HTTPException:
        user = None
    if user is None or not user.is_owner:
        raise HTTPException(404, "Not Found")
    return user


TheOwner = Annotated[store.User, Depends(the_owner)]


class Access(BaseModel, extra="forbid"):
    email: Email  # in the body, so that it stays out of every log
    allowed: bool


@router.get("/access")
async def who_may(_owner: TheOwner) -> list[str]:
    """The emails of the accounts that have it, and of no others."""
    return await access.emails()


@router.put("/access", status_code=204)
async def change(_owner: TheOwner, request: Request) -> None:
    """The body is read here and not by FastAPI, which would tell anyone that it is broken."""
    try:
        sent = Access.model_validate_json(await request.body())
    except ValidationError:
        raise HTTPException(422, "An email, and whether it is allowed") from None
    if not await access.change(sent.email, allowed=sent.allowed):
        raise HTTPException(404, "unknown")


@router.api_route("/access", methods=["POST", "PATCH", "DELETE", "HEAD", "OPTIONS"])
async def nothing_else() -> None:
    """Or "method not allowed" would tell that there is something here."""
    raise HTTPException(404, "Not Found")
