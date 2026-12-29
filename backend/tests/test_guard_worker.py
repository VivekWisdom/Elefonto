"""The guard on a call: what it does with the room, whoever does what in it."""

import asyncio
import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from elefonto import faults, guarding, store, usage
from elefonto.core.guard import Heard, Line, Outcome, Sign, State
from elefonto.core.language import Language
from elefonto.rooms import ANSWER_TOPIC, DECLINE, HOST, RELATIVE
from elefonto.sarvam import guard as checker
from elefonto.sarvam import voice
from elefonto.stores import guard as calls
from elefonto.worker import agent
from elefonto.worker import guard as worker

SECRET = "A sentence that nobody may read later."
ERRAND = {"why": 0.9, "errand": 0.9}
FRAUD = dict.fromkeys((Sign.CODE, Sign.THREAT, Sign.NO_CHECK), 0.9)


class Room:
    name = "call-x"

    def __init__(self) -> None:
        self.remote_participants = {RELATIVE: SimpleNamespace(track_publications={})}
        self.local_participant = SimpleNamespace(unpublish_track=self.gone)

    async def gone(self, _sid) -> None: ...


@pytest.fixture
def line(monkeypatch, no_database):
    """A call that has begun. `said` has its lines, `rows` what is saved, `told` who hears of it."""
    monkeypatch.setenv("GUARD", "1")
    monkeypatch.setattr(worker, "LAST_QUIET_SECONDS", 0)
    seen = SimpleNamespace(said=[], rows={}, told=[], left=[], ended=[], rings=True, order=[])

    async def remove(wanted):
        seen.left.append(wanted.identity)
        seen.room.remote_participants.pop(wanted.identity, None)

    async def update(_wanted): ...

    async def save(_call_id, **values):
        seen.rows |= values
        seen.order.append("saved")

    async def tell(_call, report):
        seen.told.append(report)
        return True

    async def ring(_call, message):
        seen.rows["message"] = message
        return seen.rings

    async def note(*_): ...

    room = SimpleNamespace(remove_participant=remove, update_room_metadata=update)
    seen.room = Room()
    ctx = SimpleNamespace(
        room=seen.room,
        job=SimpleNamespace(room=seen.room),
        api=SimpleNamespace(room=room),
        shutdown=lambda reason="": seen.ended.append(reason),
    )
    monkeypatch.setattr(calls, "save", save)
    monkeypatch.setattr(guarding, "tell", tell)
    monkeypatch.setattr(guarding, "ring", ring)
    monkeypatch.setattr(faults, "note", note)
    monkeypatch.setattr(usage, "save", note)
    monkeypatch.setattr(worker.voice, "client", lambda: None)
    record = calls.GuardCall(
        uuid4(),
        store.User(1, "Kamla", is_owner=True),
        Language.ENGLISH,
        False,
        datetime.now(UTC),
        "waiting",
        None,
        None,
        answered=False,
        ended=False,
    )

    async def begin(**changed):
        made = worker.StrangerCall(ctx, worker.GuardCall(**(vars(record) | changed)))

        async def play(clip, _line):
            seen.said.append(clip)

        made.play = play
        made.clips = SimpleNamespace(get=clip, stop=lambda: None, ready={})
        await made.perform(made.guard.begin())
        return made

    async def clip(line):
        return SimpleNamespace(text=str(line), line=line)

    seen.begin = begin
    seen.lines = lambda: [one.line for one in seen.said]
    return seen


def hears(monkeypatch, *found: Heard | dict):
    """What the checks find, one turn after the other."""
    left = list(found)

    async def hear(_sarvam, said, _language, **_):
        one = left.pop(0)
        return one if isinstance(one, Heard) else Heard(said, **one)

    monkeypatch.setattr(checker, "hear", hear)


async def settle(call) -> None:
    for _ in range(200):
        await asyncio.sleep(0.005)
        busy = [t for t in call.tasks if t is not call.ringing]
        if not busy and not call.saves:
            return


