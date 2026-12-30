"""All that depends on Meta: the message that asks, what Meta tells us, and LiveKit's connector, which
speaks to WhatsApp for us. Off unless `phones.whatsapp()`.

Meta's and LiveKit's pages couldn't be opened from where this was written, only found by search. What
isn't confirmed stands in docs/whatsapp.md, and whatever differs is changed here.

WhatsApp's IDs of messages and calls have the person's number inside them, so none of them is logged,
and none is kept as it is.
"""

import hashlib
import hmac
import json
import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import aiohttp
import httpx
from google.protobuf.duration_pb2 import Duration
from livekit import api
from livekit.protocol.rtc import SessionDescription

from .core.dial import COUNTRY, RINGS_FOR, Step
from .core.language import Language
from .core.whatsapp import LASTS, OTHERWISE, template_language
from .logs import quiet_http
from .rooms import RELATIVE, room_name

logger = logging.getLogger("elefonto.whatsapp")
quiet_http()

VERSION = "26.0"  # of Meta's Graph API, since 29 July 2026
GRAPH = f"https://graph.facebook.com/v{VERSION}"
ANSWERS_WITHIN = 10  # seconds
NO_SUCH_TEMPLATE = 132001  # the message isn't approved in this language
ENDS = api.DisconnectWhatsAppCallRequest.DisconnectReason


@dataclass(frozen=True)
class Settings:
    number_id: str  # Meta's ID of our number, not the number
    token: str
    app_secret: str
    verify: str
    template: str


def settings() -> Settings:
    names = ("NUMBER_ID", "TOKEN", "APP_SECRET", "VERIFY", "TEMPLATE")
    return Settings(*(os.environ.get(f"WHATSAPP_{name}", "").strip() for name in names))


class NotAsked(Exception):
    """`surely`: nothing was sent. If not, they may have been asked all the same."""

    def __init__(self, why: str, *, surely: bool) -> None:
        super().__init__(why)
        self.surely = surely


# --- asking them


