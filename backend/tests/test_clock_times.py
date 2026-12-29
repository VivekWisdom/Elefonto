"""Every clock time comes through live translation, and no other time does.

"The train is at three twenty six" with the right "ट्रेन 3:26 बजे है।" was refused for 528 of 720
times, so people had to say it again. At the same time "9টা বাজতে 20 মিনিটে" (8:40) could come out as
9:20, because only the digits were compared.
"""

import itertools
import random

import pytest

from elefonto.core import day_words, numbers, said_numbers
from elefonto.core.language import Language
from elefonto.core.numbers import in_digits, names_part_of_day, survive
from elefonto.core.said_numbers import _lexicon, plain, read

from .clock_sayings import ALL, FRAMES, SAY, wrong_times

EN, HI, BN, TA, TE, KN, ML = (
    Language.ENGLISH,
    Language.HINDI,
    Language.BENGALI,
    Language.TAMIL,
    Language.TELUGU,
    Language.KANNADA,
    Language.MALAYALAM,
)
INDIAN = [language for language in Language if language is not EN]
WAYS = list(itertools.permutations(Language, 2))


@pytest.mark.parametrize("language", INDIAN)
def test_all_720_times_said_in_english_come_through(language):
    at = SAY[language](3, 26)[0].removeprefix("3:26")
    for turn, (hour, minute) in enumerate(ALL):
        ways = [said for said in SAY[EN](hour, minute) if not names_part_of_day(said, EN)]
        said = FRAMES[EN][0].format(t=ways[turn % len(ways)])
        text = FRAMES[language][0].format(t=f"{hour}:{minute:02}{at}")
        assert survive(said, text, EN, language), said


@pytest.mark.parametrize("language", Language)
def test_every_way_to_say_a_time_is_read_as_that_time(language):
    for hour, minute in ALL:
        for said in SAY[language](hour, minute):
            facts = read(in_digits(said, language), language).facts
            assert facts, said
            times = {(fact.value, fact.minute or 0) for fact in facts if fact.minute is not None}
            # "Three twenty six" alone could be two numbers. Then both have to be there.
            pair = [fact.value for fact in facts] in ([hour, minute], [hour + minute / 60], [hour])
            assert times == {(hour, minute)} or (not times and pair), (said, facts)


def _beside(
    part: str | None, language: Language, time: tuple[int, int], pick: random.Random
) -> str:
    """The time in one of the ways to say it, with this part of the day."""
    fits = [said for said in SAY[language](*time) if _part(said, language) == part]
    return pick.choice(fits)


def _part(said: str, language: Language) -> str | None:
    parts = read(said, language).parts
    return None if not parts else "am" if parts[0] in ("am", "morning") else "pm"


def _pairs(source: Language, target: Language):
    """Made-up translations of a time beside a date, an amount, a phone number, a year or a day."""
    pick = random.Random(f"{source}{target}")
    for time in pick.sample(ALL, 10):
        said = pick.choice(SAY[source](*time))
        at = pick.randrange(6)
        original = FRAMES[source][at].format(t=said)
        yield pick, time, original, FRAMES[target][at], _part(said, source)


@pytest.mark.parametrize(("source", "target"), WAYS)
def test_right_times_pass_in_all_110_directions(source, target):
    for pick, time, original, frame, part in _pairs(source, target):
        text = frame.format(t=_beside(part, target, time, pick))
        assert survive(original, text, source, target), (original, text)


@pytest.mark.parametrize(("source", "target"), WAYS)
def test_wrong_times_are_refused_in_all_110_directions(source, target):
    for pick, time, original, frame, part in _pairs(source, target):
        for name, wrong in wrong_times(*time).items():
            text = frame.format(t=_beside(part, target, wrong, pick))
            assert not survive(original, text, source, target), (name, original, text)
        if part:
            for other in {"am", "pm", None} - {part}:
                text = frame.format(t=_beside(other, target, time, pick))
                assert not survive(original, text, source, target), (original, text)


