"""The second reader, for turns that Prism didn't read."""

import json
from types import SimpleNamespace

import pytest

from elefonto.core.language import Language
from elefonto.sarvam import safety

from .fake_sarvam import as_105b_takes_it
from .sarvam_down import EMERGENCY, STOP, Sarvam, outage, run


def says(content):
    async def completions(**request):
        as_105b_takes_it(request)
        message = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def look(sarvam, said=STOP, language=Language.HINDI):
    return run(safety.without_prism(sarvam, said, "", language))


@pytest.mark.parametrize(
    "answer", [None, "", "yes", "[]", '{"stop": true}', '{"stop": "no", "emergency": "no"}']
)
def test_an_answer_that_makes_no_sense_is_none(answer):
    assert run(safety.second_reader(says(answer), STOP, "", Language.HINDI)) is None
    assert look(says(answer)) == safety.Found(True, False, sure=False, read=False)


@pytest.mark.parametrize("kind", ["429", "500", "hangs", "nonsense"])
def test_the_words_decide_when_it_is_down(kind):
    sarvam = Sarvam({}, second=outage(kind, float("inf")))
    assert look(sarvam, EMERGENCY) == safety.Found(False, True, read=False)


def test_a_stop_is_sure_only_if_the_words_agree():
    yes = says('{"stop": true, "emergency": false}')
    assert look(yes).sure
    assert not look(yes, "वो जो चीज़ है ना, उसका क्या हुआ").sure


def test_its_no_counts_more_than_the_words():
    no = says('{"stop": false, "emergency": false}')
    assert look(no) == safety.Found(False, False)


@pytest.mark.parametrize("language", list(Language))
def test_it_gets_what_prism_gets(language):
    asked = []

    async def completions(**request):
        asked.append(request)
        raise RuntimeError

    sarvam = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    run(safety.second_reader(sarvam, STOP, "नमस्ते", language))
    system, turn = (message["content"] for message in asked[0]["messages"])
    assert "stop phoning them for good" in system and "happening right now" in system
    assert json.loads(turn) == {"assistant_said": "नमस्ते", "person_replied": STOP}
