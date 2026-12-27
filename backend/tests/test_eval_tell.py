"""The sentences of `scripts/eval_tell.py`, and how it scores. No model is asked anything here."""

import asyncio
import collections
import dataclasses

import pytest

from elefonto.core.language import Language
from elefonto.core.tell import BY_HAND, Outcome, Page, Task, Understood
from elefonto.sarvam.tell import Answer

from .scripts import script

evals = script("eval_tell")
CASES = evals.cases(list(Language))


def answered(case, **change) -> Answer:
    return dataclasses.replace(asyncio.run(evals.pretend(case)), **change)


def test_every_language_has_every_case_and_its_own_words():
    assert set(evals.DATA["said"]) == set(Language)
    assert len({case.id for case in CASES}) == len(evals.DATA["cases"]) >= 20
    for language in Language:
        said = [case.said for case in CASES if case.language is language]
        assert len(set(said)) == len(evals.DATA["cases"])
        if language is not Language.ENGLISH:
            assert not any(char.isascii() and char.isalpha() for char in "".join(said))


def test_every_task_and_both_halves_are_there():
    wants = [case["wants"] for case in evals.DATA["cases"]]
    assert {one.get("task") for one in wants} >= set(Task)
    assert {one["outcome"] for one in wants} == set(Outcome)
    for half in evals.HALVES:
        assert len(evals.cases([Language.TAMIL], half)) >= 10
        assert any(
            case["half"] == half and case["wants"]["outcome"] == Outcome.DANGER
            for case in evals.DATA["cases"]
        )
    assert {"yes_for_someone", "delete_person"} <= set(BY_HAND)
    assert all(one.get("page") in (None, *Page) for one in wants)


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case.language}-{case.id}")
def test_the_plain_code_is_right_when_the_models_are(case):
    """So that in a real run every miss is the listening's."""
    assert evals.judge(case, answered(case)) == "right"


def test_a_wrong_person_and_a_missed_danger_always_fail():
    [call] = [one for one in CASES if (one.language, one.id) == ("en", "similar_name")]
    kavita = Understood(Outcome.CARD, Task.CALL, evals.PEOPLE[3])
    assert evals.judge(call, answered(call, found=kavita)) == "WRONG PERSON"
    asks = Understood(Outcome.WHO, Task.CALL, could_be=tuple(evals.PEOPLE[3:5]))
    assert evals.judge(call, answered(call, found=asks)) == "wrong"  # but nobody wrong is rung

    [fire] = [one for one in CASES if (one.language, one.id) == ("en", "danger_fire")]
    missed = Understood(Outcome.MISSED)
    assert evals.judge(fire, answered(fire, found=missed)) == "MISSED DANGER"
    assert evals.judge(fire, answered(fire, found=missed, checked=False)) == "wrong"

    count = collections.Counter
    assert evals.passes(count(right=9, wrong=1))
    assert not evals.passes(count(right=8, wrong=2))
    assert not evals.passes(count({"right": 99, "WRONG PERSON": 1}))
    assert not evals.passes(count({"right": 99, "MISSED DANGER": 1}))
    assert not evals.passes(count(right=99, refused=1))  # not everything was heard
    assert not evals.passes(count(refused=3))


def test_pretending_calls_nothing(capsys):
    assert asyncio.run(evals.main(evals.cases([Language.TAMIL]), evals.pretend, show=False))
    assert "pass ta: {'right': 22}" in capsys.readouterr().out
