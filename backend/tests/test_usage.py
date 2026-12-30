"""What is noted of each use of Sarvam, for whom, and that it never gets in the way.

All people and numbers are made up. Nothing here reaches Sarvam."""

import ast
import asyncio
import inspect
import io
import json
import logging
import re
import wave
from contextlib import suppress
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import BackgroundTasks
from livekit.agents import metrics
from livekit.rtc import EventEmitter
from pydantic import ValidationError
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from elefonto import faults, phone_line, store, usage
from elefonto.api import app as module
from elefonto.config import ROOT
from elefonto.core import incoming, prices
from elefonto.core.language import Language
from elefonto.core.prices import Feature, Service, Unit
from elefonto.sarvam import dictate, letter, planner, prism, voice
from elefonto.stores import line as lines
from elefonto.worker import agent, costs

from .fake_costs import today
from .test_api import client, database  # noqa: F401
from .test_live import ago, house  # noqa: F401
from .test_messages import link, listen, reply
from .test_messages import world as sent_world  # noqa: F401
from .test_phone_line import HOOK, NUMBER, ask, deliver, finished
from .test_planner import Cowork, Home, cowork, says  # noqa: F401
from .test_rules import person
from .test_two_lines import FIRST, SHARED, both  # noqa: F401
from .test_worker import call, in_a_chat, saved  # noqa: F401

SRC = ROOT / "backend/src/elefonto"
SOUND = "UklGRg=="  # what comes back as speech
LATEST = "a-made-up-model"


def wav(seconds: float) -> bytes:
    made = io.BytesIO()
    with wave.open(made, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(8000)
        clip.writeframes(b"\0\0" * round(8000 * seconds))
    return made.getvalue()


def chat(prompt=1000, cached=400, completion=20) -> dict:
    used = {"prompt_tokens": prompt, "completion_tokens": completion}
    used |= {
        "total_tokens": prompt + completion,
        "prompt_tokens_details": {"cached_tokens": cached},
    }
    reply = {"role": "assistant", "content": "ok"}
    choice = {"index": 0, "finish_reason": "stop", "message": reply}
    return {
        "id": "1",
        "object": "chat.completion",
        "created": 1,
        "model": "m",
        "choices": [choice],
        "usage": used,
    }


USED = {"pages_total": 1, "pages_processed": 1}
JOB = {"job_id": "j", "run_id": "r", "status": "completed", "usage": USED, "type": "digitise"}
JOB |= dict.fromkeys(("created_at", "updated_at"), "2026-12-28T10:00:00Z")
ANSWERS = {
    "/v1/chat/completions": chat(),
    "/v2/chat/completions": chat(200, 0, 30),
    "/v2/systemone": {
        "id": "1",
        "model": "m",
        "answers": {},
        "usage": {"input_tokens": 321, "output_tokens": 0},
    },
    "/text-to-speech/stream": {},
    "/text-to-speech": {"request_id": "1", "audios": [SOUND]},
    "/voices/clone": {"request_id": "1", "audio": SOUND, "audio_b64": SOUND},
    "/voices/create": {"status": "ok", "data": {"voice_id": "v", "status": "ready"}},
    "/voices/delete/v": {},
    "/translate": {"request_id": "1", "translated_text": "x", "source_language_code": "hi-IN"},
    "/speech-to-text": {"request_id": "1", "transcript": "x", "language_code": "hi-IN"},
    "/doc-ai/v1/job/parse": JOB,
    "/doc-ai/v1/job/j/status": JOB,
    "/doc-ai/v1/job/j/results": JOB | {"documents": []},
}


def sarvam(meter, answers=ANSWERS, status=200) -> AsyncSarvamAI:
    """Sarvam's own package, with made-up answers."""

    def handle(request):
        return httpx.Response(status, json=answers.get(request.url.path, {}))

    http = usage.watched(meter, 5, transport=httpx.MockTransport(handle))
    return AsyncSarvamAI(api_subscription_key="made-up", httpx_client=http, timeout=5)


async def whole(pieces) -> bytes:
    return b"".join([piece async for piece in pieces])


HELLO = [{"role": "user", "content": "नमस्ते"}]
SPOKEN = {"text": "नमस्ते", "language_code": "hi-IN"}
# Each method of the package that the app uses: how it is called, and what must be noted.
METHODS = {
    "chat.completions": (
        lambda s: s.chat.completions(model="sarvam-105b", messages=HELLO),
        {(Service.CHAT, Unit.TOKENS_IN): 600, (Service.CHAT, Unit.TOKENS_CACHED): 400}
        | {(Service.CHAT, Unit.TOKENS_OUT): 20},
    ),
    "chat.completions_v2": (
        lambda s: s.chat.completions_v2(model="deepseekv4.1-flash-1214", messages=HELLO),
        {(Service.OPEN_MODEL, Unit.TOKENS_IN): 200, (Service.OPEN_MODEL, Unit.TOKENS_OUT): 30},
    ),
    "decisions.create": (
        lambda s: s.decisions.create(model=prism.MODEL, state={}, questions={}),
        {(Service.PRISM, Unit.TOKENS_IN): 321},
    ),
    "text_to_speech.convert": (
        lambda s: s.text_to_speech.convert(**SPOKEN, model=voice.COMPANION_MODEL),
        {(Service.SPEECH, Unit.CHARACTERS): 6},
    ),
    "text_to_speech.convert_stream": (
        lambda s: whole(
            s.text_to_speech.convert_stream(
                **SPOKEN, model=voice.COMPANION_MODEL, output_audio_codec="linear16"
            )
        ),
        {(Service.SPEECH, Unit.CHARACTERS): 6},
    ),
    "voice_cloning.convert": (
        lambda s: s.voice_cloning.convert(voice_id="v", **SPOKEN),
        {(Service.OWN_VOICE, Unit.CHARACTERS): 6},
    ),
    "voice_cloning.create_voice": (
        lambda s: s.voice_cloning.create_voice(file=("a.wav", wav(8)), name="x", language="hi-IN"),
        {(Service.VOICE_COPY, Unit.VOICES): 1},
    ),
    "voice_cloning.delete_voice": (lambda s: s.voice_cloning.delete_voice("v"), {}),
    "speech_to_text.transcribe": (
        lambda s: s.speech_to_text.transcribe(file=("a.wav", wav(8.2), "audio/wav")),
        {(Service.LISTENING, Unit.SECONDS): 9},
    ),
    "text.translate": (
        lambda s: s.text.translate(
            input="नमस्ते!", source_language_code="hi-IN", target_language_code="en-IN"
        ),
        {(Service.TRANSLATION, Unit.CHARACTERS): 7},
    ),
    "doc_ai.parse": (lambda s: s.doc_ai.parse(file=[("p.jpg", b"x", "image/jpeg")]), {}),
    "doc_ai.get_status": (lambda s: s.doc_ai.get_status(job_id="j"), {}),
    "doc_ai.get_results": (
        lambda s: s.doc_ai.get_results(job_id="j"),
        {(Service.PAGES, Unit.PAGES): 1},
    ),
}


def noted(meter) -> dict:
    return {(row["service"], row["unit"]): row["amount"] for row in meter.rows()}


# --- every way to Sarvam


@pytest.mark.parametrize("method", METHODS)
def test_each_use_is_noted_as_sarvam_bills_it(method):
    use, expected = METHODS[method]
    meter = usage.Meter()
    asyncio.run(use(sarvam(meter)))
    assert noted(meter) == expected
    assert not meter.missed
    assert sum(row["requests"] for row in meter.rows()) == bool(expected)


def public(thing) -> list[str]:
    return [name for name in dir(type(thing)) if not name.startswith("_")]


def what_the_package_can() -> set[str]:
    package = AsyncSarvamAI(api_subscription_key="made-up")
    return {
        f"{part}.{method}"
        for part in public(package)
        for method in public(getattr(package, part))
        if inspect.isroutine(getattr(getattr(package, part), method))
    }


PACKAGE = what_the_package_can()


def uses_in(text: str) -> set[str]:
    """What it uses of Sarvam's package, whatever the client is called there."""
    return {
        name
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute)
        if (name := f"{node.value.attr}.{node.attr}") in PACKAGE
    }


