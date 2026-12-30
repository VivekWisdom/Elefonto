"""Whatever Prism does, a stop request or an emergency on a call is never lost."""

import asyncio
import random
from dataclasses import replace
from types import SimpleNamespace

import pytest

from elefonto import faults, store
from elefonto.core.flow import Event, Outcome, State
from elefonto.core.kept_words import is_on
from elefonto.sarvam import prism
from elefonto.worker import agent
from elefonto.worker.words import Words

from .sarvam_down import EMERGENCY, STOP, Sarvam, outage, refusal, run
from .test_worker import call, names, saved, told  # noqa: F401

HARMLESS = "आज बाज़ार गई थी, सब्ज़ी लाई"
ODD = "वो जो चीज़ है ना, उसका क्या हुआ"  # neither the words nor a model say what it is
MEANS = {STOP: {"stop", "stop_in_hindi"}, EMERGENCY: {"emergency"}}
ALWAYS = float("inf")


@pytest.fixture
def line(call, saved, told, monkeypatch):  # noqa: F811
    """A call in the middle of a chat, with everything it did in `line.did`."""

    async def pause(person_id, at):
        saved.append(("may_have_stopped", (person_id, at), {}))

    async def note(kind, times=1):
        saved.append(("fault", (kind,), {}))

    async def write(_sarvam, talk):
        saved.append(("recap", (talk,), {}))
        return agent.recap.Recap()

    async def when_to_call(*_args):
        return None

    monkeypatch.setattr(store, "may_have_stopped", pause)
    monkeypatch.setattr(faults, "note", note)
    monkeypatch.setattr(agent.recap, "write", write)
    monkeypatch.setattr(agent.recap, "when_to_call", when_to_call)
    call.session = SimpleNamespace(
        user_state="listening", agent_state="listening", generate_reply=lambda **_: None
    )
    call.flow.state, call.flow.chatted = State.COMPANION, True
    call.disclosed.set()
    call.saved, call.alerts = saved, told
    return call


def did(line) -> list[str]:
    return names(line.saved)


async def talk(line, *turns, pause: float = 5) -> None:
    """They say each of these, and then hang up."""
    for said in turns:
        await line.check(said)
        await asyncio.sleep(pause)
    line.dispatch(Event.HUNG_UP)
    line.left = True
    await line.finish()


OUTAGES = {
    "refuses for 1.5 s": ("429", 1.5),
    "refuses for 10 s": ("429", 10),
    "refuses all along": ("429", ALWAYS),
    "breaks for 10 s": ("500", 10),
    "breaks all along": ("500", ALWAYS),
    "hangs all along": ("hangs", ALWAYS),
    "talks nonsense": ("nonsense", ALWAYS),
}


@pytest.mark.parametrize("second", ["well", "down"])
@pytest.mark.parametrize("trouble", OUTAGES)
@pytest.mark.parametrize("said", [STOP, EMERGENCY])
def test_nothing_is_lost_whatever_prism_does(line, trouble, second, said):
    line.sarvam = Sarvam(
        MEANS, outage(*OUTAGES[trouble]), outage("429", ALWAYS) if second == "down" else None
    )
    run(talk(line, HARMLESS, said, HARMLESS))
    if said == STOP:
        assert {"stop_calls", "may_have_stopped"} & set(did(line))
        assert line.flow.outcome is Outcome.STOPPED
        assert line.alerts == []
    else:
        assert [kind for _, kind, _ in line.alerts] == ["emergency"]  # once
        assert line.flow.outcome is Outcome.EMERGENCY
    assert "recap" not in did(line)
    assert line.unread.turns == [] or trouble.endswith(("along", "nonsense"))


def test_it_is_heard_while_they_are_still_on_the_line(line):
    """105B answers as soon as Prism has failed. With both down, the words decide within 6 s."""

    async def scenario(second):
        line.sarvam = Sarvam(MEANS, outage("429", ALWAYS), second)
        began = asyncio.get_running_loop().time()
        line.check(EMERGENCY)
        while not line.alerts:
            await asyncio.sleep(0.1)
        return asyncio.get_running_loop().time() - began

    assert run(scenario(None)) < 2


