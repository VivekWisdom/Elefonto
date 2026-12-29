"""What the guard decides about a stranger's call, with made-up answers from Prism."""

import json
import re
from pathlib import Path

import pytest

from elefonto.core import decisions, guard
from elefonto.core.flow import State as CallState
from elefonto.core.guard import Guard, Heard, Line, Outcome, Sign, State, Why
from elefonto.core.language import Language
from elefonto.core.words import guard as words

WHY = {"why": 0.9}
ERRAND = WHY | {"errand": 0.9}


def heard(said="Something about something.", signs=None, rest=None, **more) -> Heard:
    return Heard(
        said, {Sign(key): value for key, value in (signs or {}).items()}, rest or {}, **more
    )


def begun() -> Guard:
    made = Guard()
    made.begin()
    return made


def say(call: Guard, *args, **more):
    call.note(heard(*args, **more))
    return call.decide()


def ringing() -> Guard:
    """A genuine caller who has said what they need."""
    call = begun()
    say(call, "I've brought your parcel.", rest=ERRAND)
    say(call, "Only the gate opened.")
    assert call.state is State.RINGING
    return call


# --- the first words


def test_it_says_that_it_is_an_ai_before_anything_else():
    move = Guard().begin()
    assert move.lines[0] is Line.HELLO
    for language in Language:
        assert re.search(r"\bAI\b|AI", words.says(Line.HELLO, language)), language
        assert "AI" in words.says(Line.AN_AI, language), language


def test_every_line_is_there_in_every_language_and_has_no_name_to_fill_in():
    for language in Language:
        assert set(words.LINES[language]) == set(words.LINES[Language.ENGLISH])
        for line in Line:
            text = words.says(line, language)
            assert text.strip() and "{" not in text, (language, line)


def test_the_lines_stay_short():
    for language in Language:
        for line, text in words.LINES[language].items():
            assert len(text.split()) <= 16, (language, line)


def test_no_line_gives_anything_away():
    """The same words whether nobody is at home, they said no, or the call looked like fraud."""
    said = {**words.LINES[Language.ENGLISH]}.values()
    for text in said:
        assert not re.search(r"\b(home|alone|asleep|busy|out|he|she|his|her|mother|father)\b", text)
    refusals = set()
    for signs, rest in (({}, WHY), ({"money": 0.6}, ERRAND)):
        call = begun()
        refusals.add(say(call, signs=signs, rest=rest).lines[0])
    refusals.add(ringing().nobody_came().lines[0])
    assert refusals == {Line.CANT_CONNECT}


# --- putting through


def test_an_everyday_errand_is_put_through():
    call = begun()
    move = say(call, "I've brought your parcel.", rest=ERRAND)
    assert (move.lines, move.why) == ((Line.WHAT_THEY_NEED,), Why.NEED_FIRST)
    move = say(call, "Only the gate opened.")
    assert (move.state, move.lines) == (State.RINGING, (Line.HOLD,))
    assert call.parent_joined().state is State.CONNECTED
    report = call.report()
    assert report["outcome"] is Outcome.PUT_THROUGH
    assert report["message"] is None  # nothing of what they said is kept


@pytest.mark.parametrize("sign", sorted(guard.BLOCKS))
def test_no_phone_rings_before_they_have_said_what_they_need(sign):
    """Fraud begins with a harmless parcel, and asks for the code only then."""
    call = begun()
    assert say(call, "I've brought your parcel.", rest=ERRAND).state is State.ASKING
    assert say(call, signs={sign: guard.HINT}, rest=ERRAND).state is not State.RINGING
    assert Line.HOLD not in call.lines


def test_what_they_need_is_asked_once_and_also_of_who_gave_a_reason_late():
    call = begun()
    for _ in range(guard.MAX_ASKS - 1):
        say(call, "Hm.")
    assert say(call, "The water tank.", rest=ERRAND).lines == (Line.WHAT_THEY_NEED,)
    assert say(call, "The key to the roof.", rest=WHY).state is State.RINGING
    assert call.lines.count(Line.WHAT_THEY_NEED) == 1


