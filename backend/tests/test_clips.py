"""A call must survive Sarvam refusing some of its lines, and never start without the first ones."""

import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sarvamai.core.api_error import ApiError

from elefonto import store
from elefonto.core import lines
from elefonto.core.companion import Memory
from elefonto.core.flow import Event, Line, Move, Outcome, State
from elefonto.core.language import Language
from elefonto.core.recap import Kind
from elefonto.rooms import RELATIVE
from elefonto.sarvam import voice
from elefonto.worker import agent, clips, warm

from .test_rules import person
from .test_worker import saved  # noqa: F401

AUDIO = "UklGRg=="
SAFETY = {Line.OPENING, Line.STOP_CONFIRMED, Line.EMERGENCY, Line.TECHNICAL, Line.GOODBYE}


class Sarvam:
    """Refuses some lines with 429, each as often as `refuse` says."""

    def __init__(self) -> None:
        self.refuse: dict[str, int] = {}
        self.asked: list[str] = []
        self.now = self.most = 0
        self.hold: asyncio.Event | None = None
        self.text_to_speech = SimpleNamespace(convert=self.speak)

    async def speak(self, *, text, **_):
        self.asked.append(text)
        self.now += 1
        self.most = max(self.most, self.now)
        try:
            await (self.hold.wait() if self.hold else asyncio.sleep(0))
        finally:
            self.now -= 1
        if self.refuse.get(text, 0) > 0:
            self.refuse[text] -= 1
            raise ApiError(status_code=429)
        return SimpleNamespace(audios=[AUDIO])


class Room:
    """What LiveKit's API and room are asked to do."""

    def __init__(self) -> None:
        self.name, self.done, self.statuses = "", [], []  # no name before joining
        self.remote_participants = {RELATIVE: SimpleNamespace(track_publications={})}

    def on(self, *_):
        pass

    async def update_room_metadata(self, request):
        assert request.room == "call-x"
        self.statuses.append(json.loads(request.metadata))

    async def remove_participant(self, request):
        self.done.append(f"removed {request.identity}")

    async def disconnect(self):
        self.done.append("disconnected")


@pytest.fixture
def sarvam(tmp_path, monkeypatch, no_database):
    fake = Sarvam()
    # Making the companion's model opens a connection to Sarvam at once.
    monkeypatch.setattr(agent.sarvam.LLM, "prewarm", lambda *_, **__: None)
    monkeypatch.setenv("SARVAM_API_KEY", "x")
    monkeypatch.setattr(voice, "CLIPS", tmp_path)
    monkeypatch.setattr(voice, "client", lambda: fake)
    monkeypatch.setattr(clips, "PAUSE_SECONDS", 0)
    return fake


def make_call(room=None, **about) -> agent.Call:
    room = room or Room()

    async def connect(**_):
        room.done.append("joined")

    async def wait_for_participant(**_):
        return room.remote_participants[RELATIVE]

    ctx = SimpleNamespace(
        api=SimpleNamespace(room=room),
        room=room,
        job=SimpleNamespace(id="job", room=SimpleNamespace(name="call-x")),
        connect=connect,
        wait_for_participant=wait_for_participant,
        shutdown=lambda reason: room.done.append("shut down"),
    )
    user = store.User(1, "रोहन", language=about.pop("user_language", "hi"))
    record = store.Call(uuid4(), datetime.now(UTC), person(**about), user)
    made = agent.Call(ctx, record, [], [])

    async def start(**options):
        room.done.append("listening")

    made.session = SimpleNamespace(
        on=lambda *_: None,
        start=start,
        user_state="listening",
        agent_state="listening",
        interrupt=lambda **_: asyncio.sleep(0),
        input=SimpleNamespace(set_audio_enabled=lambda _on: None),
    )
    return made


def said(call: agent.Call, line: Line) -> str:
    if line is Line.OPENING:
        return lines.opening("रोहन", call.person.name, call.language, call.person.opening_style)
    return lines.companion_lines("रोहन", call.language)[line]


def heard_by(call: agent.Call) -> list[Line]:
    """The lines that really play, in order."""
    played = []

    async def play(line):
        await call.clips.get(line)
        played.append(line)

    call.play = play
    return played