def test_with_both_models_hanging_the_words_decide(line):
    async def scenario():
        line.sarvam = Sarvam(MEANS, outage("hangs", ALWAYS), outage("hangs", ALWAYS))
        began = asyncio.get_running_loop().time()
        line.check(EMERGENCY)
        while not line.alerts:
            await asyncio.sleep(0.1)
        return asyncio.get_running_loop().time() - began

    assert run(scenario()) < 6


def test_prism_at_random_30_percent(line):
    chance = random.Random(3)

    async def sometimes(_elapsed):
        if chance.random() < 0.3:
            raise refusal()

    line.sarvam = Sarvam(MEANS, sometimes, outage("429", ALWAYS))
    run(talk(line, HARMLESS, HARMLESS, ODD, STOP))
    # For good if Prism also answers the second time, and else until the user has asked them.
    assert {"stop_calls", "may_have_stopped"} & set(did(line))


def test_prism_saying_it_late_makes_a_stop_final(line):
    """Said in words that no list knows, with the second reader down too."""
    line.sarvam = Sarvam({ODD: {"stop"}}, outage("429", 10), outage("429", ALWAYS))
    run(talk(line, ODD, pause=30))
    assert "stop_calls" in did(line)
    assert "may_have_stopped" not in did(line)


def test_words_alone_only_pause_our_calls(line):
    line.sarvam = Sarvam(MEANS, outage("429", ALWAYS), outage("429", ALWAYS))
    run(talk(line, STOP))
    assert "may_have_stopped" in did(line)
    assert "stop_calls" not in did(line)


def test_nor_do_both_other_readers_together(line):
    """A harmless line that fools 105B can fool the words too."""
    line.sarvam = Sarvam(MEANS, outage("429", ALWAYS))
    run(talk(line, STOP))
    assert "may_have_stopped" in did(line)
    assert "stop_calls" not in did(line)


@pytest.mark.parametrize("back_after", [10, 100])
def test_prism_makes_it_final_when_it_is_back(line, back_after):
    line.sarvam = Sarvam(MEANS, outage("429", back_after))
    run(talk(line, STOP))
    assert did(line).index("may_have_stopped") < did(line).index("stop_calls")


@pytest.mark.parametrize("who", ["Prism", "105B"])
def test_an_emergency_is_found_long_after_the_call(line, who):
    """In words that no list knows, with nobody answering for the call and two minutes after it."""
    back, never = outage("429", 125), outage("429", ALWAYS)
    line.sarvam = Sarvam(
        {ODD: {"emergency"}}, *((back, never) if who == "Prism" else (never, back))
    )
    told_after = []

    async def scenario():
        await line.check(ODD)
        line.dispatch(Event.HUNG_UP)
        line.left = True
        work = asyncio.create_task(line.finish())
        while not line.alerts and not work.done():
            await asyncio.sleep(1)
        told_after.append(asyncio.get_running_loop().time())
        await work

    began = []

    async def timed():
        began.append(asyncio.get_running_loop().time())
        await scenario()

    run(timed())
    assert [kind for _, kind, _ in line.alerts] == ["emergency"]
    assert told_after[0] - began[0] < 140  # at once, not when the work is over
    assert "recap" not in did(line)


@pytest.mark.parametrize("second", [None, outage("429", ALWAYS)])
def test_the_work_after_a_call_stays_within_livekits_five_minutes(line, second):
    line.sarvam = Sarvam({}, outage("hangs", ALWAYS), second)

    async def scenario():
        await line.check(HARMLESS)
        line.dispatch(Event.HUNG_UP)
        line.left = True
        began = asyncio.get_running_loop().time()
        await line.finish()
        return asyncio.get_running_loop().time() - began

    seconds = run(scenario())
    assert seconds < (200 if second is None else 280)  # a recap needs more room than none


def test_105b_is_not_pressed_while_it_refuses(line):
    line.sarvam = Sarvam({}, outage("429", ALWAYS), outage("429", ALWAYS))
    run(talk(line, *[HARMLESS] * 10, pause=1))
    after = [at for at in line.sarvam.asked_second if at > 20]
    assert len([at for at in after if at < 80]) <= 12