def run(line, work, **changed):
    async def whole():
        call = await line.begin(**changed)
        await work(call)
        await settle(call)
        if call.left:
            await call.finish()
        return call

    return asyncio.run(whole())


async def rings(call, said="A parcel.") -> None:
    """They say why, and what they need. Takes two turns of `hears`."""
    call.heard(said)
    await settle(call)
    assert call.guard.state is State.ASKING
    call.heard("Only the gate.")
    await settle(call)


def joins(line, call, identity=HOST):
    line.room.remote_participants[identity] = SimpleNamespace(track_publications={})
    call.on_participant(SimpleNamespace(identity=identity))


def test_the_parent_comes_in_and_the_guard_goes(line, monkeypatch):
    hears(monkeypatch, {"rest": ERRAND}, {})

    async def work(call):
        await rings(call, SECRET)
        assert call.guard.state is State.RINGING
        assert (
            line.rows["message"] == f"{SECRET} Only the gate."
        )  # the parent reads it while it rings
        joins(line, call)

    run(line, work)
    assert line.lines() == [
        Line.HELLO,
        Line.WHO_AND_WHY,
        Line.WHAT_THEY_NEED,
        Line.HOLD,
        Line.THROUGH,
    ]
    assert line.left == []  # both stay
    assert line.ended == ["the guard left the call"]
    assert line.rows["outcome"] is Outcome.PUT_THROUGH
    assert line.rows["message"] is None  # and nothing of it is kept
    assert line.told[-1]["outcome"] is Outcome.PUT_THROUGH


def test_the_parent_is_never_left_with_somebody_who_was_found_out(line, monkeypatch):
    """They picked up in the very moment in which the guard heard something."""
    hears(monkeypatch, {"rest": ERRAND}, {}, {"signs": {Sign.CODE: 0.9}})

    async def work(call):
        await rings(call)
        call.heard("And the code.")
        await settle(call)
        joins(line, call)
        await settle(call)
        assert line.left == [HOST]
        assert call.guard.state is State.MESSAGE

    run(line, work)
    assert Line.THROUGH not in line.lines()


@pytest.mark.parametrize("how", ["declined", "no phone may ring"])
def test_not_now_and_nobody_there_sound_the_same(line, monkeypatch, how):
    hears(monkeypatch, {"rest": ERRAND}, {})
    line.rings = how == "declined"

    async def work(call):
        await rings(call)
        if how == "declined":
            sent = SimpleNamespace(participant=None, topic=ANSWER_TOPIC, data=DECLINE)
            call.on_data(sent)
            await settle(call)
        assert call.guard.state is State.MESSAGE

    run(line, work)
    assert line.lines()[-2:] == [Line.CANT_CONNECT, Line.ANYTHING_ELSE]
    assert line.rows["rings_until"] is None


def test_only_our_server_can_say_not_now(line, monkeypatch):
    hears(monkeypatch, {"rest": ERRAND}, {})

    async def work(call):
        await rings(call)
        them = SimpleNamespace(identity=RELATIVE)
        call.on_data(SimpleNamespace(participant=them, topic=ANSWER_TOPIC, data=DECLINE))
        await settle(call)
        assert call.guard.state is State.RINGING
        call.ringing.cancel()

    run(line, work)


def test_clear_danger_is_turned_away_and_the_family_is_told(line, monkeypatch):
    hears(monkeypatch, {"signs": FRAUD, "rest": {"why": 0.9}})

    async def work(call):
        call.heard(SECRET)

    run(line, work)
    assert line.lines()[-1] is Line.TURNED_AWAY
    assert line.left == [RELATIVE]
    assert line.told[-1]["outcome"] is Outcome.TURNED_AWAY
    assert SECRET not in str(line.rows) + str(line.told)


