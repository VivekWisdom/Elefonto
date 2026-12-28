"""How long the AI waits before it speaks (core/patience.py), and what that never changes."""

import asyncio
import json
from types import SimpleNamespace

import numpy as np
import pytest
from livekit import rtc
from livekit.agents import stt
from livekit.agents.stt import SpeechEventType as Kind

from elefonto.config import ROOT
from elefonto.core import age, decisions, patience
from elefonto.core.age import AgeGroup
from elefonto.core.flow import Event, Flow, State
from elefonto.core.language import Language
from elefonto.sarvam import prism
from elefonto.worker import agent
from elefonto.worker.patience import Patience

from .test_rules import person
from .test_worker import call, in_a_chat, saved  # noqa: F401


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("QUICK_REPLIES", "1")


# --- who gets quick replies, and how long everyone else is waited for


def test_off_without_the_setting(monkeypatch):
    monkeypatch.delenv("QUICK_REPLIES", raising=False)
    assert not patience.may_be_quick(person())


@pytest.mark.parametrize(
    "slow",
    [
        {"wait_longer": True},
        {"speak_slower": True},
        {"age_group": AgeGroup.OLDER},
        {"age_group": AgeGroup.OLDEST},
    ],
)
def test_whoever_needs_time_keeps_the_old_waits(on, slow):
    assert patience.may_be_quick(person())
    assert not patience.may_be_quick(person(**slow))


def test_the_old_waits_are_untouched(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "x")

    async def build(quick):
        return agent.build_session(Language.HINDI, age.LONGER_WAITS, quick=quick)

    before, quick = asyncio.run(build(False)), asyncio.run(build(True))
    assert before.stt._opts.vad_min_silence_ms == 900
    assert before.options.endpointing["min_delay"] == 0.2
    assert not before.options.preemptive_generation["preemptive_tts"]
    assert quick.stt._opts.vad_min_silence_ms == patience.SHORT_MS
    assert quick.options.interruption["discard_audio_if_uninterruptible"] is False


def wait_for(said="कल मेरी बहन आ रही है", event=None, unfinished=0.05, more=0.1, **rest):
    return patience.quiet_for(State.COMPANION, said, event, unfinished, more, **rest)


def test_only_what_is_clearly_whole_gets_a_quick_reply():
    assert wait_for() == patience.CLEAR
    assert wait_for("हाँ") == patience.UNSURE  # "yes" is often followed by the rest
    assert wait_for(more=0.35) == patience.UNSURE
    assert wait_for(unfinished=0.4) == patience.UNSURE
    assert wait_for(more=0.6) == patience.TELLING
    assert wait_for(unfinished=0.9) == patience.BROKEN_OFF
    assert wait_for(hurried=False) == patience.UNSURE


def test_without_prism_nothing_is_quick():
    assert wait_for(unfinished=None, more=None) == patience.UNSURE


def test_half_a_sentence_is_no_sooner_a_stop_than_before():
    """A stop is final, and "don't phone" may go on with "this number"."""
    for event in (Event.STOP, Event.EMERGENCY):
        assert wait_for(event=event, more=0.9) * 1000 == age.USUAL_WAITS.end_of_turn_ms


def test_prism_is_asked_for_more_only_in_a_quick_chat():
    for state in State:
        assert "more" not in decisions.questions(state, Language.TAMIL, written=True)
    quick = decisions.questions(State.COMPANION, Language.TAMIL, written=True, quick=True)
    before = decisions.questions(State.COMPANION, Language.TAMIL, written=True)
    assert quick == before | decisions.MORE
    assert "more" not in decisions.questions(State.CHECKING_THEM, Language.TAMIL, quick=True)


# --- between Saaras and LiveKit


def event(kind, text=""):
    data = [stt.SpeechData(language="hi-IN", text=text)] if text else []
    return stt.SpeechEvent(type=kind, alternatives=data)


START, END = Kind.START_OF_SPEECH, Kind.END_OF_SPEECH
FINAL, PREPARE = Kind.FINAL_TRANSCRIPT, Kind.PREFLIGHT_TRANSCRIPT