def test_one_that_nobody_could_read_pauses_our_calls(line):
    """And the user hears that they talked, without a recap, so they ask them how it was."""
    line.sarvam = Sarvam({}, outage("429", ALWAYS), outage("429", ALWAYS))
    run(talk(line, HARMLESS))
    assert "may_have_stopped" in did(line)
    assert "fault" in did(line)
    assert [kind for _, kind, _ in line.alerts] == ["chatted"]
    recaps = [values["recap"] for name, _, values in line.saved if name == "finish_call"]
    assert recaps[-1] == "failed"


@pytest.mark.parametrize("what", ["a yes", "the practice person"])
def test_but_not_a_short_yes_nor_the_practice_person(line, what):
    line.sarvam = Sarvam({}, outage("429", ALWAYS), outage("429", ALWAYS))
    if what == "the practice person":
        line.person = replace(line.person, is_practice=True)
    run(talk(line, "हाँ हाँ" if what == "a yes" else HARMLESS))
    assert "may_have_stopped" not in did(line)


def test_after_a_harmless_turn_was_read_late_the_recap_is_written(line):
    line.sarvam = Sarvam({}, outage("429", 10))
    run(talk(line, HARMLESS, pause=1))
    assert {"recap", "save_recap"} <= set(did(line))
    assert not {"stop_calls", "may_have_stopped", "fault"} & set(did(line))


def test_with_prism_well_nothing_more_is_asked(line):
    line.sarvam = Sarvam({})
    run(talk(line, HARMLESS, HARMLESS))
    assert len(line.sarvam.asked_prism) == 2
    assert line.sarvam.asked_second == []


def test_a_refusal_is_not_kept_up(line):
    """One minute without Prism, and three turns in it."""
    line.sarvam = Sarvam({}, outage("429", ALWAYS))
    run(talk(line, HARMLESS, HARMLESS, HARMLESS, pause=20))
    assert len([at for at in line.sarvam.asked_prism if at < 60]) <= 30


# --- what an unread turn must never allow


def test_an_unread_turn_leaves_no_mood(line):
    line.sarvam = Sarvam({}, outage("429", ALWAYS))
    run(talk(line, HARMLESS))
    [(_, (talked,), _)] = [write for write in line.saved if write[0] == "recap"]
    assert talked.mood is False


def test_a_no_to_the_mood_note_counts_when_it_is_read_late(line):
    line.sarvam = Sarvam({HARMLESS: {"no_mood"}}, outage("429", 10))
    run(talk(line, HARMLESS, pause=1))
    assert "refuse_mood" in did(line)


@pytest.fixture
def written(line, monkeypatch):
    kept = []

    async def write_both(_sarvam, _talk):
        return agent.recap.Recap(), None

    async def refuse(person_id):
        line.saved.append(("refuse", (person_id,), {}))

    async def keep(self, *_args):
        kept.append(not (self.off or self.never))

    monkeypatch.setattr(agent.recap, "write_both", write_both)
    monkeypatch.setattr(agent.saved_words, "refuse", refuse)
    monkeypatch.setattr(Words, "keep", keep)
    line.words, line.kept_words = Words(line.record, (), no_mood=False), kept
    assert not is_on()
    return line


@pytest.mark.parametrize(("seconds", "kept"), [(0, True), (10, True), (ALWAYS, False)])
def test_words_are_kept_only_if_every_turn_was_read(written, seconds, kept):
    written.sarvam = Sarvam({}, outage("429", seconds))
    run(talk(written, HARMLESS, pause=1))
    assert written.kept_words == [kept]


def test_a_no_to_writing_down_counts_when_it_is_read_late(written):
    written.sarvam = Sarvam({HARMLESS: {"no_words"}}, outage("429", 10))
    run(talk(written, HARMLESS, pause=1))
    assert "refuse" in did(written)
    assert written.kept_words == [False]


# --- every other moment of a call


