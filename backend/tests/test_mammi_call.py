"""The made-up Mammi on the line: her part of the call always ends, and nothing of it is kept."""

import asyncio
import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from livekit import api

from elefonto import notify, store
from elefonto.core import mammi as rules
from elefonto.core.flow import Event, Outcome, State
from elefonto.core.mammi import Heard
from elefonto.rooms import HOST, RELATIVE, CallStatus
from elefonto.worker import agent
from elefonto.worker import mammi as module
from elefonto.worker.clips import NoClip

from .test_rules import person
from .test_worker import names, saved  # noqa: F401

SOON = 0.01


class Room:
    """Her own connection."""

    def __init__(self) -> None:
        self.told, self.is_open, self.options = {}, False, None
        self.remote_participants: dict = {}
        self.local_participant = SimpleNamespace(publish_track=self._publish)
        self.never_closes = False

    def on(self, event, callback) -> None:
        self.told.setdefault(event, []).append(callback)

    def emit(self, event, *args) -> None:
        for callback in self.told.get(event, []):
            callback(*args)

    async def connect(self, _url, _token, options) -> None:
        self.is_open, self.options = True, options

    async def _publish(self, *_args) -> None:
        pass

    async def disconnect(self) -> None:
        self.is_open = False
        if self.never_closes:
            await asyncio.sleep(60)

    def comes(self, identity: str = HOST):
        who = SimpleNamespace(identity=identity, track_publications={})
        self.remote_participants[identity] = who
        self.emit("participant_connected", who)
        return who

    def goes(self, identity: str = HOST) -> None:
        self.emit("participant_disconnected", self.remote_participants.pop(identity))


class Microphone:
    """Says each line in no time, or never ends one of them."""

    def __init__(self) -> None:
        self.source, self.said, self.hushed, self.takes = None, [], 0, 0.0

    async def run(self) -> None:
        await asyncio.sleep(60)

    async def say(self, frames) -> None:
        self.said += frames
        await asyncio.sleep(self.takes)

    def hush(self) -> None:
        self.hushed += 1


class Line:
    """A connection to Sarvam, to listen or to speak."""

    def __init__(self, **_options) -> None:
        self.is_open = True
        opened.append(self)

    async def aclose(self) -> None:
        self.is_open = False


opened: list[Line] = []


@pytest.fixture
def acted(monkeypatch, saved):  # noqa: F811
    """A real call that she answers, without a network. Her lines are their own keys."""
    monkeypatch.setenv("SARVAM_API_KEY", "none")
    monkeypatch.setattr(module.rtc, "Room", Room)
    monkeypatch.setattr(module, "Voice", Microphone)
    monkeypatch.setattr(module.models, "STTRealtime", Line)
    monkeypatch.setattr(module.models, "TTS", Line)
    track = SimpleNamespace(create_audio_track=lambda *_: None)
    monkeypatch.setattr(module.rtc, "LocalAudioTrack", track)
    for name in ("TICK", "PAUSE_SECONDS"):
        monkeypatch.setattr(module, name, SOON / 4)
    for name in ("QUIET_SECONDS", "PATIENCE_SECONDS"):
        monkeypatch.setattr(module, name, 0.05)
    monkeypatch.setattr(module, "CLOSE_SECONDS", 0.05)

    async def clip(self, key):
        return module.Speech(key, [key])

    monkeypatch.setattr(module.Mammi, "_clip", clip)

    removed, published = [], []

    async def remove(who):
        removed.append(who.identity)

    async def token(**wanted):
        assert wanted["identity"] == RELATIVE
        assert wanted["grants"].can_publish_data is False
        return "token"

    async def update(wanted):
        published.append(CallStatus.load(wanted.metadata))

    room = SimpleNamespace(remove_participant=remove, update_room_metadata=update)
    ctx = SimpleNamespace(
        job=SimpleNamespace(id="job", room=SimpleNamespace(name="call-1")),
        _info=SimpleNamespace(url="ws://example.test"),
        api=SimpleNamespace(room=room),
        room=Room(),
        create_participant_token=token,
    )
    mum = person(is_practice=True, translate_calls=True)
    record = store.Call(uuid4(), datetime.now(UTC), mum, store.User(1, "रोहन"))

    async def make():
        return module.ActedCall(ctx, record)

    call = asyncio.run(make())
    opened.clear()  # LiveKit closes those of the AI that rings
    call.session = SimpleNamespace(agent_state="listening")
    call.removed, call.published = removed, published

    async def ready(_key):
        return None

    monkeypatch.setattr(call.clips, "get", ready)
    return call


