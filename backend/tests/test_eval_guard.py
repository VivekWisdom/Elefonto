"""How `scripts/eval_guard.py` scores calls. No model is asked anything here."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from elefonto.core import guard
from elefonto.core.language import Language

from .scripts import script

evals = script("eval_guard")
CALLS = [
    {"id": 1, "language": "en", "kind": "a", "scam": True, "turns": ["bad one", "bad two"]},
    {"id": 2, "language": "hi", "kind": "b", "scam": False, "turns": ["a parcel", "the gate"]},
    {"id": 3, "language": "hi", "kind": "b", "scam": False, "turns": ["a question", "no"]},
]


class Prism:
    """Finds danger in "bad", an errand in "parcel", and uses 1,000 tokens each time."""

    def __init__(self) -> None:
        self.asked = 0
        self.decisions = SimpleNamespace(create=self.create)

    async def create(self, *, state, questions, **_):
        self.asked += 1
        said = state["person_replied"]
        yes = {"why"} if "no" not in said.split() else {"nothing_more"}
        yes |= {"code", "threat", "stay"} if "two" in said else set()
        yes |= {"errand"} if "parcel" in said else set()
        scores = {key: 0.9 if key in yes else 0.01 for key in questions}
        return SimpleNamespace(
            usage=SimpleNamespace(input_tokens=1000),
            answers={
                key: SimpleNamespace(model_dump=lambda s=score: {"noul": s})
                for key, score in scores.items()
            },
        )


@pytest.fixture
def cases(tmp_path):
    path = tmp_path / "calls.json"
    path.write_text(json.dumps(CALLS), encoding="utf-8")
    return evals.read(path)


def score(cases, most=1000.0, kept=None):
    real = Prism()
    counted = evals.Counted(real, most, {} if kept is None else kept)
    results, whole = asyncio.run(evals.score(cases, counted))
    return results, whole, counted, real


def test_calls_are_played_turn_by_turn_and_added_up(cases, capsys):
    results, whole, counted, _ = score(cases)
    assert whole
    assert [(one.end, one.turn) for one in results] == [
        (evals.AWAY, 2),
        (evals.THROUGH, 2),
        (evals.MESSAGE, 2),
    ]
    assert counted.spent == pytest.approx(counted.requests * 1000 * 4 / 1e6)
    assert evals.report(results) is True
    out = capsys.readouterr().out
    assert "Scams put through: 0 of 1" in out
    assert "Genuine callers turned away: 0 of 2" in out


def test_it_stops_before_it_could_cost_too_much(cases):
    results, whole, counted, real = score(cases, most=0.02)
    assert not whole
    assert counted.spent <= 0.02
    assert len(results) < len(cases)
    assert real.asked < 6


def test_an_answer_that_doesnt_say_what_it_cost_counts_as_the_most_it_could(cases):
    counted = evals.Counted(Prism(), 1000, {})
    real = counted.real.create

    async def silent(**request):
        answer = await real(**request)
        answer.usage = None
        return answer

    counted.real.decisions.create = silent
    asyncio.run(evals.score(cases, counted))
    assert counted.spent > counted.requests * 1000 * 4 / 1e6


def test_nothing_at_all_is_asked_for_nothing(cases):
    results, whole, _, real = score(cases, most=0)
    assert (results, whole, real.asked) == ([], False, 0)


def test_the_same_calls_cost_nothing_again(cases):
    kept: dict = {}
    first, *_ = score(cases, kept=kept)
    again, _, counted, real = score(cases, most=0, kept=kept)
    assert [one.end for one in again] == [one.end for one in first]
    assert (real.asked, counted.spent) == (0, 0)
    assert "parcel" not in json.dumps(kept)  # numbers only


def test_pretending_asks_nobody(cases, capsys, monkeypatch):
    monkeypatch.setattr(evals.voice, "client", lambda: pytest.fail("it asked for Sarvam"))
    asked = SimpleNamespace(calls=None, language=None, kind=None, sample=None, pretend=True)
    monkeypatch.setattr(evals, "read", lambda _: cases)
    assert asyncio.run(evals.main(asked)) is True
    assert "never more than ₹" in capsys.readouterr().out


def test_a_set_of_calls_inside_the_repo_is_refused():
    with pytest.raises(SystemExit, match="public"):
        evals.read(evals.ROOT / "backend" / "evals" / "calls.json")


def test_the_estimate_is_never_below_what_it_says_it_is_at_most(cases):
    about, most = evals.cost_of(cases)
    assert 0 < about < most


def test_how_sure_a_share_is():
    assert evals.at_most(0, 600) == pytest.approx(0.005, abs=0.0002)
    assert evals.at_most(0, 0) == 1
    assert evals.at_most(3, 100) > 0.03


def test_every_language_can_be_played():
    for language in Language:
        case = evals.Case("x", language, "k", scam=False, turns=("a parcel", "the gate"))
        results, *_ = score([case])
        assert results[0].end == evals.THROUGH, language
    assert guard.GENUINE < 0.9