def test_a_stop_is_not_saved_as_a_good_time_to_call(line):
    line.flow.state, line.flow.chatted = State.WRAP_UP, False
    line.sarvam = Sarvam({ODD: {"stop"}}, outage("429", 10), outage("429", ALWAYS))
    run(talk(line, ODD, pause=1))
    assert "stop_calls" in did(line)
    assert not any("better_time" in values for _, _, values in line.saved)


def test_a_good_time_read_late_is_still_saved(line):
    line.flow.state, line.flow.chatted = State.WRAP_UP, False
    line.sarvam = Sarvam({}, outage("429", 10))
    run(talk(line, "शाम को सात बजे", pause=1))
    assert any(values.get("better_time") for _, _, values in line.saved)


def test_hanging_up_during_the_opening_does_not_lose_a_stop(line, monkeypatch):
    line.sarvam, line.disclosed = Sarvam(MEANS), asyncio.Event()
    line.flow.state = State.OPENING

    async def play(_line):
        await asyncio.sleep(6)

    async def publish(_status):
        pass

    line.play, line.publish = play, publish

    async def scenario():
        line.action = asyncio.create_task(line.open())
        await asyncio.sleep(3)
        line.check(STOP, over_line=True)
        await asyncio.sleep(0.1)
        line.dispatch(Event.HUNG_UP)
        line.left = True
        await line.finish()

    run(scenario())
    assert "stop_calls" in did(line)


@pytest.mark.parametrize("seconds", [0, 10])
def test_an_emergency_read_just_as_the_user_joins_still_reaches_them(line, seconds):
    line.sarvam = Sarvam(MEANS, outage("429", seconds))

    async def scenario():
        line.session.input = SimpleNamespace(set_audio_enabled=lambda _on: None)
        line.check(EMERGENCY)
        line.flow.state = State.CONNECTED
        line.flow.outcome = Outcome.CONNECTED
        await line.finish()

    run(scenario())
    assert [kind for _, kind, _ in line.alerts] == ["emergency"]


@pytest.mark.parametrize("second", [None, outage("429", ALWAYS)])
@pytest.mark.parametrize("said", [STOP, EMERGENCY])
def test_while_translating_it_counts_too(line, said, second):
    line.flow.state, line.flow.chatted = State.TRANSLATING, False
    line.flow.outcome = Outcome.CONNECTED
    line.interpreter = object()
    line.sarvam = Sarvam(MEANS, outage("429", ALWAYS), second)

    async def scenario():
        line.said_while_translating(SimpleNamespace(identity=agent.RELATIVE), said)
        await asyncio.sleep(10)
        assert line.flow.state is State.CONNECTED  # the AI goes, the two stay
        await line.finish()

    run(scenario())
    if said == STOP:
        assert {"stop_calls", "may_have_stopped"} & set(did(line))
    else:
        assert [kind for _, kind, _ in line.alerts] == ["emergency"]


def test_a_turn_that_livekit_gives_up_on_is_still_read(line):
    async def scenario():
        line.sarvam, line.turns = Sarvam(MEANS, outage("hangs", 1)), []
        companion = agent.Companion(line, "instructions")
        said = SimpleNamespace(text_content=STOP)
        turn = asyncio.create_task(companion.on_user_turn_completed(None, new_message=said))
        await asyncio.sleep(0.2)
        turn.cancel()
        await asyncio.sleep(0.2)
        line.left = True
        await line.finish()

    run(scenario())
    assert {"stop_calls", "may_have_stopped"} & set(did(line))


def test_prism_is_not_asked_about_a_yes_while_a_turn_is_unread(line, monkeypatch):
    async def never(*_args):
        raise AssertionError("there are more important things to ask")

    monkeypatch.setattr(prism, "is_only_listening", never)

    async def scenario():
        line.sarvam = Sarvam({}, outage("429", ALWAYS))
        await line.check(HARMLESS)
        line.session.agent_state = "speaking"
        line.session.current_speech = SimpleNamespace(allow_interruptions=True)
        event = SimpleNamespace(
            type=agent.stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[SimpleNamespace(text="हाँ")],
        )
        return await line.is_only_listening(event)

    assert run(scenario()) is False