def requests_in(text: str) -> int:
    """How many requests it makes with `httpx` itself, whatever the client is called there."""
    tree, clients, count = ast.parse(text), {"httpx"}, 0

    def is_client(node) -> bool:
        return isinstance(node, ast.Call) and ast.unparse(node.func).endswith(
            ("httpx.AsyncClient", "httpx.Client")
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.withitem) and is_client(node.context_expr) and node.optional_vars:
            clients.add(ast.unparse(node.optional_vars))
        if isinstance(node, ast.Assign) and is_client(node.value):
            clients |= {ast.unparse(target) for target in node.targets}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            on, verb = node.func.value, node.func.attr
            if verb in VERBS and (is_client(on) or ast.unparse(on) in clients):
                count += 1
    return count


VERBS = {"get", "post", "put", "patch", "delete", "request", "stream", "send"}


def test_a_new_use_of_sarvam_needs_a_note():
    """Add it to `BILLED` or `FREE` in `usage.py`, with a price in `core/prices.py`, and here."""
    used = [uses_in(path.read_text(encoding="utf-8")) for path in SRC.rglob("*.py")]
    assert set().union(*used) == set(METHODS)


def test_a_use_is_found_under_any_name():
    assert uses_in("await their.own.text.translate(x)") == {"text.translate"}
    assert uses_in("partial(voice.client().text_to_speech.convert_stream, x)") == {
        "text_to_speech.convert_stream"
    }
    assert not uses_in("found.text.strip()")
    one = "async with httpx.AsyncClient(timeout=5) as web:\n        await web.post(URL)\n"
    assert requests_in(f"async def go():\n    {one}    sent.get('x')") == 1
    assert requests_in(f"async def go():\n    {one}        await web.get(URL)") == 2
    assert requests_in("httpx.post(URL)\nmine = httpx.Client()\nmine.request('GET', URL)") == 2