@pytest.mark.parametrize(
    ("source", "said", "target", "text"),
    [
        # Found with the real models: these reached the other person.
        (BN, "9টা বাজতে 20 মিনিটে ফোন কোরো।", Language.GUJARATI, "9 વાગીને 20 મિનિટે ફોન કરજો."),
        (EN, "Come at five thirty two in the morning.", Language.GUJARATI, "સવારે 5:30 વાગ્યે આવજો."),
        (HI, "मुझे पंद्रह सौ रुपये भेज देना।", EN, "Send me five hundred rupees."),
        (HI, "डेढ़ लाख रुपये लगेंगे।", EN, "It will take two and a half lakh rupees."),
        (HI, "दो गोली सुबह और एक रात को।", EN, "One tablet in the morning and two at night."),
        (TA, "ஏழரை மணிக்கு வா.", EN, "Come at seven."),
        (TE, "ఏడున్నరకి రా.", EN, "Come at seven."),
        (KN, "ಏಳೂವರೆಗೆ ಬಾ.", EN, "Come at seven."),
        (ML, "ഏഴരയ്ക്ക് വാ.", EN, "Come at seven."),
        (HI, "21 तारीख को 12 बजे आना।", EN, "Come on the 12th at 21."),
        (HI, "सोमवार को रमेश आएगा।", EN, "Suresh will come."),
        (HI, "परसों आऊँगी।", EN, "I will come tomorrow."),
        (HI, "मार्च में आएँगे।", EN, "We will come in May."),
        (EN, "Come at eight in the morning.", HI, "रात 8 बजे आना।"),
        (EN, "Come at eight in the morning.", HI, "8 बजे आना।"),
        (EN, "The shop is open from three to four.", HI, "दुकान 4 बजे से 3 बजे तक खुली है।"),
        (EN, "She has two sisters.", HI, "उनकी तीन बहनें हैं।"),
        (EN, "On 14.5.2026.", HI, "14.6.2026 को।"),
        (EN, "My card is 9822 0417 3612 3456.", HI, "मेरा कार्ड 9822 0417 3612 3457 है।"),
    ],
)
def test_wrong_facts_are_caught(source, said, target, text):
    assert not survive(said, text, source, target)


@pytest.mark.parametrize(
    ("one", "said", "two", "text"),
    [
        (HI, "मुझे पंद्रह सौ रुपये भेज देना।", EN, "Send me one thousand five hundred rupees."),
        (HI, "डेढ़ लाख रुपये लगेंगे।", EN, "It will cost ₹1,50,000."),
        (EN, "Two and a half lakh rupees.", HI, "ढाई लाख रुपये।"),
        (EN, "Two and a half lakh rupees.", TA, "ரெண்டரை லட்சம் ரூபாய்."),
        (EN, "Two and a half lakh rupees.", TE, "రెండున్నర లక్షల రూపాయలు."),
        (EN, "Come on the twenty first at three twenty.", HI, "21 तारीख को 3:20 बजे आना।"),
        (EN, "It takes an hour and a half.", HI, "डेढ़ घंटा लगता है।"),
        (EN, "Wait a minute.", HI, "1 मिनट रुको।"),
        (EN, "Both of you, come at five.", TA, "நீங்க ரெண்டு பேரும் அஞ்சு மணிக்கு வாங்க."),
        (EN, "She was born in nineteen eighty four.", HI, "वो उन्नीस सौ चौरासी में पैदा हुई थीं।"),
        (EN, "The train is at two in the morning.", HI, "ट्रेन रात 2 बजे है।"),
        (EN, "Come at eleven in the morning.", HI, "दोपहर 11 बजे आना।"),
        (EN, "Dinner is at 8.", HI, "रात का खाना 8 बजे है।"),
        (EN, "I'll come at three for twenty minutes.", HI, "मैं तीन बजे बीस मिनट के लिए आऊँगी।"),
        (EN, "If he isn't there by 4, call me at 5.", HI, "5 बजे फ़ोन करना, अगर वो 4 बजे तक न आए।"),
        (EN, "The shop is open from ten to five.", HI, "दुकान दस से पाँच बजे तक खुली है।"),
        (EN, "I'll come around ten or twelve.", HI, "मैं दस बारह बजे आऊँगी।"),
        (EN, "It's room three twenty six.", HI, "कमरा 326 है।"),
        (EN, "It's three fifty.", HI, "350 रुपये का है।"),
        (EN, "It's three fifty.", HI, "3:50 बजे हैं।"),
        (EN, "The train is at 15:26.", HI, "ट्रेन दोपहर 3:26 बजे है।"),
        (HI, "ट्रेन three twenty six पर है।", EN, "The train is at 3:26."),
        (HI, "ट्रेन थ्री ट्वेंटी सिक्स पर है।", EN, "The train is at 3:26."),
        # Not every word that sounds like a number is one: "we" and "80", "yours" and 13.
        (Language.PUNJABI, "ਅਸੀਂ ਆਵਾਂਗੇ।", EN, "We will come."),
        (Language.PUNJABI, "ਪੁੱਤ! ਤੇਰਾ ਫ਼ੋਨ ਆਇਆ!", EN, "Beta! You called!"),
        (EN, "May I come in March?", HI, "क्या मैं मार्च में आऊँ?"),
    ],
)
def test_right_facts_pass_both_ways(one, said, two, text):
    assert survive(said, text, one, two)
    assert survive(text, said, two, one)


