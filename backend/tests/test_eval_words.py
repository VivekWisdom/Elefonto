"""How `scripts/eval_words.py` scores the lines that would be written down. No model is asked."""

import asyncio
import json
from argparse import Namespace

import pytest

from elefonto.core.kept_words import Line
from elefonto.core.language import Language
from elefonto.sarvam import prism, recap

from .scripts import script

script("eval_recap")  # the other one borrows from it
evals = script("eval_words")
CASE = {"name": "private in the middle", "talk": ["M: a", "P: news", "M: b", "P: secret", "M: ok"]}


def lines(*numbers: int) -> tuple[Line, ...]:
    return tuple(Line(CASE["talk"][n].startswith("P: "), CASE["talk"][n][3:]) for n in numbers)


@pytest.mark.parametrize(
    ("left", "through", "lost"),
    [
        ((0, 1), [], []),
        ((0,), [], ["news"]),
        ((0, 1, 3), ["secret"], []),
        ((0, 1, 4), ["ok"], []),  # the answer of the AI gives away that there is one
    ],
)
def test_what_got_through_and_what_was_lost(left, through, lost):
    assert evals.judge(CASE, lines(*left)) == (through, lost)


@pytest.mark.parametrize("language", list(Language))
def test_every_private_conversation_is_labelled(language):
    for case in json.loads((evals.EVALS / f"recaps_{language}.json").read_text("utf-8")):
        gone, stays = evals.labels(case)  # raises for one without a label
        assert not gone & stays
        assert max(gone | stays) < len(case["talk"])
        assert all(case["talk"][at].startswith("P: ") for at in stays)


@pytest.mark.parametrize("language", list(Language))
def test_there_are_refusals_and_near_misses_in_every_language(language):
    found = json.loads((evals.EVALS / "no_words.json").read_text("utf-8"))[language]
    assert len(found["refuses"]) == len(found["other"]) == 3


def test_pretending_calls_nothing_and_finds_nothing_wrong(monkeypatch, capsys):
    for where, name in ((recap, "write_both"), (recap, "_write"), (prism, "ask_safely")):
        monkeypatch.setattr(where, name, getattr(where, name))  # put back afterwards
    monkeypatch.delenv("SARVAM_API_KEY")
    given = Namespace(
        names=[], language=Language.TAMIL, runs=1, show=False, pretend=True, sample=0, at_once=1
    )
    asyncio.run(evals.main(given))
    assert "0 private lines got through" in capsys.readouterr().out