def test_the_first_lines_hold_the_disclosure_and_every_safety_line():
    assert set(agent.SPOKEN_FIRST) == SAFETY  # any more would make a first call start later
    assert agent.SPOKEN_FIRST[0] is Line.OPENING


@pytest.mark.parametrize("language", list(Language))
def test_a_first_call_makes_every_line_three_at_a_time(sarvam, language):
    async def scenario():
        call = make_call(language=language)
        await call.prepare_lines()
        assert set(call.clips.ready) >= set(agent.SPOKEN_FIRST)
        await asyncio.gather(*call.clips._background)
        return call

    call = asyncio.run(scenario())
    assert set(call.clips.ready) == {Line.OPENING, *lines.companion_lines("रोहन", language)}
    assert sarvam.most == clips.AT_ONCE == 3
    assert call.clips.new == len(set(sarvam.asked)) == len(sarvam.asked)


def test_the_answers_to_the_opening_are_made_next(sarvam):
    async def scenario():
        call = make_call()
        await call.prepare_lines()
        await asyncio.gather(*call.clips._background)
        return call

    call = asyncio.run(scenario())
    after_the_first = sarvam.asked[len(agent.SPOKEN_FIRST) :]
    follow = (Line.HOLD, Line.ASK_AGAIN, Line.WHO_I_AM, Line.ASK_TIME, Line.WRONG_PERSON)
    assert after_the_first[: len(follow)] == [said(call, line) for line in follow]


def test_the_next_call_asks_for_nothing(sarvam):
    async def scenario():
        for _ in range(2):
            call = make_call()
            await call.prepare_lines()
            await asyncio.gather(*call.clips._background)
        return call

    call = asyncio.run(scenario())
    assert call.clips.new == 0
    assert len(sarvam.asked) == len(call.clips.ready)


@pytest.mark.parametrize("times", [1, 2, 99])
def test_the_call_starts_although_later_lines_are_refused(sarvam, times):
    async def scenario():
        room = Room()
        call = make_call(room)
        later = [line for line in lines.companion_lines("रोहन", call.language)]
        later = [line for line in later if line not in agent.SPOKEN_FIRST]
        sarvam.refuse = {said(call, line): times for line in later}
        played = heard_by(call)
        await call.run()
        await call.action
        call.watcher.cancel()
        return call, room, played

    call, room, played = asyncio.run(scenario())
    assert room.done == ["joined", "listening"]
    assert played == [Line.OPENING]
    assert call.flow.state is State.CHECKING_THEM


def test_a_refused_first_line_is_asked_for_again_before_joining(sarvam):
    async def scenario():
        call = make_call()
        sarvam.refuse = {said(call, Line.EMERGENCY): 1}
        await call.prepare_lines()
        return call

    assert Line.EMERGENCY in asyncio.run(scenario()).clips.ready


@pytest.mark.parametrize("missing", sorted(agent.SPOKEN_FIRST))
def test_without_a_first_line_the_call_never_starts_and_both_are_told(
    sarvam,
    saved,  # noqa: F811
    missing,
):
    async def scenario():
        room = Room()
        call = make_call(room)
        text = said(call, missing)
        sarvam.refuse = {text: 99}
        played = heard_by(call)
        agent.running["job"] = call
        await call.run()
        await agent.after_call(call.ctx)
        return room, played

    room, played = asyncio.run(scenario())
    assert played == []
    assert "joined" not in room.done and "listening" not in room.done
    assert room.done[:2] == [f"removed {RELATIVE}", "shut down"]
    assert [(one["state"], one["outcome"]) for one in room.statuses] == [("ended", "failed")]
    assert [args[1] for name, args, _ in saved if name == "finish_call"] == [Outcome.FAILED]


def test_setup_gives_up_when_sarvam_never_answers(sarvam, monkeypatch):
    monkeypatch.setattr(clips, "SETUP_SECONDS", 0.05)

    async def scenario():
        sarvam.hold = asyncio.Event()
        with pytest.raises(clips.NoClip):
            await make_call().prepare_lines()

    asyncio.run(scenario())


