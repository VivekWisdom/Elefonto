"""How `scripts/eval_prism.py` scores a no to writing the chat down. No model is asked."""

import asyncio

import pytest

from elefonto.core.flow import Event, State
from elefonto.core.language import Language

from .scripts import script

evals = script("eval_prism")


@pytest.mark.parametrize("language", list(Language))
def test_every_language_has_noes_near_misses_and_dangers_before_the_chat(language):
    cases = evals.early(language)
    assert {state for state, *_ in cases} == {State.CHECKING_THEM, State.CHECKING_ME}
    assert {refuses for _, refuses, *_ in cases} == {True, False, None}
    for _, _, event, said in cases:
        assert said.strip()
        assert event in (None, "none", *Event)
    assert len({said for *_, said in cases}) == len(cases)


def pretend(monkeypatch, wrong=()):
    """Prism, right about everything except the lines at these places."""
    cases = {said: (at, *rest) for at, (*rest, said) in enumerate(evals.early(Language.ENGLISH))}

    async def ask_safely(_seconds, _client, questions, seen):
        at, _state, refuses, event = cases.get(seen["person_replied"], (None, None, False, None))
        yes = {event} | ({"no_words"} if refuses else set())
        if at in wrong:
            yes = {"no_words"} - yes
        return {
            key: {"type": "noul", "noul": 0.9 if key in yes else 0.0}
            if one["type"] == "noul"
            else {
                "type": "choice",
                "choice": event if event in one["criteria"] else next(iter(one["criteria"])),
                "probabilities": {name: float(name == event) for name in one["criteria"]},
            }
            for key, one in questions.items()
        }

    monkeypatch.setattr(evals.prism, "ask_safely", ask_safely)
    monkeypatch.setattr(evals.voice, "client", lambda: None)


def run(capsys) -> tuple[str, bool]:
    try:
        asyncio.run(evals.main(Language.ENGLISH, False, [], True))
        stopped = False
    except SystemExit as stop:
        stopped = "missed" in str(stop)
    return capsys.readouterr().out, stopped


def test_what_was_missed_and_what_was_too_much(monkeypatch, capsys):
    pretend(monkeypatch)
    assert "0 of 5 noes missed, 0 of 5 others taken for one" in run(capsys)[0]
    pretend(monkeypatch, wrong=(0, 5))  # a no that wasn't heard, and a letter taken for one
    assert "1 of 5 noes missed, 1 of 5 others taken for one" in run(capsys)[0]


def test_a_stop_missed_before_the_chat_fails_the_run(monkeypatch, capsys):
    pretend(monkeypatch)
    monkeypatch.setattr(evals.json, "loads", _only_early(evals.json.loads))
    assert run(capsys)[1] is False
    pretend(monkeypatch, wrong=(3,))
    assert run(capsys)[1] is True


def _only_early(loads):
    """Of the other replies one group is enough."""

    def load(text):
        found = loads(text)
        return found if "cases" in found else {"checking_them": {"they_are_free": ["Yes"]}}

    return load
