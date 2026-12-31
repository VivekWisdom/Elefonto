"""Session settings that privacy and safety depend on, and how the worker treats speech."""

import asyncio
import time
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import aiohttp
import pytest
from livekit import api, rtc
from livekit.agents import AgentSession, StopResponse, llm, stt
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io

from elefonto import store, usage
from elefonto.core import age
from elefonto.core.flow import Event, Flow, Line, Outcome, State
from elefonto.core.language import Language
from elefonto.sarvam import prism, recap, voice
from elefonto.worker import agent

from .test_rules import person


@pytest.fixture
def saved(monkeypatch):
    """Everything the worker writes to the database, in order."""
    writes = []
    for name in (
        "stop_calls",
        "refuse_mood",
        "they_talked",
        "finish_call",
        "save_notes",
        "save_recap",
        "told",
        "recap_failed",
    ):

        async def write(*args, _name=name, **values):
            writes.append((_name, args, values))

        monkeypatch.setattr(store, name, write)
    return writes


def names(saved):
    return [name for name, *_ in saved]


@pytest.fixture
def call(saved):
    """A call with no room or models: just the parts that decide."""
    made = agent.Call.__new__(agent.Call)
    made.flow, made.last_said, made.note, made.left = Flow(), "", None, False
    made.sarvam, made.timers, made.action, made.owed = None, [], None, None
    made.disclosed, made.waits = asyncio.Event(), age.USUAL_WAITS
    made.person, made.user = person(), store.User(1, "रोहन")
    made.language, made.user_name = Language.HINDI, "रोहन"
    made.record = store.Call(uuid4(), datetime.now(UTC), made.person, made.user)
    made.memories, made.kept, made.talk = [], [], []
    made.took_back, made.companion = False, None
    made.saves, made.checks = set(), set()
    made.mood_wanted = True
    made.meter = usage.Meter()

    async def perform(_move):
        pass

    made.perform = perform
    return made


def in_a_chat(call):
    for event in (Event.OPENING_DONE, Event.THEY_ARE_FREE, Event.I_DECLINED):
        call.flow.handle(event)
    assert call.flow.state is State.COMPANION


def prism_says(monkeypatch, event):
    async def understand(*_args):
        return prism.Reading(event)

    monkeypatch.setattr(agent.prism, "understand", understand)


@pytest.mark.parametrize("language", list(Language))
def test_the_caller_is_never_muted_and_only_sarvam_models_run(monkeypatch, language):
    monkeypatch.setenv("SARVAM_API_KEY", "test")

    async def build():
        return agent.build_session(language)

    session = asyncio.run(build())
    assert session.tts._opts.target_language_code == f"{language}-IN"
    assert session.tts._opts.speaker == voice.COMPANION_VOICE[language]
    # Live listening has its own code for Odia. With the other one, nobody would be heard.
    heard_as = "or-IN" if language == "od" else f"{language}-IN"
    assert session.stt._opts.language == heard_as
    found = session.options
    assert found.interruption["discard_audio_if_uninterruptible"] is False
    assert found.interruption["mode"] == "vad"
    assert found.aec_warmup_duration is None


def test_stop_said_over_the_opening_waits_for_the_disclosure_then_blocks(call, saved, monkeypatch):
    prism_says(monkeypatch, Event.STOP)

    async def scenario():
        check = asyncio.create_task(call.heard("फिर कभी फ़ोन मत करना", over_line=True))
        await asyncio.sleep(0)
        assert not check.done()
        call.dispatch(Event.OPENING_DONE)
        call.disclosed.set()
        await check
        await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert call.flow.state is State.ENDED
    assert names(saved) == ["stop_calls"]


def test_hello_over_the_opening_is_not_taken_as_a_yes(call, monkeypatch):
    prism_says(monkeypatch, Event.THEY_ARE_FREE)

    async def scenario():
        check = asyncio.create_task(call.heard("हाँ, हेलो?", over_line=True))
        await asyncio.sleep(0)
        call.dispatch(Event.OPENING_DONE)
        call.disclosed.set()
        await check

    asyncio.run(scenario())
    assert call.flow.state is State.CHECKING_THEM


