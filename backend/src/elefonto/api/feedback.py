"""What users write about the app, for the one who makes it."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from ..core import limits
from ..stores import feedback
from .access import TheOwner
from .who import MyUser

router = APIRouter(prefix="/api")

Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
# As the page shows it, such as "a1b2c3d, 0.4.0".
Version = Annotated[str, StringConstraints(max_length=60, pattern=r"^[0-9A-Za-z.,+ -]*$")]


class Thought(BaseModel, extra="forbid"):
    wrote: Words
    version: Version = ""


@router.post("/feedback", status_code=204)
async def write(user: MyUser, sent: Thought) -> None:
    """Kept with the user, and gone with them."""
    from .app import allow

    await allow(limits.Kind.FEEDBACK, user)
    await feedback.add(user.id, sent.wrote, sent.version, user.language)


@router.get("/feedback")
async def read(_owner: TheOwner) -> list[feedback.Written]:
    """The newest first, without who wrote it."""
    return await feedback.newest()