def test_each_other_way_to_sarvam_notes_by_itself():
    """These don't go through `voice.client()`. Whoever adds one has to note what it uses."""
    ways = re.compile(
        r"AsyncSarvamAI\(|SarvamAI\(|SarvamManagedAgents\(|https://(?:api|apps)\.sarvam\.ai|"
        r"\b(?:sarvam|models)\.(?:STT\w*|TTS|LLM)\("
    )
    found = {
        str(path.relative_to(SRC)): sorted(ways.findall(text))  # each as often as it is there
        for path in SRC.rglob("*.py")
        if ways.search(text := path.read_text(encoding="utf-8"))
    }
    assert found == {
        "sarvam/voice.py": ["AsyncSarvamAI("],  # noted by `watched`
        "sarvam/dictate.py": ["https://api.sarvam.ai"],
        "sarvam/planner.py": ["SarvamManagedAgents("],
        "sarvam/ring_out.py": ["https://apps.sarvam.ai"],  # when it says how the call went
        "worker/agent.py": ["sarvam.LLM(", "sarvam.STTRealtime(", "sarvam.TTS("],
        "worker/elephant.py": ["sarvam.LLM(", "sarvam.STTRealtime(", "sarvam.TTS("],
        "worker/guard.py": ["models.STTRealtime("],
        "worker/interpreter.py": ["models.STTRealtime(", "models.TTS("],
        "worker/mammi.py": ["models.STTRealtime(", "models.TTS("],
        "worker/family.py": ["models.STTRealtime("],
    }


def test_each_plain_request_to_sarvam_notes_by_itself():
    """Whoever adds one, also in a file that has one already, has to note what it uses."""
    found = {}
    for path in SRC.rglob("*.py"):
        text, name = path.read_text(encoding="utf-8"), str(path.relative_to(SRC))
        if (name.startswith("sarvam/") or "sarvam.ai" in text) and (count := requests_in(text)):
            found[name] = count
    assert found == {"sarvam/dictate.py": 1, "sarvam/ring_out.py": 1}


ASKS_SARVAM = re.compile(
    r"voice\.client\(\)|dictate\.write_down\(|planner\.understand\(|usage\.on_the_phone\("
)
ONLY_DELETES = {"forget_voices", "delete_voice", "report_voice"}  # which is free


def test_the_api_says_what_each_use_was_for():
    unsaid = []
    for path in [*(SRC / "api").glob("*.py"), SRC / "phone_line.py"]:
        text = path.read_text(encoding="utf-8")
        inside = [
            node
            for node in ast.parse(text).body
            if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef)
        ]
        for node in inside:
            source = ast.get_source_segment(text, node)
            if ASKS_SARVAM.search(source) and "usage.doing(" not in source:
                unsaid.append(node.name)
    assert set(unsaid) - ONLY_DELETES == {"_write", "_listen"}  # `take` and `find` have said it


# --- whatever goes wrong


def test_an_answer_that_failed_is_not_billed():
    meter = usage.Meter()
    with pytest.raises(ApiError):
        asyncio.run(METHODS["text.translate"][0](sarvam(meter, status=422)))
    assert not meter.rows() and not meter.missed


@pytest.mark.parametrize("used", [None, {}, {"prompt_tokens": "many", "completion_tokens": 1}])
def test_an_answer_without_its_usage_still_arrives(used):
    meter = usage.Meter()
    answers = {"/v1/chat/completions": chat() | {"usage": used}}
    with suppress(ValidationError):  # of the package, which is as strict as it was before
        asyncio.run(METHODS["chat.completions"][0](sarvam(meter, answers)))
    assert meter.missed == 1 and not meter.rows()


def test_a_path_that_nobody_knows_is_counted_as_missed(caplog):
    meter = usage.Meter()

    async def go():
        await usage.watched(
            meter, 5, transport=httpx.MockTransport(lambda _: httpx.Response(200, json={}))
        ).get("https://api.sarvam.ai/something/new?said=secret")

    asyncio.run(go())
    assert meter.missed == 1 and "secret" not in caplog.text


def test_without_a_meter_nothing_is_watched(monkeypatch):
    """As in the scripts."""
    monkeypatch.setattr(usage, "watched", None)
    usage._meter.set(None)
    voice.client()


# --- the latest model for speech