def test_an_emergency_is_told_at_once_and_only_once(line, monkeypatch):
    hears(monkeypatch, {"emergency": True}, {"rest": {"nothing_more": 0.9}})

    async def work(call):
        call.heard("He has collapsed.")
        await settle(call)
        assert len(line.told) == 1  # while the call goes on
        assert call.left is False
        call.heard("No.")

    run(line, work)
    assert line.lines()[2:5] == [Line.IN_DANGER, Line.TELLING, Line.ANYTHING_ELSE]
    assert [report["outcome"] for report in line.told] == [Outcome.EMERGENCY]


def test_an_emergency_doesnt_wait_until_they_stop_talking(line, monkeypatch):
    hears(monkeypatch, {"emergency": True})

    async def work(call):
        call.speaking = True
        call.heard("Fire!")
        await settle(call)
        assert Line.IN_DANGER in line.lines()

    run(line, work)


def test_it_waits_while_they_go_on(line, monkeypatch):
    hears(monkeypatch, {}, {"rest": ERRAND})

    async def work(call):
        call.speaking = True
        call.heard("Hello?")
        await asyncio.sleep(0.12)
        assert len(line.said) == 2  # nothing yet
        call.heard("I've brought a parcel.")
        call.speaking = False
        await settle(call)

    run(line, work)
    assert line.lines()[2:] == [Line.WHAT_THEY_NEED]


def test_turns_are_noted_in_the_order_in_which_they_were_said(line, monkeypatch):
    waits = {"first": 0.05, "second": 0}

    async def hear(_sarvam, said, _language, **_):
        await asyncio.sleep(waits[said])
        return Heard(said, rest={"why": 0.9})

    monkeypatch.setattr(checker, "hear", hear)

    async def work(call):
        call.speaking = True
        call.heard("first")
        call.heard("second")
        call.speaking = False

    call = run(line, work)
    assert call.guard.told == ["first second"]


def test_hanging_up_is_an_end_too(line, monkeypatch):
    hears(monkeypatch, {"signs": {Sign.CODE: 0.9, Sign.THREAT: 0.8}})

    async def work(call):
        call.speaking = True
        call.heard("The code!")
        line.room.remote_participants.pop(RELATIVE)
        call.on_left(SimpleNamespace(identity=RELATIVE))

    run(line, work)
    assert line.ended == ["the guard left the call"]
    assert line.rows["outcome"] is Outcome.HUNG_UP
    assert line.told[-1]["worrying"] is True


def test_when_it_cant_hear_it_says_so_and_goes(line):
    async def work(call):
        await call.broken()

    run(line, work)
    assert line.lines()[-1] is Line.TECHNICAL
    assert line.left == [RELATIVE]
    assert line.rows["outcome"] is Outcome.FAILED


def test_a_line_that_cant_be_spoken_ends_the_call_and_never_leaves_silence(line, monkeypatch):
    hears(monkeypatch, {})

    async def work(call):
        ready = call.clips.get

        async def clip(line_):
            if line_ is Line.WHO_AND_WHY:
                raise worker.NoClip(line_)
            return await ready(line_)

        call.clips.get = clip
        call.heard("Hello?")

    run(line, work)
    assert line.lines()[-1] is Line.TECHNICAL
    assert line.left == [RELATIVE]


def test_silence_is_asked_about_and_then_ends_the_call(line, monkeypatch):
    monkeypatch.setattr(worker, "SILENCE_SECONDS", 0)

    async def work(call):
        call.keep(call.watch())
        await asyncio.wait_for(call.over.wait(), 5)

    run(line, work)
    assert line.lines()[2:] == [Line.STILL_THERE, Line.STILL_THERE, Line.GOODBYE]
    assert line.left == [RELATIVE]


def test_the_parents_microphone_is_never_heard(line):
    async def work(call):
        asked = []
        track = SimpleNamespace(set_subscribed=asked.append)
        call.on_published(track, SimpleNamespace(identity=HOST))
        assert asked == []
        call.on_published(track, SimpleNamespace(identity=RELATIVE))
        assert asked == [True]

    run(line, work)


