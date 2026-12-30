import socket

import pytest
from livekit import api as livekit

from elefonto import budget, store, switches, usage
from elefonto.stores.admin import Kept
from elefonto.stores.budget import Kept as NoLimit

from .fake_livekit import Rooms, livekit_api
from .world import two, world  # noqa: F401  accounts on a made-up database

tried: list[str] = []  # where a test wanted to go
HERE = ("127.0.0.1", "::1", "localhost", None, "")


def _here(address) -> None:
    """Raises for any place but this computer, and for port 9, where `nothing_real` puts the database
    and LiveKit: a test that asks them forgot to say what they answer."""
    if not isinstance(address, tuple):
        return  # a socket in a file
    host, port = address[:2]
    host = host.decode() if isinstance(host, bytes) else host
    if host in HERE and port != 9:
        return
    tried.append(f"{host}:{port}")
    raise OSError(f"a test wanted to reach {host}:{port}")


@pytest.fixture(autouse=True, scope="session")
def no_network():
    """Under everything that asks for something, so also for what a test forgot to replace."""
    with pytest.MonkeyPatch.context() as patched:
        for name in ("connect", "connect_ex"):
            real = getattr(socket.socket, name)

            def guarded(self, address, _real=real):
                _here(address)
                return _real(self, address)

            patched.setattr(socket.socket, name, guarded)
        send_to = socket.socket.sendto

        def sent(self, data, *more):
            _here(more[-1])
            return send_to(self, data, *more)

        patched.setattr(socket.socket, "sendto", sent)
        look_up = socket.getaddrinfo

        def looked_up(host, port, *more, **named):
            _here((host, port))
            return look_up(host, port, *more, **named)

        patched.setattr(socket, "getaddrinfo", looked_up)
        yield


@pytest.fixture(autouse=True)
def nobody_was_asked(no_network):
    """Most of the app goes on when a service doesn't answer, so the error alone would go unseen."""
    tried.clear()
    yield
    assert not tried, f"this test wanted to reach {', '.join(tried)}"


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
    budget.forget_everything()
    budget._heard(NoLimit())
    usage._Seen.day = None  # nobody was here yet
    for key in ("LINE_ALERTS", "LINE_JOINS"):
        monkeypatch.delenv(key, raising=False)
    off = ("LINE_CLOSES", "LINE_SHARED", "LINE_NUMBER", "SHARED_LINE_ON", "RING_OUT", "DIAL")
    for key in (
        *off,
        "OWN_QUESTIONS",
        "OWN_VOICE_MESSAGES",
        "PLAN_AGENT_ID",
        "QUICK_REPLIES",
        "TELL",
        "TELL_SPEAKS",
        "TELL_STAYS",
        "TELL_TALKS",
        "TELL_LIVE",
        "KEEP_WORDS",
        "LOCK_NOTES",
        "CHAT",
        "FAMILY_CALL",
        "LONG_CALLS",
        "WORDS_KEY",
        "GUARD",
        "DIAL_CLEARED",
        "TOGETHER",
        "TOGETHER_A_DAY",
        "MISSED_CALLS",
        "WHATSAPP",
        "PHONE_MONEY",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def no_database(monkeypatch):
    """For tests that are about something else: the database doesn't answer, and they go on. What one
    of them replaces in `store` or `stores` still works."""

    async def down(method, table, **_):
        raise store.StoreError(f"{method} {table}: there is no database in this test")

    monkeypatch.setattr(store, "_send", down)