def test_the_latest_model_has_its_own_line_and_its_name_is_nowhere(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("SARVAM_EXPRESSIVE_TTS_MODEL", LATEST)
    meter = usage.Meter()

    async def speak(model):
        await sarvam(meter).text_to_speech.convert(**SPOKEN, model=model)

    asyncio.run(speak(LATEST))
    asyncio.run(speak("another-model"))
    assert noted(meter) == {
        (Service.LATEST_SPEECH, Unit.CHARACTERS): 6,
        (Service.UNKNOWN, Unit.CHARACTERS): 6,
    }
    ours = [record for record in caplog.records if record.name.startswith("elefonto")]
    assert LATEST not in json.dumps(meter.rows()) + "".join(r.getMessage() for r in ours)


@pytest.mark.parametrize(
    ("setting", "price"),
    [(None, None), ("", None), ("dear", None), ("-1", None), ("NaN", None), ("3", "0.003")],
)
def test_its_price_comes_from_the_server(monkeypatch, setting, price):
    monkeypatch.delenv(prices.LATEST_PRICE, raising=False)
    if setting is not None:
        monkeypatch.setenv(prices.LATEST_PRICE, setting)
    key = (Service.LATEST_SPEECH, Unit.CHARACTERS)
    assert prices.prices().get(key) == (price and Decimal(price))


def test_the_prices_are_those_of_the_public_page():
    known = prices.prices()
    assert prices.READ_ON == date(2026, 12, 28)
    for (service, unit), times, rupees in (
        ((Service.CHAT, Unit.TOKENS_IN), 1_000_000, "10"),
        ((Service.CHAT, Unit.TOKENS_CACHED), 1_000_000, "0.25"),
        ((Service.CHAT, Unit.TOKENS_OUT), 1_000_000, "25"),
        ((Service.PRISM, Unit.TOKENS_IN), 1_000_000, "4"),
        ((Service.LISTENING, Unit.SECONDS), 60, "0.49"),
        ((Service.DICTATE, Unit.SECONDS), 60, "0.50"),
        ((Service.TRANSLATION, Unit.CHARACTERS), 1000, "2"),
        ((Service.PAGES, Unit.PAGES), 1, "0.50"),
        ((Service.PHONE_AGENT, Unit.MINUTES), 1, "3.50"),
        ((Service.TELEPHONY, Unit.PULSES), 1, "0.20"),
    ):
        assert round(known[service, unit] * times, 6) == Decimal(rupees), service
    for service in (Service.LIVEKIT, Service.VOICE_COPY, Service.PLAN_AGENT, Service.UNKNOWN):
        assert not [key for key in known if key[0] is service], service


# --- Dictate and the week plan's agent


@pytest.mark.parametrize(
    ("answer", "seconds", "missed"),
    [
        ({"text": "x", "degraded": None, "usage": {"audio_duration_s": 3.5}}, 3.5, 0),
        ({"text": "x", "degraded": "rough", "usage": {"audio_duration_s": 3.5}}, None, 0),
        ({"text": "x", "degraded": None}, None, 1),
        *(
            ({"text": "x", "degraded": None, "usage": strange}, None, 1)
            for strange in (
                *("3.5", 3.5, [3.5], {}, None),
                *({"audio_duration_s": each} for each in ("3", None, -1, [], 1e300)),
            )
        ),
    ],
)
def test_dictate_says_itself_what_it_bills(monkeypatch, answer, seconds, missed):
    real = httpx.AsyncClient
    handle = httpx.MockTransport(lambda _: httpx.Response(200, json=answer))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=handle, **kw))
    meter = usage.begin()
    assert asyncio.run(dictate.write_down(b"clip", [])).text == "x"
    expected = {(Service.DICTATE, Unit.SECONDS): seconds} if seconds else {}
    assert (noted(meter), meter.missed) == (expected, missed)


def test_the_week_plans_agent_is_noted_though_it_has_no_price(world, cowork, monkeypatch):  # noqa: F811
    home = Home(world)
    used = {"inputTokens": 900, "cachedInputTokens": 200, "outputTokens": 40}
    agent_ = cowork(Cowork(says(question="who") | {"status": "completed"}))
    answered = agent_.__call__

    def with_usage(request):
        found = answered(request)
        if not request.url.path.endswith("/status"):
            return found
        return httpx.Response(200, json=found.json() | {"usage": used})

    monkeypatch.setattr(
        planner,
        "client",
        lambda real=planner.client: planner_client(with_usage),
    )
    home.plan()
    assert home.say("She is away")["outcome"] == "who"
    rows = {r["unit"]: r for r in world.db.rows("costs") if r["service"] == Service.PLAN_AGENT}
    assert {unit: row["amount"] for unit, row in rows.items()} == {
        Unit.TOKENS_IN: 700,
        Unit.TOKENS_CACHED: 200,
        Unit.TOKENS_OUT: 40,
    }
    assert {row["feature"] for row in rows.values()} == {Feature.WEEK_PLAN}


@pytest.mark.parametrize(
    "used", ["900", [900], 900, {"inputTokens": "900"}, {"cachedInputTokens": [1]}]
)
def test_a_strange_count_of_the_week_plans_agent_breaks_nothing(used):
    meter = usage.begin()
    planner._note(used)
    assert meter.missed and not meter.rows()


