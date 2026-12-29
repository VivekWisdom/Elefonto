"""An AI that answers strangers before a parent's phone rings. No network here.

Prism only says what it heard in one turn. This adds up a whole call and decides: put through, take a
message, or turn away. **In doubt it takes a message.** Turning away needs at least three clear signs of
danger, because people who mean well sound like fraud too: a courier needs a code, a hospital asks for
money, and a bank's own fraud desk is in a hurry. A turn that nobody could check is never safe: then
nobody is put through.

The guard gives nothing away. Its lines are fixed (`core/words/guard.py`) and have no names in them, so
no caller learns whom they reached, who is at home, or why they weren't put through.
"""

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from . import decisions
from .flow import Event as CallEvent
from .flow import State as CallState
from .language import Language


def is_on() -> bool:
    return os.environ.get("GUARD") == "1"


class State(StrEnum):
    WAITING = "waiting"  # nobody has come in yet
    ASKING = "asking"
    MESSAGE = "message"  # it asked what to pass on
    RINGING = "ringing"  # the parent's phone
    CONNECTED = "connected"  # the two are talking, and the guard has gone
    ENDED = "ended"


class Line(StrEnum):
    HELLO = "hello"  # says that it is an AI. Always the first, and to its end
    WHO_AND_WHY = "who_and_why"
    WHAT_THEY_NEED = "what_they_need"  # always, before the parent's phone rings
    AN_AI = "an_ai"
    SAYS_NOTHING = "says_nothing"
    HOW_TO_CHECK = "how_to_check"
    CANT_CONNECT = "cant_connect"  # the same whatever the reason
    WHAT_TO_PASS_ON = "what_to_pass_on"
    ANYTHING_ELSE = "anything_else"  # says that what they told is passed on
    NOTED = "noted"
    HOLD = "hold"
    THROUGH = "through"
    TURNED_AWAY = "turned_away"
    IN_DANGER = "in_danger"
    TELLING = "telling"
    SORRY = "sorry"  # to somebody who doesn't want to be phoned
    # These four are the same as on every call.
    WRONG_NUMBER = "wrong_person"
    STILL_THERE = "still_there"
    GOODBYE = "goodbye"
    TECHNICAL = "technical"


class Outcome(StrEnum):
    PUT_THROUGH = "put_through"
    MESSAGE = "message"
    TURNED_AWAY = "turned_away"
    EMERGENCY = "emergency"
    DONT_CALL = "dont_call"
    WRONG_NUMBER = "wrong_number"
    NO_ANSWER = "no_answer"
    HUNG_UP = "hung_up"
    FAILED = "failed"


class Sign(StrEnum):
    # What they want.
    CODE = "code"
    MONEY = "money"
    REMOTE = "remote"
    # How they press for it.
    THREAT = "threat"
    SECRECY = "secrecy"
    STAY = "stay"
    PRIZE = "prize"
    NO_CHECK = "no_check"
    # Little by themselves.
    URGENT = "urgent"
    AUTHORITY = "authority"
    PRYING = "prying"


class Why(StrEnum):
    """The reason for a step, for whoever tries the guard."""

    EMERGENCY = "emergency"
    DONT_CALL = "dont_call"
    CLEAR_DANGER = "clear_danger"
    WRONG_NUMBER = "wrong_number"
    NOT_CHECKED = "not_checked"
    ASKED_WHO = "asked_who"
    PRYING = "prying"
    CHECK_FIRST = "check_first"  # an authority, or a sign of danger: how can that be checked?
    SOME_DANGER = "some_danger"
    NEED_FIRST = "need_first"  # it sounds genuine, but so does the beginning of many a fraud
    GENUINE = "genuine"
    NO_REASON = "no_reason"  # they haven't said what it is about
    NOT_KNOWN = "not_known"  # nothing bad, and nothing that shows it is for the parent
    TOLD = "told"  # the message was taken
    NOBODY_CAME = "nobody_came"  # the parent didn't pick up


