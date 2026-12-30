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


def heard(**more) -> Heard:
    return Heard(**more)


def says(at: Times, what: Heard, helps: bool = False) -> Say:
    return rules.next_word(at, what, NOW, helps=helps)


# --- the one word that the agent gets


def test_a_yes_is_told_once_and_then_they_go_on_talking():
    assert says(times(), heard(yes=True)) is Say.TOLD
    assert says(free(), heard()) is Say.CHAT
    assert says(free(), heard(yes=True)) is Say.CHAT, "the user was told already"


def test_nothing_happens_without_a_yes():
    for more in ({}, {"read": False}, {"other": True, "yes": False}):
        assert says(times(answers=1), heard(**more)) is Say.CHAT


def test_only_the_first_answer_is_asked_for_again_and_only_if_nobody_read_it():
    """Each answer comes once, so a yes that Prism didn't read would be lost."""
    assert says(times(), heard(read=False)) is Say.AGAIN
    assert says(times(), heard()) is Say.CHAT
    assert says(times(answers=1), heard(read=False)) is Say.CHAT, "never twice"
    assert says(times(), heard(read=False, emergency=True)) is Say.HELP
    assert says(times(), heard(read=False, may_stop=True)) is Say.STOP
    late = times(answered_at=ago(301))
    assert says(late, heard(read=False)) is Say.END


def test_only_a_press_connects_and_it_counts_for_90_seconds():
    assert says(free(), heard()) is Say.CHAT
    assert says(free(join_pressed_at=ago(89)), heard()) is Say.CONNECT
    assert says(free(join_pressed_at=ago(91)), heard()) is Say.CHAT, "the phone was put down"
    # On the page the user is in the room, or they aren't, and that is asked of LiveKit.
    assert says(free(join_pressed_at=ago(200), comes=Comes.PAGE), heard()) is Say.CONNECT


def test_a_press_without_their_yes_connects_nobody():
    assert says(times(join_pressed_at=ago(5)), heard()) is Say.CHAT


@pytest.mark.parametrize("what", [{"read": False}, {"other": True}, {"goes": True}])
def test_what_they_said_last_has_to_be_read_and_must_not_speak_against_it(what):
    assert says(free(join_pressed_at=ago(5)), heard(**what)) is not Say.CONNECT


def test_after_a_stop_or_an_emergency_nobody_is_ever_connected():
    """In whatever order things come: every state, every reading."""
    options = {
        "join_pressed_at": (None, ago(5)),
        "free_at": (None, ago(30)),
        "told_agent_at": (None, ago(3)),
        "ended_at": (None, ago(2)),
        "answered_at": (None, ago(10), ago(400)),
        "comes": tuple(Comes),
    }
    for values in product(*options.values()):
        at = times(**dict(zip(options, values, strict=True)), free_turn=1)
        for yes, goes, read in product((True, False), repeat=3):
            more = {"yes": yes, "goes": goes, "read": read}
            assert says(at, heard(emergency=True, stop=True, **more)) is Say.HELP
            assert says(at, heard(**more), helps=True) is Say.HELP
            assert says(at, heard(stop=True, **more)) is Say.STOP
            assert says(at, heard(may_stop=True, **more)) is Say.STOP
            blocked = Times(**(vars(at) | {"blocked_at": ago(1)}))
            assert says(blocked, heard(**more)) is Say.STOP
            helped = Times(**(vars(blocked) | {"blocked_for": "help"}))
            assert says(helped, heard(stop=True, **more)) is Say.HELP


def test_if_nobody_comes_it_ends_after_six_answers_or_five_minutes():
    """By our own count and our own clock: Sarvam sends neither during a call."""
    assert says(free(answers=5), heard()) is Say.CHAT
    assert says(free(answers=6), heard()) is Say.GOODBYE
    assert says(free(answers=1, answered_at=ago(299)), heard()) is Say.CHAT
    assert says(free(answers=1, answered_at=ago(300)), heard()) is Say.GOODBYE
    never = times(answers=3, answered_at=ago(300))
    assert says(never, heard()) is Say.END, "they never said that they are free"
    # Whoever pressed in the last moment still comes.
    last = free(join_pressed_at=ago(1), answers=6, answered_at=ago(300))
    assert says(last, heard()) is Say.CONNECT


def test_whoever_was_free_and_has_to_go_hears_that_the_user_will_know():
    assert says(free(answers=2), heard(goes=True)) is Say.GOODBYE
    assert says(times(answers=2), heard(goes=True)) is Say.CHAT, "the agent says goodbye by itself"


def test_nobody_is_connected_twice():
    at = free(join_pressed_at=ago(5), told_agent_at=ago(3))
    assert says(at, heard()) is Say.GOODBYE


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


# --- after the call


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