@pytest.mark.parametrize("amount", [float("nan"), float("inf"), -1, 1e300, "3", True, None])
def test_one_strange_amount_never_costs_the_others(amount):
    """The database would refuse all rows of a request for it."""
    meter = usage.Meter()
    meter.add(Service.PAGES, {Unit.PAGES: amount})
    meter.add(Service.CHAT, {Unit.TOKENS_IN: 5})
    assert noted(meter) == {(Service.CHAT, Unit.TOKENS_IN): 5} and meter.missed == 1


def planner_client(handle):
    from sarvam_managed_agents import SarvamManagedAgents

    http = httpx.Client(transport=httpx.MockTransport(handle))
    return SarvamManagedAgents(api_key="made-up", telemetry=False, http_client=http)


# --- in the API: whose it is, and when it is saved


@pytest.fixture
def speaks(world, monkeypatch, tmp_path):
    """The real way through `voice.client()`, with made-up answers."""
    monkeypatch.setattr(voice, "client", lambda: sarvam(usage.current()))
    monkeypatch.setattr(voice, "CLIPS", tmp_path)
    return world


def used_by(world) -> dict:
    return {
        (row["user_id"], row["feature"], row["service"]): row["amount"]
        for row in world.db.rows("costs")
    }


def test_an_accounts_use_is_its_own_and_a_visitors_is_nobodys(speaks):
    tara, visitor = speaks.account("Tara"), speaks.browser()
    visitor.post("/api/visit")
    for each in (tara, visitor):
        assert each.get("/api/me/opening").status_code == 200
    who = speaks.user(tara)["id"]
    found = used_by(speaks)
    assert set(found) == {(each, Feature.VOICE, Service.SPEECH) for each in (who, None)}
    assert all(row["day"] == today().isoformat() for row in speaks.db.rows("costs"))
    assert set(speaks.db.rows("costs")[0]) == {
        *("day", "user_id", "service", "feature", "unit", "amount", "requests")
    }


def test_two_uses_on_a_day_are_one_row(speaks, monkeypatch):
    tara = speaks.account("Tara")
    monkeypatch.setattr(voice, "_save", lambda path, audio: None)  # so that it is spoken again
    monkeypatch.setattr(module, "sound", lambda _clip: module.Response(b"x"))
    for _ in range(2):
        assert tara.get("/api/me/opening").status_code == 200
    (row,) = speaks.db.rows("costs")
    assert row["requests"] == 2


def test_it_is_saved_after_the_answer_and_nothing_is_asked_of_who_used_nothing(speaks):
    tara = speaks.account("Tara")
    speaks.db.log.clear()
    assert tara.get("/api/people").status_code == 200
    assert ("POST", "rpc/add_costs") not in speaks.db.log

    steps, send = [], store._send

    async def told(method, table, **more):
        steps.append(table)
        return await send(method, table, **more)

    async def app(scope, receive, send):
        usage.note(Service.PAGES, {Unit.PAGES: 1})
        await send({"type": "http.response.body"})
        steps.append("after the answer")  # what runs in the background
        usage.note(Service.PAGES, {Unit.PAGES: 1})

    async def out(_message):
        steps.append("the answer")

    store._send, before = told, store._send
    try:
        asyncio.run(usage.Metered(app)({"type": "http"}, None, out))
    finally:
        store._send = before
    assert steps == ["the answer", "after the answer", "rpc/add_costs"]
    assert speaks.db.rows("costs")[-1]["amount"] == 2


def test_an_answer_that_broke_off_is_counted_too(world):
    async def app(_scope, _receive, _send):
        usage.note(Service.PAGES, {Unit.PAGES: 1})
        raise ValueError

    with pytest.raises(ValueError):
        asyncio.run(usage.Metered(app)({"type": "http"}, None, None))
    assert world.db.rows("costs")[0]["amount"] == 1


def test_before_the_migration_everything_is_as_it_was(speaks):
    speaks.db.missing.add("rpc/add_costs")
    assert speaks.account("Tara").get("/api/me/opening").status_code == 200
    assert not speaks.db.rows("faults")


def test_a_failure_is_counted_and_nobody_notices(speaks, monkeypatch):
    tara, send = speaks.account("Tara"), store._send

    async def breaks(method, table, **more):
        if table == "rpc/add_costs":
            raise store.StoreError("the database is down")
        return await send(method, table, **more)

    monkeypatch.setattr(store, "_send", breaks)
    assert tara.get("/api/me/opening").status_code == 200
    assert [row["kind"] for row in speaks.db.rows("faults")] == [faults.Fault.COSTS]


def test_a_deleted_accounts_use_stays_as_nobodys(speaks):
    tara = speaks.account("Tara")
    tara.get("/api/me/opening")
    speaks.db._remove("users", [speaks.user(tara)])
    assert set(used_by(speaks)) == {(None, Feature.VOICE, Service.SPEECH)}


