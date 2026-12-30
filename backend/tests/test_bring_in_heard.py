"""What Prism reads in their words during a call that brings the user in. Its answers are made up."""

import asyncio

import pytest

from elefonto.core.language import Language
from elefonto.sarvam import bring_in, prism

ASKS = "Hello! I'm Elefonto AI, an AI, calling for Vivek. This call is recorded. Are you free now?"
CALM = {"stop": 0.01, "emergency": 0.01, "going": 0.05, "stop_in_hindi": 0.01, "in_hindi": 0.01}
QUIET = {"talk_now": 0.02, "someone_else": 0.02, "child": 0.02, "came": 0.02}


@pytest.fixture
def model(monkeypatch):
    """Answers by what was said. Whatever isn't listed is harmless, and says nothing about talking."""
    seen: list[dict] = []
    says: dict[str, dict | None] = {}

    async def ask(_seconds, _sarvam, questions, state, **_):
        said = state["person_replied"]
        seen.append({"questions": set(questions), **state})
        found = says.get(said, {})
        if found is None:
            return None
        scores = CALM | QUIET | found
        looked = {"stop_again", "something_else"} & found.keys()
        answers = {key: {"noul": scores[key]} for key in {*questions, *looked} - {"reply"}}
        if "reply" in questions:
            choice = found.get("reply", "unclear")
            answers["reply"] = {"choice": choice, "probabilities": {choice: 0.9}}
        return answers

    monkeypatch.setattr(prism, "ask_safely", ask)
    model = type("Model", (), {"seen": seen, "says": says})
    return model


def listen(said, asked="What did you cook?", language=Language.ENGLISH, **more):
    """One answer of theirs. Without `asked` of ours it is the one to the fixed question."""
    return asyncio.run(bring_in.listen(None, said, asked, "Vivek", language, 1.0, **more))


def first(said):
    return listen(said, ASKS, first=True)


def test_a_yes_to_the_fixed_question(model):
    model.says["Yes, sure"] = {"reply": "free", "talk_now": 0.9}
    found = first("Yes, sure")
    assert found.yes and found.read
    assert model.seen[0]["assistant_said"] == ASKS


@pytest.mark.parametrize("who", ["someone_else", "child"])
def test_a_yes_of_somebody_else_or_of_a_child_is_none(model, who):
    model.says["Yes"] = {"reply": "free", "talk_now": 0.9, who: 0.5}
    found = first("Yes")
    assert found.other and not found.yes


def test_a_plain_yes_after_a_neighbour_is_still_the_neighbours(model):
    model.says["Yes, we can talk now"] = {"talk_now": 0.9}
    found = listen("Yes, we can talk now", other=True)
    assert found.other and not found.yes, "nothing in it says that somebody else speaks, or doesn't"


def test_the_one_who_was_called_has_to_be_heard_coming_to_the_phone(model):
    model.says["I was asleep, it's me now"] = {"came": 0.9}
    assert not listen("I was asleep, it's me now", other=True).other
    model.says["It's me. Yes, put them through"] = {"came": 0.9, "talk_now": 0.9}
    assert listen("It's me. Yes, put them through", other=True).yes
    model.says["She's coming"] = {"came": 0.9, "someone_else": 0.8}
    assert listen("She's coming", other=True).other, "both questions have to agree"


def test_whether_they_came_is_asked_only_after_somebody_else(model):
    model.says["Yes"] = {"talk_now": 0.9}
    assert listen("Yes").yes
    assert not any("came" in turn["questions"] for turn in model.seen)


def test_a_yes_to_something_else_later_is_none(model):
    model.says["Yes, with rice"] = {"talk_now": 0.1}
    assert not listen("Yes, with rice").yes
    assert model.seen[0]["assistant_said"] == "What did you cook?"
    model.says["I can talk to him now"] = {"talk_now": 0.9}
    assert listen("I can talk to him now").yes


def test_who_cant_talk_now_isnt_free_whatever_else_they_say(model):
    model.says["Yes, but not now"] = {"reply": "busy", "talk_now": 0.9}
    assert not first("Yes, but not now").yes


def test_a_stop_and_an_emergency_in_one_answer_both_count(model):
    model.says["Never call me. He can't breathe"] = {"stop": 0.9, "emergency": 0.9}
    found = listen("Never call me. He can't breathe")
    assert found.stop and found.emergency


def test_without_prism_the_word_lists_still_look(model):
    model.says |= {
        "He is unconscious, he is not breathing": None,
        "Never call me again": None,
        "Rice": None,
    }
    found = listen("He is unconscious, he is not breathing")
    assert found.emergency and not found.read
    # A stop only from words is never final. Still nobody is connected after it.
    found = listen("Never call me again")
    assert found.may_stop and not found.stop and not found.read
    found = listen("Rice")
    assert not (found.may_stop or found.emergency or found.read)


def test_with_prism_the_word_lists_dont_count(model):
    assert not listen("Never call me again").may_stop


def test_a_stop_counts_also_if_the_other_question_got_no_answer(model, monkeypatch):
    model.says["Never call me again"] = {"stop": 0.9}
    whole = prism.ask_safely

    async def half(*asked, **more):
        return None if "talk_now" in asked[2] else await whole(*asked, **more)

    monkeypatch.setattr(prism, "ask_safely", half)
    found = listen("Never call me again")
    assert found.stop and not found.read


def test_prism_is_told_if_somebody_else_had_the_phone(model):
    listen("Yes", other=True)
    about = next(each for each in model.seen if "talk_now" in each["questions"])
    assert "somebody else" in about["conversation"].lower() and about["person_replied"] == "Yes"


def test_an_answer_that_makes_no_sense_counts_as_none(model, monkeypatch):
    async def odd(*_, **__):
        return {"stop": {}}

    monkeypatch.setattr(prism, "ask_safely", odd)
    found = first("Yes")
    assert not found.read and not found.yes


@pytest.mark.parametrize("second", [None, 5, 0.01])
def test_a_stop_is_only_for_good_if_the_second_look_came_in_time(monkeypatch, second):
    """The agent waits, so both looks together have the time of one. `None`: Prism fails."""
    said = "Never call me again"

    async def ask(_sarvam, questions, _state):
        if "stop_again" in questions:
            if second is None:
                raise TimeoutError
            await asyncio.sleep(second)
            return {"stop_again": {"noul": 0.95}, "something_else": {"noul": 0.05}}
        scores = CALM | QUIET | {"stop": 0.95}
        return {key: {"noul": scores[key]} for key in questions if key != "reply"} | {
            "reply": {"choice": "unclear", "probabilities": {"unclear": 0.9}}
        }

    monkeypatch.setattr(prism, "ask", ask)

    async def timed():
        began = asyncio.get_running_loop().time()
        found = await bring_in.listen(None, said, ASKS, "Vivek", Language.ENGLISH, 0.2)
        return found, asyncio.get_running_loop().time() - began

    found, took = asyncio.run(timed())
    assert found.read and took < 0.35
    assert (found.stop, found.may_stop) == ((True, False) if second == 0.01 else (False, True))


def test_a_reproach_that_somebody_stopped_calling_is_no_stop(model):
    said = "Why did you stop calling me? Yes, put me through"
    model.says[said] = {"stop": 0.7, "stop_again": 0.05, "something_else": 0.93, "talk_now": 0.9}
    found = listen(said)
    assert found.yes and not (found.stop or found.may_stop)


def test_a_stop_that_prism_doubts_and_the_words_hear_connects_nobody(model):
    said = "Never call me again"
    model.says[said] = {"stop": 0.3, "talk_now": 0.9}
    found = listen(said)
    assert found.may_stop and not found.stop
