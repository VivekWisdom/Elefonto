"""The noise behind the made-up caller in `scripts/live_calls.py --noise`, and what the script
counts as hearing someone. No service is asked anything here."""

import asyncio
import math
from types import SimpleNamespace

import numpy as np
import pytest

from .scripts import script

live = script("live_calls")
kinds = pytest.mark.parametrize("kind", live.NOISES)


@pytest.fixture(autouse=True)
def a_loop():
    """A room takes the event loop when it is made, and an earlier test may have closed it."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield
    asyncio.set_event_loop(None)
    loop.close()


def tone(rms: float, seconds: float = 1.0) -> np.ndarray:
    t = np.arange(int(live.RATE * seconds)) / live.RATE
    return (np.sin(2 * np.pi * 220 * t) * rms * math.sqrt(2)).astype(np.int16)


@kinds
@pytest.mark.parametrize("level", [20, 10, 0])
def test_the_noise_is_as_loud_as_asked(kind, level):
    speech = tone(3000)
    noise = live.Noise(kind, level, speech)
    between_lines = noise.under(np.zeros(noise.loop.size, np.int16), 0)
    measured = 20 * math.log10(live.rms(speech) / live.rms(between_lines))
    assert measured == pytest.approx(level, abs=0.2)


@kinds
def test_it_is_the_same_every_time(kind):
    one, other = live.Noise(kind, 10, tone(3000)), live.Noise(kind, 10, tone(3000))
    assert np.array_equal(one.loop, other.loop)


@kinds
def test_it_runs_on_round_its_loop_under_speech_and_silence(kind):
    noise = live.Noise(kind, 10, tone(3000))
    end = noise.loop.size - live.FRAME // 2
    silence = np.zeros(live.FRAME, np.int16)
    wrapped = noise.under(silence, end + 3 * noise.loop.size)
    half = live.FRAME // 2
    assert np.array_equal(wrapped[:half], noise.under(silence, end)[:half])
    assert np.array_equal(wrapped[half:], noise.under(silence, 0)[:half])
    words = tone(3000, 0.02)
    added = noise.under(words, 0).astype(int) - noise.under(silence, 0)
    assert np.array_equal(added, words)


def test_loud_speech_and_noise_clip_and_dont_wrap():
    loud = np.full(live.FRAME, 32767, np.int16)
    noise = live.Noise("pink", -10, loud)
    mixed = noise.under(loud, 0)
    assert mixed.dtype == np.int16
    assert mixed.max() == 32767
    assert np.all(mixed[noise.loop[: live.FRAME] > 0] == 32767)


@kinds
def test_noise_alone_is_never_heard_as_the_caller_speaking(kind):
    """The user hears the caller's own microphone, and `LOUD` alone would take noise for words."""
    speech = tone(3000)
    noise = live.Noise(kind, 10, speech)
    user = live.Person()
    user.floors["relative"] = noise.floor
    silence = np.zeros(live.FRAME // 2, np.int16)
    for at in range(0, noise.loop.size, silence.size):
        part = noise.under(silence, at)
        user.hear("relative", part, 1.0)
    assert user.heard_from == {}
    assert live.rms(noise.under(np.zeros(noise.loop.size, np.int16), 0)) > live.LOUD
    for at in range(0, live.RATE, silence.size):
        user.hear("relative", noise.under(speech[at : at + silence.size], at), 2.0)
    assert user.heard_from == {"relative": 2.0}


@pytest.mark.parametrize("person", ["relative", "host"])
def test_silence_is_judged_on_the_ais_side_alone(person):
    """Someone's noisy microphone must not look like the AI still talking."""
    listener = live.Person()
    listener.hear("agent-x", tone(3000, 0.02), 1.0)
    listener.hear(person, tone(3000, 0.02), 5.0)
    assert listener.last_sound == 1.0
    assert listener.sounds == [1.0]
    assert listener.heard_from[person] == 5.0


def test_only_the_made_up_caller_is_noisy():
    noise = live.Noise("babble", 10, tone(3000))
    scenario = live.Scenario(None, None, {}, live.Language.HINDI, noise)
    assert scenario.relative.noise is noise and scenario.user.noise is None
    assert scenario.user.floors == {"relative": noise.floor}
    assert scenario.new_relative().noise is noise  # who answers the second call
    quiet = live.Scenario(None, None, {}, live.Language.HINDI)
    assert quiet.relative.noise is None and quiet.user.floors == {}


@pytest.mark.parametrize(("level", "checked"), [(None, True), (10, True), (5, False), (0, False)])
def test_the_user_hearing_the_caller_is_left_out_in_loud_noise(monkeypatch, level, checked):
    """From about 5 dB down the noise floor is above the voice, so the check would mean nothing."""
    waited = []

    async def until(check, _seconds, what):
        waited.append(what)

    async def nothing(*_):
        pass

    async def reply(*_, **__):
        return SimpleNamespace(raise_for_status=lambda: SimpleNamespace(json=dict))

    async def present(_):
        people = [SimpleNamespace(identity=who) for who in live.PEOPLE]
        return SimpleNamespace(participants=people)

    monkeypatch.setattr(live, "until", until)
    monkeypatch.setattr(live.Person, "join", nothing)
    monkeypatch.setattr(live.Person, "say", nothing)
    monkeypatch.setattr(live.asyncio, "sleep", nothing)
    noise = None if level is None else live.Noise("pink", level, tone(3000))
    livekit = SimpleNamespace(room=SimpleNamespace(list_participants=present))
    http = SimpleNamespace(post=reply)
    clips = {"temple": tone(3000, 0.02)}
    scenario = live.Scenario(http, livekit, clips, live.Language.HINDI, noise)
    scenario.call, scenario.headers, scenario.path = {"id": "x"}, {}, "/x"
    scenario.state = nothing
    asyncio.run(scenario.user_joins_and_ai_leaves())
    assert "hearing host" in waited
    assert ("hearing relative" in waited) is checked
    assert any("left out" in note for note in scenario.notes) is not checked
