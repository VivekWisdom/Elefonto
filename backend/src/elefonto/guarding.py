"""What the guard does outside the call: rings the account's own phones, and tells the family.

Everything here says only what happened and with whom, never what was said: it shows on a locked screen.
Nothing raises, because the call goes on whatever the database or a push service says.
"""

import asyncio
import logging
from datetime import UTC, datetime

from . import notify, push, rings, store
from .core import hours
from .core.guard import Outcome
from .stores import guard, my_hours
from .stores.guard import GuardCall

logger = logging.getLogger("elefonto.guard")

READ_WITHIN = 3  # seconds. The caller waits meanwhile, and hears "one moment"

# Which of our notifications each end is. What isn't here, nobody is told of.
_KINDS = {
    Outcome.EMERGENCY: notify.Kind.GUARD_DANGER,
    Outcome.TURNED_AWAY: notify.Kind.GUARD_AWAY,
    Outcome.MESSAGE: notify.Kind.GUARD_MESSAGE,
    Outcome.DONT_CALL: notify.Kind.GUARD_MESSAGE,
}


def kind_for(report: dict) -> notify.Kind | None:
    """None: nothing that anybody has to know at once."""
    kind = _KINDS.get(report["outcome"])
    if kind is notify.Kind.GUARD_MESSAGE or (kind is None and report["worrying"]):
        return notify.Kind.GUARD_WORRY if report["worrying"] else kind
    return kind


async def ring(call: GuardCall, message: str) -> bool:
    """The account's own phones and open pages. False if they may not ring now: then the caller hears
    the same as when nobody picks up, and can't tell."""
    now = datetime.now(UTC)
    try:
        async with asyncio.timeout(READ_WITHIN):
            mine = await my_hours.read(call.user.id)
            if not hours.allow(mine.ring_hours, mine.timezone or rings.HOME, now):
                return False
            until = now + guard.RINGS_FOR
            await guard.save(call.id, rings_until=until.isoformat(), message=message)
    except (store.StoreError, TimeoutError) as error:
        logger.warning("no phone could ring (%s)", type(error).__name__)
        return False
    shown = push.Ring(
        call_id=call.id,
        user_name=rings.STRANGER[call.user.language],
        language=call.user.language,
        expires_at=until,
        kind="direct",  # the app answers it on the same routes
    )
    note = notify.Note(notify.Kind.GUARD_RINGS, None, str(call.id))
    await asyncio.gather(rings.ring(call.user.id, shown), notify.tell(call.user, note))
    return True


async def tell(call: GuardCall, report: dict) -> bool:
    """The account itself, and everyone it chose to be told. Whether anybody was reached."""
    kind = kind_for(report)
    if kind is None:
        return False
    try:
        others = await guard.told(call.user.id)
        await guard.tell(call, others, **report)
    except store.StoreError as error:
        logger.warning("the family wasn't looked up (%s)", type(error).__name__)
        others = []
    telling = []
    for user, person in [(call.user, None), *others]:
        note = notify.Note(kind, person, str(call.id), joinable=False)
        telling += [notify.tell(user, note), rings.say_guard(user, person, kind, str(call.id))]
    return any(await asyncio.gather(*telling))