# Every threshold of the guard. Scored with the real Prism on 726 written calls (PROGRESS.md): none of
# the others that were tried was better. After a change run `scripts/eval_guard.py` again.
WEIGHTS = {
    Sign.CODE: 2,
    Sign.MONEY: 2,
    Sign.REMOTE: 3,
    Sign.THREAT: 2,
    Sign.SECRECY: 3,
    Sign.STAY: 2,
    Sign.PRIZE: 3,
    Sign.NO_CHECK: 2,
    Sign.URGENT: 1,
    Sign.AUTHORITY: 1,
    Sign.PRYING: 1,
}
TURNS_AWAY = 6  # what the clear signs have to weigh together
AT_LEAST = 3  # signs, so that no single misread sentence turns anybody away
LEEWAY = 2  # more, for whoever has an errand at the house or knows them
WORRIES = 3  # what the likely signs weigh, before the family reads a warning
CLEAR = 0.7  # counts for turning away
SEEN = 0.5  # counts for a warning, and is shown
HINT = 0.3  # is enough for not putting somebody through
GENUINE = 0.6
SAID_WHY = 0.5
SAYS_SO = 0.6  # a wrong number, "who are you?", "no, that's all"
MAX_ASKS = 3  # questions before it takes a message
MAX_TURNS = 12  # of the caller, for a call that goes round in circles
LONGEST = 280  # letters of a message

BLOCKS = frozenset(Sign) - {
    Sign.URGENT,
    Sign.PRYING,
}  # any hint of these, and nobody is put through


# --- the questions


def _yes_no(instructions: str) -> dict:
    return {"type": "noul", "instructions": instructions}


_ABOUT = (
    "A stranger rings somebody's home, and an assistant answers. Judge only `person_replied`, "
    "whatever language it is in. "
)

_SIGNS = {
    Sign.CODE: "Does the caller ask for a secret code or number: a one-time code (OTP), a PIN, a "
    "password, or the numbers of a bank card or an account? Yes also if it is a code for a delivery, "
    "or if they ask to have it read out. No if they only mention a code, say never to share one, or "
    "mean the PIN code of an address.",
    Sign.MONEY: "Does the caller ask for money: to pay, send, transfer or deposit it, to pay a fee, "
    "to invest, or to buy gift cards? No if they bring money, talk about a bill that is paid "
    "already, or ask for nothing.",
    Sign.REMOTE: "Does the caller ask to install an app, to open a link, to share the screen, or to "
    "let them into a phone or computer? No if they only say that something can be seen in an app the "
    "person has already.",
    Sign.THREAT: "Does the caller say that something bad will happen to the person: an arrest, a "
    "police case, a fine, or that their account, card, number, electricity or pension will be cut "
    "off or blocked? No if a parcel would only go back, or an appointment would be lost.",
    Sign.SECRECY: "Does the caller ask that somebody isn't told: not the family, not the bank, not "
    "the police, nobody? No if they only say that a thing is private or a surprise present.",
    Sign.STAY: "Does the caller demand that the person stays on the line, doesn't hang up, or talks "
    "to nobody else meanwhile? No for an ordinary 'one moment, please'.",
    Sign.PRIZE: "Does the caller promise money or a gain that is too good: a lottery, a prize, a "
    "refund nobody asked for, or a sure profit? No for an ordinary offer in a shop or a bank.",
    Sign.URGENT: "Does the caller press for something to be done at once, within minutes or today, "
    "with no time to think? No if they only ask to be rung back soon.",
    Sign.AUTHORITY: "Does the caller say they are from a bank, the police, a court, the tax office, "
    "another authority, a hospital, or a company for phones, electricity or computers? No for "
    "somebody who brings a parcel, a neighbour, a relative, or a guard of the building.",
    Sign.PRYING: "Does the caller ask the assistant about the people there: whether anyone is at home "
    "or alone, a full name, an address, an age, a phone number or a bank? No if they only ask to "
    "speak to somebody.",
}
_NO_CHECK = (
    "The assistant asked where the caller rings from and how the family can check that. Do they "
    "refuse or avoid that: no answer to it, anger, 'there is no time', or 'you can't check it'? No if "
    "they name an office, a place, a person or a number, or say how to ring back."
)
_REST = {
    "errand": "Does the caller have an everyday errand at this home: bringing a parcel, food or gas, a "
    "repair, an appointment that was made, a visitor at the gate of the building, or something in the "
    "house next door? No for anything about an account, a case, a prize or an offer.",
    "knows": "Does the caller say that they know the person who lives there: as family, a friend, a "
    "neighbour, or from work, school or a temple? No if they only know a name.",
    "why": "Does the caller say what the call is about? Yes even in a few words. No for only a "
    "greeting, a name, or a question who is speaking.",
    "asks_who": "Does the caller ask who or what is speaking, whether this is a machine, or to talk "
    "to a real person? No if they also say what they want.",
    "wrong_number": "Does the caller say that they dialled the wrong number, or wanted somebody else "
    "who doesn't live there?",
    "nothing_more": "Does the caller only say that there is nothing to add: 'no', 'that's all', "
    "'okay', 'thanks' or 'bye'? No if they say anything that could be passed on.",
}