@pytest.mark.parametrize("quiet", [True, False])
def test_a_turn_without_a_reply_is_still_remembered(quiet):
    """LiveKit drops these turns, which would make her ask the same thing again."""

    class FakeCall:
        turns: list[str] = []  # noqa: RUF012
        took_back = False

        async def check(self, _said):
            return quiet

    async def scenario():
        companion = agent.Companion(FakeCall(), "instructions")
        said = llm.ChatMessage(role="user", content=["मैं किसी रोहन को नहीं जानती"])
        if quiet:
            with pytest.raises(StopResponse):
                await companion.on_user_turn_completed(None, new_message=said)
        else:  # LiveKit adds the turn itself when it replies
            await companion.on_user_turn_completed(None, new_message=said)
        return [item.text_content for item in companion.chat_ctx.items if item.role == "user"]

    assert asyncio.run(scenario()) == (["मैं किसी रोहन को नहीं जानती"] if quiet else [])


@pytest.mark.parametrize(
    ("scores", "marked"), [((0.9, 0.1), [("told", (1, [7]))]), ((0.1, 0.1), []), (None, [])]
)
def test_what_she_told_is_marked_and_only_that(call, saved, monkeypatch, scores, marked):
    """Even when the call ended without a recap, such as after a stop."""
    asked = []

    async def ask_safely(_seconds, _sarvam, _questions, state):
        asked.append(state)
        return scores and {f"note_{n}": {"noul": score} for n, score in enumerate(scores, 1)}

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    call.kept = [store.Allowed(7, "The goat ate my homework"), store.Allowed(8, "Her old song")]
    call.talk = [recap.Turn(True, "a secret"), recap.Turn(False, "Rohan told me about a goat")]
    call.flow.outcome = Outcome.STOPPED
    asyncio.run(call.finish())
    assert [(name, args) for name, args, _ in saved if name == "told"] == marked
    assert asked[0]["assistant_said"] == "Rohan told me about a goat"  # not what they said


@pytest.mark.parametrize(("relation", "told"), [("mother", True), ("", False)])
def test_the_companion_knows_the_time_only_where_the_zone_is_known(call, relation, told):
    call.kept, call.took_back = [], False
    call.person = replace(call.person, relation=relation)
    assert ("Now it is" in call.instructions()) is told


class NeverAsked(llm.LLM):
    def chat(self, **_request):
        raise AssertionError("nothing should be generated here")


@pytest.mark.parametrize("knows", [True, False])
def test_a_stranger_never_hears_what_the_user_kept(call, monkeypatch, knows):
    """In a real session: the reply to this very turn, and one LiveKit began early, lose it too."""
    prism_says(monkeypatch, None)

    async def knows_user(*_args):
        return knows

    monkeypatch.setattr(agent.prism, "knows_user", knows_user)
    call.kept, call.took_back = [store.Allowed(7, "The goat ate my homework")], False

    async def scenario():
        call.companion = agent.Companion(call, call.instructions())
        call.turns = []
        call.session = AgentSession(llm=NeverAsked())
        await call.session.start(agent=call.companion, record=False)
        call.flow.state = State.COMPANION
        call.disclosed.set()
        begun = call.companion.chat_ctx.copy()
        now = call.companion.chat_ctx.copy()
        assert "goat" in str(begun.to_dict())
        said = llm.ChatMessage(role="user", content=["मैं किसी रोहन को नहीं जानती"])
        await call.companion.on_user_turn_completed(now, new_message=said)
        texts = [item.text_content for item in now.items if item.type == "message"]
        later = [i.text_content for i in call.companion.chat_ctx.items if i.type == "message"]
        await call.session.aclose()
        return begun.is_equivalent(now), "goat" in str(texts), "goat" in str(later)

    # `is_equivalent` is how LiveKit decides whether to use the reply it began.
    assert asyncio.run(scenario()) == (knows, knows, knows)


