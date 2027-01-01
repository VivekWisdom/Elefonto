"""Tells the user something at once, in their own browsers (Web Push). Off unless its key is set.

What is sent says only what happened and with whom, never what was said: it shows on a locked
screen. It is locked with the browser's own keys (RFC 8291), so Google, Apple and Mozilla pass it
on without being able to read it. Nothing here logs an address, a name or what was sent.
"""

import asyncio
import base64
import json
import logging
import os
import time
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import push, rings, store
from .config import app_name, app_site
from .core import deactivated
from .core.rules import Person
from .logs import quiet_http
from .stores import own_phones

logger = logging.getLogger("elefonto.notify")
quiet_http()

SITE = app_site()  # says who sends, as the standard asks. No email address
BROWSERS = 10  # of one user
ANSWERS_WITHIN = 5  # seconds
WAITS_SECONDS = 24 * 60 * 60  # for a phone that is off. After a day it is on Today anyway
RINGS_SECONDS = 30
CALL_SECONDS = 5 * 60  # the longest call that the agent at Sarvam takes
KEY_LASTS = 12 * 60 * 60  # the standard allows a day at most
RECORD = 4096
CURVE = ec.SECP256R1()

# The address comes from a browser, so without this list anyone could make our server call any
# other. These are the services behind Chrome, Firefox, Safari and Edge.
SERVICES = ("fcm.googleapis.com", "web.push.apple.com", "updates.push.services.mozilla.com")
SERVICE_ENDINGS = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")


class Kind(StrEnum):
    """The wording is in the user's language, in `notify.says` of `web/lib/words`."""

    EMERGENCY = "emergency"
    RANG = "rang"  # they rang, and the AI answered
    ON_LINE = "on_line"  # they are on the phone with the AI right now
    CHATTED = "chatted"  # the user rang, and the AI kept them company
    DIRECT = "direct"  # another account is ringing right now
    DIRECT_MISSED = "direct_missed"  # and nobody answered. Takes its place on the screen
    ASKED = "asked"  # they were busy and named a better time
    ANSWERED = "answered"  # they answered a message in the user's voice
    WROTE = "wrote"  # another account wrote a text, which nobody but the two reads
    # Their own phone noticed it (core/long_call.py): how long, never with whom.
    LONG_CALL = "long_call"
    LONG_CALL_FINE = "long_call_fine"  # and they said that they are fine
    LONG_CALL_OVER = "long_call_over"
    READY = "ready"  # they accepted an invitation, so the two can call each other
    # The guard (`guarding.py`). The name is that of whoever's phone it was, or nobody's.
    GUARD_RINGS = "guard_rings"  # it lets a stranger through, if the user answers now
    GUARD_AWAY = "guard_away"  # it turned away a call that looked like fraud
    GUARD_WORRY = "guard_worry"  # a stranger left a message, or rang, and it may be fraud
    GUARD_MESSAGE = "guard_message"  # a stranger left a message
    GUARD_DANGER = "guard_danger"  # a stranger says that someone may be in danger
    TIMED = "timed"  # the AI rings them soon, as the user set it
    NOT_REACHED = "not_reached"  # it was to ring them, and they didn't talk
    DAY_FULL = "day_full"  # the same, because no more calls could go out that day
    NO_MINUTES = "no_minutes"  # the same, or soon to be: the user's minutes don't reach
    # Of a call at a set time that brings the user in (core/bring_in.py).
    TIMED_BRINGS = "timed_brings"  # it rings them soon, so the user should keep the phone near
    NO_OWN_NUMBER = "no_own_number"  # it can't, because the user's own number is missing
    FREE_NOW = "free_now"  # they said that they can talk now
    WAS_FREE = "was_free"  # and it came to nothing. Takes the place of the line before
    CALL_OVER = "call_over"  # as well, for every other end
    MISSED = "missed"  # a missed call to our own number came from theirs (api/missed.py)
    # Nobody has opened their space for long, so it goes in 15 or 7 days (core/unused.py).
    UNUSED_15 = "unused_15"
    UNUSED_7 = "unused_7"
    TEST = "test"
    BROKEN = "broken"  # only for the owner; see faults.py
    # Only for the owner too: 80 and 100 percent of the day's money (budget.py).
    NEARLY_SPENT = "nearly_spent"
    SPENT = "spent"
    REPORTED = "reported"  # and this: someone reported a text (api/direct_texts.py). Never who


FREE_FOR = 5 * 60  # seconds after which "free now" is no news any more
# About no person, so the name of the app stands above it. And the page behind it.
ABOUT_US = {Kind.BROKEN: "/numbers", Kind.NEARLY_SPENT: "/admin", Kind.SPENT: "/admin"}
ABOUT_US |= {Kind.REPORTED: "/admin", Kind.UNUSED_15: "/", Kind.UNUSED_7: "/"}

