import pytest
from livekit import api as livekit

from elefonto import switches, usage
from elefonto.stores.admin import Kept

from .fake_livekit import Rooms, livekit_api
from .world import two, world  # noqa: F401  accounts on a made-up database


@pytest.fixture(autouse=True)
def nothing_real(monkeypatch):
    """No test may reach the live database, Sarvam, LiveKit, Apple or Google, whatever `.env`
    holds."""
    monkeypatch.setenv("SUPABASE_URL", "http://127.0.0.1:9")
    for key in ("SUPABASE_SECRET_KEY", "SARVAM_API_KEY", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.setenv(key, "test")
    monkeypatch.setenv("LIVEKIT_URL", "ws://127.0.0.1:9")
    monkeypatch.setattr(livekit, "LiveKitAPI", livekit_api(Rooms()))
    for key in (
        "VISITORS_A_DAY",
        "VISITOR_CALLS_A_DAY",
        "FAMILY_CALLS_A_DAY",
        "AI_CALLS_AT_ONCE",
    ):
        monkeypatch.delenv(key, raising=False)
    for key in ("TRIAL_PERCENT_OF_DAY", "TRIAL_PERCENT_OF_PLACES"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PRACTICE_ACTOR", "0")  # on by itself, but only in tests that ask for her
    for key in ("APNS_KEY", "APNS_KEY_ID", "APPLE_TEAM_ID", "APPLE_BUNDLE_ID", "APNS_SANDBOX"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("FCM_SERVICE_ACCOUNT", raising=False)
    monkeypatch.setenv("WEB_PUSH_KEY", "")
    # The phone line is on only in tests that set it up, also on a computer whose `.env` has it.
    for key in ("LINE_USER_ID", "LINE_HOOK_SECRET", "LINE_WEBHOOK_SECRET", "PHONE_KEY_SECRET"):
        monkeypatch.setenv(key, "")
    # As if the database had just said that nothing is switched off. Not what an earlier test did.
    switches.forget_everything()
    switches._heard(Kept())
    usage._Seen.day = None  # nobody was here yet
    for key in ("LINE_ALERTS", "LINE_JOINS"):
        monkeypatch.delenv(key, raising=False)
    off = ("LINE_CLOSES", "LINE_SHARED", "LINE_NUMBER", "SHARED_LINE_ON", "RING_OUT")
    for key in (
        *off,
        "OWN_QUESTIONS",
        "OWN_VOICE_MESSAGES",
        "PLAN_AGENT_ID",
        "QUICK_REPLIES",
        "TELL",
        "TELL_SPEAKS",
        "KEEP_WORDS",
        "CHAT",
        "FAMILY_CALL",
        "WORDS_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