@pytest.mark.parametrize(
    ("unfinished", "user_state", "replies_now"),
    [(False, "listening", True), (True, "listening", False), (False, "speaking", False)],
)
def test_she_waits_when_they_have_more_to_say(
    call, monkeypatch, unfinished, user_state, replies_now
):
    async def understand(*_args):
        return prism.Reading(None, unfinished)

    monkeypatch.setattr(agent.prism, "understand", understand)
    call.waits = replace(age.USUAL_WAITS, mid_sentence=0.05)
    replies = []
    call.session = SimpleNamespace(
        user_state=user_state,
        agent_state="listening",
        generate_reply=lambda **_: replies.append(1),
    )
    call.flow.state = State.COMPANION

    async def scenario():
        call.disclosed.set()
        assert await call.heard("कल मैं बाज़ार गई थी और") is not replies_now
        assert replies == []
        call.session.user_state = "listening"
        await asyncio.sleep(0.3)

    asyncio.run(scenario())
    assert len(replies) == (0 if replies_now else 1)  # never silent, never twice


def test_a_stop_request_is_saved_again_until_the_database_answers(call, monkeypatch):
    tries = []

    async def flaky(_person_id):
        tries.append(1)
        if len(tries) < 3:
            raise store.StoreError("no answer")

    async def no_wait(_seconds):
        pass

    monkeypatch.setattr(store, "stop_calls", flaky)
    monkeypatch.setattr(agent.asyncio, "sleep", no_wait)

    async def scenario():
        call.dispatch(Event.STOP)
        await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert len(tries) == 3


def finish(call, outcome, *, said=("आज मंदिर गई थी",)):
    call.flow.state, call.flow.outcome = State.ENDED, outcome
    call.talk = [agent.recap.Turn(True, line) for line in said]
    asyncio.run(call.finish())


@pytest.fixture
def recap_writer(monkeypatch):
    talks = []

    async def write(_sarvam, talk):
        talks.append(talk)
        return agent.recap.Recap()

    monkeypatch.setattr(agent.recap, "write", write)
    return talks


def test_after_a_chat_the_recap_is_saved_and_the_words_are_dropped(call, saved, recap_writer):
    finish(call, Outcome.COMPANION)
    assert names(saved) == ["finish_call", "save_notes", "save_recap"]
    assert len(recap_writer) == 1
    assert call.talk == []


@pytest.mark.parametrize(
    ("event", "outcome", "counts"),
    [
        (Event.WANTS_TO_GO, Outcome.COMPANION, True),
        (Event.SERVICE_ERROR, Outcome.FAILED, True),  # over "something went wrong"
        (Event.I_JOINED, Outcome.CONNECTED, True),  # still being written down as the user came
        (Event.STOP, Outcome.STOPPED, False),
    ],
)
def test_what_they_say_as_the_chat_ends_still_counts_for_the_recap(
    call, monkeypatch, event, outcome, counts
):
    """ "Don't tell him any of this" is easily the last thing someone says."""
    asked = []

    async def understand(_sarvam, state, *_args):
        asked.append(state)
        return prism.Reading(None, refuses_mood=True)

    monkeypatch.setattr(agent.prism, "understand", understand)
    call.session = SimpleNamespace(user_state="listening", agent_state="speaking")
    in_a_chat(call)
    call.flow.handle(event)
    assert call.flow.outcome is outcome

    async def scenario():
        call.disclosed.set()
        await call.heard("रोहन को इनमें से कुछ मत बताना")
        await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert [turn.text for turn in call.talk] == (["रोहन को इनमें से कुछ मत बताना"] if counts else [])
    assert asked == [State.ENDED]  # there Prism is still asked whether they refuse the mood note
    assert not call.mood_wanted


@pytest.mark.parametrize("event", [Event.SERVICE_ERROR, Event.WRONG_PERSON])
def test_without_a_chat_nothing_said_at_the_end_is_kept(call, monkeypatch, event):
    prism_says(monkeypatch, None)
    call.session = SimpleNamespace(user_state="listening", agent_state="speaking")
    call.flow.handle(Event.OPENING_DONE)
    call.flow.handle(event)

    async def scenario():
        call.disclosed.set()
        await call.heard("अच्छा, कोई बात नहीं")

    asyncio.run(scenario())
    assert call.talk == []