FROM_GUARD = (Kind.GUARD_AWAY, Kind.GUARD_WORRY, Kind.GUARD_MESSAGE, Kind.GUARD_DANGER)
LONG_CALLS = (Kind.LONG_CALL, Kind.LONG_CALL_FINE, Kind.LONG_CALL_OVER)


@dataclass(frozen=True)
class Note:
    kind: Kind
    person: Person | None = None  # None: a number that isn't on the user's list
    call_id: str = ""  # a later one about the same call replaces it
    replaces: str = ""  # a tag, if it takes the place of more than the ones about this call
    joinable: bool = True  # False when it wasn't said on a call, so there is no line to join
    name: str = ""  # of someone on a family call. They may not be on the user's list
    page: str = ""  # to open, if it isn't the usual one
    lasts: int | None = None  # seconds, where it depends on more than the kind
    texts: bool = False  # of READY: the two can write to each other too

    def payload(self, language: str) -> bytes:
        """Everything a browser is told."""
        about_us = self.kind in ABOUT_US
        found = {
            "kind": self.kind,
            "name": app_name() if about_us else self._name(),
            "language": language,
            "open": self._page(),
            "tag": self._tag(),
        } | ({"texts": True} if self.texts else {})
        return json.dumps(found, ensure_ascii=False).encode()

    def _name(self) -> str | None:
        return self.person.name if self.person else self.name or None

    def _tag(self) -> str:
        """An emergency stays, whatever else comes about the same call."""
        if self.kind is Kind.EMERGENCY:
            return f"{self.call_id}{self.kind}"
        return self.replaces or self.call_id

    def _page(self) -> str:
        if self.page:
            return self.page
        # After the #, so that a call's ID reaches no server log.
        if self.kind in (Kind.DIRECT, Kind.GUARD_RINGS):
            return f"/talk#{self.call_id}"
        if self.kind in (Kind.ON_LINE, Kind.FREE_NOW):
            return f"/live#{self.call_id}"
        if self.kind in LONG_CALLS:
            return f"/long-call#{self.call_id}"
        if self.kind is Kind.EMERGENCY and self.call_id and self.joinable:
            return f"/help#{self.call_id}"
        if self.kind in ABOUT_US:
            return ABOUT_US[self.kind]
        if self.kind in FROM_GUARD:
            return "/guard"
        return f"/people/{self.person.id}" if self.person else "/"

    @property
    def waits(self) -> int:
        """Seconds. Being rung is no news once it is over, and neither is a call that goes on."""
        if self.lasts is not None:
            return self.lasts
        short = {
            Kind.DIRECT: RINGS_SECONDS,
            Kind.GUARD_RINGS: RINGS_SECONDS,
            Kind.ON_LINE: CALL_SECONDS,
            Kind.UNUSED_15: rings.UNUSED_WAITS,
            Kind.UNUSED_7: rings.UNUSED_WAITS,
        }
        short |= dict.fromkeys(LONG_CALLS, rings.LONG_CALL_WAITS)
        return short.get(self.kind, WAITS_SECONDS)


def is_service(endpoint: str) -> bool:
    """Whether this is an address at one of the known push services."""
    try:
        parts = urlsplit(endpoint)
        plain = parts.scheme == "https" and parts.port is None and "@" not in parts.netloc
    except ValueError:
        return False
    host = parts.hostname or ""
    return plain and (host in SERVICES or host.endswith(SERVICE_ENDINGS))