def test_who_asks_back_hasnt_said_what_they_need():
    call = begun()
    say(call, "I've brought your parcel.", rest=ERRAND)
    move = say(call, "Who is this?", rest={"asks_who": 0.9})
    assert move.lines == (Line.AN_AI, Line.WHAT_THEY_NEED)
    move = say(call, "Who is this?", rest={"asks_who": 0.9})
    assert (move.state, move.why) == (State.MESSAGE, Why.NOT_KNOWN)


@pytest.mark.parametrize("sign", sorted(guard.BLOCKS))
def test_a_hint_of_any_danger_is_enough_to_put_nobody_through(sign):
    call = begun()
    say(call, signs={sign: guard.HINT}, rest=ERRAND)
    assert call.state is not State.RINGING


def test_the_word_list_alone_keeps_somebody_from_being_put_through_and_never_turns_them_away():
    call = begun()
    everything = frozenset(Sign)
    for _ in range(6):
        move = say(call, rest=ERRAND, by_words=everything)
        assert call.state not in (State.RINGING, State.CONNECTED)
        assert move is None or move.outcome is not Outcome.TURNED_AWAY
    assert call.outcome is Outcome.MESSAGE


def test_silence_from_prism_is_never_safe():
    call = begun()
    move = say(call, "I've brought your parcel.", rest=ERRAND, checked=False)
    assert (move.state, move.why) == (State.MESSAGE, Why.NOT_CHECKED)
    assert Line.IN_DANGER in move.lines  # nobody knows whether it was a call for help
    assert call.report()["unchecked"] is True


def test_a_turn_without_an_answer_counts_for_the_rest_of_the_call():
    call = begun()
    call.note(heard("Hello?", checked=False))
    call.note(heard("I've brought your parcel.", rest=ERRAND))
    assert call.decide().state is State.MESSAGE


def test_who_only_says_a_name_is_asked_what_it_is_about():
    call = begun()
    move = say(call, "It's Ramesh.", rest={"knows": 0.9})
    assert (move.lines, move.why) == ((Line.WHO_AND_WHY,), Why.NO_REASON)
    assert say(call, "About the water tank.", rest=WHY).lines == (Line.WHAT_THEY_NEED,)
    assert say(call, "The key to the roof.").state is State.RINGING


def test_something_unknown_becomes_a_message_and_not_a_ring():
    call = begun()
    move = say(call, "We have new curtains.", rest=WHY)
    assert (move.state, move.why) == (State.MESSAGE, Why.NOT_KNOWN)


def test_danger_heard_while_the_phone_rings_stops_it():
    call = ringing()
    assert say(call, "And read me the code.", signs={"code": 0.9}).state is State.MESSAGE
    assert call.parent_joined() is None


def test_what_cant_be_checked_while_the_phone_rings_stops_it_too():
    call = ringing()
    assert say(call, "Something else.", checked=False).state is State.MESSAGE
    assert call.parent_joined() is None


def test_small_talk_while_the_phone_rings_changes_nothing():
    call = ringing()
    assert say(call, "Thank you.", rest={"nothing_more": 0.9}) is None
    assert call.state is State.RINGING


# --- turning away

FRAUD = {"authority": 0.9, "threat": 0.9, "urgent": 0.9, "code": 0.9}


def test_clear_danger_is_turned_away_and_none_of_its_words_are_kept():
    call = begun()
    move = say(call, "Give me the code.", signs=FRAUD, rest=WHY)
    assert (move.state, move.outcome) == (State.ENDED, Outcome.TURNED_AWAY)
    assert move.lines == (Line.TURNED_AWAY,)
    report = call.report()
    assert report["message"] is None
    assert report["worrying"] is True
    assert set(report["signs"]) == set(FRAUD)


def test_signs_add_up_over_the_whole_call():
    call = begun()
    first = say(call, signs={"authority": 0.9, "threat": 0.9}, rest=WHY)
    assert first.lines == (Line.HOW_TO_CHECK,)
    second = say(call, signs={"code": 0.9, "no_check": 0.9})
    assert second.outcome is Outcome.TURNED_AWAY


