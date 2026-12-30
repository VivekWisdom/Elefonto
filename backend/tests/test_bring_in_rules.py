"""What decides about a call that brings the user in. No network, no database."""

from datetime import UTC, datetime, timedelta
from itertools import product

import pytest

from elefonto.core import bring_in as rules
from elefonto.core import timed_calls
from elefonto.core.bring_in import Comes, Heard, Say, State, Times
from elefonto.core.language import Language

NOW = datetime(2026, 12, 30, 12, 30, tzinfo=UTC)


def ago(seconds: float) -> datetime:
    return NOW - timedelta(seconds=seconds)


def times(**more) -> Times:
    usual = {"rang_at": ago(60), "comes": Comes.PHONE, "answered_at": ago(50)}
    return Times(**(usual | more))


def free(**more) -> Times:
    return times(**({"free_at": ago(30), "free_turn": 1} | more))


def heard(turns=1, **more) -> Heard:
    return Heard(turns=turns, **more)


def says(at: Times, what: Heard, length: float | None = 60, helps: bool = False) -> Say:
    return rules.next_word(at, what, length, NOW, helps=helps)


# --- the one word that the agent gets


def test_a_yes_is_told_once_and_then_they_go_on_talking():
    assert says(times(), heard(yes=True)) is Say.TOLD
    assert says(free(), heard(2)) is Say.CHAT
    assert says(free(), heard(2, yes=True)) is Say.CHAT, "the user was told already"


def test_nothing_happens_without_a_yes():
    for more in ({}, {"read": False}, {"other": True, "yes": False}):
        assert says(times(), heard(**more)) is Say.CHAT


def test_only_a_press_connects_and_it_counts_for_90_seconds():
    assert says(free(), heard(2)) is Say.CHAT
    assert says(free(join_pressed_at=ago(89)), heard(2)) is Say.CONNECT
    assert says(free(join_pressed_at=ago(91)), heard(2)) is Say.CHAT, "the phone was put down"
    # On the page the user is in the room, or they aren't, and that is asked of LiveKit.
    assert says(free(join_pressed_at=ago(200), comes=Comes.PAGE), heard(2)) is Say.CONNECT


def test_a_press_without_their_yes_connects_nobody():
    assert says(times(join_pressed_at=ago(5)), heard()) is Say.CHAT


@pytest.mark.parametrize("what", [{"read": False}, {"other": True}, {"goes": True}])
def test_what_they_said_last_has_to_be_read_and_must_not_speak_against_it(what):
    assert says(free(join_pressed_at=ago(5)), heard(2, **what)) is not Say.CONNECT


def test_after_a_stop_or_an_emergency_nobody_is_ever_connected():
    """In whatever order things come: every state, every reading."""
    options = {
        "join_pressed_at": (None, ago(5)),
        "free_at": (None, ago(30)),
        "told_agent_at": (None, ago(3)),
        "ended_at": (None, ago(2)),
        "comes": tuple(Comes),
    }
    for values in product(*options.values()):
        at = times(**dict(zip(options, values, strict=True)), free_turn=1)
        for yes, goes, length in product((True, False), (True, False), (10, 400)):
            more = {"yes": yes, "goes": goes}
            assert says(at, heard(2, emergency=True, stop=True, **more), length) is Say.HELP
            assert says(at, heard(2, **more), length, helps=True) is Say.HELP
            assert says(at, heard(2, stop=True, **more), length) is Say.STOP
            blocked = Times(**(vars(at) | {"blocked_at": ago(1)}))
            assert says(blocked, heard(2, **more), length) is Say.STOP
            helped = Times(**(vars(blocked) | {"blocked_for": "help"}))
            assert says(helped, heard(2, stop=True, **more), length) is Say.HELP


def test_if_nobody_comes_it_ends_after_six_answers_or_five_minutes():
    assert says(free(), heard(6)) is Say.CHAT
    assert says(free(), heard(7)) is Say.GOODBYE
    assert says(free(), heard(2), 299) is Say.CHAT
    assert says(free(), heard(2), 300) is Say.GOODBYE
    assert says(times(), heard(4), 300) is Say.END, "they never said that they are free"
    # Without a length from Sarvam our own clock counts.
    assert says(free(answered_at=ago(301)), heard(2), None) is Say.GOODBYE
    # Whoever pressed in the last moment still comes.
    assert says(free(join_pressed_at=ago(1)), heard(7), 300) is Say.CONNECT


def test_whoever_was_free_and_has_to_go_hears_that_the_user_will_know():
    assert says(free(), heard(3, goes=True)) is Say.GOODBYE
    assert says(times(), heard(3, goes=True)) is Say.CHAT, "the agent says goodbye by itself"


def test_nobody_is_connected_twice():
    at = free(join_pressed_at=ago(5), told_agent_at=ago(3))
    assert says(at, heard(3)) is Say.GOODBYE


# --- what the page shows


