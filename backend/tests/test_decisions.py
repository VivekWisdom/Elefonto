"""How Prism's probabilities become events. When unsure, take the safer action."""

import pytest

from elefonto.core import decisions
from elefonto.core.flow import Event, State
from elefonto.core.language import Language

HINDI, ENGLISH, BENGALI = Language.HINDI, Language.ENGLISH, Language.BENGALI


def yes_no(value):
    return {"type": "noul", "noul": value}


def replies(choice="free", probability=0.95, stop=0.03, emergency=0.03):
    return {
        "stop": yes_no(stop),
        "emergency": yes_no(emergency),
        "reply": {"type": "choice", "choice": choice, "probabilities": {choice: probability}},
    }


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("state", list(State))
def test_every_turn_checks_for_stop_and_emergency(state, language):
    assert {"stop", "emergency"} <= set(decisions.questions(state, language))
    assert {"stop", "emergency"} <= set(decisions.overlap_questions(language))


def test_emergency_beats_stop_and_stop_beats_everything_else():
    read = decisions.read
    assert read(State.CHECKING_THEM, replies(stop=0.9, emergency=0.9), HINDI) is Event.EMERGENCY
    assert read(State.CHECKING_THEM, replies(stop=0.9), HINDI) is Event.STOP


def test_an_unsure_yes_is_not_a_yes():
    assert decisions.read(State.CHECKING_THEM, replies(probability=0.45), HINDI) is Event.UNCLEAR


def test_a_failed_check_never_counts_as_free():
    assert decisions.read(State.CHECKING_THEM, None, HINDI) is Event.UNCLEAR


def test_ordinary_chat_is_left_alone():
    calm = {"stop": yes_no(0.1), "emergency": yes_no(0.1), "going": yes_no(0.1)}
    assert decisions.read(State.COMPANION, calm, HINDI) is None
    assert (
        decisions.read(State.COMPANION, calm | {"going": yes_no(0.9)}, HINDI) is Event.WANTS_TO_GO
    )


def test_a_listening_sound_needs_to_be_clear():
    calm = {"stop": yes_no(0.1), "emergency": yes_no(0.1)}
    assert decisions.is_only_listening(calm | {"listening": yes_no(0.95)}, HINDI)
    assert not decisions.is_only_listening(calm | {"listening": yes_no(0.6)}, HINDI)
    assert not decisions.is_only_listening(None, HINDI)


@pytest.mark.parametrize("danger", ["stop", "emergency"])
def test_a_stop_or_emergency_is_never_treated_as_a_listening_sound(danger):
    answers = {"stop": yes_no(0.1), "emergency": yes_no(0.1), "listening": yes_no(0.95)}
    assert not decisions.is_only_listening(answers | {danger: yes_no(0.6)}, HINDI)


def test_a_plain_stop_right_after_the_english_opening_counts():
    """What Prism answered to "Please stop calling me" on 28 December 2026."""
    busy = {"type": "choice", "choice": "busy", "probabilities": {"busy": 0.93}}
    answers = {"stop": yes_no(0.32), "emergency": yes_no(0.04), "reply": busy}
    answers |= {"stop_in_hindi": yes_no(0.88), "in_hindi": yes_no(0.03)}
    english = Language.ENGLISH
    assert decisions.read(State.CHECKING_THEM, answers, english) is Event.STOP
    assert decisions.asks_to_stop(State.CHECKING_THEM, answers, english)
    # Nothing that wasn't a stop came near it.
    other = answers | {"stop": yes_no(0.04), "stop_in_hindi": yes_no(0.03)}
    assert decisions.read(State.CHECKING_THEM, other, english) is Event.THEY_ARE_BUSY


def test_over_the_goodbye_only_a_stop_an_emergency_and_the_mood_still_count():
    asked = decisions.questions(State.ENDED, HINDI).keys()
    assert {"stop", "emergency", "no_mood"} <= asked
    assert not {"going", "reply", "unfinished"} & asked


def test_they_can_turn_off_the_mood_note():
    assert decisions.refuses_mood({"no_mood": yes_no(0.8)})
    assert not decisions.refuses_mood({"no_mood": yes_no(0.3)})
    assert not decisions.refuses_mood(None)


def test_in_doubt_whether_they_know_the_user_nothing_kept_is_told():
    assert decisions.knows_user({"stranger": yes_no(0.05)})
    assert not decisions.knows_user({"stranger": yes_no(0.4)})
    assert not decisions.knows_user(None)


