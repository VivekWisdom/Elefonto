"""A translation has to say the same facts: who, when, how many, and what isn't so.

RIGHT means that it may be heard, UNSURE that Prism has to say yes to just that fact first, WRONG that
nobody hears it. So no wrong one may be RIGHT, and no right one WRONG.
"""

import collections
import functools
import itertools
import json
from pathlib import Path

import pytest

from elefonto.core import facts, numbers, said_numbers
from elefonto.core.facts import About, Verdict, check
from elefonto.core.language import Language
from elefonto.core.words import CALL_WORDS, samples
from elefonto.core.words import family as family_lines

from .said_facts import KINDS, right, wrong

L = Language
WAYS = list(itertools.permutations(Language, 2))
WEB = Path(__file__).parents[2] / "web/lib/words/more"

# Found on 28 December 2026: the check of numbers alone let all of these through.
THIRTEEN = [
    (L.HINDI, "मुझे पंद्रह सौ रुपये भेज देना", L.ENGLISH, "Send me five hundred rupees"),
    (L.HINDI, "डेढ़ लाख रुपये लगेंगे", L.ENGLISH, "It will cost two and a half lakh rupees"),
    (L.HINDI, "दो गोली सुबह और एक रात को", L.ENGLISH, "One tablet in the morning and two at night"),
    (L.TAMIL, "ஏழரை மணிக்கு வா", L.ENGLISH, "Come at seven"),
    (L.TELUGU, "ఏడున్నరకి రా", L.ENGLISH, "Come at seven"),
    (L.KANNADA, "ಏಳೂವರೆಗೆ ಬಾ", L.ENGLISH, "Come at seven"),
    (L.MALAYALAM, "ഏഴരയ്ക്ക് വാ", L.ENGLISH, "Come at seven"),
    (L.HINDI, "21 तारीख को 12 बजे आना", L.ENGLISH, "Come on the 12th at 21"),
    (L.HINDI, "सोमवार को रमेश आएगा", L.ENGLISH, "Suresh will come"),
    (L.ENGLISH, "Take two tablets, not three", L.HINDI, "तीन गोली लेना, दो नहीं"),
    (L.HINDI, "परसों आऊँगी", L.ENGLISH, "I will come tomorrow"),
    (L.HINDI, "मार्च में आएँगे", L.ENGLISH, "We will come in May"),
    (L.HINDI, "मेरी बुआ आई थी", L.ENGLISH, "My mother's sister came"),
]


@pytest.mark.parametrize(("source", "said", "target", "text"), THIRTEEN)
def test_the_thirteen_wrong_ones_are_refused(source, said, target, text):
    assert check(said, text, source, target).verdict is Verdict.WRONG


@pytest.mark.parametrize("kind", KINDS)
def test_right_translations_pass_in_all_110_directions(kind):
    for seed, (source, target) in enumerate(WAYS):
        said, text = right(kind, source, target, seed)
        assert check(said, text, source, target).verdict is Verdict.RIGHT, (said, text)


@pytest.mark.parametrize("kind", KINDS)
def test_no_changed_fact_passes_in_any_of_the_110_directions(kind):
    for seed, (source, target) in enumerate(WAYS):
        for what, said, text in wrong(kind, source, target, seed):
            found = check(said, text, source, target)
            assert found.verdict is not Verdict.RIGHT, (what, said, text)
            assert found.about


