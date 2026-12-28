"""The most that the service may cost in a day in India, as the owner set it on the admin page: for
everyone together, and for each account. Nothing set means no limit.

This is the one place that decides. Once an amount is reached, **what costs money and is new stops**
until midnight in India. What goes on never asks here: a call or a chat that has begun and its recap,
the check for a stop or an emergency, 112, alerts, calls between two accounts, texts, and reading,
answering or deleting what is there. So the worker doesn't know this file, except to tell the owner.
Which uses stop is `limits.GOES_ON` turned round, so a new one stops unless somebody decides otherwise.

The owner's own use counts towards the amount for everyone, and is never stopped: `is_owner` has no
daily limits anywhere, and it is the owner who has to look into it when everything else stands still.

It is a limit of our own estimate, and costs are saved after they were made, so it is always passed by
a little. The answer of the database is kept for a few seconds and read beside something that is
written or read anyway, so nothing waits longer for it. If it can't be read, the last known answer
counts until midnight. A server that never had one lets everything go on, because a limit for money
must never stop calls by accident: the limits for each visitor and all of them still hold.
"""

import asyncio
import logging
import time
from datetime import date, datetime
from functools import partial

from . import store
from .core import limits
from .core.limits import TooMany
from .stores import budget
from .stores.budget import Kept
from .usage import INDIA

logger = logging.getLogger("elefonto.budget")

LASTS = 10  # seconds that an answer counts
READ_WITHIN = 2  # seconds
CALL_WITHIN = 0.5  # while a phone call waits for its first word
TELL_WITHIN = 12


class _Memory:
    def __init__(self) -> None:
        self.kept = Kept()
        self.at: float | None = None  # when we last asked, also if there was no answer


_memory = _Memory()


def forget() -> None:
    """The next one who needs it asks the database. What was known counts until it answers."""
    _memory.at = None


def forget_everything() -> None:
    _memory.__init__()


def _heard(kept: Kept) -> None:
    _memory.kept, _memory.at = kept, time.monotonic()


def _is_fresh() -> bool:
    return _memory.at is not None and time.monotonic() - _memory.at < LASTS


def today() -> date:
    return datetime.now(INDIA).date()


async def fresh(within: float | None = None) -> None:
    """Read it again if the last answer is too old. Never raises, whatever the database says."""
    if _is_fresh():
        return
    try:
        async with asyncio.timeout(within or READ_WITHIN):
            _heard(await budget.read())
    except Exception as error:  # noqa: BLE001
        _memory.at = time.monotonic()
        if not isinstance(error, store.Missing):  # before its migration nothing can be set
            logger.warning("the daily limit couldn't be read (%s)", type(error).__name__)


def is_over(user_id: int) -> bool:
    """Whether this account has reached the amount for each. Never the owner's."""
    return _memory.kept.day == today() and user_id in _memory.kept.over


def is_reached(user: store.User) -> bool:
    """Whether anything new has to wait, as far as we know now. After midnight nothing is used yet,
    also when the database can't say so."""
    kept = _memory.kept
    if user.is_owner or kept.day != today():
        return False
    return is_over(user.id) or (kept.everyone is not None and kept.spent >= kept.everyone)


async def _asked(user: store.User) -> TooMany | None:
    await fresh()
    return TooMany.TODAY if is_reached(user) else None


async def use(kind: limits.Kind, user: store.User, *, goes_on: bool = False) -> TooMany | None:
    """Count one use, or say why not. Every use that costs money begins here.

    `goes_on` if it belongs to something that has begun: then money never stops it."""
    if goes_on or user.is_owner or kind in limits.GOES_ON:
        return await store.use(kind, user)
    if _is_fresh():
        return TooMany.TODAY if is_reached(user) else await store.use(kind, user)
    return await store.use(kind, user, beside=partial(_asked, user))


async def used_up(kind: limits.Kind, user: store.User) -> TooMany | None:
    """Whether it would be refused now. It counts nothing."""
    if user.is_owner or kind in limits.GOES_ON:
        return await store.used_up(kind, user)
    reached, reason = await asyncio.gather(_asked(user), store.used_up(kind, user))
    return reached or reason


async def after_use() -> None:
    """Costs were just saved. Tells the owner at 80 and at 100 percent of the amount for everyone,
    each once a day. If nobody was reached, it is tried again when costs are saved, a minute later at
    the earliest. Nobody waits for it, and it never raises."""
    reached, told = 0, False
    try:
        async with asyncio.timeout(TELL_WITHIN):
            reached = await _news()
            told = bool(reached) and await _tell(reached)
    except Exception as error:  # noqa: BLE001
        logger.warning("the owner wasn't told of the daily limit (%s)", type(error).__name__)
    if not reached or told:
        return
    try:
        async with asyncio.timeout(READ_WITHIN):
            await budget.not_told(reached, today())
    except Exception as error:  # noqa: BLE001
        logger.warning("nor will they be today (%s)", type(error).__name__)


async def _news() -> int:
    """80 or 100 if that was just reached. The database has then marked it as told."""
    from . import notify  # it uses `faults`, which this may not wait for

    await fresh()
    kept = _memory.kept
    if kept.everyone is None and kept.each is None:
        return 0
    forget()  # what was just used counts for the next one
    return await budget.news() if kept.everyone is not None and notify.public_key() else 0


async def _tell(reached: int) -> bool:
    from . import notify
    from .stores import trust

    kind = notify.Kind.SPENT if reached == 100 else notify.Kind.NEARLY_SPENT
    owner = await trust.owner()
    return bool(owner) and await notify.tell(owner, notify.Note(kind, replaces="daily_limit"))
