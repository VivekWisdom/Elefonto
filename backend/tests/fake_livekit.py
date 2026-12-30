"""A small stand-in for LiveKit's server: rooms, who is in them, and which got the AI."""

import asyncio
import time
from itertools import count
from types import SimpleNamespace

import jwt
from livekit import api

from elefonto.rooms import CallStatus, family_call_id


class Rooms:
    """`takes` is how long a request takes, so that tests can let others in between."""

    def __init__(self) -> None:
        self.rooms: dict[str, api.Room] = {}
        self.sent_for: list[api.CreateAgentDispatchRequest] = []  # the AI, by room
        self.asked: list[str] = []
        self.takes = 0.0
        self.clock = time.time
        self.family: dict[
            str, list[api.ParticipantInfo]
        ] = {}  # who is in the room of a family call
        self.removed: list[str] = []
        self.waiting: dict[str, list] = {}  # where the user waits for somebody who comes by phone
        self.arrivals = count(1)

    async def _request(self, name: str) -> None:
        self.asked.append(name)
        if self.takes:
            await asyncio.sleep(self.takes)

    async def list_rooms(self, wanted):
        await self._request("list")
        return SimpleNamespace(
            rooms=[
                room
                for name, room in self.rooms.items()
                if not wanted.names or name in wanted.names
            ]
        )

    async def create_room(self, wanted):
        await self._request("create")
        if wanted.name not in self.rooms:
            now = self.clock()
            self.rooms[wanted.name] = api.Room(
                name=wanted.name,
                metadata=wanted.metadata,
                creation_time=int(now),
                creation_time_ms=int(now * 1000),
            )
        return self.rooms[wanted.name]

    async def delete_room(self, wanted):
        await self._request("delete")
        self.rooms.pop(wanted.room, None)
        self.waiting.pop(wanted.room, None)
        self.family.pop(wanted.room, None)

    async def list_participants(self, wanted):
        await self._request("participants")
        if wanted.room in self.waiting:
            return SimpleNamespace(participants=self.waiting[wanted.room])
        if family_call_id(wanted.room):
            return SimpleNamespace(participants=self.family.get(wanted.room, []))
        here = self.rooms[wanted.room].num_participants if wanted.room in self.rooms else 0
        return SimpleNamespace(participants=[SimpleNamespace(identity="relative")] * min(here, 1))

    async def create_dispatch(self, wanted):
        await self._request("dispatch")
        assert wanted.room in self.rooms
        self.sent_for.append(wanted)

    async def update_room_metadata(self, wanted):
        await self._request("metadata")
        self.rooms[wanted.room].metadata = wanted.metadata

    async def remove_participant(self, wanted):
        await self._request("remove")
        self.removed.append(wanted.identity)
        here = self.family.get(wanted.room, [])
        self.family[wanted.room] = [one for one in here if one.identity != wanted.identity]

    async def update_participant(self, wanted):
        await self._request("update")
        here = self.family.get(wanted.room, [])
        found = next((one for one in here if one.identity == wanted.identity), None)
        if found is None:
            raise api.ServerError(api.ServerErrorCode.NOT_FOUND, "no such participant", status=404)
        found.attributes.update(wanted.attributes)
        return found

    def comes(self, token: str) -> None:
        """Someone with a token from our API gets into the room of a family call."""
        claims = jwt.decode(token, options={"verify_signature": False})
        info = api.ParticipantInfo(
            identity=claims["sub"],
            name=claims["name"],
            attributes=claims["attributes"],
            joined_at_ms=next(self.arrivals),
        )
        here = self.family.setdefault(claims["video"]["room"], [])
        self.family[claims["video"]["room"]] = [
            one for one in here if one.identity != info.identity
        ] + [info]

    def put(self, name: str, state: str | None, people: int = 2, *, trial: bool = False) -> None:
        """A room with a call in it. Without a state it is one between two accounts."""
        metadata = CallStatus(state, trial=trial).dump() if state else ""
        self.rooms[name] = api.Room(
            name=name, metadata=metadata, num_participants=people, creation_time_ms=1
        )


def livekit_api(rooms: Rooms) -> type:
    """What replaces `LiveKitAPI`."""

    class FakeLiveKit:
        room = SimpleNamespace(
            **{
                name: getattr(rooms, name)
                for name in (
                    "list_rooms",
                    "create_room",
                    "delete_room",
                    "list_participants",
                    "update_room_metadata",
                    "remove_participant",
                    "update_participant",
                )
            }
        )
        agent_dispatch = SimpleNamespace(create_dispatch=rooms.create_dispatch)

        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

    return FakeLiveKit