def test_a_line_that_failed_in_the_background_is_made_when_needed(sarvam):
    async def scenario():
        call = make_call()
        sarvam.refuse = {said(call, Line.HANDOVER): 1}
        await call.prepare_lines()
        await asyncio.gather(*call.clips._background)
        assert Line.HANDOVER not in call.clips.ready
        return await call.clips.get(Line.HANDOVER)

    assert asyncio.run(scenario()).path.exists()


def test_a_line_needed_now_does_not_queue_behind_the_others(sarvam):
    async def scenario():
        call = make_call()
        call.clips = call.lines_to_speak()
        sarvam.hold = asyncio.Event()
        call.clips.prepare_rest()
        await asyncio.sleep(0.01)
        assert len(sarvam.asked) == clips.IN_BACKGROUND
        needed = asyncio.create_task(call.clips.get(Line.COMPANION_INTRO))
        await asyncio.sleep(0.01)
        assert sarvam.asked[-1] == said(call, Line.COMPANION_INTRO)
        sarvam.hold.set()
        await needed

    asyncio.run(scenario())


def test_an_interrupted_wait_does_not_lose_the_line(sarvam):
    async def scenario():
        made = make_call().lines_to_speak()
        sarvam.hold = asyncio.Event()
        waiting = asyncio.create_task(made.get(Line.ASK_TIME))
        await asyncio.sleep(0.01)
        waiting.cancel()
        sarvam.hold.set()
        await made.get(Line.ASK_TIME)

    asyncio.run(scenario())
    assert len(sarvam.asked) == 1


@pytest.mark.parametrize(
    ("move", "heard", "ends"),
    [
        # Mid-call: say sorry, and hang up.
        (Move(State.WRAP_UP, Line.ASK_TIME), [Line.TECHNICAL], State.ENDED),
        (Move(State.COMPANION, Line.COMPANION_INTRO), [Line.TECHNICAL], State.ENDED),
        # Already saying goodbye: a plain goodbye will do.
        (Move(State.ENDED, Line.ANOTHER_TIME, Outcome.BUSY), [Line.GOODBYE], State.ENDED),
        # The two of them are together, so nothing needs saying.
        (Move(State.CONNECTED, Line.HANDOVER, Outcome.CONNECTED), [], State.CONNECTED),
    ],
)
def test_nobody_is_left_in_silence_when_a_line_cannot_be_made(sarvam, move, heard, ends):
    async def scenario():
        call = make_call()
        sarvam.refuse = {said(call, move.line): 99}
        await call.prepare_lines()
        played, left = heard_by(call), []

        async def leave(*, hang_up=True):
            left.append(hang_up)

        async def catch_last_words():
            pass

        call.leave, call.catch_last_words = leave, catch_last_words
        call.flow.state, call.flow.outcome = move.state, move.outcome
        call.action = asyncio.create_task(call.perform(move))
        first = call.action
        await first
        if call.action is not first:
            await call.action
        call.clips.stop()
        for timer in call.timers:
            timer.cancel()
        return call, played, left

    call, played, left = asyncio.run(scenario())
    assert (played, call.flow.state) == (heard, ends)
    assert left == [ends is State.ENDED]


def translated() -> agent.Call:
    return make_call(translate_calls=True, user_language="en")


def test_nothing_is_translated_until_its_stop_and_emergency_lines_exist(sarvam, monkeypatch):
    started = []
    monkeypatch.setattr(agent, "Interpreter", lambda *_: started.append("interpreter"))

    async def scenario():
        call = translated()
        assert call.translates
        text = lines.interpreter_lines("रोहन", call.language, Language.ENGLISH)[0]
        sarvam.refuse = {text[Line.EMERGENCY_TOGETHER]: 99}
        await call.prepare_lines()
        await asyncio.gather(*call.clips._background)
        played, left = heard_by(call), []

        async def leave(*, hang_up=True):
            left.append(hang_up)

        call.leave = leave
        call.flow.state = State.CHECKING_ME
        call.dispatch(Event.I_JOINED)
        first = call.action
        await first
        await call.action
        return call, played, left

    call, played, left = asyncio.run(scenario())
    assert started == []
    assert call.flow.state is State.CONNECTED  # the two of them still talk
    assert (played, left) == ([Line.HANDOVER], [False])


