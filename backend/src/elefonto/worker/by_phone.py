"""A call through the app to an ordinary phone or to WhatsApp. Once somebody has picked up, it is a call
like any other.

What a page does for somebody with a link, a phone can't: there is no button to report a copied voice,
so the AI opens in its own. No page says that a chat is written down, so nothing is. And nothing is
translated yet, because each side would have to hear another sound.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime

from livekit import rtc

from .. import phone_money, phone_times, whatsapp
from ..core.dial import RINGS_FOR, Step, Unreached
from ..core.flow import Flow
from ..core.ways import Way
from ..rooms import READY, RELATIVE, RINGING, CallStatus
from ..store import StoreError
from ..stores import dialled
from .agent import Call

logger = logging.getLogger("elefonto.worker")

RUNG_WITHIN = 20  # seconds from "ready" to the ring. The page asks for it at once
# After they have picked up. They lift it to their ear and say "Hello?", and the line itself swallows the
# first instant. Without this, the beginning of the AI disclosure was cut off.
SAYS_NOTHING_FOR = 0.9
STATUS = "sip.callStatus"
LOOK_EVERY = 0.05
ASK_EVERY = 0.4  # seconds, for what Meta has told our server
IN_THE_ROOM_WITHIN = 8  # seconds after they picked up on WhatsApp
Why = rtc.DisconnectReason
WHY = {
    Why.USER_REJECTED: Unreached.BUSY,
    Why.USER_UNAVAILABLE: Unreached.NOT_REACHABLE,
    Why.SIP_TRUNK_FAILURE: Unreached.NOT_PLACED,
}


class PhoneCall(Call):
    opening_voices = ()
    picked_up_at: datetime | None = None
    gone: rtc.RemoteParticipant | None = None  # who left before they had picked up

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.translates = False
        self.flow = Flow(may_chat=self.person.may_chat, translate=False)

    async def look(self) -> Step | Unreached:
        """What their phone does. LiveKit's phone bridge writes it on whoever it brings in."""
        if self.gone:
            return WHY.get(self.gone.disconnect_reason, Unreached.NOT_PICKED_UP)
        if (them := self.ctx.room.remote_participants.get(RELATIVE)) is None:
            return Step.WAITING
        return Step.PICKED_UP if them.attributes.get(STATUS) == "active" else Step.RINGING

    async def they_come(self) -> rtc.RemoteParticipant | None:
        await self.publish(CallStatus(READY))
        room, since, rang = self.ctx.room, time.monotonic(), None
        while True:
            if (
                not room.isconnected()
            ):  # the user changed their mind, or a stop came at the last moment
                self.left = self.never_began = True
                await phone_money.release(self.record.id)
                return None
            step = await self.look()
            waited = time.monotonic() - (rang or since)
            if isinstance(step, Unreached):
                rang_out = rang and waited >= RINGS_FOR.total_seconds() - 1
                return await self.nobody(Unreached.NOT_PICKED_UP if rang_out else step)
            if step is Step.PICKED_UP:
                return await self.they_are_there()
            if step is Step.WAITING:
                if waited > RUNG_WITHIN:
                    return await self.nobody(Unreached.NOT_PLACED)
            elif rang is None:
                rang = time.monotonic()
                await self.publish(CallStatus(RINGING))
            elif waited > RINGS_FOR.total_seconds() + 5:  # LiveKit should have ended it by now
                return await self.nobody(Unreached.NOT_PICKED_UP)
            await asyncio.sleep(LOOK_EVERY)

    async def they_are_there(self) -> rtc.RemoteParticipant | None:
        self.picked_up_at = at = datetime.now(UTC)
        await asyncio.sleep(SAYS_NOTHING_FOR)
        if them := self.ctx.room.remote_participants.get(RELATIVE):
            # In case this worker goes down before it can say how long the call took.
            self.save(lambda: dialled.picked_up(self.record.id, at))
            return them
        return await self.nobody(Unreached.HUNG_UP)

    async def nobody(self, why: Unreached) -> None:
        """Nobody was on the line, so nothing is saved. The room stays for a minute, for the user's page
        to read this."""
        logger.info("no call by phone: %s", why)
        self.left = self.never_began = True
        await self.publish(CallStatus("ended", why))
        await self.drop_the_line()
        await phone_money.release(self.record.id)
        self.ctx.shutdown(reason="nobody picked up")

    async def drop_the_line(self) -> None:
        if RELATIVE in self.ctx.room.remote_participants:
            await self.hang_up()

    def on_participant_left(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == RELATIVE and self.companion is None:  # before the AI said a word
            self.gone = participant
            return
        super().on_participant_left(participant)

    async def leave(self, *, hang_up: bool = True) -> None:
        if not self.left:
            at, them = datetime.now(UTC), RELATIVE in self.ctx.room.remote_participants
            await super().leave(hang_up=hang_up)
            # Closing takes two seconds. They are on the line until then, but not alone.
            self.count_the_time(datetime.now(UTC) if hang_up else at, over=hang_up or not them)

    async def give_up(self) -> None:
        await super().give_up()
        await phone_money.release(self.record.id)

    def count_the_time(self, at: datetime, *, over: bool) -> None:
        if self.picked_up_at:
            picked_up_at = self.picked_up_at
            self.save(lambda: phone_times.ai_left(self.record.id, picked_up_at, at, over=over))


class WhatsAppCall(PhoneCall):
    """Here LiveKit doesn't say when they picked up: nothing we could read promises it. Meta does, to our
    server, which writes it down. So the AI begins only on Meta's own word, and never while it rings."""

    heard = Step.WAITING
    asked_at = 0.0
    waits_since: float | None = None  # they picked up, and aren't in the room yet

    async def look(self) -> Step | Unreached:
        if time.monotonic() - self.asked_at >= ASK_EVERY or self.gone:
            self.asked_at = time.monotonic()
            try:
                if found := await dialled.find(self.record.id):
                    self.heard = found.state
            except StoreError as error:
                logger.warning("how far it got couldn't be read (%s)", type(error).__name__)
        match self.heard:
            case Step.REFUSED:
                return Unreached.BUSY
            case Step.FAILED:
                return Unreached.NOT_REACHABLE
            case Step.OVER:
                return Unreached.HUNG_UP if self.waits_since else Unreached.NOT_PICKED_UP
            case Step.PICKED_UP if RELATIVE in self.ctx.room.remote_participants:
                return Step.PICKED_UP
            case Step.PICKED_UP:
                self.waits_since = self.waits_since or time.monotonic()
                late = time.monotonic() - self.waits_since > IN_THE_ROOM_WITHIN
                return Unreached.NOT_PLACED if late else Step.RINGING
        if self.gone:
            return Unreached.NOT_PICKED_UP
        return Step.WAITING if self.heard is Step.WAITING else Step.RINGING

    async def drop_the_line(self) -> None:
        await self.end_on_whatsapp()
        await super().drop_the_line()

    async def leave(self, *, hang_up: bool = True) -> None:
        if hang_up and not self.left:
            await self.end_on_whatsapp()
        await super().leave(hang_up=hang_up)

    async def end_on_whatsapp(self) -> None:
        """Taking them out of the room may not hang up their phone: we found nothing that says so."""
        try:
            their_id = await dialled.their_id(self.record.id, self.record.user.id)
        except StoreError as error:
            logger.error("a call by WhatsApp couldn't be ended (%s)", type(error).__name__)
            return
        if their_id:
            await whatsapp.hang_up(their_id)


async def phone_call(ctx, record, memories, kept) -> PhoneCall | None:
    """None if the database doesn't say which way it goes: then nobody could know when they pick up."""
    try:
        way = await dialled.way_of(record.id)
    except StoreError as error:
        logger.error("no call without the way to them (%s)", error)
        return None
    kind = WhatsAppCall if way is Way.WHATSAPP else PhoneCall
    return kind(ctx, record, memories, kept)
