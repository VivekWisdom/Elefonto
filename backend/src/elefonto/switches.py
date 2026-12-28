"""What the owner of the app decided on the admin page: features switched off, and whose a line is.

The strictest wins. A feature needs its own settings on the server, and this can only take it away.
With nothing in the database, or before its migration, everything is as those settings say.

**Off stops what is new.** What is there already stays readable, can be deleted and answered, and a
stop or an emergency always counts, also in a call that goes on. So the consent, the hours, "stop
calling me", 112, the disclosure, the rules under 18 and what is private are no features and have
no switch.

The answers are kept in memory for a few seconds, and read beside something that is read anyway
(`my_user`, `phone_line.reach`), so nothing waits longer for them. If they can't be read, the last
ones that this server knows still count. A server that never read any goes by its settings: then the
database doesn't answer for the user either, so hardly anything is started. Two things are stricter.
Writing down what people say (`surely_allows`): in doubt, no. And whose a line is (`known`): in doubt
it fails, because nothing about a call may reach the wrong account.
"""

import asyncio
import logging
import time
from datetime import datetime
from enum import StrEnum

from . import store
from .stores import admin
from .stores.admin import Home, Kept

logger = logging.getLogger("elefonto.switches")

LASTS = 5  # seconds that an answer counts
READ_WITHIN = 2  # seconds. The agent on the phone waits 5 for everything


class Feature(StrEnum):
    ALERTS = "phone_alerts"
    JOIN = "join"
    SHARED_LINE = "shared_line"
    RING_OUT = "ring_out"
    OWN_VOICE = "own_voice"
    CHAT = "chat"
    TELL = "tell"
    WORDS = "words"
    QUESTIONS = "questions"
    PLAN_AGENT = "plan_agent"


class _Memory:
    def __init__(self) -> None:
        self.kept = Kept()
        self.at: float | None = None  # when we last asked, also if there was no answer
        self.ever = False  # whether there ever was one
        self.sure = False  # whether there was one the last time


_memory = _Memory()


def forget() -> None:
    """The next one who needs it asks the database. After a change, and in tests."""
    _memory.at = None


def forget_everything() -> None:
    _memory.__init__()


def _heard(kept: Kept) -> None:
    _memory.kept, _memory.at = kept, time.monotonic()
    _memory.ever = _memory.sure = True


def _no_answer(error: Exception) -> None:
    _memory.at = time.monotonic()
    # Before the migration nothing can be switched off yet. Later, it is an answer we can't trust.
    _memory.sure = isinstance(error, store.Missing) and not _memory.ever
    if not _memory.sure:
        logger.warning("the switches couldn't be read (%s)", type(error).__name__)


async def fresh() -> None:
    """Read them again if the last answer is too old. Never raises."""
    if _memory.at is not None and time.monotonic() - _memory.at < LASTS:
        return
    try:
        async with asyncio.timeout(READ_WITHIN):
            _heard(await admin.read())
    except (store.StoreError, TimeoutError) as error:
        _no_answer(error)


async def home_of(line: str, phone_key: str | None) -> Home | None:
    """Whose this line is, and who rings, asked anew for each call. None: it was never linked, or
    there was no answer. Then `account_of` still has what we knew. Never raises."""
    try:
        async with asyncio.timeout(READ_WITHIN):
            kept, home = await admin.read_for_call(line, phone_key)
    except (store.StoreError, TimeoutError) as error:
        _no_answer(error)
        return None
    _heard(kept)
    return home


def allows(feature: Feature) -> bool:
    """Whether it isn't switched off here. Its settings on the server are asked apart from this."""
    return feature not in _memory.kept.off


async def surely_allows(feature: Feature) -> bool:
    """For what writes down what people say."""
    await fresh()
    return _memory.sure and allows(feature)


def known() -> bool:
    """Whether there ever was an answer, or it is sure that there is nothing to know yet."""
    return _memory.ever or _memory.sure


def linked_at(line: str) -> datetime | None:
    """When this line was linked on the page. None: never, so it is whose the server says."""
    return _memory.kept.since.get(line)


def account_of(line: str, otherwise: int) -> int:
    """The account that a line is linked to: on the page, or `otherwise` on the server. 0 is nobody:
    a line whose account was deleted never goes back to an older one by itself."""
    lines = _memory.kept.lines
    return (lines[line] or 0) if line in lines else otherwise