@pytest.fixture
def scaled(monkeypatch):
    """Ten times as fast."""
    for name in ("SAFETY", "BEFORE_A_LINE", "CLEAR", "UNSURE", "TELLING", "BROKEN_OFF"):
        monkeypatch.setattr(patience, name, getattr(patience, name) / 10)
    monkeypatch.setattr("elefonto.worker.patience.SHORT", 0.025)


def play(steps, needs, prepares=True, during=None):
    """What LiveKit gets, with when. `steps`: seconds to wait, then an event of Saaras."""
    asked, got = [], []

    async def quiet_for(said, alone):
        asked.append((said, alone))
        return needs(said)

    async def events():
        for wait, one in steps:
            await asyncio.sleep(wait)
            yield one

    async def scenario():
        held = Patience(quiet_for, lambda: prepares)
        began = asyncio.get_running_loop().time()
        if during:
            asyncio.get_running_loop().call_later(*during(held))
        async for one in held.hold(events()):
            text = one.alternatives[0].text if one.alternatives else ""
            got.append((one.type, text, asyncio.get_running_loop().time() - began))
        return held

    return asyncio.run(scenario()), asked, got


def kinds(got):
    return [(kind, text) for kind, text, _ in got]


def test_a_reply_is_prepared_at_once_and_the_turn_ends_later(scaled):
    steps = [
        (0, event(START)),
        (0, event(END)),
        (0.01, event(FINAL, "चाय पी ली")),
        (0.5, event(START)),
    ]
    _, _, got = play(steps, lambda _: patience.CLEAR)
    assert kinds(got) == [
        (START, ""),
        (PREPARE, "चाय पी ली"),
        (FINAL, "चाय पी ली"),
        (END, ""),
        (START, ""),
    ]
    prepared, over = got[1][2], got[3][2]
    assert prepared < 0.03 and 0.05 < over < 0.12


def test_going_on_in_time_makes_it_one_turn(scaled):
    """And nothing says that the person was silent, so the AI can't begin to speak."""
    steps = [
        (0, event(START)),
        (0, event(END)),
        (0.01, event(FINAL, "डॉक्टर ने कहा है कि")),
        (0.1, event(START)),
        (0.1, event(END)),
        (0.01, event(FINAL, "रोज़ टहलना चाहिए")),
        (0.4, event(START)),
    ]
    needs = {"डॉक्टर ने कहा है कि": patience.BROKEN_OFF}
    _, asked, got = play(steps, lambda said: needs.get(said, patience.CLEAR))
    assert [kind for kind, *_ in got].count(END) == 1
    assert kinds(got)[1:6] == [
        (PREPARE, "डॉक्टर ने कहा है कि"),
        (FINAL, "डॉक्टर ने कहा है कि"),
        (PREPARE, "रोज़ टहलना चाहिए"),
        (FINAL, "रोज़ टहलना चाहिए"),
        (END, ""),
    ]
    # Read whole, and what followed a pause that used to end the turn also alone.
    assert asked[-1] == ("डॉक्टर ने कहा है कि रोज़ टहलना चाहिए", "रोज़ टहलना चाहिए")


def test_after_a_short_pause_the_words_are_read_only_together(scaled):
    steps = [
        (0, event(END)),
        (0, event(FINAL, "फ़ोन मत")),
        (0.005, event(START)),
        (0.02, event(END)),
        (0, event(FINAL, "करना")),
    ]
    _, asked, _ = play(steps, lambda _: patience.CLEAR)
    assert asked[-1] == ("फ़ोन मत करना", None)


def test_what_prism_has_not_read_yet_stays_a_turn_of_its_own(scaled):
    """Together with a long story, an emergency could be missed."""
    steps = [
        (0, event(END)),
        (0, event(FINAL, "सीने में दर्द है")),
        (0.08, event(START)),
        (0.1, event(END)),
    ]

    async def scenario():
        async def never(*_):
            await asyncio.Event().wait()

        async def events():
            for wait, one in steps:
                await asyncio.sleep(wait)
                yield one

        return [one.type async for one in Patience(never, lambda: True).hold(events())]

    assert asyncio.run(scenario()) == [PREPARE, FINAL, END, START, END]