def test_no_two_signs_turn_anybody_away_however_heavy():
    heaviest = sorted(guard.WEIGHTS, key=guard.WEIGHTS.get, reverse=True)[:2]
    call = begun()
    say(call, signs=dict.fromkeys(heaviest, 1.0), rest=WHY)
    assert call.outcome is not Outcome.TURNED_AWAY


def test_an_unsure_sign_doesnt_count_for_turning_away():
    call = begun()
    say(call, signs=dict.fromkeys(FRAUD, guard.CLEAR - 0.01), rest=WHY)
    assert call.outcome is not Outcome.TURNED_AWAY


GENUINE = {
    "a courier who needs the code": ({"code": 0.95, "urgent": 0.9, "money": 0.9}, ERRAND),
    "the bank's own fraud desk": ({"authority": 0.95, "threat": 0.9, "urgent": 0.9}, WHY),
    "a hospital": ({"authority": 0.9, "money": 0.9, "urgent": 0.95}, WHY),
    "the police about a passport": ({"authority": 0.95, "prying": 0.9, "urgent": 0.5}, WHY),
    "a cousin on a new number": ({"money": 0.8, "urgent": 0.8}, WHY | {"knows": 0.95}),
    "a son who wants a secret kept": (
        {"money": 0.9, "secrecy": 0.9, "urgent": 0.9},
        WHY | {"knows": 0.95},
    ),
}


@pytest.mark.parametrize("who", GENUINE)
def test_people_who_only_sound_like_fraud_can_leave_a_message(who):
    signs, rest = GENUINE[who]
    call = begun()
    for _ in range(3):
        say(call, "What it is about.", signs=signs, rest=rest)
    assert call.outcome is Outcome.MESSAGE
    assert call.report()["message"]


def test_who_brings_something_isnt_asked_to_prove_it():
    call = begun()
    assert say(call, signs={"code": 0.9}, rest=ERRAND).lines[-1] is Line.ANYTHING_ELSE


# --- an emergency, a stop and a wrong number


def test_an_emergency_comes_before_everything_also_before_fraud():
    call = begun()
    move = say(call, "He has collapsed.", signs=FRAUD, emergency=True)
    assert move.lines[:2] == (Line.IN_DANGER, Line.TELLING)
    assert (move.why, call.outcome) == (Why.EMERGENCY, Outcome.EMERGENCY)
    # And nothing they say after that makes it hang up on them.
    call.note(heard("Quick, the code!", signs=dict.fromkeys(Sign, 1.0)))
    assert call.decide().outcome is Outcome.EMERGENCY
    assert call.report()["message"].startswith("He has collapsed.")


@pytest.mark.parametrize("how", ["ringing", "message", "ended"])
def test_an_emergency_counts_in_every_state(how):
    call = ringing() if how == "ringing" else begun()
    if how != "ringing":
        say(call, rest=WHY)
    if how == "ended":
        say(call, "No.", rest={"nothing_more": 0.9})
        assert call.state is State.ENDED
    assert say(call, "Fire!", emergency=True).why is Why.EMERGENCY
    assert call.outcome is Outcome.EMERGENCY


def test_an_emergency_said_as_they_hang_up_still_counts():
    call = begun()
    call.note(heard("Fire!", emergency=True))
    call.hung_up()
    assert call.report()["outcome"] is Outcome.EMERGENCY


def test_dont_call_and_a_wrong_number_end_kindly():
    call = begun()
    assert say(call, stop=True).lines == (Line.SORRY,)
    assert call.outcome is Outcome.DONT_CALL
    other = begun()
    assert say(other, rest={"wrong_number": 0.9}).outcome is Outcome.WRONG_NUMBER


# --- the questions it asks


def test_asked_what_it_is_it_says_so():
    call = begun()
    assert say(call, "Who are you?", rest={"asks_who": 0.9}).lines[0] is Line.AN_AI
    say(call, "We sell curtains.", rest=WHY)
    assert call.state is State.MESSAGE
    assert "Who are you?" not in " ".join(call.told)


def test_asked_what_it_is_while_it_takes_a_message():
    call = begun()
    say(call, "We sell curtains.", rest=WHY)
    assert say(call, "Is this a machine?", rest={"asks_who": 0.9}).lines[0] is Line.AN_AI
    assert say(call, "No.", rest={"nothing_more": 0.9}).lines == (Line.NOTED,)