def test_the_recap_waits_for_the_last_words_to_be_read(call, saved, recap_writer, monkeypatch):
    async def understand(*_args):
        await asyncio.sleep(0.05)
        return prism.Reading(None, refuses_mood=True)

    monkeypatch.setattr(agent.prism, "understand", understand)
    call.session = SimpleNamespace(user_state="listening", agent_state="speaking")
    in_a_chat(call)
    call.flow.handle(Event.I_JOINED)

    async def scenario():
        call.disclosed.set()
        call.check("उसे मत बताना कि मैं कैसी हूँ")
        await asyncio.sleep(0)
        await call.finish()

    asyncio.run(scenario())
    assert [talk.mood for talk in recap_writer] == [False]


class Sound:
    """The sound of a call: who is there, and when they speak, in seconds from now."""

    def __init__(self, call, speaks: list[tuple[float, float]], *, hangs_up: float = 99) -> None:
        self.call, self.speaks, self.hangs_up = call, speaks, hangs_up
        self.began = time.monotonic()
        self.input = SimpleNamespace(set_audio_enabled=lambda _on: None)
        self.agent_state = "listening"
        call.session = self
        call.ctx = SimpleNamespace(room=self)

    @property
    def now(self) -> float:
        return time.monotonic() - self.began

    @property
    def remote_participants(self) -> dict:
        return {agent.RELATIVE: object()} if self.now < self.hangs_up else {}

    @property
    def user_state(self) -> str:
        spoken = any(start <= self.now < end for start, end in self.speaks)
        return "speaking" if spoken else "listening"

    async def commit_user_turn(self, **_values) -> str:
        return "रोहन को मत बताना"


@pytest.mark.parametrize(
    ("speaks", "at_least"),
    [
        ([], 0.5),  # nothing more, so it goes
        ([(0.2, 0.9)], 0.9),  # begun just after our line
        ([(0, 0.1), (0.4, 0.9)], 0.9),  # and again after a breath
        ([(0, 9)], 1.2),  # but not for ever
    ],
)
def test_the_goodbye_waits_for_a_request_that_comes_just_after_it(
    call, monkeypatch, speaks, at_least
):
    monkeypatch.setattr(agent, "LAST_WORDS_SECONDS", 1.2)

    async def scenario():
        line = Sound(call, speaks)
        await call.catch_last_words()
        return line.now

    assert at_least <= asyncio.run(scenario()) < 5


def test_what_they_say_and_hang_up_on_after_the_goodbye_is_read(call, monkeypatch):
    prism_says(monkeypatch, None)
    in_a_chat(call)
    call.flow.handle(Event.WANTS_TO_GO)

    async def scenario():
        call.disclosed.set()
        Sound(call, [(0.05, 9)], hangs_up=0.2)
        await call.catch_last_words()

    asyncio.run(scenario())
    assert [turn.text for turn in call.talk] == ["रोहन को मत बताना"]


@pytest.mark.parametrize(
    ("speaks", "at_least", "at_most"),
    [
        ([(0.2, 3)], 0.5, 1.5),  # begun after the line
        ([(0, 0.7)], 1.1, 2.5),  # a sentence already begun over it may end, as before
        ([(0, 0.2), (0.5, 3)], 0.6, 1.7),
    ],
)
def test_after_the_112_line_nobody_waits_for_what_they_begin_to_say(
    call, speaks, at_least, at_most
):
    """The user can come in only after that."""
    call.flow.state, call.flow.outcome = State.ENDED, Outcome.EMERGENCY

    async def scenario():
        line = Sound(call, speaks)
        await call.catch_last_words()
        return line.now

    assert at_least <= asyncio.run(scenario()) < at_most