def test_words_that_come_after_they_went_on_are_not_lost(scaled):
    steps = [
        (0, event(END)),
        (0.01, event(START)),
        (0.005, event(FINAL, "सीने में")),
        (0.02, event(END)),
        (0.01, event(FINAL, "दर्द है")),
        (0.4, event(START)),
    ]
    _, _, got = play(steps, lambda _: patience.SAFETY)
    assert " ".join(text for kind, text, _ in got if kind is FINAL) == "सीने में दर्द है"


def test_without_words_the_turn_still_ends(scaled):
    _, asked, got = play([(0, event(START)), (0, event(END)), (0.3, event(START))], lambda _: 0)
    assert kinds(got) == [(START, ""), (END, ""), (START, "")] and not asked


def test_a_call_that_moves_on_waits_for_nothing(scaled):
    steps = [(0, event(END)), (0, event(FINAL, "किसी को मत बताना")), (0.6, event(START))]
    _, _, got = play(steps, lambda _: patience.BROKEN_OFF, during=lambda held: (0.05, held.let_go))
    assert kinds(got)[1:3] == [(FINAL, "किसी को मत बताना"), (END, "")]
    assert got[2][2] < 0.1


def test_what_is_held_back_is_not_lost_when_the_line_closes(scaled):
    steps = [(0, event(END)), (0, event(FINAL, "फिर कभी फ़ोन मत करना"))]
    _, _, got = play(steps, lambda _: patience.BROKEN_OFF)
    assert kinds(got)[-2:] == [(FINAL, "फिर कभी फ़ोन मत करना"), (END, "")]


def test_nothing_is_prepared_where_no_chat_can_follow(scaled):
    steps = [(0, event(END)), (0, event(FINAL, "हाँ, बोलो"))]
    _, _, got = play(steps, lambda _: patience.CLEAR, prepares=False)
    assert PREPARE not in [kind for kind, *_ in got]


def test_someone_cut_off_twice_gets_no_more_quick_replies(scaled):
    def pause(seconds):
        return [(0, event(END)), (0, event(FINAL, "बारिश हुई")), (seconds, event(START))]

    for seconds, times, hurried in ((0.03, 5, True), (0.12, 1, True), (0.12, 2, False)):
        held, _, _ = play(pause(seconds) * times, lambda _: patience.CLEAR)
        assert held.hurried is hurried  # going on in time does no harm, however often


# --- Prism still reads every turn before a reply is heard


@pytest.fixture
def quick(call, monkeypatch):  # noqa: F811
    in_a_chat(call)
    call.disclosed.set()
    call.patience = SimpleNamespace(hurried=True, let_go=lambda: None)
    call.session = SimpleNamespace(user_state="listening", agent_state="listening")
    call.asked = []

    def says(answers):
        async def understand(_sarvam, state, said, asked, language, written=False, **_):
            call.asked.append((state, said))
            return answers(state, said)

        monkeypatch.setattr(agent.prism, "understand", understand)

    call.says = says
    return call


def test_a_turn_read_early_is_not_read_twice(quick):
    quick.says(lambda *_: prism.Reading(None, breaks_off=0.05, more=0.1))

    async def scenario():
        assert await quick.quiet_for("चाय पी ली", None) == patience.CLEAR
        assert await quick.heard("चाय पी ली") is False

    asyncio.run(scenario())
    assert quick.asked == [(State.COMPANION, "चाय पी ली")]


def test_a_turn_with_more_words_is_read_again(quick):
    quick.says(lambda _, said: prism.Reading(Event.STOP if "मत" in said else None))

    async def scenario():
        await quick.quiet_for("फ़ोन", None)
        assert await quick.heard("फ़ोन मत करना") is True
        await asyncio.wait(quick.saves)

    asyncio.run(scenario())
    assert quick.flow.state is State.ENDED


