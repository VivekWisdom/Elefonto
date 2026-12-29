"""What each use of Sarvam was billed for, noted where it happens and saved at the end.

A note holds an amount, what for, and the number of an account. Never a person, a call, a text, a
phone number or anything that was said. Nobody waits for it: in the API it is saved once the answer
is out, in a call once the AI has gone. Whatever fails here is counted as a fault and stops nothing.

Without a meter nothing is noted: scripts have none.
"""

import io
import json
import logging
import math
import os
import re
import wave
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, ClassVar
from urllib.parse import parse_qs

import httpx

from .core.prices import Feature, Service, Unit

if TYPE_CHECKING:
    from .store import User

logger = logging.getLogger("elefonto.usage")

MOST = 1_000_000_000  # of anything, in one request or call


class Meter:
    """What one request, or one call, has used."""

    def __init__(self, feature: Feature = Feature.OTHER) -> None:
        self.feature = feature  # what it is for, where nobody says it more exactly
        self.user_id: int | None = None  # None: nobody's, such as a visitor's
        self.found: dict[tuple[Feature, Service, Unit], list[float]] = {}  # amount, requests
        self.missed = 0  # uses that couldn't be read
        self.here: int | None = None  # the account that uses the app itself

    def count_for(self, user: "User") -> None:
        """Only accounts are counted one by one. What visitors use belongs to nobody."""
        self.user_id = user.id if user.auth_user_id or user.is_owner else None

    def add(self, service: Service, amounts: Mapping[Unit, object], *, requests: int = 1) -> None:
        """Never raises. The request is counted once, with the first of its amounts."""
        feature = _feature.get() or self.feature
        for unit, amount in amounts.items():
            if isinstance(amount, bool) or not isinstance(amount, int | float):
                self.missed += 1
                continue
            if not 0 <= amount <= MOST:  # nor NaN: the database would refuse all rows for it
                self.missed += 1
                continue
            row = self.found.setdefault((feature, service, unit), [0, 0])
            row[0] += amount
            row[1] += requests
            requests = 0

    def add_from(
        self, service: Service, read: Callable[[], Mapping[Unit, object]], *, requests: int = 1
    ) -> None:
        """The same for amounts that stand in an answer from outside. One that looks strange is
        counted as missed, and never breaks what was asked for."""
        try:
            self.add(service, read(), requests=requests)
        except Exception as error:  # noqa: BLE001
            self.missed += 1
            logger.warning("a use of Sarvam wasn't noted (%s)", type(error).__name__)

    def rows(self) -> list[dict]:
        return [
            {
                "user_id": self.user_id,
                "feature": feature,
                "service": service,
                "unit": unit,
                "amount": round(amount, 3),
                "requests": int(requests),
            }
            for (feature, service, unit), (amount, requests) in self.found.items()
            if amount > 0 or requests
        ]


_meter: ContextVar[Meter | None] = ContextVar("meter", default=None)
_feature: ContextVar[Feature | None] = ContextVar("feature", default=None)


def begin(feature: Feature = Feature.OTHER) -> Meter:
    """From here on, and in every task that begins here."""
    _meter.set(meter := Meter(feature))
    _feature.set(None)
    return meter


def current() -> Meter | None:
    return _meter.get()


def doing(feature: Feature) -> None:
    """What the next uses are for. Each of several things done at once has its own."""
    _feature.set(feature)


def count_for(user: "User") -> None:
    if meter := _meter.get():
        meter.count_for(user)


def is_here(user: "User") -> None:
    """Whoever sent this request has a space of their own, and pays for what it uses."""
    if meter := _meter.get():
        meter.count_for(user)
        meter.here = user.id if user.auth_user_id else None


def belongs_to(user_id: int | None) -> None:
    """An account that is known only by its number."""
    if meter := _meter.get():
        meter.user_id = user_id or None


def note(service: Service, amounts: Mapping[Unit, object], *, requests: int = 1) -> None:
    if meter := _meter.get():
        meter.add(service, amounts, requests=requests)


