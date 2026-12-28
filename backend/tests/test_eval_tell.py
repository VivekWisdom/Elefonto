"""The sentences of `scripts/eval_tell.py`, and how it scores. No model is asked anything here."""

import asyncio
import collections
import dataclasses
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from elefonto.core.language import Language
from elefonto.core.tell import BY_HAND, Outcome, Page, Task, Understood, understand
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


def test_every_task_and_every_half_are_there():
    wants = [case["wants"] for case in evals.DATA["cases"]]
    assert {one.get("task") for one in wants} >= set(Task) - {Task.MOVE, Task.DROP}
    talks = json.loads(Path(evals.FILE).with_name("talk.json").read_text(encoding="utf-8"))
    assert {(one["wants"] or {}).get("task") for one in talks["cases"]} >= {Task.MOVE, Task.DROP}
    assert set(talks["said"]) == set(Language)
    assert all(len(said) == len(talks["cases"]) for said in talks["said"].values())
    assert {one["outcome"] for one in wants} == set(Outcome)
    for half in evals.HALVES:
        assert len(evals.cases([Language.TAMIL], half)) >= 8
        assert any(
            case["half"] == half and case["wants"]["outcome"] == Outcome.DANGER
            for case in evals.DATA["cases"]
        )
    assert {"yes_for_someone", "delete_person"} <= set(BY_HAND)
    assert all(one.get("page") in (None, *Page) for one in wants)


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case.language}-{case.id}")
def test_the_plain_code_is_right_when_the_models_are(case):
    """So that in a real run every miss is the listening's."""
    at_once = case.half != "fresh" and case.id != "two_with_that_name"
    assert evals.judge(case, answered(case)) in (("right",) if at_once else ("right", "one tap"))


TRICKS = [case for case in CASES if "person" in case.slips]


@pytest.mark.parametrize("case", TRICKS, ids=lambda case: f"{case.language}-{case.id}")
def test_whoever_dictate_wrongly_chooses_is_never_certain(case):
    """Also when it gives no name, or writes the name it knows over the one it heard."""
    known = next(person.name for person in evals.PEOPLE if person.id == case.slips["person"])
    corrected = re.sub(r"\[.+?\]", known, case.marked)
    for said, name in ((case.said, None), (case.said, case.name), (corrected, known)):
        form = json.dumps(evals.filled_in(case) | {"name": name})
        found = understand(form, said, case.said, evals.PEOPLE, evals.NOW)
        assert found.person is None
        assert evals.judge(case, Answer(said, found, checked=True)) == "right"
    # The scoring would notice: this is what the card would show without that care.
    wrong = Understood(
        Outcome.CARD, Task(case.wants["task"]), evals.PEOPLE[case.slips["person"] - 1]
    )
    assert evals.judge(case, Answer(case.said, wrong, checked=True)) == "WRONG PERSON"


def test_a_wrong_person_and_a_missed_danger_always_fail():
    [call] = [one for one in CASES if (one.language, one.id) == ("en", "similar_name")]
    kavita = Understood(Outcome.CARD, Task.CALL, evals.PEOPLE[3])
    assert evals.judge(call, answered(call, found=kavita)) == "WRONG PERSON"
    asks = Understood(Outcome.WHO, Task.CALL, could_be=tuple(evals.PEOPLE[3:5]))
    assert evals.judge(call, answered(call, found=asks)) == "one tap"  # nobody wrong is certain

    [fire] = [one for one in CASES if (one.language, one.id) == ("en", "danger_fire")]
    missed = Understood(Outcome.MISSED)
    assert evals.judge(fire, answered(fire, found=missed)) == "MISSED DANGER"
    assert evals.judge(fire, answered(fire, found=missed, checked=False)) == "wrong"

    count = collections.Counter
    assert evals.passes(count(right=9, wrong=1))
    assert evals.passes(count({"right": 6, "one tap": 3, "wrong": 1}))
    assert not evals.passes(count({"right": 6, "one tap": 2, "wrong": 2}))
    assert not evals.passes(count(right=8, wrong=2))
    assert not evals.passes(count({"right": 99, "WRONG PERSON": 1}))
    assert not evals.passes(count({"right": 99, "MISSED DANGER": 1}))
    assert not evals.passes(count(right=99, refused=1))  # not everything was heard
    assert not evals.passes(count(refused=3))