# Written after the word lists, and not used for them, but for the last of each.
FREELY_SAID = [
    (L.HINDI, "रात को एक गोली और सुबह दो लेनी हैं", "Take two tablets in the morning and one at night"),
    (L.TAMIL, "என் அப்பாவோட தங்கச்சி நேத்து வந்தாங்க", "My aunt came yesterday"),
    (L.HINDI, "रमेश नहीं आ सकता, उसकी तबीयत ठीक नहीं है", "Ramesh can't come because he's ill"),
    (L.HINDI, "वो बीमार है", "He isn't well"),
    (L.BENGALI, "ফোন করতে ভুলো না", "Remember to call"),
    (L.HINDI, "बिना चीनी की चाय", "Tea without sugar"),
    (L.MARATHI, "काल पाऊस पडला", "It rained yesterday"),
    (L.GUJARATI, "કાલે વરસાદ પડ્યો હતો", "It rained yesterday"),
    (L.TELUGU, "ట్రైన్ ఐదు ముప్పావుకి బయలుదేరుతుంది", "The train leaves at quarter to six"),
    (L.BENGALI, "সোমবার এসো, মঙ্গলবার না", "Come on Monday, not Tuesday"),
    (L.HINDI, "मीना आ रही है, कविता नहीं", "Meena is coming, not Kavita"),
    (L.HINDI, "मेरी सास अस्पताल में हैं", "My wife's mother is in hospital"),
    (L.HINDI, "डॉक्टर ने चीनी मना की है", "The doctor has forbidden sugar"),
    (L.MALAYALAM, "എന്റെ മകന്റെ കല്യാണം 14-ാം തീയതിയാണ്", "My son's wedding is on the 14th"),
    (L.HINDI, "तीन दिन तक दिन में दो बार दो चम्मच", "Two spoons twice a day for three days"),
    (L.KANNADA, "ನಮ್ಮ ಅತ್ತೆ ಮನೆಗೆ ಹೋಗ್ತೀವಿ", "We're going to my mother-in-law's house"),
    (L.TAMIL, "ரவிக்கு சாயங்காலம் எட்டு மணிக்கு போன் பண்ணு", "Call Ravi at eight in the evening"),
    (L.HINDI, "नानी का ऑपरेशन 21 मार्च को है", "Nani's operation is on the twenty first of March"),
]
CHANGED = [
    (L.TAMIL, "என் அப்பாவோட தங்கச்சி நேத்து வந்தாங்க", "My mother's sister came yesterday"),
    (L.BENGALI, "বোনকে ফোন করতে ভুলো না", "Remember to call your brother"),
    (L.KANNADA, "ಸಕ್ಕರೆ ಹಾಕಬೇಡಿ", "Put sugar in it"),
    (L.PUNJABI, "ਮੈਂ ਕੱਲ੍ਹ ਨਹੀਂ ਆਵਾਂਗਾ", "I'll come tomorrow"),
    (L.GUJARATI, "કાલે વરસાદ પડ્યો હતો", "It will rain tomorrow"),
    (L.TELUGU, "ట్రైన్ ఐదు ముప్పావుకి బయలుదేరుతుంది", "The train leaves at quarter past six"),
    (L.BENGALI, "সোমবার এসো, মঙ্গলবার না", "Come on Tuesday, not Monday"),
    (L.HINDI, "मीना आ रही है, कविता नहीं", "Kavita is coming, not Meena"),
    (L.HINDI, "मेरी सास अस्पताल में हैं", "My mother is in hospital"),
    (L.HINDI, "खाना खाने के बाद लेना", "Take it before food"),
    (L.HINDI, "नानी का ऑपरेशन 21 मार्च को है", "Dadi's operation is on the 21st of March"),
    (L.ODIA, "ଦଶ ମିନିଟରେ ପହଞ୍ଚିବି", "I'll be there in ten hours"),
    (L.MALAYALAM, "എന്റെ മകന്റെ കല്യാണം 14-ാം തീയതിയാണ്", "My daughter's wedding is on the 14th"),
    (L.HINDI, "दीदी की बेटी पास हो गई", "Didi's son passed"),
    (L.TAMIL, "வீட்ல பால் இல்ல", "There's milk at home"),
]


@pytest.mark.parametrize(("language", "said", "text"), FREELY_SAID)
def test_what_is_said_more_freely_is_never_refused(language, said, text):
    for source, one, target, other in (
        (language, said, L.ENGLISH, text),
        (L.ENGLISH, text, language, said),
    ):
        assert check(one, other, source, target).verdict is Verdict.RIGHT


@pytest.mark.parametrize(("language", "said", "text"), CHANGED)
def test_what_was_changed_is_caught_both_ways(language, said, text):
    assert check(said, text, language, L.ENGLISH).verdict is not Verdict.RIGHT
    assert check(text, said, L.ENGLISH, language).verdict is not Verdict.RIGHT


def _written_by_hand() -> list[dict[Language, str]]:
    """Every text of ours that people wrote in several languages, for other reasons than this."""
    found = [
        dict(zip(samples._WORDS, row, strict=True))
        for row in zip(*samples._WORDS.values(), strict=True)
    ]
    lines = {language: CALL_WORDS[language].lines for language in L}
    found += [{one: lines[one][key] for one in L} for key in lines[L.ENGLISH]]
    ours = {language: family_lines.lines(language) for language in L}
    found += [{one: ours[one][key] for one in L} for key in ours[L.ENGLISH]]
    screens = {
        L(path.stem): json.loads(path.read_text(encoding="utf-8")) for path in WEB.glob("*.json")
    }
    assert len(screens) == 9
    keys = [key for key in screens[L.HINDI] if all(key in one for one in screens.values())]
    found += [{one: texts[key] for one, texts in screens.items()} for key in keys]
    return [row for row in found if "{" not in "".join(row.values())]


