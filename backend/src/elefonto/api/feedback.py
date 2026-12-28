"""What users write about the app, for the one who makes it, and an answer that they read in the app.
The admin writes the answer, and no model reads or writes any of it. Nothing is sent to anyone."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, StringConstraints

from .. import store
from ..core import limits
from ..stores import admin, feedback
from .access import TheOwner, sent_as
from .who import MyUser

router = APIRouter(prefix="/api")

FEEDBACK = "feedback:"  # in the log, with its number
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
# As the page shows it, such as "a1b2c3d, 0.4.0".
Version = Annotated[str, StringConstraints(max_length=60, pattern=r"^[0-9A-Za-z.,+ -]*$")]


class Thought(BaseModel, extra="forbid"):
    wrote: Words
    version: Version = ""
    # The page said that name and email go with it. One that was opened earlier didn't.
    told: bool = False


class Thoughts(BaseModel):
    ready: bool  # False before the migration: then nothing can be answered
    written: list[feedback.Told | feedback.Written]


class Answer(BaseModel, extra="forbid"):
    done: bool
    reply: Words | None = None  # it closes it too, and takes the place of the one before


class Seen(BaseModel, extra="forbid"):
    up_to: AwareDatetime  # `replied_at` of the newest on their screen


@router.post("/feedback", status_code=204)
async def write(user: MyUser, sent: Thought) -> None:
    """Kept with the user, and gone with them."""
    from .app import allow

    await allow(limits.Kind.FEEDBACK, user)
    await feedback.add(user.id, sent.wrote, sent.version, user.language, named=sent.told)


@router.get("/feedback/replies")
async def read_replies(user: MyUser) -> list[feedback.Reply]:
    return await feedback.replies(user.id)


@router.post("/feedback/replies/read", status_code=204)
async def replies_were_read(user: MyUser, sent: Seen) -> None:
    await feedback.were_read(user.id, sent.up_to)


@router.get("/feedback")
async def read(_owner: TheOwner) -> Thoughts:
    found = await feedback.newest()
    if found is None:
        return Thoughts(ready=False, written=await feedback.newest_as_before())
    return Thoughts(ready=True, written=found)


@router.put("/admin/feedback/{which}", status_code=204)
async def answer(owner: TheOwner, which: int, request: Request) -> None:
    """The log has the number of the feedback, and never a word of it, or whose it is."""
    sent = await sent_as(Answer, request)
    new = "answered" if sent.reply else "done" if sent.done else "open"
    try:
        async with admin.written_down(owner.id, f"{FEEDBACK}{which}", None, new):
            if not await feedback.answer(which, sent.done or sent.reply is not None, sent.reply):
                raise HTTPException(404, "unknown")
    except store.Missing:
        raise HTTPException(409, "not_ready") from None