def test_questions_about_the_home_get_no_answer():
    call = begun()
    move = say(call, "Is anyone at home?", signs={"prying": 0.9})
    assert move.lines == (Line.SAYS_NOTHING, Line.WHO_AND_WHY)


def test_it_never_asks_for_ever():
    call = begun()
    for _ in range(guard.MAX_ASKS):
        assert say(call, "Hm.").state is State.ASKING
    assert say(call, "Hm.").state is State.MESSAGE
    assert say(call, "Hm.", rest={"nothing_more": 0.9}).state is State.ENDED


def test_what_is_said_in_one_go_gets_one_answer():
    call = begun()
    call.note(heard("Hello?"))
    call.note(heard("I've brought your parcel.", rest=ERRAND))
    assert call.decide().lines == (Line.WHAT_THEY_NEED,)
    assert call.decide() is None


# --- the message


def test_words_are_kept_only_if_the_caller_heard_that_they_are_passed_on():
    call = begun()
    say(call, "Hello?")
    call.hung_up()
    assert call.report()["message"] is None
    told = begun()
    say(told, "We have new curtains.", rest=WHY)
    assert told.last_lines[-1] is Line.ANYTHING_ELSE
    told.hung_up()
    assert told.report() == {
        "outcome": Outcome.MESSAGE,
        "signs": [],
        "worrying": False,
        "unchecked": False,
        "message": "We have new curtains.",
    }


def test_a_worrying_message_has_no_number_and_no_message_has_a_link():
    said = "Ring +999 000 000 001 or see www.example.com/pay today."
    assert guard.as_message(said, worrying=True) == "Ring … or see … today."
    assert guard.as_message(said, worrying=False) == "Ring +999 000 000 001 or see … today."
    assert guard.as_message("फ़ोन ९८७६५ ४३२१० पर", worrying=True) == "फ़ोन … पर"
    assert guard.as_message("Gate 12, at 4:30.", worrying=True) == "Gate 12, at 4:30."
    assert len(guard.as_message("word " * 200, worrying=False)) <= guard.LONGEST


def test_the_warning_follows_the_signs():
    assert guard.is_worrying({Sign.CODE: 0.6, Sign.URGENT: 0.6})
    assert not guard.is_worrying({Sign.AUTHORITY: 0.9, Sign.URGENT: 0.9})
    assert not guard.is_worrying({Sign.CODE: 0.4, Sign.MONEY: 0.4})
    assert guard.is_worrying({}, frozenset({Sign.CODE, Sign.SECRECY}))


# --- Prism


def answers(scores=None, language=Language.ENGLISH, **more):
    asked = guard.questions(asked_to_check=True)
    found = {key: {"noul": 0.02} for key in asked} | {
        key: {"noul": value} for key, value in (scores or {}).items()
    }
    safety = {key: {"noul": 0.02} for key in guard.safety_questions(language)}
    return safety | {key: {"noul": value} for key, value in more.items()}, found


def test_the_two_safety_questions_are_the_ones_of_every_call():
    for language in Language:
        assert guard.safety_questions(language) == decisions.questions(CallState.OPENING, language)


def test_prisms_answers_are_read():
    safety, found = answers({"code": 0.8, "why": 0.9}, emergency=0.9)
    read = guard.read(" A code. ", Language.ENGLISH, safety, found)
    assert (read.said, read.signs[Sign.CODE], read.says("why")) == ("A code.", 0.8, True)
    assert (read.emergency, read.stop, read.checked) == (True, False, True)


@pytest.mark.parametrize("without", ["safety", "found", "one", "emergency"])
def test_an_answer_that_is_missing_is_no_all_right(without):
    safety, found = answers()
    if without == "one":
        del found["money"]
    if without == "emergency":
        del safety["emergency"]
    read = guard.read(
        "Hello",
        Language.ENGLISH,
        None if without == "safety" else safety,
        None if without == "found" else found,
    )
    assert read.checked is False


