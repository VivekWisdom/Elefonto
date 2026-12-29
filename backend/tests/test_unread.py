"""Whatever Prism does, nothing said in a family call is forgotten before a stop or an emergency was
looked for in it."""

import asyncio

import pytest

from elefonto.core import decisions
from elefonto.core.flow import Event, State
from elefonto.core.language import Language
from elefonto.worker.unread import Turn, Unread

from .sarvam_down import EMERGENCY, STOP, Sarvam, outage, run

ODD = "वो जो चीज़ है ना, उसका क्या हुआ"  # neither the words nor a model say what it is
MEANS = {STOP: {"stop", "stop_in_hindi"}, EMERGENCY: {"emergency"}}
ALWAYS = float("inf")

OUTAGES = {
    "refuses for 10 s": ("429", 10),
    "refuses all along": ("429", ALWAYS),
    "breaks all along": ("500", ALWAYS),
    "hangs all along": ("hangs", ALWAYS),
    "talks nonsense": ("nonsense", ALWAYS),
}


def read(sarvam, *said, after=(60, 120)) -> tuple[list[str], Unread]:
    """What was found in them, and by whom, with the end of the call right after."""
    found = []

    def looked(_turn, seen):
        found.extend(f"looked: {name}" for name in ("stop", "emergency") if getattr(seen, name))

    def late(_turn, reading):
        if reading.event is Event.EMERGENCY:
            found.append("Prism: emergency")
        if reading.stops:
            found.append("Prism: stop")

    async def scenario():
        unread = Unread(sarvam, Language.HINDI, looked, late)
        for one in said:
            unread.add(Turn(State.TRANSLATING, one, "", language=Language.HINDI))
        await unread.read_the_rest(*after)
        return unread

    return found, run(scenario())


@pytest.mark.parametrize("second", ["well", "down"])
@pytest.mark.parametrize("trouble", OUTAGES)
@pytest.mark.parametrize(("said", "what"), [(STOP, "stop"), (EMERGENCY, "emergency")])
def test_nothing_is_lost_whatever_prism_does(trouble, second, said, what):
    other = outage("429", ALWAYS) if second == "down" else None
    found, unread = read(Sarvam(MEANS, outage(*OUTAGES[trouble]), other), said)
    assert f"looked: {what}" in found
    if trouble == "refuses for 10 s":
        assert f"Prism: {what}" in found and unread.turns == []


@pytest.mark.parametrize("who", ["Prism", "105B"])
def test_an_emergency_that_no_list_knows_is_found_long_after_the_call(who):
    back, never = outage("429", 50), outage("429", ALWAYS)
    models = (back, never) if who == "Prism" else (never, back)
    found, _ = read(Sarvam({ODD: {"emergency"}}, *models), ODD)
    assert found == ["Prism: emergency" if who == "Prism" else "looked: emergency"]


def test_one_that_nobody_could_read_leaves_a_doubt():
    down = outage("429", ALWAYS)
    _, unread = read(Sarvam({}, down, down), ODD, "हाँ")
    assert [turn.leaves_doubt for turn in unread.turns] == [True, False]


def test_a_refusal_is_not_kept_up():
    sarvam = Sarvam(MEANS, outage("429", ALWAYS))
    read(sarvam, *[ODD] * 6)
    in_a_minute = [at for at in sarvam.asked_prism if at < 60]
    assert len(in_a_minute) < 60  # Prism allows 120, and the others in the call need them


def test_an_answer_that_breaks_something_doesnt_end_the_asking(monkeypatch):
    """The next try has to come, or the turn would be forgotten."""
    tries, reads = [], decisions.read

    def no_sense_twice(state, found, *more):
        if found is None:
            return reads(state, found, *more)
        tries.append(1)
        if len(tries) < 3:
            raise KeyError("answers")
        return Event.EMERGENCY

    monkeypatch.setattr(decisions, "read", no_sense_twice)
    found, _ = read(Sarvam({}, None, outage("429", ALWAYS)), ODD)
    assert found == ["Prism: emergency"]


def test_the_time_after_a_call_has_an_end():
    down = outage("hangs", ALWAYS)

    async def scenario():
        unread = Unread(Sarvam({}, down, down), Language.HINDI, lambda *_: None, lambda *_: None)
        unread.add(Turn(State.TRANSLATING, ODD, ""))
        began = asyncio.get_running_loop().time()
        await unread.read_the_rest(60, 120)
        return asyncio.get_running_loop().time() - began

    assert run(scenario()) <= 121