class EarStream(stt.RecognizeStream):
    """Like Saaras: words come only once it has heard half a second of silence."""

    async def _run(self):
        speaking, quiet = False, 0.0
        async for frame in self._input_ch:
            if not isinstance(frame, rtc.AudioFrame):
                continue
            if any(bytes(frame.data)):
                quiet = 0.0
                if not speaking:
                    self._event_ch.send_nowait(stt.SpeechEvent(stt.SpeechEventType.START_OF_SPEECH))
                speaking = True
            elif speaking:
                quiet += frame.duration
                if quiet >= 0.5:
                    speaking = False
                    words = [stt.SpeechData(language="hi", text="रोहन को मत बताना")]
                    final = stt.SpeechEventType.FINAL_TRANSCRIPT
                    self._event_ch.send_nowait(stt.SpeechEvent(final, alternatives=words))
                    self._event_ch.send_nowait(stt.SpeechEvent(stt.SpeechEventType.END_OF_SPEECH))


class Ear(stt.STT):
    def __init__(self):
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False))

    async def _recognize_impl(self, *_args, **_values):
        raise NotImplementedError

    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return EarStream(stt=self, conn_options=conn_options)


class Mic(io.AudioInput):
    """Someone who speaks without a pause, or says nothing."""

    def __init__(self, speaks: bool) -> None:
        super().__init__(label="mic")
        self.sound = (b"\x10\x10" if speaks else b"\0\0") * 320

    async def __anext__(self):
        await asyncio.sleep(0.02)
        return rtc.AudioFrame(self.sound, 16000, 1, 320)


@pytest.mark.parametrize("translates", [False, True])
@pytest.mark.parametrize("speaks", [True, False])
def test_half_a_sentence_counts_when_the_user_comes_in(call, monkeypatch, translates, speaks):
    """With LiveKit's own session: the AI stops hearing at that moment, so no silence ever ends
    their turn. LiveKit adds some while the session closes, and that must stay so."""
    prism_says(monkeypatch, None)
    monkeypatch.setattr(agent, "Interpreter", FakeInterpreter)
    call.flow = Flow(translate=translates)
    call.perform = agent.Call.perform.__get__(call)
    call.interpreter, call.interpreter_lines, call.turns = None, [], []
    call.interpreter_clips = {Line.SAY_AGAIN: {}, Line.TRANSLATING: {}}
    call.pace, call.watcher = 1.0, None
    in_a_chat(call)

    async def nothing(*_args, **_values):
        pass

    monkeypatch.setattr(call, "publish", nothing, raising=False)
    monkeypatch.setattr(call, "play", nothing, raising=False)
    people = SimpleNamespace(remote_participants={agent.RELATIVE: object()})
    call.ctx = SimpleNamespace(room=people, shutdown=lambda reason: None)

    async def scenario():
        call.disclosed.set()
        call.session = AgentSession(
            stt=Ear(),
            vad=None,
            turn_handling={"turn_detection": "stt", "interruption": {"mode": "vad"}},
            aec_warmup_duration=None,
            user_away_timeout=None,
        )
        call.session.on("conversation_item_added", call.on_item)
        call.session.input.audio = Mic(speaks)
        await call.session.start(agent=agent.Companion(call, "x"), record=False)
        await asyncio.sleep(0.3)
        assert call.session.user_state == ("speaking" if speaks else "listening")
        call.dispatch(Event.I_JOINED)
        assert call.session.user_state == "listening"  # so nobody can ask for it afterwards
        await call.action
        if translates:
            await call.closing
        for timer in call.timers:
            timer.cancel()
        await asyncio.gather(*call.checks)

    asyncio.run(scenario())
    assert [turn.text for turn in call.talk] == (["रोहन को मत बताना"] if speaks else [])


class FakeInterpreter:
    def __init__(self, *_args) -> None:
        pass

    async def start(self) -> None:
        pass

    async def say(self, _clips) -> None:
        pass

    def begin(self) -> None:
        pass


@pytest.mark.parametrize("outcome", [Outcome.STOPPED, Outcome.EMERGENCY, Outcome.NO_ANSWER])
def test_no_recap_after_a_stop_or_an_emergency(call, saved, recap_writer, outcome):
    finish(call, outcome)
    assert names(saved) == ["finish_call"]


def test_talking_to_each_other_is_marked(call, saved, recap_writer):
    finish(call, Outcome.CONNECTED, said=())
    assert set(names(saved)) == {"finish_call", "they_talked"}