@pytest.mark.parametrize(
    ("at", "ring", "state"),
    [
        (times(answered_at=None), "ringing", State.RINGING),
        (times(), "ringing", State.ASKING),
        (free(), "ringing", State.FREE),
        (free(join_pressed_at=ago(5)), "ringing", State.PRESSED),
        (free(join_pressed_at=ago(95)), "ringing", State.FREE),
        (free(join_pressed_at=ago(95), comes=Comes.PAGE), "ringing", State.PRESSED),
        (free(told_agent_at=ago(5)), "ringing", State.CONNECTING),
        (free(told_agent_at=ago(5)), "connected", State.CONNECTING),
        (free(told_agent_at=ago(46)), "connected", State.DID_YOU_TALK),
        (free(told_agent_at=ago(46), talked=False), "connected", State.OVER),
        (free(told_agent_at=ago(46), talked=True), "connected", State.OVER),
        (free(told_agent_at=ago(5), comes=Comes.PAGE), "ringing", State.CONNECTING),
        (free(told_agent_at=ago(61), comes=Comes.PAGE), "ringing", State.OVER),
        (free(told_agent_at=ago(9), talked_at=ago(5), comes=Comes.PAGE), "ringing", State.TALKING),
        (free(), "connected", State.OVER),
        (times(answered_at=None), "no_answer", State.OVER),
        (free(ended_at=ago(1)), "ringing", State.OVER),
        (free(blocked_at=ago(1)), "ringing", State.OVER),
        (free(rang_at=ago(601)), "ringing", State.OVER),
    ],
)
def test_what_the_page_shows(at, ring, state):
    assert rules.state_of(at, ring, NOW) is state


def test_whether_they_were_free_and_nobody_came():
    assert rules.was_free(free()) and not rules.was_free(times())
    assert not rules.was_free(free(told_agent_at=ago(5), comes=Comes.PAGE, talked_at=ago(3)))
    assert not rules.was_free(free(blocked_at=ago(5)))
    # On the user's own phone nobody knows, until the user has said it.
    assert not rules.was_free(free(told_agent_at=ago(5)))
    assert rules.was_free(free(told_agent_at=ago(5), talked=False))


# --- what Sarvam sends


HI = {"role": "agent", "en_text": "Hello! Are you free now?"}


@pytest.mark.parametrize(
    "sent",
    [
        [HI, {"role": "user", "en_text": "Yes"}],
        '[{"role": "agent", "en_text": "Hello! Are you free now?"}, {"role": "user", "text": "Yes"}]',
        "agent: Hello! Are you free now?\nuser: Yes",
        "Assistant: Hello!\nAre you free now?\n\nUser: Yes",
    ],
)
def test_the_words_are_read_in_whichever_form_they_come(sent):
    turns = rules.words_in(sent)
    assert [by_them for by_them, _ in turns] == [False, True]
    assert turns[-1] == (True, "Yes") and turns[0][1].endswith("free now?")


@pytest.mark.parametrize(
    "sent", [None, 7, {}, "Yes, I am free", [{"role": "x", "text": "Yes"}], [3], "{", "who: yes"]
)
def test_what_cant_be_read_is_never_taken_for_silence(sent):
    assert rules.words_in(sent) is None


def test_silence_is_silence():
    assert rules.words_in([]) == rules.words_in("") == []
    assert rules.words_in([HI, {"role": "user", "en_text": "  "}]) == [(False, HI["en_text"])]


@pytest.mark.parametrize(
    ("sent", "found"),
    [(61, 61.0), ("61", 61.0), ("x", None), (None, None), (True, None), (-1, None), ("nan", None)],
)
def test_the_length_comes_from_outside(sent, found):
    assert rules.length_in(sent) == found


def test_what_is_said_after_the_agents_last_words_is_kept_apart():
    turns = [
        (False, "Hello"),
        (True, "Yes"),
        (False, "I'll connect you now."),
        (True, "Hello Vivek"),
    ]
    assert rules.before_the_two(turns) == (turns[:3], turns[3:])
    assert rules.before_the_two(turns[:3]) == (turns[:3], [])
    assert rules.before_the_two([(True, "Hello")]) == ([], [(True, "Hello")])


# --- what is said first


@pytest.mark.parametrize("language", list(Language))
def test_the_first_words(language):
    text = rules.opening("Vivek Sharma", language)
    begins = timed_calls.begins("Vivek Sharma", language)
    assert text.startswith(f"{begins} ") and text[-1] == "?"
    asks = text.removeprefix(begins)
    assert timed_calls.named("Vivek Sharma", language) in asks and "Sharma" not in asks
    assert "{" not in text and len(asks.split()) <= 14


def test_it_never_says_that_the_user_is_there():
    text = rules.opening("Vivek", Language.ENGLISH)
    assert "would like to talk with you" in text and "on the line" not in text


# --- the settings


def test_each_way_has_a_version_of_its_own_and_without_one_it_isnt_there(monkeypatch):
    names = (
        "BRING_ME_IN",
        "BRING_ME_IN_AGENT_VERSION",
        "BRING_ME_IN_PAGE_AGENT_VERSION",
        "TOGETHER_SIP",
    )
    for name in names:
        monkeypatch.delenv(name, raising=False)
    assert rules.ways() == {}
    monkeypatch.setenv("BRING_ME_IN_AGENT_VERSION", "4")
    assert rules.ways() == {}, "off until the switch is there too"
    monkeypatch.setenv("BRING_ME_IN", "1")
    assert rules.ways() == {Comes.PHONE: 4}
    monkeypatch.setenv("BRING_ME_IN_PAGE_AGENT_VERSION", "5")
    assert rules.ways() == {Comes.PHONE: 4}, "the page needs the way into LiveKit"
    monkeypatch.setenv("TOGETHER_SIP", "made-up.sip.example")
    assert rules.ways() == {Comes.PHONE: 4, Comes.PAGE: 5}
    monkeypatch.setenv("BRING_ME_IN_AGENT_VERSION", "x")
    assert rules.ways() == {Comes.PAGE: 5}