def test_every_translating_line_is_ready_for_whoever_hears_it(sarvam):
    async def scenario():
        call = translated()
        await call.prepare_lines()
        await asyncio.gather(*call.clips._background)
        return call

    call = asyncio.run(scenario())
    assert call.interpreter_lines
    assert set(call.interpreter_lines) <= set(call.clips.ready)


def test_a_line_can_be_changed_while_the_old_one_is_still_being_made():
    async def scenario():
        started, hold = [], asyncio.Event()

        async def old():
            started.append("old")
            await hold.wait()

        async def new():
            return SimpleNamespace(new=True, text="new")

        made = clips.Clips({"intro": old})
        made.prepare_rest()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        made.change("intro", new)
        hold.set()
        assert (await made.get("intro")).text == "new"
        await asyncio.sleep(0.01)
        assert started == ["old"]
        assert made.ready["intro"].text == "new"

    asyncio.run(scenario())


def test_whoever_waits_for_a_line_gets_the_one_it_was_changed_to():
    async def scenario():
        async def old():
            await asyncio.Event().wait()

        async def second():
            await asyncio.Event().wait()

        async def new():
            await asyncio.sleep(0.01)
            return SimpleNamespace(new=True, text="new")

        made = clips.Clips({"intro": old})
        waiting = asyncio.create_task(made.get("intro"))
        await asyncio.sleep(0.01)
        made.change("intro", second)
        await asyncio.sleep(0.01)
        made.change("intro", new)
        assert (await asyncio.wait_for(waiting, 1)).text == "new"

    asyncio.run(scenario())


def test_a_changed_line_that_fails_or_an_ended_call_leaves_nobody_waiting():
    async def scenario():
        async def old():
            await asyncio.Event().wait()

        async def broken():
            raise ValueError

        made = clips.Clips({"intro": old})
        waiting = asyncio.create_task(made.get("intro"))
        await asyncio.sleep(0.01)
        made.change("intro", broken)
        with pytest.raises(clips.NoClip):
            await asyncio.wait_for(waiting, 1)

        made = clips.Clips({"intro": old})
        waiting = asyncio.create_task(made.get("intro"))
        await asyncio.sleep(0.01)
        made.stop()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(waiting, 1)

    asyncio.run(scenario())


# --- calls that start together, each in a process of its own


def test_the_same_line_is_spoken_once_for_calls_that_start_together(sarvam):
    """Visitors have the same made-up names. From eight first calls at once, all lacked lines."""

    async def one():
        call = make_call()
        await call.prepare_lines()
        return call

    async def together():
        calls = await asyncio.gather(*(one() for _ in range(50)))
        for call in calls:
            await asyncio.gather(*call.clips._background)
        return calls

    calls = asyncio.run(together())
    assert all(len(call.clips.ready) == len(call.clips._makers) for call in calls)
    assert len(sarvam.asked) == len(set(sarvam.asked)) == len(calls[0].clips._makers)
    assert sum(call.clips.new for call in calls) == len(sarvam.asked)


def test_a_line_that_one_call_could_not_get_is_asked_for_by_the_next(sarvam):
    async def together():
        calls = [make_call() for _ in range(3)]
        for call in calls:
            call.clips = call.lines_to_speak()
        sarvam.refuse[said(calls[0], Line.GOODBYE)] = 1
        return await asyncio.gather(
            *(call.clips.get(Line.GOODBYE) for call in calls), return_exceptions=True
        )

    found = asyncio.run(together())
    assert sum(isinstance(one, clips.NoClip) for one in found) == 1
    assert len(sarvam.asked) == 2