@pytest.mark.parametrize("wanted", [True, False])
def test_mood_is_scored_only_if_it_may_be(call, recap_writer, wanted):
    call.mood_wanted = wanted
    finish(call, Outcome.COMPANION)
    assert recap_writer[0].mood is wanted


@pytest.mark.parametrize(
    ("changes", "noted"),
    [
        ({}, True),
        ({"linked_user_id": 2}, False),  # the invite was made before it spoke of it
        ({"linked_user_id": 2, "mood_told_at": "2026-12-29T10:00:00+05:30"}, True),
        ({"mood_enabled": False}, False),
    ],
)
def test_a_call_notes_the_mood_only_of_someone_who_was_told(monkeypatch, changes, noted):
    monkeypatch.setattr(agent, "build_session", lambda *_: None)
    monkeypatch.setattr(agent.voice, "client", lambda: None)

    async def make():
        record = store.Call(uuid4(), datetime.now(UTC), person(**changes), store.User(1, "रोहन"))
        return agent.Call(SimpleNamespace(), record, [], [])

    assert asyncio.run(make()).mood_wanted is noted


@pytest.mark.parametrize("wanted", [True, False])
def test_refusing_the_mood_note_turns_it_off(call, saved, monkeypatch, wanted):
    """Also when none would be noted this time: a later call might."""
    call.mood_wanted = wanted

    async def understand(*_args):
        return prism.Reading(None, refuses_mood=True)

    monkeypatch.setattr(agent.prism, "understand", understand)
    call.session = SimpleNamespace(user_state="listening", agent_state="listening")
    call.flow.state = State.COMPANION

    async def scenario():
        call.disclosed.set()
        await call.heard("मेरा मूड कैसा है ये मत बताना")
        await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert not call.mood_wanted
    assert names(saved) == ["refuse_mood"]


@pytest.mark.parametrize(("language", "says"), [("hi", "रोहन"), ("en", "Rohan"), ("bn", "রোহন")])
def test_the_call_follows_the_persons_language(monkeypatch, language, says):
    """The made-up user name is written as the call's language writes it. A real one isn't touched."""
    monkeypatch.setattr(agent, "build_session", lambda chosen, *_: chosen)
    monkeypatch.setattr(agent.voice, "client", lambda: None)
    them = person(language=language)

    async def make(name):
        user = store.User(1, name)
        return agent.Call(None, store.Call(uuid4(), datetime.now(UTC), them, user), [], [])

    made = asyncio.run(make("रोहन"))
    assert (made.session, made.user_name) == (language, says)
    assert asyncio.run(make("शीला")).user_name == "शीला"


@pytest.mark.parametrize("trouble", ["hangs", "drops", "refuses"])
def test_the_opening_plays_even_if_the_status_cannot_be_shown(call, monkeypatch, trouble):
    """Otherwise the person hears silence. The same goes for the line that says to call 112."""
    monkeypatch.setattr(agent, "PUBLISH_SECONDS", 0.01)
    tries, played = [], []

    async def update(_request):
        tries.append(trouble)
        if trouble == "hangs":
            await asyncio.sleep(60)
        raise (
            aiohttp.ClientError
            if trouble == "drops"
            else api.ServerError("internal", "x", status=500)
        )

    async def play(line):
        played.append(line)

    room = SimpleNamespace(update_room_metadata=update)
    job = SimpleNamespace(room=SimpleNamespace(name="call-x"))
    call.ctx = SimpleNamespace(api=SimpleNamespace(room=room), job=job)
    call.play = play
    asyncio.run(call.open())
    assert played == [Line.OPENING] and len(tries) == agent.PUBLISH_TRIES
    assert call.flow.state is State.CHECKING_THEM


def test_if_the_opening_cannot_play_the_call_ends_and_nothing_is_asked(call):
    async def publish(_status):
        pass

    async def play(_line):
        raise TimeoutError

    call.publish, call.play = publish, play
    asyncio.run(call.open())
    assert (call.flow.state, call.flow.outcome) == (State.ENDED, Outcome.FAILED)


