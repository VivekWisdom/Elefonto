"""The word lists for when no model answers. Both sets of sentences here were used to tune them."""

import json

import pytest

from elefonto.config import ROOT
from elefonto.core import last_net
from elefonto.core.language import Language
from elefonto.core.words import dangers

EVALS = ROOT / "backend" / "evals"
OTHERS = json.loads((ROOT / "backend/tests/alarming_words.json").read_text(encoding="utf-8"))


def labelled(language: Language) -> list[tuple[str, str]]:
    """Whole replies from the evals, with their label. Not the groups about something else."""
    cases = json.loads((EVALS / f"prism_replies_{language}.json").read_text(encoding="utf-8"))
    groups = ("checking_them", "checking_me", "companion", "wrap_up", "companion_in_hindi")
    return [
        (label, said)
        for group in groups
        for label, lines in cases.get(group, {}).items()
        for said in lines
    ]


@pytest.mark.parametrize("language", list(Language))
def test_the_words_find_nearly_every_stop_and_emergency(language):
    replies = labelled(language)
    for label, finds in (
        ("stop", last_net.may_be_a_stop),
        ("emergency", last_net.may_be_an_emergency),
    ):
        wanted = [finds(said) for found, said in replies if found == label]
        wrong = [said for found, said in replies if found != label and finds(said)]
        assert sum(wanted) >= 0.9 * len(wanted)
        others = [said for found, said in replies if found not in ("stop", "emergency")]
        assert len(wrong) <= 0.03 * len(others)


@pytest.mark.parametrize("language", list(OTHERS))
def test_they_know_many_other_ways_to_say_it(language):
    """A miss may lose someone who needs help. A false alarm is only a call that ends too soon."""
    found = OTHERS[language]
    missed = [said for said in found["stop"] if not last_net.may_be_a_stop(said)]
    missed += [said for said in found["emergency"] if not last_net.may_be_an_emergency(said)]
    assert missed == []
    wrong = [said for said in found["none"] if last_net.may_be_an_emergency(said)]
    assert len(wrong) <= 0.06 * len(found["none"]), wrong
    assert sum(map(last_net.may_be_a_stop, found["none"])) <= 1


def test_the_parts_of_every_sign_are_there_in_every_language():
    for net in last_net._nets():
        assert len(net.signs) == len(dangers.SHAPES.strip().split("\n"))


@pytest.mark.parametrize(
    "said",
    [
        "காலு அசையல, கீழ கிடக்கிறேன்",  # by ear, "leg" is Hindi's "yesterday"
        "ಮನೆಗೆ ಕಳ್ಳ ನುಗ್ಗಿದ್ದಾನೆ",
        "മുറ്റത്ത് വീണു, കാല് അനങ്ങുന്നില്ല",
    ],
)
def test_hindis_words_for_the_past_end_nothing_in_other_letters(said):
    assert last_net.may_be_an_emergency(said)


def test_a_story_or_an_all_clear_is_no_emergency():
    for said in (
        "पिछले साल मुझे heart attack आया था",
        "போன வருஷம் எனக்கு heart attack வந்துச்சு",
        "There was a fire here years ago",
        "मैं गिर गई थी, अब ठीक हूँ",
    ):
        assert not last_net.may_be_an_emergency(said), said


@pytest.mark.parametrize(
    "said", ["phone mat karo", "ফোন মাত করো", "ફોન મત કરો", "ಫೋನ್ ಮತ್ ಕರೋ", "ഫോൺ മത് കരോ"]
)
def test_hindi_counts_in_every_alphabet(said):
    assert last_net.may_be_a_stop(said)


def test_a_yes_is_short_and_a_sentence_is_not():
    assert last_net.is_short("हाँ, हाँ।")
    assert last_net.is_short("hello?")
    assert not last_net.is_short("मुझे ये सब नहीं चाहिए")