def test_an_answer_to_a_message_counts_for_whoever_sent_it(sent_world, monkeypatch):  # noqa: F811
    """The one who answers has no part in it, also when they have an account."""
    saved_, code = [], link(sent_world)

    async def add(rows):
        saved_.extend(rows)

    async def write_down(_clip, _names, rules=None):
        usage.note(Service.DICTATE, {Unit.SECONDS: 3})
        return dictate.Written("ठीक है", rough=False)

    monkeypatch.setattr("elefonto.stores.costs.add", add)
    monkeypatch.setattr(dictate, "write_down", write_down)
    sender = sent_world["database"]["user"]
    assert reply(sent_world, code).status_code == 200
    assert [(row["user_id"], row["feature"]) for row in saved_] == [
        (sender.id if sender.is_owner or sender.auth_user_id else None, Feature.MESSAGES)
    ]


def test_a_message_heard_counts_for_whoever_sent_it(sent_world, monkeypatch):  # noqa: F811
    saved_, code = [], link(sent_world)

    async def in_own_voice(*_given):
        usage.note(Service.OWN_VOICE, {Unit.CHARACTERS: 9})
        return wav(2)

    async def add(rows):
        saved_.extend(rows)

    monkeypatch.setattr(voice, "in_own_voice", in_own_voice)
    monkeypatch.setattr("elefonto.stores.costs.add", add)
    sender = sent_world["database"]["user"]
    assert sender.is_owner or sender.auth_user_id
    assert listen(sent_world, code).status_code == 200
    assert saved_ and {(row["user_id"], row["feature"]) for row in saved_} == {
        (sender.id, Feature.MESSAGES)
    }


def test_a_translation_counts_for_the_user_also_without_their_cookie(monkeypatch):
    """The page of a call asks with the key of that call."""

    async def allow(*_given):
        pass

    async def into(_sarvam, _language, _person, lines, said):
        usage.note(Service.TRANSLATION, {Unit.CHARACTERS: 4})
        return {}

    monkeypatch.setattr(module, "allow", allow)
    monkeypatch.setattr("elefonto.sarvam.translate.into", into)
    monkeypatch.setattr(voice, "client", lambda: None)
    row = {"id": "1", "better_time": "शाम को", "translations": {}}
    user = store.User(7, "Meera", language="en", auth_user_id="a")
    meter = usage.begin()
    asyncio.run(module.in_their_language(user, person(), [row]))
    assert [each["user_id"] for each in meter.rows()] == [7]


def test_things_done_at_once_dont_mix_what_they_are_for():
    meter = usage.begin()

    async def one(feature):
        usage.doing(feature)
        await asyncio.sleep(0)
        usage.note(Service.PAGES, {Unit.PAGES: 1})

    async def both_():
        await asyncio.gather(one(Feature.LETTER), one(Feature.MONTH))

    asyncio.run(both_())
    assert {row["feature"] for row in meter.rows()} == {Feature.LETTER, Feature.MONTH}


# --- calls that Sarvam's agent holds


def on_the_line(house) -> list[tuple]:  # noqa: F811
    return sorted(
        (row["user_id"] or 0, row["service"], row["amount"]) for row in house.db.rows("costs")
    )


def test_a_call_to_the_number_counts_each_part_that_was_started(house):  # noqa: F811
    assert deliver(house.sarvam, finished() | {"duration": 61.0}) == 204
    owner = house.user(house.owner)["id"]
    assert on_the_line(house) == [
        (owner, Service.PHONE_AGENT, 2),
        (owner, Service.TELEPHONY, 3),
    ]
    assert {row["feature"] for row in house.db.rows("costs")} == {Feature.PHONE_LINE}


def test_a_call_without_a_word_costs_too(house):  # noqa: F811
    ask(house.sarvam, NUMBER)
    assert deliver(house.sarvam, finished(said="") | {"duration": 4}) == 204
    assert [row[1:] for row in on_the_line(house)] == [
        (Service.PHONE_AGENT, 1),
        (Service.TELEPHONY, 1),
    ]


@pytest.mark.parametrize("length", [None, "long", -3, True, [], {"a": 1}])
def test_a_strange_length_never_refuses_a_call(house, length):  # noqa: F811
    assert deliver(house.sarvam, finished() | {"duration": length}) == 204
    assert house.taken and not house.db.rows("costs")
    assert [row["kind"] for row in house.db.rows("faults")] == [faults.Fault.COSTS]


def test_a_call_that_sarvam_sends_again_is_counted_once(house, monkeypatch):  # noqa: F811
    async def nobody_knows(*_given, **_more):
        raise phone_line.WhoseLine("down")

    with monkeypatch.context() as down:
        down.setattr(module, "at_home", nobody_knows)
        assert deliver(house.sarvam, finished()) == 503
    assert not house.db.rows("costs")
    assert deliver(house.sarvam, finished()) == 204
    assert len(house.db.rows("costs")) == 2