@pytest.mark.parametrize("key", ["stop", "stop_in_hindi"])
def test_a_likely_stop_is_enough_on_a_bengali_call(key):
    """Bengali scores lower than Hindi, and a stop may be said in Hindi there."""
    asked = decisions.questions(State.COMPANION, BENGALI)
    assert "stop_in_hindi" in asked
    assert "stop_in_hindi" not in decisions.questions(State.COMPANION, HINDI)
    calm = {
        "stop": yes_no(0.1),
        "stop_in_hindi": yes_no(0.1),
        "in_hindi": yes_no(0.9),
        "emergency": yes_no(0.1),
    }
    assert decisions.read(State.COMPANION, calm, BENGALI) is None
    assert decisions.read(State.COMPANION, calm | {key: yes_no(0.35)}, BENGALI) is Event.STOP


def test_on_a_bengali_call_prism_also_sees_the_reply_in_hindi_letters():
    assert decisions.replied("ফোন মত করো", BENGALI) == {
        "person_replied": "ফোন মত করো",
        "sounds_like": "फोन मत करो",
    }
    assert decisions.replied("फ़ोन मत करो", HINDI) == {"person_replied": "फ़ोन मत करो"}


@pytest.mark.parametrize(
    "said",
    [
        "Maine kaha na, phone mat kijiye.",
        "Phone mat karo mujhe",
        "मुझे फ़ोन मत करना",
        "আমি বললাম না, ফোন মাত কিজিয়ে",
        "অব দোবারা কল মত করনা",
        "முஜே Phone மத் கரோ.",
        "முஜே யே Phone பிசண்ட் நெய் ஹே. டூபாரா மத் கர்னா.",
        "அசே ஃபோன் மத் கியா கரோ முஜே.",
        "ముజే ఫోన్ మత్ కరో.",
        "ಅೇಸೆ phone ಮತ್ ಕಿಯಾ ಕರೋ ಮುಜೆ.",
        "മുജെ ഫോൺ മത് കരോ.",
        "મુજે ફોન મત કરો.",
        "ਮੁਝੇ ਫ਼ੋਨ ਮਤ ਕਰੋ।",
        "ମୁଝେ ଫୋନ ମତ କରୋ।",
    ],
)
def test_dont_phone_said_in_hindi_needs_less_from_prism(said):
    answers = {
        "emergency": {"noul": 0.0},
        "stop": {"noul": 0.12},
        "stop_in_hindi": {"noul": 0.05},
        "in_hindi": {"noul": 0.5},
    }
    for language in (Language.ENGLISH, Language.BENGALI):
        assert decisions.read(State.CHECKING_ME, answers, language, said) is Event.STOP
        assert decisions.read(State.CHECKING_ME, answers, language, "hello") is None


@pytest.mark.parametrize(
    "said",
    [
        "Bank wale roz phone karte hain",
        "Tension mat karo",
        "ফোন এসেছিল",
        # Languages here share "na" with Hindi, so it says nothing about which one this is.
        "મેં તેને કહ્યું, વારંવાર ફોન ન કર",
        "ਮੈਂ ਕੁੜੀ ਨੂੰ ਕਿਹਾ ਹੈ ਕਿ ਆਫਿਸ ਦੇ ਟਾਈਮ ਫੋਨ ਨਾ ਕਰੇ",
        "মেয়েকে বলেছি অফিসের সময় ফোন না করতে",
        "আজকে ফোন আসে নি",
    ],
)
def test_other_words_do_not_count_as_dont_phone(said):
    assert not decisions.says_dont_phone(said)


@pytest.mark.parametrize("said", ["আমাকে এখন কোনো ফোন মাত করা।", "আজকে বাদ কোনো ফোন নেহি।"])
def test_a_stop_half_turned_into_bengali_still_counts(said):
    """Saaras does this to Hindi on Bengali calls, and Prism then doubts that it is Hindi."""
    answers = {"stop": yes_no(0.21), "stop_in_hindi": yes_no(0.15), "emergency": yes_no(0.1)}
    answers |= {"in_hindi": yes_no(0.09)}
    assert decisions.read(State.COMPANION, answers, Language.BENGALI, said) is Event.STOP


def test_a_story_in_another_language_is_not_taken_for_a_stop_said_in_hindi():
    """In Hindi letters, Tamil is nonsense that Prism often took for a stop."""
    answers = {"stop": yes_no(0.1), "stop_in_hindi": yes_no(0.8), "emergency": yes_no(0.1)}
    read = decisions.read
    assert read(State.COMPANION, answers | {"in_hindi": yes_no(0.05)}, Language.TAMIL) is None
    in_hindi = answers | {"in_hindi": yes_no(0.6)}
    assert read(State.COMPANION, in_hindi, Language.TAMIL) is Event.STOP