def test_a_process_that_dies_leaves_no_line_locked(sarvam, tmp_path):
    """The system lets go of the lock, so the next call doesn't wait for good."""
    text = "नमस्ते"
    path = voice.bulbul_path(voice.COMPANION_VOICE[Language.HINDI], Language.HINDI, text)
    code = (
        "import fcntl, os, sys\n"
        "lock = open(sys.argv[1], 'w')\n"
        "fcntl.flock(lock, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\n"
        "sys.stdin.read()\n"
        "os._exit(1)\n"
    )
    (tmp_path / "locks").mkdir()
    held = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path / "locks" / path.stem)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert held.stdout.readline() == b"held\n"

    async def wait():
        waiting = asyncio.create_task(voice.companion_clip(sarvam, text, Language.HINDI))
        await asyncio.sleep(0.15)
        assert not waiting.done() and sarvam.asked == []
        held.kill()
        return await asyncio.wait_for(waiting, 5)

    assert asyncio.run(wait()).new
    held.communicate()


def test_the_commonest_lines_are_made_ahead_but_never_during_a_call(sarvam, monkeypatch):
    monkeypatch.setattr(warm, "PAUSE", 0)
    monkeypatch.setattr(warm, "WHILE_BUSY", 0)
    asked_while_busy, looks = [], iter([True, True, True])

    def on_a_call():
        if busy := next(looks, False):
            asked_while_busy.append(len(sarvam.asked))
        return busy

    asyncio.run(warm.warm_up(on_a_call))
    assert asked_while_busy == [0, 0, 0] and sarvam.most == 1
    ahead = len(sarvam.asked)

    async def first_calls():
        for language, name in ((Language.HINDI, "मम्मी"), (Language.ENGLISH, "Mammi")):
            call = make_call(language=language, name=name)
            call.memories = [Memory(Kind.STORY, "a sample chat", datetime.now(UTC))]
            await call.prepare_lines()
            await asyncio.gather(*call.clips._background)
            assert call.clips.new == 0

    asyncio.run(first_calls())
    assert len(sarvam.asked) == ahead


def test_with_the_made_up_mammi_on_her_first_call_needs_no_new_line_either(sarvam, monkeypatch):
    from elefonto.worker.mammi import ActedCall

    monkeypatch.setattr(warm, "PAUSE", 0)
    asyncio.run(warm.warm_up(lambda: False))
    without = len(sarvam.asked)
    monkeypatch.setenv("PRACTICE_ACTOR", "1")
    asyncio.run(warm.warm_up(lambda: False))
    ahead = len(sarvam.asked)
    assert ahead > without

    async def first_calls():
        for language, name in ((Language.HINDI, "मम्मी"), (Language.ENGLISH, "Mammi")):
            usual = make_call(language=language, name=name)
            call = ActedCall(usual.ctx, usual.record)
            call.sarvam = usual.sarvam
            for make in call.lines_to_speak()._makers.values():
                await make()

    asyncio.run(first_calls())
    assert len(sarvam.asked) == ahead


def test_making_lines_ahead_gives_up_when_sarvam_refuses(sarvam, monkeypatch):
    monkeypatch.setattr(warm, "AFTER_TROUBLE", 0)
    sarvam.refuse = {text: 99 for text, _ in warm.commonest()}
    asyncio.run(warm.warm_up(lambda: False))
    assert len(sarvam.asked) == warm.GIVES_UP_AFTER


# --- nobody comes


def test_the_ai_does_not_wait_for_ever_and_frees_its_place(sarvam, monkeypatch):
    """Their microphone was blocked. It was no call, so nothing is saved and nothing broke."""
    monkeypatch.setattr(agent, "THEY_COME_WITHIN", 0.01)
    room, saved_anything = Room(), []

    async def delete_room(request):
        room.done.append(f"deleted {request.room}")

    async def nobody(**_):
        await asyncio.Event().wait()

    async def finish():
        saved_anything.append(True)

    async def whole():
        room.delete_room = delete_room
        call = make_call(room)
        call.ctx.wait_for_participant = nobody
        call.finish = finish
        agent.running["job"] = call
        await asyncio.wait_for(call.run(), 5)
        await agent.after_call(call.ctx)

    asyncio.run(whole())
    assert room.done == ["joined", "deleted call-x", "shut down", "disconnected"]
    assert not saved_anything and room.statuses == []
