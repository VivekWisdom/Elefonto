"""A call through the app to an ordinary phone. Once somebody has picked up, it is a call like any other.

What a page does for somebody with a link, a phone can't: there is no button to report a copied voice,
so the AI opens in its own. No page says that a chat is written down, so nothing is. And nothing is
translated yet, because each side would have to hear another sound.
"""

import asyncio
import logging
import time

from livekit import rtc

from ..core.dial import RINGS_FOR, Unreached
from ..core.flow import Flow
from ..rooms import READY, RELATIVE, RINGING, CallStatus
from .agent import Call

logger = logging.getLogger("elefonto.worker")

RUNG_WITHIN = 20  # seconds from "ready" to the ring. The page sends the number at once
# After they have picked up. They lift it to their ear and say "Hello?", and the line itself swallows the
# first instant. Without this, the beginning of the AI disclosure was cut off.
SAYS_NOTHING_FOR = 0.9
STATUS = "sip.callStatus"
LOOK_EVERY = 0.05
Why = rtc.DisconnectReason
WHY = {
    Why.USER_REJECTED: Unreached.BUSY,
    Why.USER_UNAVAILABLE: Unreached.NOT_REACHABLE,
    Why.SIP_TRUNK_FAILURE: Unreached.NOT_PLACED,
}


class PhoneCall(Call):
    opening_voices = ()
    picked_up = False
    gone: rtc.RemoteParticipant | None = None  # who left before they had picked up

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.translates = False
        self.flow = Flow(may_chat=self.person.may_chat, translate=False)

    async def they_come(self) -> rtc.RemoteParticipant | None:
        await self.publish(CallStatus(READY))
        room, since, rang = self.ctx.room, time.monotonic(), None
        while self.gone is None:
            if (
                not room.isconnected()
            ):  # the user changed their mind, or a stop came at the last moment
                self.left = self.never_began = True
                return None
            them = room.remote_participants.get(RELATIVE)
            waited = time.monotonic() - (rang or since)
            if them is None:
                if waited > RUNG_WITHIN:
                    return await self.nobody(Unreached.NOT_PLACED)
            elif them.attributes.get(STATUS) == "active":
                self.picked_up = True
                await asyncio.sleep(SAYS_NOTHING_FOR)
                if RELATIVE in room.remote_participants:
                    return them
                return await self.nobody(Unreached.HUNG_UP)
            elif rang is None:
                rang = time.monotonic()
                await self.publish(CallStatus(RINGING))
            elif waited > RINGS_FOR.total_seconds() + 5:  # LiveKit should have ended it by now
                return await self.nobody(Unreached.NOT_PICKED_UP)
            await asyncio.sleep(LOOK_EVERY)
        rang_out = rang and time.monotonic() - rang >= RINGS_FOR.total_seconds() - 1
        why = WHY.get(self.gone.disconnect_reason, Unreached.NOT_PICKED_UP)
        return await self.nobody(Unreached.NOT_PICKED_UP if rang_out else why)

    async def nobody(self, why: Unreached) -> None:
        """Nobody was on the line, so nothing is saved. The room stays for a minute, for the user's page
        to read this."""
        logger.info("no call by phone: %s", why)
        self.left = self.never_began = True
        await self.publish(CallStatus("ended", why))
        if RELATIVE in self.ctx.room.remote_participants:
            await self.hang_up()
        self.ctx.shutdown(reason="nobody picked up")

    def on_participant_left(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == RELATIVE and self.companion is None:  # before the AI said a word
            self.gone = participant
            return
        super().on_participant_left(participant)
