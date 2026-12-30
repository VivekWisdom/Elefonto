"""How long a call to somebody's phone took, for `phone_money.settle`.

The AI leaves once the two talk, so nobody of ours is in the room when they hang up. LiveKit tells our
server that they left (`/api/livekit/webhook`), and Meta does for a call by WhatsApp. Whoever comes
second, the worker or that message, finds both times and has the length counted. Counting twice does no
harm: `settle` counts a call once.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID

from . import phone_money, store
from .core.dial import lengths
from .stores import dialled
from .stores.dialled import Dialled

logger = logging.getLogger("elefonto.phones")


async def _count(call: Dialled) -> None:
    with_ai, alone = lengths(call.picked_up_at, call.ai_left_at, call.over_at)
    await phone_money.settle(call.call_id, agent_seconds=with_ai, talk_seconds=alone)


async def ai_left(call_id: UUID, picked_up_at: datetime, at: datetime, *, over: bool) -> None:
    """`over`: they are off the line too. Raises StoreError, so that the worker tries again."""
    found = await dialled.ai_left(call_id, picked_up_at, at, over=over)
    if found is None:  # before the migration, or the call was deleted: what the worker knows
        await _count(Dialled(call_id, None, None, picked_up_at, at, at))
    elif found.over_at:
        await _count(found)


async def they_left(call_id: UUID) -> None:
    found = await dialled.is_over(call_id, datetime.now(UTC))
    if found and found.picked_up_at and found.ai_left_at:
        await _count(found)


async def finish_old(calls: list[Dialled]) -> None:
    """Of calls that were long over, whatever we never heard. Without a word about the end, only the
    time with the AI counts: nobody pays for what we can't know."""
    for call in calls:
        if call.picked_up_at is None:
            await phone_money.release(call.call_id)
            continue
        if call.over_at is None:
            logger.warning("nobody told us when a call to a phone ended")
            await dialled.is_over(call.call_id, call.ai_left_at or call.picked_up_at)
        over = call.over_at or call.ai_left_at or call.picked_up_at
        await _count(
            Dialled(
                call.call_id, call.way, call.state, call.picked_up_at, call.ai_left_at or over, over
            )
        )
    if calls:
        try:
            await dialled.forget(call.call_id for call in calls)
        except store.StoreError as error:
            logger.warning("old calls to phones weren't forgotten (%s)", type(error).__name__)