def note_from(service: Service, read: Callable[[], Mapping[Unit, object]]) -> None:
    if meter := _meter.get():
        meter.add_from(service, read)


def missed() -> None:
    """Something was used, and nobody can say how much, or whether it was noted before."""
    if meter := _meter.get():
        meter.missed += 1


def on_the_phone(seconds: object) -> None:
    """A call that Sarvam's agent held. Both are billed for each part that was started, and nothing
    for a call that nobody took. The length comes from outside, so it may be anything."""
    if isinstance(seconds, bool) or not isinstance(seconds, int | float) or not seconds >= 0:
        missed()
        return
    if seconds and math.isfinite(seconds):
        note(Service.PHONE_AGENT, {Unit.MINUTES: math.ceil(seconds / 60)})
        note(Service.TELEPHONY, {Unit.PULSES: math.ceil(seconds / 30)})


# --- what the answers say that they cost


def tokens(usage: Mapping) -> dict[Unit, object]:
    """Of a chat model. What it had cached costs less, and is part of what went in."""
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return {
        Unit.TOKENS_IN: usage["prompt_tokens"] - cached,
        Unit.TOKENS_CACHED: cached,
        Unit.TOKENS_OUT: usage["completion_tokens"],
    }


def speech_model(model: object) -> Service:
    """Never log a model: the name of Sarvam's latest one is confidential."""
    from .sarvam.voice import COMPANION_MODEL

    if model == COMPANION_MODEL:
        return Service.SPEECH
    if model and model == os.environ.get("SARVAM_EXPRESSIVE_TTS_MODEL"):
        return Service.LATEST_SPEECH
    return Service.UNKNOWN


def _seconds_of(body: bytes) -> float:
    """Of the recording in an uploaded form. The answer doesn't say how long it was."""
    with wave.open(io.BytesIO(body[body.index(b"RIFF") :])) as clip:
        return clip.getnframes() / clip.getframerate()


def _field(request: httpx.Request, name: str) -> str:
    """Of a form that was sent, whichever of the two ways it was packed."""
    kind = request.headers["content-type"]
    if not kind.startswith("multipart/"):
        return parse_qs(request.content.decode(), keep_blank_values=True)[name][0]
    edge = b"\r\n--" + kind.partition("boundary=")[2].strip('"').encode()
    start = request.content.index(f'name="{name}"'.encode())
    start = request.content.index(b"\r\n\r\n", start) + 4
    return request.content[start : request.content.index(edge, start)].decode()


def _sent(response: httpx.Response) -> dict:
    return json.loads(response.request.content)


def _chat(response: httpx.Response) -> tuple[Service, Mapping]:
    known = _sent(response).get("model") == "sarvam-105b"
    return Service.CHAT if known else Service.UNKNOWN, tokens(response.json()["usage"])


def _open_model(response: httpx.Response) -> tuple[Service, Mapping]:
    from .sarvam.month import MODEL

    known = _sent(response).get("model") == MODEL
    return Service.OPEN_MODEL if known else Service.UNKNOWN, tokens(response.json()["usage"])


def _speech(response: httpx.Response) -> tuple[Service, Mapping]:
    sent = _sent(response)
    return speech_model(sent.get("model")), {Unit.CHARACTERS: len(sent["text"])}