def _text(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _raw(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
    form = serialization.PublicFormat.UncompressedPoint
    return key.public_bytes(serialization.Encoding.X962, form)


def are_keys(p256dh: str, auth: str) -> bool:
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(CURVE, _raw(p256dh))
        return len(_raw(auth)) == 16
    except ValueError:
        return False


@lru_cache(maxsize=2)
def _read_key(text: str) -> ec.EllipticCurvePrivateKey | None:
    try:
        return ec.derive_private_key(int.from_bytes(_raw(text)), CURVE)
    except ValueError:
        logger.warning("WEB_PUSH_KEY isn't a key, so there are no notifications")
        return None


def _key() -> ec.EllipticCurvePrivateKey | None:
    text = os.environ.get("WEB_PUSH_KEY", "").strip()
    return _read_key(text) if text else None


def public_key() -> str | None:
    """What a browser needs to accept our notifications. None: they are off."""
    key = _key()
    return _text(_point(key.public_key())) if key else None


def _derive(salt: bytes, secret: bytes, info: bytes, length: int) -> bytes:
    return HKDF(hashes.SHA256(), length, salt, info).derive(secret)


def lock(
    text: bytes, p256dh: str, auth: str, *, once: ec.EllipticCurvePrivateKey, salt: bytes
) -> bytes:
    """RFC 8291: only the browser that made these keys can open it."""
    theirs = _raw(p256dh)
    ours = _point(once.public_key())
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs))
    secret = _derive(_raw(auth), shared, b"WebPush: info\0" + theirs + ours, 32)
    key = _derive(salt, secret, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _derive(salt, secret, b"Content-Encoding: nonce\0", 12)
    head = salt + RECORD.to_bytes(4) + bytes([len(ours)]) + ours
    return head + AESGCM(key).encrypt(nonce, text + b"\x02", None)


async def _send(
    http: httpx.AsyncClient, browser: store.Browser, body: bytes, waits: int = WAITS_SECONDS
) -> bool | None:
    """Whether the service took it. None for a browser that no longer wants any: it is forgotten."""
    key = _key()
    if key is None or not is_service(browser.endpoint):
        return None
    parts = urlsplit(browser.endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(time.time()) + KEY_LASTS,
        "sub": SITE,
    }
    locked = lock(
        body,
        browser.p256dh,
        browser.auth,
        once=ec.generate_private_key(CURVE),
        salt=os.urandom(16),
    )
    try:
        async with asyncio.timeout(ANSWERS_WITHIN):
            response = await http.post(
                browser.endpoint,
                content=locked,
                headers={
                    "authorization": f"vapid t={jwt.encode(claims, key, algorithm='ES256')}, "
                    f"k={public_key()}",
                    "content-encoding": "aes128gcm",
                    "content-type": "application/octet-stream",
                    "ttl": str(waits),
                    "urgency": "high",
                },
            )
        if response.status_code in (404, 410):
            await store.forget_browser(browser.user_id, browser.endpoint)
            return None
    except Exception as error:  # noqa: BLE001  a notification must never break what it is about
        logger.warning("a notification failed (%s)", type(error).__name__)
        return False
    if not response.is_success:
        logger.warning("a notification was refused: HTTP %d", response.status_code)
    return response.is_success


async def send(user: store.User, note: Note, *, only: str | None = None) -> list[bool | None]:
    """One answer for each of the user's browsers, or for one. Never raises."""
    if public_key() is None or (user.is_deactivated and note.kind not in deactivated.STILL_TOLD):
        return []
    try:
        browsers = await store.browsers_of(user.id)
    except store.StoreError as error:
        logger.warning("no notification without the database (%s)", type(error).__name__)
        return []
    body = note.payload(user.language)
    wanted = [each for each in browsers if only in (None, each.endpoint)]
    async with httpx.AsyncClient(timeout=ANSWERS_WITHIN, follow_redirects=False) as http:
        sending = (_send(http, each, body, note.waits) for each in wanted)
        return list(await asyncio.gather(*sending))


def has_somewhere() -> bool:
    """Whether this server can show a line anywhere at all: in browsers, or on phones."""
    return public_key() is not None or bool(push.services())


async def can_reach(user_id: int) -> bool:
    """Whether an alert has anywhere to go: a browser with notifications, or a phone with the app."""
    browsers, phones = await asyncio.gather(
        store.browsers_of(user_id), own_phones.phones_of(user_id)
    )
    return bool((public_key() and browsers) or (push.services() and phones))


async def tell(user: store.User, note: Note, *, only: str | None = None) -> bool:
    """Tell all of the user's browsers, or one. In an emergency their own phones ring too. Whether
    at least one was reached. Never raises."""
    if note.kind is not Kind.EMERGENCY:
        return await _tell_browsers(user, note, only)
    both = _tell_browsers(user, note, only), rings.for_help(user, note.person, note.call_id)
    return any(await asyncio.gather(*both))


def says_free() -> bool:
    """Whether this server tells the user that somebody is free on a call by link."""
    return os.environ.get("FREE_NOTICE") == "1"


async def about_free(
    user: store.User,
    person: Person,
    kind: Kind,
    tag: str,
    *,
    call_id: str = "",
    waits: int | None = None,
    phones: bool = True,
    browsers: bool = True,
) -> None:
    """They are free to talk with the user now, or that is over: in browsers and as a line on their own
    phones, which never rings. `tag`: of the line that it replaces. `call_id`: the page with the button."""
    telling = []
    if phones:
        telling.append(
            rings.say_brought(user, person, kind, tag, call_id=call_id or None, waits=waits)
        )
    if browsers:
        telling.append(tell(user, Note(kind, person, call_id, replaces=tag, lasts=waits)))
    await asyncio.gather(*telling)


async def _tell_browsers(user: store.User, note: Note, only: str | None) -> bool:
    from . import faults  # it uses this file

    answers = await send(user, note, only=only)
    if failed := answers.count(False):
        await faults.note(faults.Fault.NOTIFICATION, failed)
    return any(answers)