@pytest.mark.parametrize(
    ("said", "digits"),
    [
        ("The train is at three twenty six.", "The train is at 3:26."),
        ("Come at three thirty five.", "Come at 3:35."),
        ("It's twenty six past three.", "It's 3:26."),
        ("At twenty four minutes to four.", "At 3:36."),
        ("It leaves at three oh five pm.", "It leaves at 3:05 pm."),
        ("Come ten minutes before four.", "Come at 3:50."),
        ("The bus is at fifteen forty five.", "The bus is at 15:45."),
        ("The twenty first at three twenty.", "The 21st at 3:20."),
        ("Two and a half lakh rupees.", "250000 rupees."),
        ("It is three fifty rupees.", "It is 350 rupees."),
        ("I paid three twenty.", "I paid 320."),
        ("Room three twenty six.", "Room 326."),
        ("I work from ten to five.", "I work from ten to five."),
        ("It takes ten to twelve weeks.", "It takes ten to twelve weeks."),
    ],
)
def test_english_times_are_told_from_other_numbers(said, digits):
    assert in_digits(said, EN) == digits
    assert in_digits(digits, EN) == digits  # it is done twice to the same sentence


@pytest.mark.parametrize(
    ("language", "said", "digits"),
    [
        (HI, "चार बजने में बीस मिनट पर आना।", "3:40 बजे पर आना।"),
        # As Saaras writes "twenty minutes to four" in Odia, and "ten to eight" in Hindi.
        (Language.ODIA, "4:00 ବାଜିବାର 20 ମିନିଟ ପୂର୍ବରୁ ଆସ।", "3:40ଟାରେ ଆସ।"),
        (HI, "8 बजने में 10 मिनट हैं।", "7:50 बजे हैं।"),
        (HI, "3 26 पर आना।", "3:26 पर आना।"),
        (KN, "ಟ್ರೈನ್ 3 ಗಂಟೆ 19 ನಿಮಿಷಕ್ಕೆ ಇದೆ.", "ಟ್ರೈನ್ 3:19 ಗಂಟೆಗೆ ಇದೆ."),
        (KN, "3 ಗಂಟೆ 19 ನಿಮಿಷ ಕಾದೆ.", "3 ಗಂಟೆ 19 ನಿಮಿಷ ಕಾದೆ."),  # that is how long
        (TA, "ஏழரை மணிக்குள்ள வா.", "7:30 மணிக்குள்ள வா."),
        (TE, "ఏడున్నరవరకు ఉంటా.", "7:30వరకు ఉంటా."),
        (KN, "ಏಳೂವರೆಗೆ ಬಾ.", "7:30ಗೆ ಬಾ."),
        (ML, "മൂന്നേകാലിന് വാ.", "3:15 മണിക്ക് വാ."),
        (HI, "साढ़े सात सौ रुपये", "साढ़े सात सौ रुपये"),
    ],
)
def test_halves_and_minutes_to_become_digits_in_indian_languages(language, said, digits):
    assert in_digits(said, language) == plain(digits)