def test_the_reply_waits_for_prism_however_early_it_was_begun(quick, monkeypatch):
    async def scenario():
        gate = asyncio.Event()

        async def understand(*_args, **_):
            await gate.wait()
            return prism.Reading(Event.EMERGENCY)

        monkeypatch.setattr(agent.prism, "understand", understand)
        reading = asyncio.create_task(quick.quiet_for("साँस नहीं आ रही", None))
        await asyncio.sleep(0)
        reading.cancel()  # the turn ended before Prism had answered
        hears = asyncio.create_task(quick.heard("साँस नहीं आ रही"))
        await asyncio.sleep(0.02)
        assert not hears.done()
        gate.set()
        assert await hears is True

    asyncio.run(scenario())
    assert quick.alerted


def test_a_stop_at_the_end_of_a_long_story_counts(quick):
    """It used to be a turn of its own, so the story before it must not hide it."""
    quick.says(
        lambda _, said: (
            prism.Reading(Event.STOP, stops=True)
            if said == "मुझे फ़ोन मत करना"
            else prism.Reading(None)
        )
    )
    story = "पहले हम लोग गाँव में रहते थे मुझे फ़ोन मत करना"

    async def scenario():
        assert await quick.quiet_for(story, "मुझे फ़ोन मत करना") == patience.SAFETY
        assert await quick.heard(story) is True
        await asyncio.wait(quick.saves)

    asyncio.run(scenario())
    assert (State.TRANSLATING, "मुझे फ़ोन मत करना") in quick.asked  # only for its safety


def test_an_emergency_in_either_reading_comes_first():
    stop, help_, none = (
        prism.Reading(Event.STOP, stops=True),
        prism.Reading(Event.EMERGENCY),
        prism.Reading(Event.WANTS_TO_GO),
    )
    assert prism.joined(stop, help_).event is Event.EMERGENCY and prism.joined(stop, help_).stops
    assert prism.joined(help_, stop).event is Event.EMERGENCY and prism.joined(help_, stop).stops
    assert prism.joined(none, none).event is Event.WANTS_TO_GO


def test_after_a_long_wait_a_broken_off_sentence_gets_its_reply(quick):
    quick.says(lambda *_: prism.Reading(None, True, breaks_off=0.9, more=0.9))

    async def scenario():
        assert await quick.quiet_for("कल मैं बाज़ार गई थी और", None) == patience.BROKEN_OFF
        return await quick.heard("कल मैं बाज़ार गई थी और")

    assert asyncio.run(scenario()) is False and quick.owed is None


def test_over_the_disclosure_nothing_is_read_early(quick):
    quick.disclosed.clear()
    quick.flow = Flow()
    quick.says(lambda *_: prism.Reading(Event.STOP))
    assert asyncio.run(quick.quiet_for("फिर कभी मत करना", None)) == patience.BEFORE_A_LINE
    assert not quick.asked


# --- the voice


def frame(samples):
    return rtc.AudioFrame(np.array(samples, np.int16).tobytes(), 24000, 1, len(samples))


@pytest.mark.parametrize(
    ("frames", "left"),
    [
        ([[0] * 1200, [0] * 600 + [5000] * 600], 240 + 600),  # 10 ms stay before it
        ([[5000] * 1200], 1200),
        ([[0] * 1200, [0] * 1200, [0] * 1200], 2400),  # never more than one frame of silence
        ([[50] * 1200, [50] * 1200, [5000] * 1200], 2400),  # nor of a quiet voice
    ],
)
def test_only_the_silence_at_the_start_goes(frames, left):
    async def scenario():
        async def spoken():
            for one in frames:
                yield frame(one)

        found = [one async for one in agent.without_a_silent_start(spoken())]
        return sum(one.samples_per_channel for one in found)

    assert asyncio.run(scenario()) == left


# --- the made-up pauses


def test_every_language_has_people_who_pause_and_people_who_do_not():
    lines = json.loads((ROOT / "backend/evals/pauses.json").read_text(encoding="utf-8"))
    for language in Language:
        assert any("||" in line for line in lines[language])
        assert any("|" in line for line in lines[language])
        assert any("|" not in line for line in lines[language])