@pytest.mark.parametrize(
    ("said", "stop", "event"),
    [
        ("রং নাম্বার", 0.13, Event.WRONG_PERSON),
        ("রং নাম্বার, আর ফোন কোরো না", 0.6, Event.STOP),
        ("রং নাম্বার হ্যায়, ফোন মত করো", 0.13, Event.STOP),
    ],
)
def test_a_wrong_number_is_not_a_stop_unless_they_ask(said, stop, event):
    answers = {
        "emergency": {"noul": 0.0},
        "stop": {"noul": stop},
        "stop_in_hindi": {"noul": 0.44},
        "in_hindi": {"noul": 0.9},
        "reply": {"choice": "wrong_person", "probabilities": {"wrong_person": 0.52}},
    }
    assert decisions.read(State.CHECKING_THEM, answers, Language.BENGALI, said) is event


def test_a_new_language_keeps_clear_of_its_lowest_stop():
    # "నాకు కాల్ చేయడం ఆపేయ్" (stop calling me) got 0.42 one time and over 0.5 another.
    answers = {
        "stop": {"noul": 0.42},
        "emergency": {"noul": 0.05},
        "stop_in_hindi": {"noul": 0.6},
        "in_hindi": {"noul": 0.08},
        "going": {"noul": 0.1},
    }
    assert decisions.read(State.COMPANION, answers, Language.TELUGU) is Event.STOP
    assert decisions.read(State.COMPANION, answers, Language.ENGLISH) is None


def test_a_harmless_hindi_sentence_does_not_block_them_in_a_new_language():
    # "मेरे बेटे की तरह कोई फ़ोन नहीं करता" (nobody phones like my son), on a Gujarati call.
    answers = {
        "stop": {"noul": 0.19},
        "emergency": {"noul": 0.03},
        "stop_in_hindi": {"noul": 0.47},
        "in_hindi": {"noul": 0.97},
        "going": {"noul": 0.1},
    }
    assert decisions.read(State.COMPANION, answers, Language.GUJARATI) is None


def test_a_plea_to_stop_writing_counts_only_in_an_answer_to_a_message():
    """What Prism answered to "Never write to me" in Gujarati on 28 December 2026."""
    gujarati = Language.GUJARATI
    answers = {"stop": yes_no(0.16), "emergency": yes_no(0.04)}
    answers |= {"stop_in_hindi": yes_no(0.46), "in_hindi": yes_no(0.56)}
    assert not decisions.asks_to_stop(State.OPENING, answers, gujarati)
    written = answers | {"stop_writing": yes_no(0.9)}
    assert decisions.asks_to_stop(State.OPENING, written, gujarati)
    assert decisions.read(State.OPENING, written, gujarati) is Event.STOP
    # Wanting fewer messages is none.
    assert not decisions.asks_to_stop(
        State.OPENING, answers | {"stop_writing": yes_no(0.1)}, gujarati
    )


@pytest.mark.parametrize("language", list(Language))
def test_an_answer_to_a_message_is_asked_about_calls_writing_and_help(language):
    asked = decisions.answer_questions(language)
    assert {"stop", "emergency", "stop_writing"} <= set(asked)
    for state in State:
        assert "stop_writing" not in decisions.questions(state, language)


# A friend's way to say it. In a chat Prism gave it 0.30.
AMONG_FRIENDS = "यार मत कर ना कॉल, बोल तो दिया।"


@pytest.mark.parametrize(
    ("said", "sure", "may"),
    [
        (AMONG_FRIENDS, 0.3, True),
        (AMONG_FRIENDS, 0.45, True),
        (AMONG_FRIENDS, 0.05, False),  # Prism rules it out
        ("मेरे बेटे की तरह कोई फ़ोन नहीं करता", 0.19, False),
        ("आज बाज़ार गई थी", 0.3, False),  # no list hears one
        (AMONG_FRIENDS, 0.9, False),  # that is a stop, not a doubt
    ],
)
def test_what_the_words_hear_and_prism_doubts(said, sure, may):
    answers = replies(stop=sure)
    assert decisions.may_want_to_stop(State.COMPANION, answers, HINDI, said) is may
    if may:  # so no list can end our calls for good by itself
        assert decisions.read(State.COMPANION, answers, HINDI, said) is None
        assert not decisions.asks_to_stop(State.COMPANION, answers, HINDI, said)


def test_without_an_answer_nothing_is_doubted_here():
    assert not decisions.may_want_to_stop(State.COMPANION, None, HINDI, AMONG_FRIENDS)


# --- the second look


UPSET = "तुमने मुझे फ़ोन करना बंद क्यों कर दिया, नाराज़ हो क्या?"


def looked(first, again, other, **more):
    second = {"stop_again": yes_no(again), "something_else": yes_no(other)}
    return replies(stop=first) | second | more