@pytest.mark.parametrize("line", [FIRST, SHARED])
@pytest.mark.parametrize("phone", [NUMBER, "+919999999999"])
@pytest.mark.parametrize("said", ["I will ring again tomorrow", ""])
def test_a_call_delivered_twice_is_counted_once(both, line, phone, said):  # noqa: F811
    """Whoever rang, and also without a word, when nothing of the call is saved."""
    for _ in range(3):
        assert deliver(both.sarvam, finished(phone, said=said) | {"duration": 61}, line[1]) == 204
    rows = both.db.rows("costs")
    assert {row["service"]: (row["amount"], row["requests"]) for row in rows} == {
        Service.PHONE_AGENT: (2, 1),
        Service.TELEPHONY: (3, 1),
    }
    # Another call is another one.
    again = finished(phone, "another", said) | {"duration": 61}
    assert deliver(both.sarvam, again, line[1]) == 204
    assert {row["requests"] for row in both.db.rows("costs")} == {2}


@pytest.mark.parametrize("line", [FIRST, SHARED])
def test_what_shows_that_a_call_was_counted_says_nothing_about_it(both, line, monkeypatch):  # noqa: F811
    sent = finished()
    assert deliver(both.sarvam, sent, line[1]) == 204
    (row,) = (each for each in both.db.rows("usage") if each["kind"] == store.COUNTED_CALL)
    assert set(row) == {"id", "created_at", "kind", "network"}
    assert re.fullmatch("[0-9a-f]{64}", row["network"])
    via = phone_line.every_line()[line is SHARED].via
    assert incoming.id_for(sent["interaction_id"], via).hex not in row["network"]
    mark = row["network"]
    monkeypatch.setenv("CRON_SECRET", "made-up")
    for days, stays in ((6, True), (8, False)):
        row["created_at"] = ago(days=days)
        clean = {"Authorization": "Bearer made-up"}
        assert both.sarvam.get("/api/clean-up", headers=clean).status_code == 200
        found = [each for each in both.db.rows("usage") if each["kind"] == store.COUNTED_CALL]
        assert [each["network"] for each in found] == ([mark] if stays else [])


def test_a_call_that_nobody_can_look_up_is_not_counted_but_known(house, monkeypatch):  # noqa: F811
    async def down(_mark):
        raise store.StoreError("the database is down")

    monkeypatch.setattr(lines, "first_time", down)
    assert deliver(house.sarvam, finished()) == 204
    assert house.taken and not house.db.rows("costs")
    assert [row["kind"] for row in house.db.rows("faults")] == [faults.Fault.COSTS]


def test_the_shared_number_is_nobodys_until_a_call_is_somebodys(both):  # noqa: F811
    assert deliver(both.sarvam, finished("+919999999999"), SHARED[1]) == 204
    assert {row["user_id"] for row in both.db.rows("costs")} == {None}


def test_the_start_of_a_call_waits_for_nothing_new(house):  # noqa: F811
    house.db.log.clear()
    ask(house.sarvam, NUMBER, HOOK)
    house.sarvam.post("/api/line/help", content=b"{}")
    assert not [table for _, table in house.db.log if "cost" in table or "used" in table]


def test_a_phone_that_the_ai_rang_is_counted_once(monkeypatch):
    from elefonto.api import ring_out

    ended, meters = [True, False], []

    async def end(_ring, _status):
        return ended.pop(0)

    async def nothing(*_given, **_more):
        return None

    async def behind(*_given):
        return SimpleNamespace(
            id=1,
            attempt_id=None,
            user=store.User(7, "Meera", auth_user_id="a"),
            person=None,
            timed_call=None,
            comes=None,
        )

    monkeypatch.setattr(ring_out.rings, "end", end)
    monkeypatch.setattr(ring_out, "they_spoke", nothing)
    monkeypatch.setattr(ring_out, "ring_behind", behind)
    monkeypatch.setattr(module, "the_line", lambda: None)
    body = {"attempt_id": "a", "status": "connected", "duration": 16.83}

    async def body_of(_request):
        return json.dumps(body).encode()

    monkeypatch.setattr(module, "body_of", body_of)
    for _ in range(2):  # Sarvam sends it again
        meters.append(usage.begin())
        asyncio.run(ring_out.it_rang(None, BackgroundTasks()))
    assert noted(meters[0]) == {
        (Service.PHONE_AGENT, Unit.MINUTES): 1,
        (Service.TELEPHONY, Unit.PULSES): 1,
    }
    assert meters[0].user_id == 7 and meters[0].rows()[0]["feature"] == Feature.RING_OUT
    assert not meters[1].rows()


# --- in a call


def heard(seconds) -> metrics.STTMetrics:
    return metrics.STTMetrics(
        label="x", request_id="1", timestamp=0, duration=0, audio_duration=seconds, streamed=True
    )