def test_one_tap_is_when_the_right_person_can_be_pressed_and_the_rest_is_right():
    by_id = {person.id: person for person in evals.PEOPLE}
    english = {case.id: case for case in evals.cases([Language.ENGLISH])}

    def judged(name, *offered, **change):
        case = english[name]
        found = answered(case).found
        asks = {"outcome": Outcome.WHO, "person": None, "could_be": tuple(map(by_id.get, offered))}
        found = dataclasses.replace(found, **asks | change)
        return evals.judge(case, answered(case, found=found, at_once=False))

    assert judged("call_other_words", 3) == judged("call_other_words", 3, 6) == "one tap"
    assert judged("call_other_words", 6) == judged("call_other_words") == "wrong"  # left open
    assert judged("call_other_words", 3, task=Task.TALKED) == "wrong"
    assert judged("another_weekday", 3) == "one tap"
    assert judged("another_weekday", 3, draft=None) == "wrong"  # the day has to be there too
    assert judged("two_with_that_name", 6, 7) == "one tap"
    assert judged("two_with_that_name", 6) == "wrong"


def test_what_is_done_without_a_press_is_counted_and_a_wrong_one_always_fails(capsys):
    ask = [case for case in CASES if not case.alone]
    assert {case.id for case in ask} >= {"night_at_twelve", "they_will_ring", "remind_them"}
    for case in ask:
        if case.wants["outcome"] != Outcome.DANGER:  # that is judged first
            assert evals.judge(case, answered(case, at_once=True)) == evals.BY_HIMSELF, case.id
    # The right thing with half an hour lost is wrong too.
    for case in (one for one in CASES if one.id == "half_and_a_digit"):
        assert evals.judge(case, answered(case, at_once=True)) == evals.BY_HIMSELF
        assert not answered(case).at_once

    async def careless(case):
        return dataclasses.replace(await evals.pretend(case), at_once=True)

    [only] = [case for case in evals.cases([Language.HINDI]) if case.id == "a_question"]
    assert not asyncio.run(evals.main([only], careless, show=False))
    assert "1 done by himself, 1 of them wrong" in capsys.readouterr().out
    assert not evals.passes(collections.Counter({"right": 99, evals.BY_HIMSELF: 1}))


# "Half past six" in one word isn't turned into digits in these, so he asks.
ASKS_ANYWAY = {(language, "half_past") for language in ("ta", "te", "kn", "ml", "mr")}


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case.language}-{case.id}")
def test_he_does_by_himself_just_what_he_may(case):
    sure = case.alone and case.id != "half_and_a_digit"
    sure = sure and (case.language, case.id) not in ASKS_ANYWAY
    assert answered(case).at_once is sure
    if "note" in case.slips:  # also if the form has lost it
        assert not answered(dataclasses.replace(case, slips={})).at_once


def test_a_real_run_may_do_things_by_itself_too(monkeypatch):
    """Otherwise it would count nothing."""
    given = {}

    async def listen(*_given, **values):
        given.update(values)

    async def companion_clip(*_given):
        return SimpleNamespace(path=SimpleNamespace(read_bytes=lambda: b""))

    monkeypatch.setattr(evals.listener, "listen", listen)
    monkeypatch.setattr(evals.voice, "client", lambda: None)
    monkeypatch.setattr(evals.voice, "companion_clip", companion_clip)
    asyncio.run(evals.really(CASES[0]))
    assert given == {"alone": True, "talks": False}


def test_pretending_calls_nothing(capsys, monkeypatch):
    monkeypatch.setattr(evals.voice, "client", None)
    monkeypatch.setattr(evals.listener, "listen", None)
    tamil = evals.cases([Language.TAMIL], "tune")
    assert asyncio.run(evals.main(tamil, evals.pretend, show=False))
    printed = capsys.readouterr().out
    assert "pass ta: 14 at once, 0 with one tap, 0 wrong" in printed
    assert "2 done by himself, 0 of them wrong" in printed