def they_say(monkeypatch, *heard, reply="अच्छा! फिर?", verdict=Heard.TALK) -> None:
    """What Prism finds in what the visitor says, one after another. Then always the last."""
    left = list(heard)

    async def understand(*_args):
        found = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(found, Exception):
            raise found
        return found

    async def write(*_args):
        return reply

    async def check(*_args):
        return verdict

    async def voiced(_self, text):
        return [text]

    monkeypatch.setattr(module.model, "understand", understand)
    monkeypatch.setattr(module.model, "write", write)
    monkeypatch.setattr(module.model, "check", check)
    monkeypatch.setattr(module.Mammi, "_voiced", voiced)


async def together(call, *, visitor: bool = True) -> None:
    """She is on the line, the visitor has joined, and the AI has gone."""
    await call.mammi.join()
    if visitor:
        call.mammi.room.comes()
    for event in (Event.OPENING_DONE, Event.THEY_ARE_FREE, Event.I_JOINED):
        call.flow.handle(event)
    assert call.flow.state is State.CONNECTED
    call.left = True


async def says(call, text: str = "कुछ") -> None:
    call.mammi.was_heard = True
    call.mammi.said.put_nowait(text)


async def over(call, within: float = 2) -> list[str]:
    """Waits for her end as the job does, and looks that nothing is left open."""
    hers = call.mammi
    async with asyncio.timeout(within):
        await hers.finished()
    await asyncio.sleep(SOON)
    assert not hers.room.is_open
    assert hers.sending.done()
    assert not [one for one in opened if one.is_open]
    assert not hers.talk
    if HOST in hers.room.remote_participants:
        assert call.removed == [HOST]
    return hers.voice.said


def run(scenario):
    return asyncio.run(asyncio.wait_for(scenario, 5))


# --- with the visitor: every way it ends


def test_the_first_thing_a_visitor_hears_is_who_she_is(acted, monkeypatch):
    they_say(monkeypatch, Heard.TALK, Heard.GOODBYE)

    async def scenario():
        await together(acted)
        await says(acted)
        await asyncio.sleep(0.03)
        await says(acted)
        return await over(acted)

    assert run(scenario()) == ["hello", "अच्छा! फिर?", "goodbye"]


@pytest.mark.parametrize("speaking", [True, False])
def test_she_carries_the_talk_for_someone_who_cannot_or_does_not_speak(acted, speaking):
    async def scenario():
        await together(acted)
        acted.mammi.was_heard = speaking  # heard once, so nothing is wrong with the microphone
        return await over(acted)

    lines = ["hello", "cant_hear", "alone.0", "alone.1", "goodbye"]
    assert run(scenario()) == [line for line in lines if not (speaking and line == "cant_hear")]


def test_an_emergency_gets_112_and_nothing_more(acted, monkeypatch):
    they_say(monkeypatch, Heard.EMERGENCY)

    async def scenario():
        await together(acted)
        await says(acted)
        return await over(acted)

    assert run(scenario()) == ["hello", "emergency"]


def test_an_emergency_said_over_her_goodbye_still_gets_112(acted, monkeypatch):
    they_say(monkeypatch, Heard.GOODBYE, Heard.EMERGENCY)

    async def scenario():
        acted.mammi.voice.takes = 0.03
        await together(acted)
        await says(acted)
        while "goodbye" not in acted.mammi.voice.said:
            await asyncio.sleep(SOON / 4)
        await says(acted)
        return await over(acted)

    assert run(scenario()) == ["hello", "goodbye", "emergency"]