def test_nothing_that_was_said_is_logged(line, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    hears(monkeypatch, {"rest": {"why": 0.9}}, {"rest": {"nothing_more": 0.9}})

    async def work(call):
        call.heard(SECRET)
        await settle(call)
        call.heard("No.")

    run(line, work)
    assert line.rows["message"] == SECRET  # they were told that it is passed on
    assert SECRET not in caplog.text
    assert SECRET not in str(line.rows["steps"])


def test_it_goes_on_in_the_callers_language_only_if_it_may(line, monkeypatch):
    monkeypatch.setattr(worker.Clips, "prepare_rest", lambda self: None)
    tamil = "நான் ஒரு பார்சல் கொண்டு வந்திருக்கேன்."
    hears(monkeypatch, {}, {})

    async def work(call):
        call.follow("Hello?")
        assert call.language is Language.HINDI
        call.follow(tamil)
        assert call.language is Language.TAMIL

    run(line, work, finds_language=True, language=Language.HINDI)

    async def chosen(call):
        call.follow(tamil)
        assert call.language is Language.HINDI

    run(line, chosen, language=Language.HINDI)


@pytest.mark.parametrize("why_not", ["off", "over", "used", "late", "unknown"])
def test_a_room_is_answered_only_once_and_only_while_it_is_on(line, monkeypatch, why_not):
    ages = {"late": datetime(2026, 1, 1, tzinfo=UTC)}
    found = SimpleNamespace(
        ended=why_not == "over",
        state="asking" if why_not == "used" else "waiting",
        created_at=ages.get(why_not, datetime.now(UTC)),
    )

    async def find(_call_id):
        return None if why_not == "unknown" else found

    monkeypatch.setattr(calls, "find", find)
    if why_not == "off":
        monkeypatch.delenv("GUARD")
    assert asyncio.run(worker.for_guard(None, uuid4())) is None


def test_a_room_of_the_guards_never_gets_the_companion(line, monkeypatch):
    ran = []

    async def find_call(_call_id):
        return None

    async def for_guard(_ctx, _call_id):
        return SimpleNamespace(run=lambda: went())

    async def went():
        ran.append("guard")

    monkeypatch.setattr(store, "find_call", find_call)
    monkeypatch.setattr(agent, "for_guard", for_guard)
    monkeypatch.setattr(agent, "running", {})
    job = SimpleNamespace(id="job", room=SimpleNamespace(name=f"call-{uuid4()}"))
    asyncio.run(agent.call(SimpleNamespace(job=job)))
    assert ran == ["guard"]


def test_the_voice_is_the_ais_own_and_never_a_copied_one(line, monkeypatch):
    spoken = []

    async def companion_clip(_sarvam, text, language, *_):
        spoken.append((text, language))
        return voice.Clip(text, None)

    monkeypatch.setattr(worker.voice, "companion_clip", companion_clip)

    async def work(call):
        clips = worker.StrangerCall.clips_in(call, Language.TAMIL)
        for each in Line:
            await clips.get(each)

    run(line, work)
    assert len(spoken) == len(Line)
    assert {language for _, language in spoken} == {Language.TAMIL}


def test_the_end_of_the_job_saves_what_happened(line, monkeypatch):
    """The worker ends every kind of call in the same way (`agent.after_call`)."""
    hears(monkeypatch, {"signs": FRAUD, "rest": {"why": 0.9}})

    async def gone(): ...

    async def whole():
        call = await line.begin()
        call.heard(SECRET)
        await settle(call)
        call.ctx.job.id = "job"
        call.ctx.room.disconnect = gone
        agent.running["job"] = call
        await agent.after_call(call.ctx)
        await settle(call)

    asyncio.run(whole())
    assert line.rows["outcome"] is Outcome.TURNED_AWAY
    assert not agent.running