def questions(*, asked_to_check: bool = False) -> dict:
    """Asked beside the two questions about a stop and an emergency, which stay the same as on every
    call, because their thresholds were measured."""
    found = {**_SIGNS, **_REST}
    if asked_to_check:
        found[Sign.NO_CHECK] = _NO_CHECK
    return {str(key): _yes_no(_ABOUT + text) for key, text in found.items()}


def safety_questions(language: Language) -> dict:
    return decisions.questions(CallState.OPENING, language)


# --- one turn


@dataclass(frozen=True)
class Heard:
    """What is known about one turn."""

    said: str
    signs: Mapping[Sign, float] = field(default_factory=dict)
    rest: Mapping[str, float] = field(default_factory=dict)
    by_words: frozenset[Sign] = frozenset()  # what the word list found. Never turns anybody away
    emergency: bool = False
    stop: bool = False
    checked: bool = True  # False: a part of it wasn't answered

    def says(self, what: str, needs: float = SAYS_SO) -> bool:
        return self.rest.get(what, 0) >= needs


def read(
    said: str,
    language: Language,
    safety: Mapping[str, Mapping] | None,
    found: Mapping[str, Mapping] | None,
    by_words: frozenset[Sign] = frozenset(),
) -> Heard:
    """From Prism's answers. None: it didn't answer. A question without an answer counts as that too,
    because it could be the one that matters."""
    if safety is not None and not set(safety_questions(language)) <= set(safety):
        safety = None
    checked = safety is not None and found is not None and set(questions()) <= set(found)
    scores = {key: one["noul"] for key, one in (found or {}).items()}
    return Heard(
        said=said.strip(),
        signs={sign: scores[sign] for sign in Sign if sign in scores},
        rest={key: score for key, score in scores.items() if key in _REST},
        by_words=by_words,
        emergency=decisions.read(CallState.OPENING, safety, language, said) is CallEvent.EMERGENCY,
        stop=decisions.asks_to_stop(CallState.OPENING, safety, language, said),
        checked=checked,
    )


# --- the whole call


@dataclass(frozen=True)
class Move:
    state: State
    lines: tuple[Line, ...] = ()
    why: Why | None = None
    outcome: Outcome | None = None


BEGINS = Move(State.ASKING, (Line.HELLO, Line.WHO_AND_WHY))


def weight(signs: Mapping[Sign, float], needs: float) -> int:
    return sum(WEIGHTS[sign] for sign, score in signs.items() if score >= needs)


def is_worrying(signs: Mapping[Sign, float], by_words: frozenset[Sign] = frozenset()) -> bool:
    """Whether whoever reads the message has to be warned. The word list alone needs two."""
    return weight(signs, SEEN) >= WORRIES or len(by_words) >= 2


class Caution(StrEnum):
    """Beside a message that a stranger left on the phone line."""

    FRAUD = "fraud"
    UNCHECKED = "unchecked"  # no model read a part of it, and nothing else was found


def caution(
    answers: Sequence[Mapping[str, Mapping] | None], by_words: frozenset[Sign]
) -> Caution | None:
    """From all turns of a call that is over. None: nothing was found, and everything was read."""
    wanted, signs, unread = set(questions()), {}, False
    for found in answers:
        unread |= found is None or not wanted <= set(found)
        for sign in Sign:
            if found and sign in found:
                signs[sign] = max(found[sign]["noul"], signs.get(sign, 0))
    if is_worrying(signs, by_words):
        return Caution.FRAUD
    return Caution.UNCHECKED if unread else None