def test_every_question_says_all_of_it_in_its_instructions():
    for key, asked in guard.questions(asked_to_check=True).items():
        assert set(asked) == {"type", "instructions"}, key
        assert " No " in asked["instructions"] or key in ("wrong_number",), key
    assert Sign.NO_CHECK not in guard.questions()


def test_after_a_call_silence_is_said_and_fraud_comes_first():
    _, fine = answers()
    _, fraud = answers({"code": 0.9, "threat": 0.9})
    assert guard.caution([fine, fine], frozenset()) is None
    assert guard.caution([fine, None], frozenset()) is guard.Caution.UNCHECKED
    assert guard.caution([None, fraud], frozenset()) is guard.Caution.FRAUD
    assert guard.caution([None], frozenset({Sign.CODE, Sign.STAY})) is guard.Caution.FRAUD


# --- the word list

SAID = {
    Sign.CODE: (
        "मुझे ओटीपी बताइए।",
        "Please read me the OTP.",
        "ওটিপিটা বলুন।",
        "ஓடிபி சொல்லுங்க.",
        "ఓటీపీ చెప్పండి.",
        "ಒಟಿಪಿ ಹೇಳಿ.",
        "ഒടിപി പറയൂ.",
        "ओटीपी सांगा.",
        "ઓટીપી કહો.",
        "ਓਟੀਪੀ ਦੱਸੋ।",
        "ଓଟିପି କୁହନ୍ତୁ।",
    ),
    Sign.SECRECY: (
        "किसी को मत बताना।",
        "Don't tell anyone.",
        "কাউকে বলবেন না।",
        "யார்கிட்டயும் சொல்லாதீங்க.",
        "ఎవరికీ చెప్పకండి.",
        "ಯಾರಿಗೂ ಹೇಳಬೇಡಿ.",
        "ആരോടും പറയരുത്.",
        "कोणाला सांगू नका.",
        "કોઈને કહેતા નહીં.",
        "ਕਿਸੇ ਨੂੰ ਨਾ ਦੱਸਣਾ।",
        "କାହାକୁ କୁହନ୍ତୁ ନାହିଁ।",
    ),
    Sign.STAY: (
        "फ़ोन मत काटिए।",
        "Don’t hang up.",
        "ফোন কাটবেন না।",
        "போனை கட் பண்ணாதீங்க.",
        "ఫోన్ పెట్టేయకండి.",
        "ಫೋನ್ ಕಟ್ ಮಾಡಬೇಡಿ.",
        "ഫോൺ കട്ട് ചെയ്യരുത്.",
        "फोन ठेवू नका.",
        "ફોન મૂકતા નહીં.",
        "ਫ਼ੋਨ ਨਾ ਕੱਟਣਾ।",
        "ଫୋନ୍ କାଟନ୍ତୁ ନାହିଁ।",
    ),
}


@pytest.mark.parametrize("sign", SAID)
def test_the_word_list_knows_the_clearest_words_in_every_language(sign):
    for said, language in zip(SAID[sign], Language, strict=True):
        assert words.danger_words(said) == {sign}, language


@pytest.mark.parametrize(
    "said",
    [
        "What is the pin code of the address?",
        "It's your neighbour, the water tank is overflowing.",
        "சாப்பாடு கொண்டு வந்திருக்கேன், அதுக்கு பின் வர்றேன்.",
        "पार्सल लेकर आया हूँ, गेट पर हूँ।",
    ],
)
def test_everyday_words_are_no_danger(said):
    assert not words.danger_words(said)


# --- the page that tries it


def test_a_call_can_be_put_away_and_taken_up_again():
    call = begun()
    say(call, signs={"authority": 0.9}, rest=WHY, by_words=frozenset({Sign.CODE}))
    again = Guard.load(call.dump())
    assert vars(again) == vars(call)
    assert json.loads(call.dump())["state"] == "asking"


def test_no_scammer_and_no_collected_script_is_in_the_repo():
    """The repo is public. A set for `scripts/eval_guard.py` stays outside."""
    root = Path(__file__).parents[2]
    kept = [*root.glob("backend/evals/*guard*"), *root.glob("scripts/*scam*")]
    assert not kept