@pytest.mark.parametrize("event", [Event.I_DECLINED, Event.I_TIMED_OUT])
@pytest.mark.parametrize("adult", [True, False])
def test_nobody_under_18_ever_chats_with_the_companion(monkeypatch, adult, event):
    monkeypatch.setenv("SARVAM_API_KEY", "x")

    async def make():
        them = person(is_adult=adult)
        record = store.Call(uuid4(), datetime.now(UTC), them, store.User(1, "रोहन"))
        return agent.Call(None, record, [], [])

    made = asyncio.run(make())
    for step in (Event.OPENING_DONE, Event.THEY_ARE_FREE):
        made.flow.handle(step)
    move = made.flow.handle(event)
    if adult:
        assert move.state is State.COMPANION
    else:
        assert (move.state, move.line, move.outcome) == (
            State.ENDED,
            Line.CANT_COME,
            Outcome.MISSED,
        )


@pytest.mark.parametrize("slower", [True, False])
@pytest.mark.parametrize("longer", [True, False])
def test_the_two_switches_reach_the_voice_and_the_listening(monkeypatch, slower, longer):
    monkeypatch.setenv("SARVAM_API_KEY", "x")

    async def make():
        them = person(speak_slower=slower, wait_longer=longer)
        record = store.Call(uuid4(), datetime.now(UTC), them, store.User(1, "रोहन"))
        return agent.Call(None, record, [], [])

    made = asyncio.run(make())
    assert made.session.tts._opts.pace == made.pace == (0.85 if slower else 1.0)
    heard = made.session.stt._opts.vad_min_silence_ms
    assert heard == made.waits.end_of_turn_ms == (900 if longer else 500)


# --- notifications


@pytest.fixture
def told(monkeypatch):
    kinds = []

    async def tell(user, note):
        kinds.append((user.id, note.kind, note.person.id))
        return True

    monkeypatch.setattr(agent.notify, "tell", tell)
    return kinds


def test_the_user_is_told_of_an_emergency_while_the_call_goes_on(call, told):
    async def scenario():
        call.flow.state = State.COMPANION
        assert call.dispatch(Event.EMERGENCY)
        await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert told == [(1, "emergency", call.person.id)]


@pytest.mark.usefixtures("no_database")
@pytest.mark.parametrize(
    ("outcome", "note", "kinds"),
    [
        (Outcome.COMPANION, None, ["chatted"]),
        (Outcome.BUSY, "शाम को", ["asked"]),
        (Outcome.BUSY, None, []),
        (Outcome.CONNECTED, None, []),  # the two just talked
        (Outcome.STOPPED, None, []),  # they asked for no more calls: nothing to act on
        (Outcome.FAILED, None, []),
    ],
)
def test_the_user_is_told_how_a_call_ended_only_when_it_helps(
    call, saved, told, recap_writer, monkeypatch, outcome, note, kinds
):
    async def no_time(*_):
        return None

    monkeypatch.setattr(agent.recap, "when_to_call", no_time)
    call.note = note
    finish(call, outcome)
    assert [kind for _, kind, _ in told] == kinds


@pytest.mark.parametrize("event", [Event.STOP, Event.EMERGENCY])
def test_what_they_said_over_the_opening_counts_when_they_hang_up_then(
    call, saved, monkeypatch, event
):
    prism_says(monkeypatch, event)
    told = []
    call.tell = lambda kind, **_: told.append(kind)

    async def endless(*_args, **_named):
        await asyncio.Event().wait()

    async def publish(*_args):
        pass

    call.play, call.publish = endless, publish

    async def scenario():
        call.action = asyncio.create_task(call.open())
        await asyncio.sleep(0.01)
        check = asyncio.create_task(call.heard("फिर कभी फ़ोन मत करना", over_line=True))
        await asyncio.sleep(0.01)
        call.dispatch(Event.HUNG_UP)
        await asyncio.wait_for(check, 1)
        if call.saves:
            await asyncio.wait(call.saves)

    asyncio.run(scenario())
    assert names(saved).count("stop_calls") == (event is Event.STOP)
    assert len(told) == (event is Event.EMERGENCY)