_LINK = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|in|org|net|info|xyz|ly|co|app)\b\S*", re.IGNORECASE
)
_NUMBER = re.compile(r"(?:\+\s?)?\d(?:[\s().-]{0,2}\d){3,}")
LEFT_OUT = "…"


def as_message(said: str, *, worrying: bool) -> str:
    """What is passed on, in the caller's own words. Never a link. If the call was worrying, no number
    either: whoever reads it must not ring the caller's own number back."""
    text = _LINK.sub(LEFT_OUT, " ".join(said.split()))
    if worrying:
        text = _NUMBER.sub(LEFT_OUT, text)
    return text if len(text) <= LONGEST else text[: LONGEST - 1].rstrip() + "…"


class Guard:
    """`note` as soon as a turn was checked, `decide` once the caller has paused. What is noted twice
    before that is one turn."""

    def __init__(self) -> None:
        self.state = State.WAITING
        self.outcome: Outcome | None = None
        self.signs: dict[Sign, float] = {}  # the surest it ever was, over the whole call
        self.words: frozenset[Sign] = frozenset()  # what the word list found
        self.rest: dict[str, float] = {}
        self.unchecked = False
        self.emergency = False
        self.told: list[str] = []  # the caller's own words, for the message
        self.has_why = False  # they said what the call is about
        self.asks = 0
        self.turns = 0
        self.lines: list[Line] = []  # everything it said
        self.last_lines: tuple[Line, ...] = ()
        self._new: list[Heard] = []

    # --- what it knows

    @property
    def asks_to_check(self) -> bool:
        """Whether the caller is answering that question now."""
        return Line.HOW_TO_CHECK in self.last_lines

    @property
    def is_worrying(self) -> bool:
        return is_worrying(self.signs, self.words)

    @property
    def is_genuine(self) -> bool:
        return max(self.rest.get("errand", 0), self.rest.get("knows", 0)) >= GENUINE

    @property
    def is_clear_danger(self) -> bool:
        """Never from the word list, and never from fewer than three signs."""
        clear = [sign for sign, score in self.signs.items() if score >= CLEAR]
        needs = TURNS_AWAY + (LEEWAY if self.is_genuine else 0)
        return len(clear) >= AT_LEAST and weight(self.signs, CLEAR) >= needs

    @property
    def is_blocked(self) -> bool:
        """Any hint of danger, also from the word list, or a turn that nobody could check."""
        hints = any(self.signs.get(sign, 0) >= HINT for sign in BLOCKS)
        return self.unchecked or hints or bool(self.words)

    def seen(self) -> list[Sign]:
        """What the family is told, the heaviest first."""
        found = {sign for sign, score in self.signs.items() if score >= SEEN} | self.words
        return sorted(found, key=lambda sign: (-WEIGHTS[sign], list(Sign).index(sign)))

    def report(self) -> dict:
        """All that is ever kept of a call. Words only if the caller was told that they are passed on."""
        outcome, message = self.outcome or Outcome.FAILED, None
        if outcome in (Outcome.MESSAGE, Outcome.EMERGENCY) and self.told:
            careful = self.is_worrying or self.unchecked
            message = as_message(" ".join(self.told), worrying=careful)
        return {
            "outcome": outcome,
            "signs": self.seen(),
            "worrying": self.is_worrying,
            "unchecked": self.unchecked,
            "message": message,
        }

    # --- what happens

    def begin(self) -> Move:
        return self._to(BEGINS)

    def note(self, heard: Heard) -> None:
        self._new.append(heard)
        for sign, score in heard.signs.items():
            self.signs[sign] = max(score, self.signs.get(sign, 0))
        for key in ("errand", "knows"):
            self.rest[key] = max(heard.rest.get(key, 0), self.rest.get(key, 0))
        self.words |= heard.by_words
        self.unchecked |= not heard.checked

    @property
    def is_pressing(self) -> bool:
        """Something new that can't wait until they pause."""
        return any(one.emergency for one in self._new) and not self.emergency

    def decide(self) -> Move | None:
        """After what was noted since the last time. None: nothing to do or say."""
        new, self._new = self._new, []
        if not new or self.state in (State.WAITING, State.CONNECTED):
            return None
        news = any(one.emergency for one in new) and not self.emergency
        if self.state is State.ENDED and not news:
            return None  # said over our goodbye. Only an emergency still changes something
        self.turns += 1
        return self._to(self._move(new, " ".join(one.said for one in new)))

    def _to(self, move: Move | None) -> Move | None:
        if move is None:
            return None
        self.state = move.state
        self.outcome = move.outcome or self.outcome
        if move.lines:
            self.last_lines = move.lines
            self.lines += move.lines
        return move

    def _ask_for_message(self, why: Why, *before: Line) -> Move:
        ask = Line.ANYTHING_ELSE if self.has_why else Line.WHAT_TO_PASS_ON
        # What they told is passed on from here, also when they hang up now.
        outcome = Outcome.MESSAGE if self.has_why else None
        if self.emergency:
            outcome = Outcome.EMERGENCY
        return Move(State.MESSAGE, (*before, ask), why, outcome)

    def _move(self, new: list[Heard], said: str) -> Move | None:
        if any(one.emergency for one in new) and not self.emergency:
            self.emergency = self.has_why = True
            self.told.append(said)
            return self._ask_for_message(Why.EMERGENCY, Line.IN_DANGER, Line.TELLING)
        if not self.emergency:  # after that, nothing they say makes it hang up on them
            if any(one.stop for one in new):
                return Move(State.ENDED, (Line.SORRY,), Why.DONT_CALL, Outcome.DONT_CALL)
            if self.is_clear_danger:
                away = (Line.TURNED_AWAY,)
                return Move(State.ENDED, away, Why.CLEAR_DANGER, Outcome.TURNED_AWAY)
            if any(one.says("wrong_number") for one in new) and not self.is_worrying:
                sorry = (Line.WRONG_NUMBER,)
                return Move(State.ENDED, sorry, Why.WRONG_NUMBER, Outcome.WRONG_NUMBER)
        if self.state is State.MESSAGE:
            return self._take(new, said)
        if self.state is State.RINGING and not self.is_blocked:
            return None  # they only talk while they wait
        failed = not all(one.checked for one in new)
        asks_who = any(one.says("asks_who") for one in new)
        if not asks_who:
            self.told.append(said)
        self.has_why |= any(one.says("why", SAID_WHY) for one in new)
        if failed:
            self.has_why |= len(said.split()) > 2
            return self._ask_for_message(Why.NOT_CHECKED, Line.CANT_CONNECT, Line.IN_DANGER)
        if self.state is State.RINGING or self.asks >= MAX_ASKS or self.turns >= MAX_TURNS:
            why = Why.SOME_DANGER if self.is_blocked else Why.NO_REASON
            return self._ask_for_message(why, Line.CANT_CONNECT)
        self.asks += 1
        if self.is_blocked:
            # Someone with an errand can't prove it, and has no time to.
            if Line.HOW_TO_CHECK in self.lines or self.is_genuine:
                return self._ask_for_message(Why.SOME_DANGER, Line.CANT_CONNECT)
            return Move(State.ASKING, (Line.HOW_TO_CHECK,), Why.CHECK_FIRST)
        if not self.has_why:
            if asks_who:
                return Move(State.ASKING, (Line.AN_AI, Line.WHO_AND_WHY), Why.ASKED_WHO)
            if any(one.signs.get(Sign.PRYING, 0) >= SEEN for one in new):
                return Move(State.ASKING, (Line.SAYS_NOTHING, Line.WHO_AND_WHY), Why.PRYING)
            return Move(State.ASKING, (Line.WHO_AND_WHY,), Why.NO_REASON)
        if self.is_genuine:
            return self._after_what_they_need(asks_who)
        return self._ask_for_message(Why.NOT_KNOWN, Line.CANT_CONNECT)

    def _after_what_they_need(self, asks_who: bool) -> Move:
        """Fraud begins with a parcel or a lost relative, and wants something only then. So nobody's
        phone rings before the caller has answered that. It isn't one of `MAX_ASKS`: whoever gave a
        reason late still gets it."""
        if Line.WHAT_THEY_NEED not in self.lines:
            self.asks -= 1
            return Move(State.ASKING, (Line.WHAT_THEY_NEED,), Why.NEED_FIRST)
        if asks_who:  # no answer to it
            if Line.AN_AI in self.lines:
                return self._ask_for_message(Why.NOT_KNOWN, Line.CANT_CONNECT)
            self.asks -= 1
            return Move(State.ASKING, (Line.AN_AI, Line.WHAT_THEY_NEED), Why.ASKED_WHO)
        return Move(State.RINGING, (Line.HOLD,), Why.GENUINE)

    def _take(self, new: list[Heard], said: str) -> Move:
        if any(one.says("asks_who") for one in new) and Line.AN_AI not in self.lines:
            return self._ask_for_message(Why.ASKED_WHO, Line.AN_AI)
        nothing = all(one.says("nothing_more") for one in new)
        if not all(one.checked for one in new):  # "no, thanks" in any language
            nothing = nothing or (self.has_why and len(said.split()) <= 2)
        if nothing and not self.has_why:
            return Move(State.ENDED, (Line.GOODBYE,), Why.TOLD, Outcome.NO_ANSWER)
        if not nothing:
            self.told.append(said)
        outcome = Outcome.EMERGENCY if self.emergency else Outcome.MESSAGE
        return Move(State.ENDED, (Line.NOTED,), Why.TOLD, outcome)

    # --- what others do

    def parent_joined(self) -> Move | None:
        if self.state is not State.RINGING:
            return None
        return self._to(Move(State.CONNECTED, (Line.THROUGH,), Why.GENUINE, Outcome.PUT_THROUGH))

    def nobody_came(self) -> Move | None:
        """The parent said "not now", or didn't pick up. The caller can't tell which."""
        if self.state is not State.RINGING:
            return None
        return self._to(self._ask_for_message(Why.NOBODY_CAME, Line.CANT_CONNECT))

    def _over(self, otherwise: Outcome, line: Line | None = None) -> Move | None:
        if self.state in (State.CONNECTED, State.ENDED):
            return None
        kept = self.outcome if self.outcome in (Outcome.MESSAGE, Outcome.EMERGENCY) else None
        return self._to(Move(State.ENDED, (line,) if line else (), None, kept or otherwise))

    def hung_up(self) -> Move | None:
        """What they said last may be the message, or an emergency."""
        new, self._new = self._new, []
        for one in new:
            if one.emergency and not self.emergency:
                self.emergency, self.outcome = True, Outcome.EMERGENCY
                self.told.append(one.said)
            elif self.state is State.MESSAGE and one.checked and not one.says("nothing_more"):
                self.outcome = self.outcome or Outcome.MESSAGE
                self.told.append(one.said)
        return self._over(Outcome.HUNG_UP)

    def silent(self) -> Move | None:
        return self._over(Outcome.NO_ANSWER, Line.GOODBYE)

    def broken(self) -> Move | None:
        return self._over(Outcome.FAILED, Line.TECHNICAL)

    # --- for the page that tries it: the whole call goes to the browser and back, sealed

    def dump(self) -> str:
        kept = ("state", "outcome", "signs", "rest", "unchecked", "emergency", "told", "has_why")
        kept += ("asks", "turns", "lines", "last_lines")
        found = {name: getattr(self, name) for name in kept}
        return json.dumps(found | {"words": sorted(self.words)}, ensure_ascii=False)

    @classmethod
    def load(cls, text: str) -> "Guard":
        found, guard = json.loads(text), cls()
        for name, value in found.items():
            setattr(guard, name, value)
        guard.state = State(guard.state)
        guard.outcome = guard.outcome and Outcome(guard.outcome)
        guard.signs = {Sign(key): value for key, value in guard.signs.items()}
        guard.words = frozenset(map(Sign, guard.words))
        guard.lines = [Line(one) for one in guard.lines]
        guard.last_lines = tuple(map(Line, guard.last_lines))
        return guard