# By the path of the request.
BILLED: dict[str, Callable[[httpx.Response], tuple[Service, Mapping]]] = {
    "v1/chat/completions": _chat,
    "v2/chat/completions": _open_model,
    "v2/systemone": lambda got: (
        Service.PRISM,
        {Unit.TOKENS_IN: got.json()["usage"]["input_tokens"]},
    ),
    "text-to-speech": _speech,
    "text-to-speech/stream": _speech,
    "voices/clone": lambda got: (
        Service.OWN_VOICE,
        {Unit.CHARACTERS: len(_field(got.request, "text"))},
    ),
    "voices/create": lambda got: (Service.VOICE_COPY, {Unit.VOICES: 1}),
    "translate": lambda got: (
        Service.TRANSLATION,
        {Unit.CHARACTERS: len(_sent(got)["input"])},
    ),
    "speech-to-text": lambda got: (
        Service.LISTENING,
        {Unit.SECONDS: math.ceil(_seconds_of(got.request.content))},
    ),
}
# Forms are sent in pieces, and nothing of them is left once they are out.
SAYS = ("v1/chat/", "v2/", "doc-ai/")  # whose answers say what they used
KEPT = {"speech-to-text", "voices/clone"}
_PAGES = re.compile(r"doc-ai/v1/job/[^/]+/results")
FREE = re.compile(r"voices/delete/[^/]+|doc-ai/v1/job/(parse|[^/]+/status)")


def watched(meter: Meter, seconds: float, **more) -> httpx.AsyncClient:
    """For Sarvam's own package: whatever is sent through it is noted."""

    async def before(request: httpx.Request) -> None:
        if request.url.path.strip("/") in KEPT:
            await request.aread()

    async def after(response: httpx.Response) -> None:
        if not response.is_success:
            return  # not billed
        path = response.request.url.path.strip("/")
        if FREE.fullmatch(path):
            return
        try:
            if path.startswith(SAYS):
                await response.aread()
            if _PAGES.fullmatch(path):
                pages = response.json()["usage"]["pages_processed"]
                meter.add(Service.PAGES, {Unit.PAGES: pages})
            else:
                service, amounts = BILLED[path](response)
                meter.add(service, amounts)
        except httpx.HTTPError:
            raise  # the answer itself didn't arrive, and whoever asked has to know
        except Exception as error:  # noqa: BLE001
            meter.missed += 1
            logger.warning("a use of Sarvam wasn't noted (%s)", type(error).__name__)

    hooks = {"request": [before], "response": [after]}
    return httpx.AsyncClient(timeout=seconds, follow_redirects=True, event_hooks=hooks, **more)


# --- saving it


async def save(meter: Meter) -> None:
    """Once, at the end, and never a second try: added twice would be wrong too."""
    from . import budget, faults
    from .store import Missing
    from .stores import costs

    rows, meter.found = meter.rows(), {}
    missed, meter.missed = meter.missed, 0
    try:
        if rows:
            await costs.add(rows)
            await budget.after_use()
    except Missing:
        return  # its migration isn't there yet
    except Exception as error:  # noqa: BLE001
        logger.warning("costs weren't saved (%s)", type(error).__name__)
        missed += 1
    if missed:
        await faults.note(faults.Fault.COSTS)


class _Seen:
    """Whose day this server has written down already, so that it asks the database only once."""

    day: ClassVar[date | None] = None
    accounts: ClassVar[set[int]] = set()


INDIA = timezone(timedelta(hours=5, minutes=30))  # as `day_in_india` in the database


async def _seen(user_id: int) -> None:
    from .store import Missing
    from .stores import costs

    if (today := datetime.now(INDIA).date()) != _Seen.day:
        _Seen.day, _Seen.accounts = today, set()
    if user_id in _Seen.accounts:
        return
    _Seen.accounts.add(user_id)
    try:
        await costs.seen(user_id)
    except Missing:
        _Seen.accounts.discard(user_id)  # its migration isn't there yet, and can come at any time
    except Exception as error:  # noqa: BLE001
        _Seen.accounts.discard(user_id)  # their next request tries again
        logger.warning("a last day wasn't written down (%s)", type(error).__name__)


class Metered:
    """Around the API. Each request has a meter, which is saved when everything is done: the answer is
    out by then, and what runs after it (`BackgroundTasks`) is counted too."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        meter = begin()
        try:
            await self.app(scope, receive, send)
        finally:
            if meter.found or meter.missed:
                await save(meter)
            if meter.here is not None:
                await _seen(meter.here)