async def ask(phone: str, user_name: str, language: Language) -> str:
    """WhatsApp asks them whether we may ring them there. Returns the ID of that message.

    The text is a message that Meta approved beforehand, so no model writes it. Only the name of the
    user is filled in."""
    using = settings()
    first = template_language(language)
    for wanted in dict.fromkeys((first, OTHERWISE)):
        sent = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": "template",
            "template": {
                "name": using.template,
                "language": {"code": wanted},
                "components": [
                    {"type": "body", "parameters": [{"type": "text", "text": user_name}]}
                ],
            },
        }
        try:
            async with httpx.AsyncClient(timeout=ANSWERS_WITHIN) as http:
                answer = await http.post(
                    f"{GRAPH}/{using.number_id}/messages",
                    json=sent,
                    headers={"Authorization": f"Bearer {using.token}"},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise NotAsked(type(error).__name__, surely=True) from None
        except httpx.HTTPError as error:
            raise NotAsked(type(error).__name__, surely=False) from None
        if answer.status_code >= 500:
            raise NotAsked(f"HTTP {answer.status_code}", surely=False)
        if answer.is_success:
            return _message_id(answer)
        if _error_code(answer) != NO_SUCH_TEMPLATE:
            break
    # The code only: what stands beside it can repeat the number.
    raise NotAsked(f"HTTP {answer.status_code}, code {_error_code(answer)}", surely=True)


def _message_id(answer: httpx.Response) -> str:
    try:
        return str(answer.json()["messages"][0]["id"])
    except (ValueError, LookupError, TypeError):
        raise NotAsked("an answer that can't be read", surely=False) from None


def _error_code(answer: httpx.Response) -> int | None:
    try:
        code = answer.json()["error"]["code"]
    except (ValueError, LookupError, TypeError):
        return None
    return code if isinstance(code, int) else None


# --- the call. LiveKit speaks with WhatsApp, and puts them into the room


class NotPlaced(Exception):
    pass


def _livekit() -> api.LiveKitAPI:
    """By itself its library sends a request again that failed. This one would ring twice."""
    return api.LiveKitAPI(failover=False)


async def place(phone: str, call_id: UUID) -> str:
    """The only place that makes a WhatsApp ring. Who picks up sits where somebody with a link would.
    Returns WhatsApp's ID of the call."""
    using = settings()
    wanted = api.DialWhatsAppCallRequest(
        whatsapp_phone_number_id=using.number_id,
        whatsapp_to_phone_number=phone,
        whatsapp_api_key=using.token,
        whatsapp_cloud_api_version=VERSION,
        # Meta sends it back with what it tells us about this call. It says nothing about anyone.
        whatsapp_biz_opaque_callback_data=str(call_id),
        room_name=room_name(call_id),
        participant_identity=RELATIVE,
        destination_country=COUNTRY,
        ringing_timeout=Duration(seconds=int(RINGS_FOR.total_seconds())),
    )
    try:
        async with _livekit() as livekit:
            return (await livekit.connector.dial_whatsapp_call(wanted)).whatsapp_call_id
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        raise NotPlaced(type(error).__name__) from None  # its text could repeat the number


async def connect(event: "Connects") -> None:
    """Meta's half of the connection. Without it the call never comes about, so it goes first."""
    wanted = api.ConnectWhatsAppCallRequest(
        whatsapp_call_id=event.call,
        sdp=SessionDescription(type="answer", sdp=event.sdp),
    )
    try:
        async with api.LiveKitAPI() as livekit:
            await livekit.connector.connect_whatsapp_call(wanted)
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:
        logger.error("a call by WhatsApp wasn't connected (%s)", type(error).__name__)


async def hang_up(their_id: str, *, by_them: bool = False) -> None:
    """Also stops the ringing. `by_them`: Meta said that it is over, and LiveKit has to know."""
    wanted = api.DisconnectWhatsAppCallRequest(
        whatsapp_call_id=their_id,
        whatsapp_api_key="" if by_them else settings().token,
        disconnect_reason=ENDS.USER_INITIATED if by_them else ENDS.BUSINESS_INITIATED,
    )
    try:
        async with api.LiveKitAPI() as livekit:
            await livekit.connector.disconnect_whatsapp_call(wanted)
    except (api.ServerError, aiohttp.ClientError, TimeoutError) as error:  # it may be over already
        logger.info("hanging up on WhatsApp hit %s", type(error).__name__)


# --- what Meta tells us


@dataclass(frozen=True)
class Answers:
    """They answered whether we may ring them, or changed it later by themselves."""

    asked: str | None  # the ID of our message
    phone: str | None  # WhatsApp may leave it out
    yes: bool
    until: datetime | None = None  # None: for ever
    by_hand: bool = True  # not by WhatsApp itself


@dataclass(frozen=True)
class Says:
    """They wrote to our number. Nobody reads it there."""

    phone: str
    text: str


@dataclass(frozen=True)
class Connects:
    call: str
    sdp: str


@dataclass(frozen=True)
class Goes:
    """How far a call got."""

    call: str
    ours: UUID | None  # our own ID of it, if Meta sent it back
    step: Step


Event = Answers | Says | Connects | Goes
STEPS = {"RINGING": Step.RINGING, "ACCEPTED": Step.PICKED_UP, "REJECTED": Step.REFUSED}


def is_from_meta(body: bytes, signature: str) -> bool:
    secret = settings().app_secret
    right = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={right}".encode(), signature.encode())


def is_verify_word(word: str) -> bool:
    return hmac.compare_digest(settings().verify.encode(), word.encode())


def read(body: bytes, now: datetime | None = None) -> list[Event]:
    """What we know in it, the connections first because WhatsApp waits for them. Meta adds new kinds
    all the time, so whatever looks strange is left out and never breaks the rest."""
    found: list[Event] = []
    try:
        entries = json.loads(body)["entry"]
        values = [
            (change.get("field"), change["value"])
            for entry in entries
            for change in entry.get("changes") or []
        ]
    except (ValueError, LookupError, TypeError, AttributeError):
        return []
    number_id = settings().number_id
    for field, value in values:
        try:
            if value["metadata"]["phone_number_id"] != number_id:
                continue  # another number of the same business
            if field == "messages":
                found += _of_messages(value, now or datetime.now(UTC))
            elif field == "calls":
                found += _of_calls(value)
        except (LookupError, TypeError, AttributeError, ValueError):
            logger.warning("a message from Meta couldn't be read")
    return sorted(found, key=lambda event: not isinstance(event, Connects))


def _phone(text: object) -> str | None:
    digits = str(text or "").removeprefix("+")
    return f"+{digits}" if digits.isdecimal() else None


def _of_messages(value: dict, now: datetime) -> Iterator[Event]:
    for message in value.get("messages") or []:
        phone = _phone(message.get("from"))
        if message.get("type") == "text":
            if phone:
                yield Says(phone, str(message["text"]["body"]))
            continue
        inside = message.get("interactive") or {}
        reply = inside.get("call_permission_reply")
        if inside.get("type") != "call_permission_reply" or not reply:
            continue
        said = str(reply.get("response")).lower()
        if said not in ("accept", "reject"):
            continue
        until = None
        if said == "accept" and reply.get("is_permanent") is not True:
            ends = reply.get("expiration_timestamp")
            until = datetime.fromtimestamp(int(ends), UTC) if ends else now + LASTS
        yield Answers(
            asked=(message.get("context") or {}).get("id"),
            phone=phone,
            yes=said == "accept",
            until=until,
            by_hand=reply.get("response_source") != "automatic",
        )


def _ours(row: dict) -> UUID | None:
    try:
        return UUID(str(row.get("biz_opaque_callback_data")))
    except ValueError:
        return None


def _of_calls(value: dict) -> Iterator[Event]:
    for call in value.get("calls") or []:
        if call.get("direction") != "BUSINESS_INITIATED":
            continue  # somebody rings our number there. Nobody answers it
        if call.get("event") == "connect":
            session = call["session"]
            if str(session.get("sdp_type")).lower() == "answer":
                yield Connects(str(call["id"]), str(session["sdp"]))
        elif call.get("event") == "terminate":
            status = call.get("status")
            failed = "FAILED" in (status if isinstance(status, list) else [status])
            yield Goes(str(call["id"]), _ours(call), Step.FAILED if failed else Step.OVER)
    for status in value.get("statuses") or []:
        if step := STEPS.get(str(status.get("status")).upper()):
            yield Goes(str(status["id"]), _ours(status), step)