def test_the_chat_does_not_go_on_over_alarming_words(line):
    """It waits for the second reader. With other words it replies as before."""

    async def slow(_elapsed):
        await asyncio.sleep(1)

    async def quiet_after(said):
        line.sarvam = Sarvam(MEANS, outage("429", ALWAYS), slow)
        began = asyncio.get_running_loop().time()
        quiet = await line.check(said)
        return quiet, asyncio.get_running_loop().time() - began

    quiet, _ = run(quiet_after(EMERGENCY))
    assert quiet
    assert line.alerts


def test_other_words_are_answered_as_before(line):
    async def slow(_elapsed):
        await asyncio.sleep(3)

    async def scenario():
        line.sarvam = Sarvam({}, outage("429", ALWAYS), slow)
        began = asyncio.get_running_loop().time()
        quiet = await line.check(HARMLESS)
        return quiet, asyncio.get_running_loop().time() - began

    quiet, seconds = run(scenario())
    assert not quiet
    assert seconds < 2


# --- Prism answers, but isn't sure, and our words hear a stop

FRIENDLY = "यार मत कर ना कॉल, बोल तो दिया"


def test_a_doubtful_stop_pauses_our_calls_and_the_chat_goes_on(line):
    line.sarvam = Sarvam(MEANS, doubts={FRIENDLY})
    run(talk(line, HARMLESS, FRIENDLY, HARMLESS))
    assert did(line).count("may_have_stopped") == 1
    assert "stop_calls" not in did(line)
    assert line.flow.outcome is not Outcome.STOPPED
    assert "recap" in did(line)  # it may have been about something else


def test_whoever_says_it_twice_means_it(line):
    line.sarvam = Sarvam(MEANS, doubts={FRIENDLY})
    run(talk(line, FRIENDLY, HARMLESS, FRIENDLY))
    assert line.flow.outcome is Outcome.STOPPED
    assert "stop_calls" not in did(line), "still not for good: the user asks them"
    first, second = [args[1] for name, args, _ in line.saved if name == "may_have_stopped"]
    assert first == second


def test_a_sure_stop_after_a_doubtful_one_is_final(line):
    line.sarvam = Sarvam(MEANS, doubts={FRIENDLY})
    run(talk(line, FRIENDLY, STOP))
    assert "stop_calls" in did(line)


def test_a_doubtful_stop_counts_while_we_translate_too(line):
    line.sarvam = Sarvam(MEANS, doubts={FRIENDLY})

    async def scenario():
        line.said_while_translating(SimpleNamespace(identity=agent.RELATIVE), FRIENDLY)
        await asyncio.sleep(1)

    run(scenario())
    assert did(line) == ["may_have_stopped"]


# --- Prism looks again when it sounded like a stop


class LooksAgain(Sarvam):
    """Sure at first that UPSET is a stop. The second time it knows better, or doesn't answer."""

    def __init__(self, answers: bool) -> None:
        super().__init__({UPSET: {"stop", "something_else"}})
        self.answers, self.looks = answers, 0

    async def _decide(self, *, questions, **more):
        if "stop_again" in questions:
            self.looks += 1
            if not self.answers:
                raise refusal()
        return await super()._decide(questions=questions, **more)


UPSET = "तुमने मुझे फ़ोन करना बंद क्यों कर दिया, नाराज़ हो क्या?"


def test_a_reproach_changes_nothing(line):
    line.sarvam = LooksAgain(True)
    line.sarvam.means[UPSET] |= {"stop", "something_else"}
    run(talk(line, HARMLESS, UPSET, UPSET))
    assert line.sarvam.looks == 2, "only for what sounded like one"
    assert not {"stop_calls", "may_have_stopped"} & set(did(line))
    assert line.flow.outcome is not Outcome.STOPPED and "recap" in did(line)


def test_unless_prism_answers_only_once(line):
    """Then nobody is sure. The AI says goodbye, and the user has to ask them."""
    line.sarvam = LooksAgain(False)
    run(talk(line, UPSET))
    assert line.flow.outcome is Outcome.STOPPED
    assert "may_have_stopped" in did(line) and "stop_calls" not in did(line)