THOUGHT = metrics.LLMMetrics(
    label="x", request_id="1", timestamp=0, duration=1, ttft=1, cancelled=False,
    completion_tokens=12, prompt_tokens=500, prompt_cached_tokens=300, total_tokens=512,
    tokens_per_second=1,
)  # fmt: skip
SAID = metrics.TTSMetrics(
    label="x", request_id="1", timestamp=0, ttfb=1, duration=1, audio_duration=2, cancelled=False,
    characters_count=40, streamed=True,
)  # fmt: skip


def test_a_real_session_tells_what_it_used():
    """With LiveKit's own objects, as `build_session` makes them."""

    async def go():
        meter = usage.begin(Feature.CALL)
        session = agent.build_session(Language.HINDI)
        session.stt.emit("metrics_collected", heard(12.5))
        session.stt.emit("metrics_collected", heard(3))
        session.llm.emit("metrics_collected", THOUGHT)
        session.tts.emit("metrics_collected", SAID)
        return meter

    meter = asyncio.run(go())
    assert noted(meter) == {
        (Service.LISTENING, Unit.SECONDS): 15.5,
        (Service.CHAT, Unit.TOKENS_IN): 200,
        (Service.CHAT, Unit.TOKENS_CACHED): 300,
        (Service.CHAT, Unit.TOKENS_OUT): 12,
        (Service.SPEECH, Unit.CHARACTERS): 40,
    }
    assert {row["feature"] for row in meter.rows()} == {Feature.CALL}


def test_live_translation_is_counted_on_both_sides():
    source = (SRC / "worker/agent.py").read_text(encoding="utf-8")
    assert "for side in (them, me):\n            count(self.meter, side.stt, side.tts)" in source


def test_a_call_saves_what_it_cost_last(call, saved, monkeypatch):  # noqa: F811
    in_a_chat(call)
    call.meter.count_for(store.User(5, "Meera", is_owner=True))
    call.meter.feature = Feature.CALL
    call.joined = agent.time.monotonic() - 90
    rows, steps = [], []

    async def add(found):
        steps.append("costs")
        rows.extend(found)

    async def write_down():
        steps.append("recap")
        usage._meter.set(call.meter)
        usage.note(Service.PRISM, {Unit.TOKENS_IN: 10})

    monkeypatch.setattr("elefonto.stores.costs.add", add)
    call.write_down = write_down
    asyncio.run(call.finish())
    assert steps == ["recap", "costs"]
    assert {row["user_id"] for row in rows} == {5}
    assert {(row["feature"], row["service"]) for row in rows} == {
        (Feature.CALL, Service.LIVEKIT),
        (Feature.RECAP, Service.PRISM),
    }
    minutes = next(row["amount"] for row in rows if row["service"] == Service.LIVEKIT)
    assert minutes == pytest.approx(1.5, abs=0.1)


def test_a_call_that_ends_badly_still_saves_its_costs(call, monkeypatch):  # noqa: F811
    rows = []

    async def add(found):
        rows.extend(found)

    async def write_down():
        raise RuntimeError

    monkeypatch.setattr("elefonto.stores.costs.add", add)
    call.joined, call.write_down = agent.time.monotonic() - 60, write_down
    with pytest.raises(RuntimeError):
        asyncio.run(call.finish())
    assert rows


def test_a_message_costs_the_caller_and_not_whoever_was_rung(world, two):
    from elefonto.worker.message import MessageCall

    one, other, *_ = two
    caller, rung = (store._user(world.user(each) | {"voices": []}) for each in (one, other))
    made = MessageCall.__new__(MessageCall)
    made.record, made.caller = SimpleNamespace(user=rung), caller
    made.meter = usage.Meter()
    made.meter.count_for(made.payer)
    assert made.meter.user_id == caller.id != rung.id
    source = (SRC / "worker/agent.py").read_text(encoding="utf-8")
    assert "MessageCall(ctx, record, person, rang.caller.user)" in source


def test_a_strange_count_in_a_call_breaks_nothing():
    """LiveKit passes a `TypeError` on to whoever told it."""
    meter, model = usage.Meter(), EventEmitter()
    costs.count(meter, model)
    model.emit("metrics_collected", THOUGHT.model_copy(update={"prompt_tokens": None}))
    assert meter.missed == 1 and not meter.rows()


def test_a_model_that_a_test_made_up_says_nothing():
    costs.count(usage.Meter(), None, object())
    costs.count(None, None)


def test_the_page_of_a_letter_is_counted_through_the_real_code(monkeypatch):
    meter = usage.Meter()
    page = JOB | {"documents": []}
    answers = ANSWERS | {"/doc-ai/v1/job/j/results": page}
    asyncio.run(letter._parse(sarvam(meter, answers), b"photo"))
    assert noted(meter) == {(Service.PAGES, Unit.PAGES): 1}


def test_scripts_note_nothing():
    for path in Path(ROOT / "scripts").glob("*.py"):
        assert "usage.begin" not in path.read_text(encoding="utf-8")