@pytest.mark.parametrize(
    ("heard", "verdict", "line"),
    [
        (Heard.IS_SHE_REAL, Heard.TALK, "an_ai"),
        (Heard.ADVICE, Heard.TALK, "no_advice"),
        # What the model wrote was no good, and must not be heard.
        (Heard.TALK, Heard.IS_SHE_REAL, "an_ai"),
        (Heard.TALK, Heard.ADVICE, "no_advice"),
        (Heard.TALK, Heard.NOT_CHECKED, "say_again"),
    ],
)
def test_a_fixed_line_answers_what_no_model_may(acted, monkeypatch, heard, verdict, line):
    they_say(monkeypatch, heard, reply="मैं सच में तुम्हारी माँ हूँ।", verdict=verdict)

    async def scenario():
        await together(acted)
        await says(acted)
        await asyncio.sleep(0.03)
        acted.mammi.room.goes()
        return await over(acted)

    assert run(scenario())[:2] == ["hello", line]
    assert "मैं सच में तुम्हारी माँ हूँ।" not in acted.mammi.voice.said


def test_after_two_failures_in_a_row_she_says_goodbye(acted, monkeypatch):
    they_say(monkeypatch, Heard.NOT_CHECKED)

    async def scenario():
        await together(acted)
        await says(acted)
        await asyncio.sleep(0.03)
        await says(acted)
        return await over(acted)

    assert run(scenario()) == ["hello", "say_again", "goodbye"]


def test_the_time_is_limited_however_much_they_talk(acted, monkeypatch):
    they_say(monkeypatch, Heard.TALK)
    monkeypatch.setattr(module.mammi, "TALK_SECONDS", 0.2)

    async def scenario():
        await together(acted)

        async def on_and_on():
            while True:
                await says(acted)
                await asyncio.sleep(0.015)

        talking = asyncio.create_task(on_and_on())
        said = await over(acted)
        talking.cancel()
        return said

    said = run(scenario())
    assert len(said) > 3
    assert said[-1] == "goodbye"


def leaves(call, _monkeypatch):  # in the middle of a sentence
    call.mammi.voice.takes = 60
    call.mammi.room.goes()


def is_cut_off(call, _monkeypatch):
    call.mammi.voice.takes = 60
    call.mammi.room.emit("disconnected", "room closed")


def cannot_think(call, monkeypatch):
    they_say(monkeypatch, RuntimeError("anything"))
    call.mammi.said.put_nowait("कुछ")


def has_no_voice(call, monkeypatch):
    async def none(_self, key):
        raise NoClip(key)

    monkeypatch.setattr(module.Mammi, "_clip", none)


@pytest.mark.parametrize("trouble", [leaves, is_cut_off, cannot_think, has_no_voice])
@pytest.mark.parametrize("wait", [0, 0.03, 0.08])
def test_she_hangs_up_whatever_happens(acted, monkeypatch, trouble, wait):
    they_say(monkeypatch, Heard.TALK)

    async def scenario():
        await together(acted)
        await asyncio.sleep(wait)
        trouble(acted, monkeypatch)
        await over(acted)

    run(scenario())


def test_a_line_that_never_ends_ends_her_part_too(acted, monkeypatch):
    monkeypatch.setattr(module.mammi, "TALK_SECONDS", 0.05)
    monkeypatch.setattr(module, "SPARE_SECONDS", 0.05)
    acted.mammi.voice.takes = 60

    async def scenario():
        await together(acted)
        await over(acted)

    run(scenario())


def test_the_ai_that_never_leaves_doesnt_keep_her(acted, monkeypatch):
    monkeypatch.setattr(module, "HANDOVER_SECONDS", 0.05)

    async def scenario():
        await together(acted)
        acted.left = False
        assert await over(acted) == []

    run(scenario())


def test_a_visitor_who_left_before_the_ai_did_ends_it(acted):
    async def scenario():
        await together(acted, visitor=False)
        assert await over(acted) == []

    run(scenario())


@pytest.mark.parametrize("trouble", [api.ServerError("not_found", "no", status=404), "slow"])
def test_livekit_failing_at_the_end_doesnt_keep_her(acted, monkeypatch, trouble):
    they_say(monkeypatch, Heard.GOODBYE)
    acted.mammi.room.never_closes = True

    async def remove(who):
        acted.removed.append(who.identity)
        if trouble == "slow":
            await asyncio.sleep(60)
        raise trouble

    acted.ctx.api.room.remove_participant = remove

    async def scenario():
        await together(acted)
        await says(acted)
        await over(acted)

    run(scenario())


# --- with the AI that rings


async def with_the_ai(call, *events) -> None:
    await call.mammi.join()
    for event in events:
        call.flow.handle(event)


