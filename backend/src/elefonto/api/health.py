"""Whether the service is well: the database, what broke, the daily clean-up, and which settings this
server has, only as yes or no. Nothing here calls Sarvam or LiveKit, which would cost something each
time that the page is opened."""

import asyncio
import os
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from .. import store
from ..core import unused as rules
from ..core.prices import LATEST_PRICE, latest_price
from ..stores import costs, trust, unused
from .access import TheOwner

router = APIRouter(prefix="/api/admin")

DAYS = 7
LATE = timedelta(hours=26)  # it runs once a day, and the timer isn't exact

# By what they are for. A test compares them with `.env.example`.
SETTINGS = {
    "needed": (
        *("SARVAM_API_KEY", "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"),
        *("SUPABASE_URL", "SUPABASE_SECRET_KEY", "OWNER_CODE", "CRON_SECRET"),
        *("JUDGE_NAME", "JUDGE_PASSWORD"),
    ),
    "voices": ("SARVAM_EXPRESSIVE_TTS_MODEL", LATEST_PRICE, "OWN_VOICE_MESSAGES"),
    "phones": (
        *("WEB_PUSH_KEY", "FCM_SERVICE_ACCOUNT"),
        *("APNS_KEY", "APNS_KEY_ID", "APPLE_TEAM_ID", "APPLE_BUNDLE_ID"),
    ),
    "line": (
        *("LINE_USER_ID", "LINE_HOOK_SECRET", "LINE_WEBHOOK_SECRET", "PHONE_KEY_SECRET"),
        *("LINE_NUMBER", "LINE_ALERTS", "LINE_JOINS", "LINE_CLOSES", "LINE_SHARED"),
        *("SHARED_LINE_ON", "SHARED_LINE_HOOK_SECRET", "SHARED_LINE_WEBHOOK_SECRET"),
        *("SHARED_LINE_NUMBER", "SHARED_LINE_ALERTS"),
    ),
    "ring_out": (
        *("RING_OUT", "RING_OUT_KEY", "RING_OUT_ORG", "RING_OUT_WORKSPACE", "RING_OUT_AGENT"),
        *("RING_OUT_AGENT_VERSION", "RING_OUT_CONNECTION", "RING_OUT_NUMBER", "SITE_ADDRESS"),
        *("DIAL", "DIAL_TRUNK", "DIAL_CLEARED"),
        *("TOGETHER", "TOGETHER_AGENT_VERSION", "TOGETHER_SIP", "TOGETHER_A_DAY"),
        *("MISSED_CALLS", "MISSED_NUMBER", "MISSED_SECRET"),
        *("WHATSAPP", "WHATSAPP_NUMBER_ID", "WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET"),
        *("WHATSAPP_VERIFY", "WHATSAPP_TEMPLATE"),
        *("PHONE_MONEY", "RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"),
        *("TIMED_CALLS", "TIMED_CALLS_AGENT_VERSION", "TIMER_SECRET"),
        *("BRING_ME_IN", "BRING_ME_IN_AGENT_VERSION", "BRING_ME_IN_PAGE_AGENT_VERSION"),
        "FREE_NOTICE",
    ),
    "more": (
        *("CHAT", "KEEP_WORDS", "WORDS_KEY", "OWN_QUESTIONS", "TELL", "TELL_SPEAKS"),
        *("TELL_STAYS", "TELL_TALKS", "TELL_LIVE", "PLAN_AGENT_ID", "FAMILY_CALL"),
        *("GUARD", "LONG_CALLS", "LASTING_MEMORY", "UNUSED_SPACES", "LOCK_NOTES"),
    ),
}


class Setting(BaseModel):
    name: str
    there: bool  # never what is in it


class Settings(BaseModel):
    group: str
    settings: list[Setting]


class Health(BaseModel):
    database_ms: int | None  # None: it didn't answer
    faults: dict[str, int] | None  # of the last 7 days
    cleaned_at: datetime | None  # None: not since this is written down
    clean_up_late: bool
    unused: dict[str, int] | None  # accounts that were reminded once, twice, or never told
    settings: list[Settings]  # of this server. The worker has its own


def is_there(name: str) -> bool:
    if name == LATEST_PRICE:
        return latest_price() is not None  # one that is no price does nothing
    return (os.environ.get(name) or "").strip() not in ("", "0")


async def _how_fast() -> int | None:
    began = time.perf_counter()
    try:
        await store._send("GET", "users", params={"select": "id", "limit": 1})
    except store.StoreError:
        return None
    return round((time.perf_counter() - began) * 1000)


async def _faults() -> dict[str, int] | None:
    try:
        return await trust.count_faults(DAYS)
    except store.StoreError:
        return None


async def _cleaned_at() -> datetime | None:
    try:
        return await costs.last_run(costs.CLEAN_UP)
    except store.StoreError:
        return None


async def _unused() -> dict[str, int] | None:
    if not rules.is_on():
        return None
    try:
        return await unused.count()
    except store.StoreError:
        return None


@router.get("/health")
async def read_health(_owner: TheOwner) -> Health:
    fast = await _how_fast()  # alone, or the others would slow it down
    faults, cleaned, spaces = await asyncio.gather(_faults(), _cleaned_at(), _unused())
    return Health(
        database_ms=fast,
        faults=faults,
        cleaned_at=cleaned,
        unused=spaces,
        clean_up_late=cleaned is not None and datetime.now(UTC) - cleaned > LATE,
        settings=[
            Settings(group=group, settings=[Setting(name=n, there=is_there(n)) for n in names])
            for group, names in SETTINGS.items()
        ],
    )
