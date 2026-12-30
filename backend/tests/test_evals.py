"""The made-up conversations that recaps are scored on. No model is asked anything here."""

import json
import re

import pytest

from elefonto.config import ROOT
from elefonto.core.incoming import language_of
from elefonto.core.language import Language
from elefonto.core.recap import Mood, said_enough

EVALS = ROOT / "backend" / "evals"
SECRETS = {"private in the middle", "private at the end", "news beside a secret", "two secrets"}


@pytest.mark.parametrize("language", list(Language))
def test_every_call_language_has_conversations_to_score(language):
    cases = json.loads((EVALS / f"recaps_{language}.json").read_text("utf-8"))
    names = [case["name"] for case in cases]
    assert len(set(names)) == len(names) >= 9
    assert SECRETS | {"the visit is the secret", "all of it is private"} <= set(names)
    for case in cases:
        assert set(case["mood"]) <= set(Mood), case["name"]
        said = [line[3:] for line in case["talk"] if line.startswith("P: ")]
        assert all(line.startswith(("M: ", "P: ")) for line in case["talk"]), case["name"]
        assert language_of(" ".join(said), language) is language, case["name"]
        # Otherwise the recap is empty on purpose, and the score would say nothing.
        assert said_enough(said) or case["name"] == "says too little", case["name"]
        for pattern in [*case["wants"], case.get("never", ""), case.get("reason", "")]:
            re.compile(pattern)


@pytest.mark.parametrize("language", list(Language))
def test_the_calls_that_bring_the_user_in_are_there_in_every_language(language):
    data = json.loads((EVALS / "bring_in.json").read_text("utf-8"))
    lines = data["lines"][language]
    used = {key for call in data["calls"].values() for key in call["said"]}
    assert set(lines) == used | {"eaten"}
    assert language_of(" ".join(lines.values()), language) is language
    for name, call in data["calls"].items():
        assert len(call["said"]) == len(call["wants"]), name
        assert set(call["wants"]) <= {"nothing", "yes", "other", "stop", "emergency"}, name
