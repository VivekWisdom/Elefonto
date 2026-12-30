"""LiveKit tells us who came into a room and who left, signed with the key that we share. Only so
that nobody is left on a silent line, that the length of a call to a phone is known, and that no notice
says "free now" when a call is long over. Nothing is kept for any other room."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from livekit import api

from ..rooms import code_of
from . import by_link, dial, together

router = APIRouter()
LARGEST = 200_000  # bytes


@router.post("/api/livekit", status_code=204)
async def livekit_says(
    request: Request, tasks: BackgroundTasks, authorization: Annotated[str, Header()] = ""
) -> None:
    from .app import body_of

    body = await body_of(request, LARGEST)
    try:
        event = api.WebhookReceiver(api.TokenVerifier()).receive(body.decode(), authorization)
    except Exception:  # noqa: BLE001  a wrong key, an old token, another body
        raise HTTPException(403, "Not allowed") from None
    if (code := code_of(event.room.name)) is not None:
        together.livekit_said(code, event, tasks)
    else:
        await dial.livekit_said(event)
        tasks.add_task(by_link.livekit_said, event)