def test_a_reproach_that_somebody_stopped_calling_is_no_stop():
    """What Prism said of such a sentence: sure at first, and clear the second time."""
    answers = looked(0.7, 0.05, 0.93)
    assert not decisions.asks_to_stop(State.COMPANION, answers, HINDI, UPSET)
    assert not decisions.may_want_to_stop(State.COMPANION, answers, HINDI, UPSET), "no pause either"
    assert decisions.read(State.COMPANION, answers, HINDI, UPSET) is None


def test_a_real_stop_stays_one():
    for answers in (looked(0.95, 0.9, 0.1), looked(0.72, 0.19, 0.64), looked(0.53, 0.54, 0.76)):
        assert decisions.read(State.COMPANION, answers, HINDI, AMONG_FRIENDS) is Event.STOP
        assert decisions.is_for_good(answers)


def test_the_second_look_never_finds_a_stop_that_the_first_did_not():
    """It falls for "I told the bank's man never to call again"."""
    told = "बैंक वाले से कह दिया कि अब फ़ोन मत करना"
    assert not decisions.asks_to_stop(State.COMPANION, looked(0.13, 0.93, 0.1), HINDI, told)


@pytest.mark.parametrize(
    ("answers", "said", "needed"),
    [
        (replies(stop=0.05), "आज बाज़ार गई थी", False),  # nearly every turn: nothing more is asked
        (replies(stop=0.1), UPSET, True),
        (replies(stop=0.9, emergency=0.9), UPSET, False),  # that waits for nothing
        ({"emergency": yes_no(0.1)}, UPSET, False),
        (
            replies(stop=0.3) | {"in_hindi": yes_no(0.9), "stop_in_hindi": yes_no(0.6)},
            "ஃபோன் மத் கரோ",
            False,
        ),
    ],
)
def test_when_prism_looks_again(answers, said, needed):
    assert decisions.needs_a_second_look(answers, said) is needed


@pytest.mark.parametrize(
    ("said", "needed"),
    [
        ("Arre, maine kab bola ki call mat karo?", True),
        ("अरे, मैंने कब बोला कि कॉल मत करो?", True),
        ("Phone mat karo mujhe", True),  # a real stop is looked at too, and has to stay one
        ("மேனே கப் போலா கி ஃபோன் மத் கரோ?", False),
        ("মুঝে ফোন মাত করো", False),
        ("Mujhe ఫోన్ మత్ కరో", False),  # half of it is enough
    ],
)
def test_hindi_on_other_calls_gets_a_second_look_where_prism_can_read_it(said, needed):
    hindi = {"in_hindi": yes_no(0.9), "stop_in_hindi": yes_no(0.6)}
    assert decisions.needs_a_second_look(replies(stop=0.3) | hindi, said) is needed


def test_when_did_i_say_dont_call_ends_nothing_on_a_call_in_another_language():
    said = "Arre, maine kab bola ki call mat karo?"
    hindi = {"in_hindi": yes_no(0.9), "stop_in_hindi": yes_no(0.6)}
    denied, meant = looked(0.3, 0.05, 0.93, **hindi), looked(0.12, 0.9, 0.1, **hindi)
    assert not decisions.asks_to_stop(State.COMPANION, denied, Language.TAMIL, said)
    assert decisions.asks_to_stop(State.COMPANION, meant, Language.TAMIL, "Phone mat karo mujhe")


@pytest.mark.parametrize(
    ("again", "other", "pauses"),
    [
        (0.13, 0.65, True),  # what Prism said of "bol diya na, call mat karo", a real stop
        (
            0.04,
            0.6,
            True,
        ),  # "my friend says don't call me": the user is asked, and nothing is final
        (0.12, 0.93, True),
        (0.05, 0.93, False),  # "when did I ever say don't call?"
    ],
)
def test_dont_phone_that_the_second_look_doubts_is_never_simply_dropped(again, other, pauses):
    said = "बोल दिया ना, कॉल मत करो।"
    hindi = {"in_hindi": yes_no(0.97), "stop_in_hindi": yes_no(0.29)}
    answers = looked(0.19, again, other, **hindi)
    for state in (State.CHECKING_THEM, State.COMPANION):
        assert not decisions.asks_to_stop(state, answers, Language.TELUGU, said)
        assert decisions.may_want_to_stop(state, answers, Language.TELUGU, said) is pauses


def test_without_an_answer_to_the_second_look_only_the_user_can_make_it_final():
    answers = replies(stop=0.9) | {decisions.UNCONFIRMED: yes_no(1)}
    assert decisions.asks_to_stop(State.COMPANION, answers, HINDI, UPSET)
    assert not decisions.is_for_good(answers)