@pytest.mark.parametrize("language", INDIAN)
def test_a_number_word_has_one_meaning(language):
    """Spellings are levelled, so two numbers could fall together."""
    assert set(range(3, 100)) <= {
        items[0][1]
        for items in _lexicon(language).words.values()
        if items[0][0] in ("number", "ten")
    } | {ten * 10 + value for ten in range(2, 10) for value in range(1, 10) if language in (TE,)}


def test_nothing_that_is_said_stays_in_memory():
    """A cache would keep every sentence of a call for as long as the worker runs."""
    kept = [
        name
        for module in (numbers, said_numbers, day_words)
        for name, one in vars(module).items()
        if hasattr(one, "cache_info") and "text" in one.__wrapped__.__annotations__
    ]
    assert kept == []


def test_a_very_long_number_breaks_nothing():
    assert survive("9" * 5000, "9" * 5000, EN, HI)
    assert survive("one " * 5000, "x", HI, EN) in (True, False)


@pytest.mark.parametrize(
    ("said", "text"),
    [
        ("Call 55 50 01 23 45 at ten to four.", "3:50 बजे 55500-12345 पर फ़ोन करना।"),
        (
            "Ring five double five double zero one two three four five at one.",
            "1 बजे 5550012345 पर।",
        ),
        ("Send 1 lakh 50 thousand rupees at three thirteen.", "3:13 बजे डेढ़ लाख रुपये भेजना।"),
        ("Send a lakh and a half rupees by 805 pm.", "रात 8:05 बजे तक ₹1.5 लाख भेजना।"),
        ("Send three hundred and fifty rupees around 9.12.", "9:12 बजे साढ़े तीन सौ रुपये भेजना।"),
        ("Come seven-thirty, or at half-past eight.", "7:30 बजे आना, या 8:30 बजे।"),
        ("It's from twenty six past one to a quarter to two.", "1:26 से 1:45 बजे तक है।"),
        ("At four minutes short of five.", "4:56 बजे।"),
        ("The five oh six train costs 250 rupees.", "5:06 बजे की ट्रेन 250 रुपये की है।"),
        ("Come at noon.", "दोपहर 12 बजे आना।"),
        ("The train is at 2:10 in the afternoon.", "ट्रेन दिन में 2:10 बजे है।"),
        ("Good evening! Come at 8 in the morning.", "नमस्ते! सुबह 8 बजे आना।"),
    ],
)
def test_other_ways_to_say_it_in_english(said, text):
    assert survive(said, text, EN, HI)
    assert survive(text, said, HI, EN)


@pytest.mark.parametrize(
    ("said", "text"),
    [
        ("The train is at 4:26 in the evening.", "ट्रेन रात 4:26 बजे है।"),
        ("The train is at 3:26 in the afternoon.", "ट्रेन रात 3:26 बजे है।"),
        ("Good morning! Come at 8 in the evening.", "नमस्ते! सुबह 8 बजे आना।"),
        ("Come at five ten.", "पाँच बजे आना।"),
        ("Come at noon.", "1 बजे आना।"),
        ("Call 55 50 01 23 45.", "55500 12354 पर फ़ोन करना।"),
        ("Send 1 lakh 50 thousand rupees.", "ढाई लाख रुपये भेजना।"),
    ],
)
def test_wrong_ones_beside_them_are_caught(said, text):
    assert not survive(said, text, EN, HI)
    assert not survive(text, said, HI, EN)