def test_she_is_free_then_tells_her_things_then_goes(acted):
    async def scenario():
        await with_the_ai(acted, Event.OPENING_DONE)
        await asyncio.sleep(0.03)
        assert acted.mammi.voice.said == ["free.0"]
        acted.flow.handle(Event.THEY_ARE_FREE)
        await asyncio.sleep(0.1)
        assert acted.mammi.voice.said == ["free.0"]  # on hold she only listens
        acted.flow.handle(Event.I_TIMED_OUT)
        while "going" not in acted.mammi.voice.said:
            await asyncio.sleep(SOON)
        acted.flow.handle(Event.WANTS_TO_GO)
        return await over(acted)

    said = run(scenario())
    assert said == ["free.0", *(f"chat.{n}" for n in range(len(acted.mammi.chat))), "going"]


def test_she_never_talks_over_the_ai(acted):
    async def scenario():
        acted.session.agent_state = "speaking"
        await with_the_ai(acted, Event.OPENING_DONE)
        await asyncio.sleep(0.1)
        assert acted.mammi.voice.said == []
        acted.session.agent_state = "listening"
        await asyncio.sleep(0.03)
        assert acted.mammi.voice.said == ["free.0"]
        acted.mammi.gone.set()
        await over(acted)

    run(scenario())


def test_her_chat_with_the_ai_is_limited(acted, monkeypatch):
    monkeypatch.setattr(module.mammi, "CHAT_SECONDS", 0.02)

    async def scenario():
        await with_the_ai(acted, Event.OPENING_DONE, Event.THEY_ARE_FREE, Event.I_DECLINED)
        await asyncio.sleep(0.4)
        acted.flow.handle(Event.WANTS_TO_GO)
        return await over(acted)

    said = run(scenario())
    assert said[-1] == "going"
    assert len(said) <= 3


def test_a_visitor_hears_nothing_of_what_she_was_telling_the_ai(acted):
    async def scenario():
        acted.mammi.voice.takes = 60
        await with_the_ai(acted, Event.OPENING_DONE, Event.THEY_ARE_FREE, Event.I_DECLINED)
        await asyncio.sleep(0.05)
        assert acted.mammi.voice.said == ["chat.0"]
        acted.mammi.room.comes()
        hushed = acted.mammi.voice.hushed  # before anything else has happened
        acted.mammi.gone.set()
        await over(acted)
        return hushed

    assert run(scenario()) == 1


@pytest.mark.parametrize("ends", [Event.SERVICE_ERROR, Event.STOP, Event.EMERGENCY])
def test_when_the_ai_ends_the_call_she_goes_with_it(acted, ends):
    async def scenario():
        await with_the_ai(acted, Event.OPENING_DONE, ends)
        await over(acted)

    run(scenario())


def test_if_the_ai_never_gets_further_she_goes(acted, monkeypatch):
    monkeypatch.setattr(module, "LONGEST_WITH_THE_AI", 0.05)

    async def scenario():
        await with_the_ai(acted)
        async with asyncio.timeout(1):
            await acted.mammi.answering
        await over(acted)

    run(scenario())


def test_she_who_cannot_pick_up_leaves_nothing_open(acted, monkeypatch):
    class NoMicrophone(Exception):
        pass

    monkeypatch.setattr(module.rtc.participant, "PublishTrackError", NoMicrophone)

    async def refused(*_args):
        raise NoMicrophone

    acted.mammi.room.local_participant = SimpleNamespace(publish_track=refused)

    async def scenario():
        with pytest.raises(NoClip):
            await acted.mammi.join()
        assert not acted.mammi.room.is_open
        await acted.mammi.finished()  # and nothing to wait for

    run(scenario())


# --- the call around her


def test_the_job_lives_until_she_has_hung_up(acted, monkeypatch):
    they_say(monkeypatch, Heard.TALK)

    async def scenario():
        await together(acted)
        agent.running["job"] = acted
        after = asyncio.create_task(agent.after_call(acted.ctx))
        await asyncio.sleep(0.05)
        assert not after.done()
        assert acted.mammi.voice.said[0] == "hello"
        acted.mammi.room.goes()
        await asyncio.wait_for(after, 1)
        await over(acted)

    run(scenario())


def test_if_saving_the_call_breaks_she_still_hangs_up(acted, monkeypatch):
    async def breaks(*_args, **_values):
        raise RuntimeError

    monkeypatch.setattr(agent.Call, "finish", breaks)

    async def scenario():
        await together(acted)
        with pytest.raises(RuntimeError):
            await acted.finish()
        await over(acted)

    run(scenario())


