"""What Prism reads in their words during a call that brings the user in. Its answers are made up."""

import asyncio

import pytest

from elefonto.core.language import Language
from elefonto.sarvam import bring_in, prism

ASKS = "Hello! I'm Elefonto AI, an AI, calling for Vivek. This call is recorded. Are you free now?"
CALM = {"stop": 0.01, "emergency": 0.01, "going": 0.05, "stop_in_hindi": 0.01, "in_hindi": 0.01}
QUIET = {"talk_now": 0.02, "someone_else": 0.02, "child": 0.02}


@pytest.fixture
def model(monkeypatch):
    """Answers by what was said. Whatever isn't listed is harmless, and says nothing about talking."""
    seen: list[dict] = []
    says: dict[str, dict | None] = {}

    async def ask(_seconds, _sarvam, questions, state):
        said = state["person_replied"]
        seen.append({"questions": set(questions), **state})
        found = says.get(said, {})
        if found is None:
            return None
        scores = CALM | QUIET | found
        answers = {key: {"noul": scores[key]} for key in questions if key != "reply"}
        if "reply" in questions:
            choice = found.get("reply", "unclear")
            answers["reply"] = {"choice": choice, "probabilities": {choice: 0.9}}
        return answers

    monkeypatch.setattr(prism, "ask_safely", ask)
    model = type("Model", (), {"seen": seen, "says": says})
    return model


def listen(turns, already=0, language=Language.ENGLISH):
    return asyncio.run(bring_in.listen(None, turns, already, "Vivek", language, 1.0))


def talk(*said: str, asks=ASKS):
    """The agent asks, they answer, and so on."""
    turns = [(False, asks)]
    for n, text in enumerate(said):
        turns += [(False, "What did you cook?")] if n else []
        turns.append((True, text))
    return turns


def test_a_yes_to_the_fixed_question(model):
    model.says["Yes, sure"] = {"reply": "free", "talk_now": 0.9}
    found = listen(talk("Yes, sure"))
    assert found.yes and found.read and found.turns == 1
    assert model.seen[0]["assistant_said"] == ASKS


@pytest.mark.parametrize("who", ["someone_else", "child"])
def test_a_yes_of_somebody_else_or_of_a_child_is_none(model, who):
    model.says["Yes"] = {"reply": "free", "talk_now": 0.9, who: 0.5}
    found = listen(talk("Yes"))
    assert found.other and not found.yes


def test_a_yes_to_something_else_later_is_none(model):
    model.says["Yes, with rice"] = {"talk_now": 0.1}
    assert not listen(talk("I'm cooking", "Yes, with rice")).yes
    model.says["I can talk to him now"] = {"talk_now": 0.9}
    assert listen(talk("I'm cooking", "I can talk to him now"), already=1).yes


def test_who_cant_talk_now_isnt_free_whatever_else_they_say(model):
    model.says["Yes, but not now"] = {"reply": "busy", "talk_now": 0.9}
    assert not listen(talk("Yes, but not now")).yes


def test_a_yes_that_was_missed_is_found_with_the_next_answer(model):
    model.says |= {"Yes": {"reply": "free", "talk_now": 0.9}, "Rice": {}}
    model.says["Rice"] = None
    assert not listen(talk("Yes", "Rice")).read
    model.says["Rice"] = {}
    found = listen(talk("Yes", "Rice"))
    assert found.yes and found.read and found.turns == 2


def test_what_was_read_isnt_asked_again(model):
    found = listen(talk("Yes", "Rice"), already=2)
    assert not model.seen and found.read and found.turns == 2 and not found.yes


def test_a_stop_and_an_emergency_count_wherever_they_were_said(model):
    model.says |= {"Stop calling me": {"stop": 0.9}, "He can't breathe": {"emergency": 0.9}}
    assert listen(talk("Stop calling me", "Rice")).stop
    both = listen(talk("Stop calling me", "He can't breathe"))
    assert both.stop and both.emergency


def test_without_prism_the_word_lists_still_look(model):
    model.says |= {"He is unconscious, he is not breathing": None, "Never call me again": None}
    found = listen(talk("He is unconscious, he is not breathing"))
    assert found.emergency and not found.read
    # A stop only from words is never final. It isn't lost: nobody is connected before it was read.
    found = listen(talk("Never call me again"))
    assert not found.stop and not found.read


def test_a_stop_counts_also_if_the_other_question_got_no_answer(model, monkeypatch):
    model.says["Never call me again"] = {"stop": 0.9}
    whole = prism.ask_safely

    async def half(seconds, sarvam, questions, state):
        return None if "talk_now" in questions else await whole(seconds, sarvam, questions, state)

    monkeypatch.setattr(prism, "ask_safely", half)
    found = listen(talk("Never call me again"))
    assert found.stop and not found.read


def test_after_a_long_silence_of_prism_all_of_it_is_read_with_few_requests(model):
    said = [f"Answer {n}" for n in range(9)]
    found = listen(talk(*said))
    assert found.read and found.turns == 9 and len(model.seen) <= 6
    assert all(any(text in each["person_replied"] for each in model.seen) for text in said)


def test_who_speaks_is_judged_from_the_talk_so_far(model):
    listen(talk("This is her neighbour", "Yes"), already=1)
    about = next(each for each in model.seen if "talk_now" in each["questions"])
    assert "neighbour" in about["conversation"] and about["person_replied"] == "Yes"


def test_an_answer_that_makes_no_sense_counts_as_none(model, monkeypatch):
    async def odd(*_):
        return {"stop": {}}

    monkeypatch.setattr(prism, "ask_safely", odd)
    found = listen(talk("Yes"))
    assert not found.read and not found.yes
