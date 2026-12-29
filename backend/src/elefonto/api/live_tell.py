"""The way into a live talk with the elephant. Off unless TELL_LIVE=1, with the switches before it.

It opens a room for this user and the AI, and nobody else. Who they are stands in the token, which only
this server can sign. What is said there is decided in `worker/elephant.py`.
"""

import json
import os
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from livekit import api
from pydantic import BaseModel

from ..config import agent_name
from ..core import limits
from ..rooms import SPEAKER, elephants_room
from . import tell
from .circles import TimeZone
from .who import MyUser

router = APIRouter(prefix="/api")

# One line fewer than calls have: a talk with him never takes the last one from a call.
ACTIVE = limits.ACTIVE_CALLS - 1


class Start(BaseModel, extra="forbid"):
    timezone: TimeZone


class Talk(BaseModel):
    url: str
    token: str


@router.post("/tell/live")
async def start(user: MyUser, given: Start) -> Talk:
    from .app import active_calls, allow

    if not tell.is_live():
        raise HTTPException(404, "Off")
    async with api.LiveKitAPI() as server:
        if await active_calls(server) >= ACTIVE:
            raise HTTPException(429, limits.TooMany.BUSY)
    await allow(limits.Kind.LIVE, user)
    about = json.dumps({"user": user.id, "zone": given.timezone})
    room = api.RoomConfiguration(
        max_participants=2,
        empty_timeout=20,
        departure_timeout=5,
        agents=[api.RoomAgentDispatch(agent_name=agent_name(), metadata=about)],
    )
    name = elephants_room(str(uuid4()))
    # Data goes both ways here, because a press on a button reaches him that way.
    grants = api.VideoGrants(
        room_join=True, room=name, can_publish_sources=["microphone"], can_publish_data=True
    )
    token = (
        api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
        .with_identity(SPEAKER)
        .with_ttl(timedelta(minutes=2))
        .with_grants(grants)
        .with_room_config(room)
    )
    return Talk(url=os.environ["LIVEKIT_URL"], token=token.to_jwt())