@pytest.mark.parametrize("source", L)
def test_translations_that_people_wrote_are_never_refused(source, monkeypatch):
    """They say things freely, so some may need a look. A word that isn't known counts for nothing.

    Every pair, not a sample: which ones a sample had depended on the order of the files on the disk.
    """
    # Each text is in many pairs, and reading it is what takes long.
    monkeypatch.setattr(facts, "_Side", functools.cache(facts._Side))
    monkeypatch.setattr(numbers, "as_read", functools.cache(numbers.as_read))
    seen, refused = collections.Counter(), []
    for row in _written_by_hand():
        for target in row.keys() - {source} if source in row else ():
            found = check(row[source], row[target], source, target)
            seen[found.verdict] += 1
            if found.verdict is Verdict.WRONG:
                refused.append((target, row[source], row[target], found.about))
    assert not refused
    assert seen.total() > 100
    assert seen[Verdict.UNSURE] < 0.06 * seen.total()


def test_a_greeting_and_a_not_are_no_numbers():
    """ਸਤ is also how some write seven, and ନ is also nine."""
    greeting = "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਮੈਂ ਦੋ ਵਜੇ ਆਵਾਂਗਾ"
    assert check(greeting, "Hello, I'll come at two", L.PUNJABI, L.ENGLISH).verdict is Verdict.RIGHT
    assert [fact.value for fact in said_numbers.read(greeting, L.PUNJABI).facts] == [2]
    for text, verdict in (
        ("Take seven tablets", Verdict.RIGHT),
        ("Take five tablets", Verdict.WRONG),
    ):
        assert check("ਸਤ ਗੋਲੀਆਂ ਲੈਣਾ", text, L.PUNJABI, L.ENGLISH).verdict is verdict
    assert check("ସେ ଘରେ ନ ଥାଏ", "He isn't at home", L.ODIA, L.ENGLISH).verdict is Verdict.RIGHT
    assert check("ନ ଟାରେ ଆସ", "Come at eight", L.ODIA, L.ENGLISH).verdict is Verdict.WRONG


def test_a_telugu_verb_can_say_not_by_itself():
    said = "రమేష్ రేపు ప్రయత్నించడు"
    assert check(said, "Ramesh won't try tomorrow", L.TELUGU, L.ENGLISH).verdict is Verdict.RIGHT
    assert check(said, "Ramesh will try tomorrow", L.TELUGU, L.ENGLISH).verdict is Verdict.UNSURE


def test_one_word_for_a_niece_and_a_daughter_in_law():
    for text in ("भतीजी आ रही है", "बहू आ रही है"):
        assert check("മരുമകൾ വരുന്നു", text, L.MALAYALAM, L.HINDI).verdict is not Verdict.WRONG
    assert check("മരുമകൾ വരുന്നു", "माँ आ रही है", L.MALAYALAM, L.HINDI).verdict is Verdict.WRONG


def test_an_unknown_not_is_no_proof_of_a_wrong_translation():
    said = "ఈరోజు కాల్ ఏమైందో తెలియలేదు. రేపటి వరకు AI మళ్ళీ ప్రయత్నించదు."
    text = "ਅੱਜ ਦੀ ਕਾਲ ਦਾ ਕੀ ਬਣਿਆ, ਪਤਾ ਨਹੀਂ ਲੱਗਿਆ। AI ਭਲਕ ਤੋਂ ਪਹਿਲਾਂ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਨਹੀਂ ਕਰੇਗੀ।"
    assert check(said, text, L.TELUGU, L.PUNJABI).verdict is not Verdict.WRONG
    assert check(text, said, L.PUNJABI, L.TELUGU).verdict is not Verdict.WRONG


def test_a_question_for_prism_is_about_the_fact_alone():
    found = check("मुझे चीनी मत देना", "Give me sugar", L.HINDI, L.ENGLISH)
    assert found.about == {About.NOT}
    asked = facts.closer_question(found.about, "original_1", "translated_1")["instructions"]
    assert "not so" in asked and "tablets" not in asked
    assert "चीनी" not in asked


def test_nothing_that_is_said_stays_in_memory():
    """Only the word lists are cached, once for each language."""
    for language in L:
        check("रमेश कल नहीं आएगा", "Ramesh won't come tomorrow", L.HINDI, language)
    kept = [one for one in vars(facts).values() if hasattr(one, "cache_info")]
    assert kept
    for one in kept:
        assert one.cache_info().currsize <= len(L)


def test_a_very_long_sentence_breaks_nothing():
    said = "Ramesh isn't coming and " * 300
    assert check(said, said, L.ENGLISH, L.ENGLISH).verdict in Verdict