@pytest.mark.usefixtures("no_database")
@pytest.mark.parametrize("outcome", [Outcome.CONNECTED, Outcome.COMPANION, Outcome.FAILED])
def test_it_never_counts_as_a_talk(acted, saved, outcome):  # noqa: F811
    acted.flow.outcome = outcome

    async def scenario():
        await acted.finish()

    run(scenario())
    assert "they_talked" not in names(saved)
    [(_, args, _)] = [one for one in saved if one[0] == "finish_call"]
    assert args[1] == f"acted_{outcome}"


def test_nothing_she_says_is_someones_own_decision(acted, saved, monkeypatch):  # noqa: F811
    told = []

    async def tell(user, note, **_more):
        told.append(note)
        return True

    monkeypatch.setattr(notify, "tell", tell)

    async def scenario():
        await with_the_ai(acted, Event.OPENING_DONE)
        acted.dispatch(Event.STOP)
        acted.tell(notify.Kind.EMERGENCY)
        acted.mammi.gone.set()
        await over(acted)

    async def perform(_move):
        pass

    acted.perform = perform
    run(scenario())
    assert (names(saved), told) == ([], [])


def test_she_gets_no_notes_and_needs_no_translator(acted):
    assert (acted.memories, acted.kept, acted.words) == ([], [], None)
    assert not acted.translates


@pytest.mark.parametrize("state", list(State))
def test_every_status_says_that_an_ai_plays_her(acted, state):
    run(acted.publish(CallStatus(state)))
    assert acted.published == [CallStatus(state, acted=True)]


def test_her_lines_are_made_with_the_others_and_the_urgent_ones_first(acted):
    keys = list(acted.lines_to_speak()._makers)
    first = [*agent.SPOKEN_FIRST, "mammi.free.0"]
    assert keys[: len(first)] == first
    needed = [f"mammi.{key}" for lines in acted.mammi._lines().values() for key in lines]
    needed += [f"mammi.{key}" for key in (*module.FIRST, *module._ANSWERS.values())]
    needed += ["mammi.cant_hear", "mammi.alone.0", "mammi.alone.1"]
    assert set(needed) <= set(keys)


def test_nothing_they_say_is_logged(acted, monkeypatch, caplog):
    they_say(monkeypatch, Heard.TALK, Heard.TALK, Heard.GOODBYE, reply="राज़ की बात")
    caplog.set_level(logging.DEBUG)

    async def scenario():
        await together(acted)
        for _ in range(3):
            await says(acted, "मेरा राज़")
            await asyncio.sleep(0.03)
        await over(acted)

    run(scenario())
    assert "राज़" not in caplog.text
    assert acted.talk == []


# --- hearing


def test_her_own_voice_from_the_visitors_speaker_is_no_answer(acted):
    hers = acted.mammi
    hers.played.append(("मेरे गेंदे आख़िरकार खिल गए!", module.time.monotonic()))
    alternatives = [SimpleNamespace(text="मेरे गेंदे आख़िरकार खिल गए")]
    final = SimpleNamespace(
        type=module.stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=alternatives
    )
    hers._on_speech(final)
    assert hers.said.empty()
    alternatives[0] = SimpleNamespace(text="कौन से फूल हैं?")
    hers._on_speech(final)
    assert hers.said.get_nowait() == "कौन से फूल हैं?"


@pytest.mark.parametrize("may_cut", [True, False])
def test_who_she_is_and_112_are_never_cut_short(acted, may_cut):
    hers = acted.mammi
    hers.may_cut = may_cut
    words = [SimpleNamespace(text="रुको रुको ज़रा")]
    kind = module.stt.SpeechEventType.INTERIM_TRANSCRIPT
    hers._on_speech(SimpleNamespace(type=kind, alternatives=words))
    assert hers.voice.hushed == may_cut


def test_she_hears_the_visitor_only_and_only_once_the_ai_has_gone(acted):
    wanted = []
    track = SimpleNamespace(set_subscribed=wanted.append)
    visitor, ringing = SimpleNamespace(identity=HOST), SimpleNamespace(identity="agent")
    acted.mammi._on_published(track, visitor)
    assert wanted == []
    acted.mammi._on_published(track, ringing)  # or its voice would never start to play
    assert wanted == [True]


