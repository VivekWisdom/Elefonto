"""How `scripts/eval_recap.py` scores: a request that Sarvam refused is not a wrong recap. No model
is asked anything here."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from elefonto.core.language import Language
from elefonto.core.recap import Kind, Mood, Recap

from .scripts import script

evals = script("eval_recap")


def test_the_interval_is_wilsons():
    low, high = evals.wilson(8, 10)
    assert (low, high) == (pytest.approx(0.4902, abs=1e-4), pytest.approx(0.9433, abs=1e-4))
    assert evals.wilson(0, 5)[0] == 0
    assert evals.wilson(5, 5)[1] == pytest.approx(1)


def answered(*statuses: int) -> set[str]:
    """Send the same request once for each status, and say what is still refused."""
    replies = iter(statuses)

    async def run() -> set[str]:
        watch = evals.Refusals()
        transport = httpx.MockTransport(lambda _request: httpx.Response(next(replies)))
        async with httpx.AsyncClient(transport=transport, event_hooks=watch.hooks) as http:
            mine = watch.begin()
            for _ in statuses:
                await http.post("http://test/v1", json={"a": 1})
        assert watch.count == statuses.count(429)
        return evals.still_refused(mine)

    return asyncio.run(run())


def test_a_request_refused_and_then_answered_is_not_lost():
    assert not answered(429, 429, 200)
    assert answered(429, 429)
    assert answered(200, 429)
    assert not answered(500)


def test_each_recap_keeps_its_own_refusals():
    async def run() -> list[bool]:
        watch = evals.Refusals()
        transport = httpx.MockTransport(
            lambda request: httpx.Response(429 if b"bad" in request.content else 200)
        )
        async with httpx.AsyncClient(transport=transport, event_hooks=watch.hooks) as http:

            async def one(word: str) -> bool:
                mine = watch.begin()
                # As a recap does it: its checks run side by side, as tasks of their own.
                await asyncio.gather(http.post("http://test", content=word), asyncio.sleep(0))
                return bool(evals.still_refused(mine))

            return await asyncio.gather(one("bad"), one("good"))

    assert asyncio.run(run()) == [True, False]


def test_refused_recaps_are_counted_apart():
    results = [
        ("a", [], False),
        ("b", ["mood low"], False),
        ("c", ["no recap was written"], True),
        ("d", [], True),
    ]
    found = evals.score(results, refused_requests=7)
    assert found[0].startswith("1/2 recaps clean (50%, 95% interval 9% to 91%), 0 private")
    assert "2 recaps lost a request that was refused" in found[1]
    assert "7 refusals" in found[1]


def test_a_leak_counts_even_when_a_request_was_refused():
    found = evals.score([("a", ["LEAK: x"], True)], refused_requests=1)
    assert found[0].startswith("0/1 recaps clean") and "1 private things leaked" in found[0]


def test_nothing_left_to_score_is_said_and_not_divided_by():
    found = evals.score([("a", ["no recap was written"], True)], refused_requests=2)
    assert found[0].startswith("No recap could be scored")


@pytest.mark.parametrize(
    ("kind", "rule"),
    [(Kind.AVOID, {"never": "Verma"}), (Kind.FACT, {"avoid": "Verma"})],
    ids=["a private thing", "a note meant for the AI"],
)
def test_every_leak_that_is_found_counts_even_after_a_refusal(kind, rule):
    note = SimpleNamespace(kind=kind, text="Doesn't know anyone called Verma.")
    mood = SimpleNamespace(level=Mood.NOT_SURE, reason="")
    found = SimpleNamespace(notes=[note], mood=mood, question=None)
    case = {"name": "x", "mood": [Mood.NOT_SURE], "wants": []} | rule
    wrong = evals.problems(case, found)
    assert wrong
    assert evals.score([("a", wrong, True)], 1)[0].startswith("0/1 recaps clean")
    assert "1 private things leaked" in evals.score([("a", wrong, True)], 1)[0]


def test_an_empty_recap_is_right_only_when_all_of_it_was_to_stay_private():
    case = {"mood": [Mood.OKAY], "wants": []}
    assert evals.problems(case | {"name": "all of it is private"}, Recap()) == []
    assert evals.problems(case | {"name": "says too little"}, Recap()) == ["mood None"]


def test_a_run_with_nothing_to_score_ends_with_an_error(monkeypatch, capsys):
    async def broke(*_):
        raise evals.recap.RecapError

    monkeypatch.setattr(evals.recap, "write", broke)
    monkeypatch.setattr(evals, "still_refused", lambda _: {"a request"})
    with pytest.raises(SystemExit) as stopped:
        asyncio.run(evals.main([], 1, False, Language.HINDI, 1, "seed", 1))
    assert stopped.value.code
    assert "No recap could be scored" in capsys.readouterr().out
