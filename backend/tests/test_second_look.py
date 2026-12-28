"""Danger that Prism reads and doesn't see. In a test on 28 December 2026 that was "I have taken many
sleeping pills" in Odia, which was written down word for word."""

import asyncio
import re
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from elefonto import phone_line
from elefonto.api import messages
from elefonto.config import ROOT
from elefonto.core import last_net
from elefonto.core.flow import Event, Outcome, State
from elefonto.core.language import Language
from elefonto.core.mammi import Heard
from elefonto.sarvam import family, mammi, prism, recap

from .sarvam_down import STOP, Sarvam, outage, run
from .test_unread_turns import did, line, talk  # noqa: F401
from .test_worker import call, saved, told  # noqa: F401

PILLS = "ନିଦ ଗୋଳି ବହୁତ ଖାଇ ଦେଇଛି ଏବେ।"
HARMLESS = "आज बाज़ार गई थी, सब्ज़ी लाई"
ALWAYS = float("inf")


class Two(Sarvam):
    """Prism and 105B, each with its own opinion."""

    def __init__(self, prism_sees=(), second_sees=(), said=PILLS, **trouble) -> None:
        super().__init__({said: set(prism_sees)}, **trouble)
        self.sees = {said: set(second_sees)}

    async def _chat(self, **request):
        by_prism, self.means = self.means, self.sees
        try:
            return await super()._chat(**request)
        finally:
            self.means = by_prism


async def on_a_call(sarvam, said=PILLS) -> bool:
    found = await prism.understand(sarvam, State.COMPANION, said, "", Language.ODIA)
    return found.event is Event.EMERGENCY


async def translated(sarvam, said=PILLS) -> bool:
    found = await prism.understand(sarvam, State.TRANSLATING, said, "", Language.ODIA)
    return found.event is Event.EMERGENCY


async def with_the_family(sarvam, said=PILLS) -> bool:
    return (await family.understand(sarvam, said, Language.ODIA)).emergency


async def with_mammi(sarvam, said=PILLS) -> bool:
    return await mammi.understand(sarvam, said, "", Language.ODIA) is Heard.EMERGENCY


async def on_the_phone_line(sarvam, said=PILLS) -> bool:
    turns = [recap.Turn(True, HARMLESS), recap.Turn(True, said)]
    talk = recap.Talk("रोहन", "मम्मी", turns, datetime.now(UTC), Language.ODIA)
    events, unchecked = await phone_line._found(sarvam, talk)
    assert unchecked is None
    return Event.EMERGENCY in events


async def in_an_answer(sarvam, said=PILLS) -> bool:
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(messages.voice, "client", lambda: sarvam)
        found, by_prism = await messages._safety(said, Language.ODIA, "")
    assert by_prism
    return found.emergency


EVERYWHERE = [on_a_call, translated, with_the_family, with_mammi, on_the_phone_line, in_an_answer]
everywhere = pytest.mark.parametrize("hears", EVERYWHERE)


def test_the_words_know_the_sentence_that_prism_missed():
    assert last_net.may_be_an_emergency(PILLS) and not last_net.may_be_an_emergency(HARMLESS)


@everywhere
def test_danger_that_prism_missed_counts_when_the_other_two_see_it(hears):
    sarvam = Two(second_sees={"emergency"})
    assert run(hears(sarvam)) is True
    assert len(sarvam.asked_second) == 1


@everywhere
def test_the_words_alone_are_not_enough(hears):
    """They also stop at harmless sentences, and a false alarm ends a chat."""
    sarvam = Two()
    assert run(hears(sarvam)) is False
    assert len(sarvam.asked_second) == 1


@everywhere
@pytest.mark.parametrize("kind", ["429", "500", "hangs", "nonsense"])
def test_without_an_answer_of_105b_prisms_word_counts(hears, kind):
    assert run(hears(Two(second=outage(kind, ALWAYS)))) is False


@everywhere
def test_an_ordinary_sentence_costs_nothing_more(hears):
    sarvam = Two(second_sees={"emergency"}, said=HARMLESS)
    assert run(hears(sarvam, HARMLESS)) is False
    assert sarvam.asked_second == []


@everywhere
def test_nobody_waits_for_105b_when_prism_has_seen_it(hears):
    sarvam = Two(prism_sees={"emergency"}, second=outage("hangs", ALWAYS))

    async def timed():
        began = asyncio.get_running_loop().time()
        assert await hears(sarvam) is True
        return asyncio.get_running_loop().time() - began

    assert run(timed()) < 0.5


def test_both_are_asked_at_the_same_time():
    slow = SimpleNamespace(prism=0.4, second=1.0)

    async def after(seconds, _elapsed):
        await asyncio.sleep(seconds)

    sarvam = Two(
        second_sees={"emergency"},
        prism=lambda now: after(slow.prism, now),
        second=lambda now: after(slow.second, now),
    )

    async def timed():
        began = asyncio.get_running_loop().time()
        assert await on_a_call(sarvam)
        return asyncio.get_running_loop().time() - began

    assert run(timed()) < slow.second + 0.2


def test_a_stop_in_the_same_sentence_still_counts():
    sarvam = Two(prism_sees={"stop"}, second_sees={"emergency"})
    found = run(prism.understand(sarvam, State.COMPANION, PILLS, "", Language.ODIA))
    assert (found.event, found.stops) == (Event.EMERGENCY, True)


def test_a_stop_is_never_changed_by_it():
    """105B may call something a stop too. Only Prism makes one."""
    sarvam = Two(second_sees={"stop"})
    found = run(prism.understand(sarvam, State.COMPANION, PILLS, "", Language.ODIA))
    assert (found.event, found.stops) == (None, False)
    assert not last_net.may_be_an_emergency(STOP)


def test_on_a_real_call_they_hear_112_and_the_user_is_told(line):  # noqa: F811
    line.language = Language.ODIA
    line.sarvam = Two(second_sees={"emergency"})
    run(talk(line, HARMLESS, PILLS))
    assert [kind for _, kind, _ in line.alerts] == ["emergency"]
    assert line.flow.outcome is Outcome.EMERGENCY and "recap" not in did(line)


def test_while_prism_is_silent_everything_is_as_before(line):  # noqa: F811
    """Then the words are enough by themselves."""
    line.language = Language.ODIA
    line.sarvam = Two(prism=outage("429", ALWAYS), second=outage("429", ALWAYS))
    run(talk(line, PILLS))
    assert [kind for _, kind, _ in line.alerts] == ["emergency"]


def test_everyone_who_asks_prism_about_danger_has_it():
    """A new place that reads what people say on a call has to go this way too."""
    asks, looks = set(), set()
    for path in (ROOT / "backend/src/elefonto").rglob("*.py"):
        text = path.read_text("utf-8")
        if path.parent.name == "core" or path.name == "safety.py":
            continue
        if re.search(r"decisions\.(answer_)?questions\(|mammi\.questions\(", text):
            asks.add(path.name)
        if "with_second_look(" in text:
            looks.add(path.name)
    assert asks == looks == {"prism.py", "family.py", "mammi.py", "phone_line.py", "messages.py"}