def test_a_microphone_that_is_hushed_stops_at_once(monkeypatch):
    sent = []

    class Source:
        queued_duration = 0.0

        def __init__(self, *_args, **_options):
            pass

        async def capture_frame(self, frame):
            sent.append(frame)
            await asyncio.sleep(0.001)

        def clear_queue(self):
            pass

    monkeypatch.setattr(module.rtc, "AudioSource", Source)

    async def scenario():
        hers = module.Voice()
        sending = asyncio.create_task(hers.run())
        await hers.say(["a", "b"])
        assert [one for one in sent if isinstance(one, str)] == ["a", "b"]
        saying = asyncio.create_task(hers.say(["c"] * 1000))
        await asyncio.sleep(0.01)
        hers.hush()
        await asyncio.wait_for(saying, 0.5)
        sending.cancel()

    run(scenario())
    assert sent.count("c") < 100


def test_the_whole_talk_fits_in_the_time_livekit_gives_after_a_call():
    """LiveKit ends a job five minutes after its AI has left."""
    longest = rules.TALK_SECONDS + module.SPARE_SECONDS + module.HANDOVER_SECONDS
    assert longest + 3 * module.CLOSE_SECONDS < 300


@pytest.mark.parametrize("practice", [True, False])
@pytest.mark.parametrize("asked_for", ["actor", ""])
def test_the_worker_decides_who_answers_and_keeps_no_words(monkeypatch, practice, asked_for):
    """Whatever the API sent: she is only ever the practice person."""
    monkeypatch.setenv("PRACTICE_ACTOR", "1")
    monkeypatch.setenv("SARVAM_API_KEY", "none")
    one = person(is_practice=practice)
    record = store.Call(uuid4(), datetime.now(UTC), one, store.User(1, "रोहन"))
    ran, closed = [], []

    async def found(_call_id):
        return record

    async def nothing(_person_id):
        return []

    async def words(*_args):
        return "written down"

    async def run_it(call):
        ran.append((type(call) is module.ActedCall, call.words))

    async def delete_room(wanted):
        closed.append(wanted.room)

    monkeypatch.setattr(store, "find_call", found)
    monkeypatch.setattr(store, "remembered", nothing)
    monkeypatch.setattr(store, "for_jumbo", nothing)
    monkeypatch.setattr(agent, "for_call", words)
    monkeypatch.setattr(agent, "why_not_call", lambda *_: None)
    monkeypatch.setattr(agent.Call, "run", run_it)
    name = f"call-{record.id}"
    ctx = SimpleNamespace(
        job=SimpleNamespace(id="job", metadata=asked_for, room=SimpleNamespace(name=name)),
        api=SimpleNamespace(room=SimpleNamespace(delete_room=delete_room)),
        shutdown=lambda **_: None,
    )
    run(agent.call(ctx))
    agent.running.pop("job", None)
    if not asked_for:
        assert (ran, closed) == ([(False, "written down")], [])
    elif practice:
        assert (ran, closed) == ([(True, None)], [])
    else:
        assert (ran, closed) == ([], [name])


@pytest.mark.parametrize("found", ["the call", "none", "no answer"])
def test_she_does_not_pick_up_for_a_page_that_gave_up(acted, monkeypatch, found):
    """It went on to the recorded call and deleted this one. Two AIs would talk to each other."""
    joined, closed = [], []

    async def prepared(_self):
        pass

    async def find_call(_call_id):
        if found == "no answer":
            raise store.StoreError("down")
        return acted.record if found == "the call" else None

    async def join():
        joined.append(True)
        raise NoClip("far enough")

    async def nobody_came():
        closed.append(True)

    async def give_up():
        pass

    monkeypatch.setattr(agent.Call, "prepare_lines", prepared)
    monkeypatch.setattr(store, "find_call", find_call)
    monkeypatch.setattr(acted.mammi, "join", join)
    monkeypatch.setattr(acted, "nobody_came", nobody_came)
    monkeypatch.setattr(acted, "give_up", give_up)
    run(acted.run())
    assert (joined, closed) == (([], [True]) if found == "none" else ([True], []))
    # So that the page knows at once that she is on her way.
    assert acted.published[0] == CallStatus("waiting", acted=True)
