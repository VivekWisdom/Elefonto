"""Once a day: reminds the owners of spaces that nobody opens any more, and deletes those whose time is up
(`core/unused.py`). Deleting is what "Delete everything" does, and there is no way back. So in doubt a space
stays, and the next day looks again."""

import asyncio
import logging
import time
from datetime import datetime, timedelta

import httpx
from sarvamai.core.api_error import ApiError

from . import faults, notify, rings, sign_in, store, switches
from .core import unused as rules
from .core.unused import Step
from .stores import unused as kept
from .switches import Feature
from .usage import INDIA

logger = logging.getLogger("elefonto.unused")

AT_MOST = 20  # spaces deleted in a day. The rest wait
TAKES = 80  # seconds for all of it
ONE_TAKES = 20
QUIET = timedelta(days=7)
FAILURES = (ApiError, httpx.HTTPError, store.StoreError, sign_in.SignInFailed, TimeoutError)
KINDS = {Step.FIRST: notify.Kind.UNUSED_15, Step.SECOND: notify.Kind.UNUSED_7}


def is_on() -> bool:
    return rules.is_on() and switches.allows(Feature.UNUSED_SPACES)


def is_meant(user: store.User) -> bool:
    """Whose space may go. Nobody else hears of it."""
    return bool(is_on() and user.auth_user_id and not user.is_owner and not user.phone_access)


async def remind(user: store.User, step: Step) -> None:
    """To their browsers and phones. Whether anyone was reached changes nothing, and is kept nowhere."""
    kind = KINDS[step]
    await asyncio.gather(
        notify.tell(user, notify.Note(kind, replaces=rings.UNUSED_TAG)),
        rings.say_unused(user, kind),
    )


async def run() -> dict[str, int]:
    done = {"reminded": 0, "deleted": 0}
    if not rules.is_on() or not await switches.surely_allows(Feature.UNUSED_SPACES):
        return done
    today, stops_at = datetime.now(INDIA).date(), time.monotonic() + TAKES
    if not await kept.anyone_since(today - QUIET):
        # Then more likely the day of use isn't written down any more than that everyone has left.
        logger.error("nobody was here for a week, so no space counts as unused")
        await faults.note(faults.Fault.SAVE)
        return done
    begins = today - timedelta(days=rules.LASTS - rules.FIRST)
    async for space in kept.not_used_since(begins):
        if time.monotonic() >= stops_at:
            break
        step = rules.next_step(
            today, space.last_used_on, space.told_on, space.reminded, space.reminded_on
        )
        if step is Step.NOTHING or (step is Step.DELETE and done["deleted"] >= AT_MOST):
            continue
        try:
            async with asyncio.timeout(ONE_TAKES):
                if await _go_on(space, step, today):
                    done["deleted" if step is Step.DELETE else "reminded"] += 1
        except FAILURES as error:
            logger.warning("an unused space waits for tomorrow (%s)", type(error).__name__)
    return done


async def _go_on(space: kept.Space, step: Step, today) -> bool:
    from .api import app  # it uses this file

    user = await store.find_user_by_id(space.user_id)
    if user is None or not is_meant(user) or await kept.held(space.user_id, today):
        return False
    if step is Step.DELETE:
        if not await kept.still_unused(space):
            return False
        await app.forget_everything(user)
        return True
    if not await kept.remind(space, today):
        return False
    await remind(user, step)
    return True
