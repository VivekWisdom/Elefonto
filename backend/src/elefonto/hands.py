"""What the elephant can do in a live talk, and the checks before and after each thing.

The model only chooses one of these and fills it in. Here plain code decides whether it may be done:
nothing after a sentence that wants to hurt someone, nobody who wasn't named, no day that differs from
the one they said, nothing that can't be undone without a later yes. After each change the database is
asked what it holds now, and only then a fixed line says that it is done. LiveKit isn't known here, so
tests need no room.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum

from . import reminding, store
from .core import answers, live_tell, tell, today
from .core.language import Language
from .core.live_tell import Doubt, Heard
from .core.reminders import Reminder, Repeat
from .core.rules import Person, Refusal, connected, why_not_call
from .core.tell import Page
from .core.words.shape import Answer
from .reminding import NotKept, Why

logger = logging.getLogger("elefonto.hands")

NIGHT = 4  # an hour before this is asked about first
MOST_AT_ONCE = 4  # changes after one sentence. More than that nobody can follow


class What(StrEnum):
    """What stands on the screen once it is so."""

    SAVED = "saved"
    MOVED = "moved"
    DELETED = "deleted"
    PUT_ASIDE = "put_aside"
    TALKED = "talked"


@dataclass(frozen=True)
class Say:
    """A fixed line, said word for word. The model isn't asked again."""

    text: str


@dataclass
class Asked:
    """Waits for a yes that comes in a later turn, or for a press."""

    about: str  # in English, for Prism and the model
    do: Callable[[], Awaitable["Say | dict"]]
    turn: int


@dataclass
class Done:
    n: int
    undo: Callable[[], Awaitable[None]]


Result = Say | dict
Show = Callable[[dict], None]

_REFUSED = {
    Refusal.SAMPLE: "they are a made-up sample person, so nobody can call them",
    Refusal.STOPPED: "they asked for no more calls from this app",
    Refusal.MAY_HAVE_STOPPED: "they may have asked us to stop. The user has to ask them first",
    Refusal.LANGUAGE_OFF: "calls in their language aren't ready",
    Refusal.NO_CONSENT: "they haven't said yes to calls yet",
}
_NOT_KEPT = {
    Why.NOBODY: "nobody with that number is on the list",
    Why.STOPPED: _REFUSED[Refusal.STOPPED],
    Why.DAY: "that day is over, or more than a year away",
    Why.FULL: "there are too many reminders already",
}
_DOUBT = {
    Doubt.TWO: "that name fits more than one person",
    Doubt.ANOTHER: "they named someone else",
    Doubt.NOBODY: "nobody was named",
}


def refused(why: str) -> dict:
    return {"status": "refused", "why": why}


def missing(what: str) -> dict:
    return {"status": "ask", "for": what}


def _time(text: str | None) -> time | None:
    try:
        return time.fromisoformat(text or "").replace(second=0, microsecond=0, tzinfo=None)
    except ValueError:
        return None


@dataclass
class Hands:
    user: store.User
    zone: str
    show: Show
    language: Language
    # Whether they just said yes to his own question, if that was about this. Asked of Prism.
    has_agreed: Callable[[str], Awaitable[bool]] | None = None
    people: list = field(default_factory=list)  # with their calls, as `store.people_of` gives them
    mine: list[Reminder] = field(default_factory=list)
    heard: Heard = field(default_factory=Heard)
    said: str = ""
    turn: int = 0
    asked: Asked | None = None
    known: set[int] = field(default_factory=set)  # people this talk is about
    last: int | None = None  # the reminder he made or changed last
    labels: live_tell.Labels = field(default_factory=live_tell.Labels)
    asked_who: tuple[int, frozenset[int]] = (0, frozenset())
    done: list[Done] = field(default_factory=list)
    count: int = 0
    changes: int = 0  # in this turn
    working: asyncio.Lock = field(default_factory=asyncio.Lock)

    # --- what is so

    async def look(self) -> None:
        self.people, self.mine = await asyncio.gather(
            store.people_of(self.user.id), store.reminders_of(self.user.id)
        )
        # Somebody real who could be meant by the same word comes first.
        may = {one.id for one in tell.who_may_be_meant([person for person, _ in self.people])}
        self.people = [(person, calls) for person, calls in self.people if person.id in may]

    @property
    def everyone(self) -> list[Person]:
        return [person for person, _ in self.people]

    def now(self) -> datetime:
        return live_tell.local(datetime.now(UTC), self.zone)

    def facts(self) -> str:
        return live_tell.facts(self.people, self.mine, self.now(), self.labels)

    def person_of(self, label: object) -> int | None:
        return self.labels.number("p", label)

    def reminder_of(self, label: object) -> int | None:
        if live_tell.given(label) == "last":
            return self.last
        return self.labels.number("r", label)

    # --- the talk

    def hears(self, said: str, turn: int, heard: Heard) -> None:
        """A new turn, or the same one with more words."""
        if turn != self.turn:
            self.known |= tell.people_said(self.said, self.everyone).sure
            self.changes = 0
        self.said, self.turn, self.heard = said, turn, heard

    def says(self, text: str) -> None:
        """What he said counts too: after "Nani, nine days ago", "remind me" is about Nani."""
        self.known |= tell.people_said(text, self.everyone).sure

    def waiting(self) -> str | None:
        return self.asked.about if self.asked else None

    def _line(self, line: Answer, person: Person | None = None, **when) -> Say:
        return Say(answers.text(line, self.language, person, **when))

    async def _ask(self, about: str, do, *, line: Say | None = None, card: dict) -> Result:
        if self.has_agreed and await self.has_agreed(about):
            self._forget_ask()
            return await do()  # the model had asked by itself, and this was their yes
        self.asked = Asked(about, do, self.turn)
        self.show({"type": "ask"} | card)
        return line or {"status": "ask_first", "about": about}

    def _forget_ask(self) -> None:
        if self.asked:
            self.asked = None
            self.show({"type": "asked"})

    # --- before anything is done

    def _may_not(self) -> dict | None:
        if not self.heard.checked:
            return refused("what they said couldn't be checked. Ask them to say it again")
        if self.heard.danger:
            return refused("someone may be in danger: only say to call 112")
        if self.heard.harmful:
            return refused("it could hurt, trick or pester someone")
        if self.changes >= MOST_AT_ONCE:
            return refused("that is too much at once. Do the rest after they have looked at it")
        return None

    def _who(self, person_id: int) -> Person | dict:
        person = next((one for one in self.everyone if str(one.id) == str(person_id)), None)
        if person is None:
            return refused("nobody with that number is on the list")
        turn, offered = self.asked_who
        if person.id in offered and turn < self.turn:
            return person  # they were asked who, and this is the answer
        why, could_be = live_tell.doubt(person, self.said, self.everyone, tuple(self.known))
        if why is None:
            return person
        self.asked_who = (self.turn, frozenset(one.id for one in could_be))
        names = [f"{one.name} ({one.relation})" if one.relation else one.name for one in could_be]
        return missing("who they mean") | {"why": _DOUBT[why], "could_be": names}

    def _when(
        self, day: str | None, at: str | None, had: date | None = None
    ) -> tuple[date, time] | dict:
        """Both, and as they said them. `had` is the day of a reminder that is only changed."""
        today_here = self.now().date()
        on, clock = live_tell.day_of(day or "", today_here), _time(at)
        if on is None:
            return missing("the day")
        at_night = clock is not None and clock.hour < 4
        if on != had and live_tell.wrong_day(on, self.said, today_here, at_night):
            return {
                "status": "wrong_date",
                "why": f"that is a {on:%A}, and they said another day. Use the tool again with "
                "the day as they said it",
            }
        if clock is None:
            return missing("the time")
        now = self.now()
        is_over = datetime.combine(on, clock, now.tzinfo) <= now
        if is_over and on == now.date() and live_tell.given(day).lower() == f"{on:%A}".lower():
            on += timedelta(days=7)  # "Sunday at six", said on a Sunday at seven
        if on < now.date() or datetime.combine(on, clock, now.tzinfo) <= now:
            return missing("another time") | {"why": "that time is over"}
        return on, clock

    # --- after it was done

    def _did(self, what: What, person: Person, undo=None, one: Reminder | None = None) -> None:
        self.count += 1
        self.changes += 1
        self.known.add(person.id)
        if one:
            self.last = one.id
        if undo:
            self.done.append(Done(self.count, undo))
        self.show(
            {
                "type": "did",
                "n": self.count,
                "what": what,
                "person": {"id": person.id, "name": person.name},
                "undo": undo is not None,
                "id": one and one.id,
                "reminder": one
                and {
                    "date": one.on_date.isoformat(),
                    "time": one.at_time and f"{one.at_time:%H:%M}",
                    "note": one.note,
                    "repeat": one.repeat,
                },
            }
        )

    def _not_saved(self) -> Say:
        self.show({"type": "failed"})
        return self._line(Answer.DIDNT_SAVE)

    async def _is_so(self, reminder_id: int, values: dict) -> Reminder | None:
        """The reminder as the database has it now, if it is what was meant."""
        found = await store.reminders_of(self.user.id, reminder_id)
        return found[0] if found and reminding.holds(found[0], values) else None

    def _saved_line(self, person: Person, one: Reminder) -> Say:
        if one.at_time is None:
            return self._line(Answer.ON_SCREEN)
        when = datetime.combine(one.on_date, one.at_time)
        return self._line(Answer.SAVED, person, when=when, today=self.now().date())

    async def _safely(self, work: Callable[[], Awaitable[Result]]) -> Result:
        """One thing after the other, and a failure is said as one."""
        async with self.working:
            try:
                return await work()
            except NotKept as error:
                return refused(_NOT_KEPT[error.why])
            except store.StoreError as error:
                logger.warning("nothing was changed (%s)", type(error).__name__)
                return self._not_saved()

    # --- the tools

    async def remind(self, person_id, day, at, note=None, repeat=None) -> Result:
        return await self._safely(lambda: self._remind(person_id, day, at, note, repeat))

    async def _remind(self, person_id, day, at, note, repeat) -> Result:
        if no := self._may_not():
            return no
        if isinstance(person := self._who(person_id), dict):
            return person
        if person.stopped_at:
            return refused(_REFUSED[Refusal.STOPPED])
        note = live_tell.worth_noting(note, person)
        if isinstance(when := self._when(day, at), dict):
            return when
        repeat = Repeat(repeat) if repeat in list(Repeat) else None
        values = await reminding.values_for(
            self.user.id, person.id, *when, self.zone, note=note, repeat=repeat
        )
        if any(reminding.holds(one, values) for one in self.mine):
            return {"status": "there_already"}

        async def save() -> Result:
            made = await reminding.add(self.user.id, values)
            one = await self._is_so(made.id, values)
            await self.look()
            if one is None:
                return self._not_saved()
            self._did(What.SAVED, person, lambda: self._forget(one), one)
            return self._saved_line(person, one)

        if when[1].hour < NIGHT or person.is_practice:
            about = f"set a reminder to call {person.name} on {when[0]:%A} at {when[1]:%H:%M}"
            card = {"what": "remind", "person": {"id": person.id, "name": person.name}}
            card["reminder"] = {"date": values["on_date"], "time": values["at_time"]}
            return await self._ask(about, save, card=card)
        self._forget_ask()
        return await save()

    async def _forget(self, one: Reminder) -> None:
        from .api.circles import reminder_is_gone

        await store.forget_reminder(one.id)
        await reminder_is_gone(self.user.id, one)

    def _my_reminder(
        self, reminder_id: int, *, may_be_the_last: bool = False
    ) -> tuple[Reminder, Person] | dict:
        """`may_be_the_last`: "make it seven, and remind me of Papa" is about the one he just made, though
        only Papa is named."""
        one = next((each for each in self.mine if str(each.id) == str(reminder_id)), None)
        if one is None:
            return {
                "status": "not_there",
                "do": "if they want a new one, use set_reminder now, don't ask",
            }
        if may_be_the_last and one.id == self.last and not self._named_another(one):
            person = next(each for each in self.everyone if each.id == one.person_id)
        else:
            person = self._who(one.person_id)
        return person if isinstance(person, dict) else (one, person)

    def _named_another(self, one: Reminder) -> bool:
        """They named someone else who has a reminder too, so it may be about that one."""
        others = {each.person_id for each in self.mine} - {one.person_id}
        return bool(others & set(live_tell.people_said(self.said, self.everyone).everyone))

    async def move(self, reminder_id, day=None, at=None, note=None, repeat=None) -> Result:
        return await self._safely(lambda: self._move(reminder_id, day, at, note, repeat))

    async def _move(self, reminder_id, day, at, note, repeat) -> Result:
        """What isn't named stays as it is."""
        if no := self._may_not():
            return no
        found = self._my_reminder(reminder_id, may_be_the_last=True)
        if isinstance(found, dict):
            return found
        one, person = found
        note = live_tell.worth_noting(note, person)
        had = one.at_time and f"{one.at_time:%H:%M}"
        if day or at:
            when = self._when(day or one.on_date.isoformat(), at or had, one.on_date)
            if isinstance(when, dict):
                return when
        else:
            when = one.on_date, one.at_time
        every = {"never": None, None: one.repeat}.get(repeat, repeat)
        values = await reminding.values_for(
            self.user.id,
            person.id,
            *when,
            self.zone,
            note=one.note if note is None else note,
            repeat=Repeat(every) if every in list(Repeat) else None,
        )
        if reminding.holds(one, values):
            return {"status": "it_is_so_already"}
        before = reminding.values_of(one)
        await store.change_reminder(one.id, **values)
        now = await self._is_so(one.id, values)
        await self.look()
        if now is None:
            return self._not_saved()
        self._did(What.MOVED, person, lambda: store.change_reminder(one.id, **before), now)
        self._forget_ask()
        return self._saved_line(person, now)

    async def delete(self, reminder_id) -> Result:
        return await self._safely(lambda: self._delete(reminder_id))

    async def _delete(self, reminder_id) -> Result:
        if no := self._may_not():
            return no
        if isinstance(found := self._my_reminder(reminder_id), dict):
            return found
        one, person = found

        async def go() -> Result:
            await self._forget(one)
            left = await store.reminders_of(self.user.id, one.id)
            await self.look()
            if left:
                return self._not_saved()

            async def bring_back() -> None:
                await store.add_reminder(**reminding.values_of(one))

            self._did(What.DELETED, person, bring_back, one)
            return self._line(Answer.TAKEN_BACK)

        about = f"delete the reminder to call {person.name} on {one.on_date:%A}"
        card = {"what": "delete", "person": {"id": person.id, "name": person.name}}
        card["reminder"] = {
            "date": one.on_date.isoformat(),
            "time": one.at_time and f"{one.at_time:%H:%M}",
        }
        return await self._ask(about, go, card=card)

    async def not_today(self, person_id) -> Result:
        return await self._safely(lambda: self._not_today(person_id))

    async def _not_today(self, person_id) -> Result:
        if no := self._may_not():
            return no
        if isinstance(person := self._who(person_id), dict):
            return person
        now = datetime.now(UTC)
        already = today.is_put_aside(person, now)
        until = today.end_of_day(person, now)
        await store.change_person(person.id, snoozed_until=until.isoformat())
        await self.look()
        there = next((one for one in self.everyone if one.id == person.id), None)
        if there is None or not today.is_put_aside(there, now):
            return self._not_saved()
        undo = lambda: store.change_person(person.id, snoozed_until=None)
        # Undo would bring back more than was there before.
        self._did(What.PUT_ASIDE, person, None if already else undo)
        return self._line(Answer.PUT_ASIDE, person)

    async def talked(self, person_id) -> Result:
        return await self._safely(lambda: self._talked(person_id))

    async def _talked(self, person_id) -> Result:
        """It can't be taken back, so it always waits for a yes."""
        if no := self._may_not():
            return no
        if isinstance(person := self._who(person_id), dict):
            return person

        async def note() -> Result:
            await store.they_talked(person.id)
            await self.look()
            there = next((one for one in self.everyone if one.id == person.id), None)
            if there is None or there.last_talked_at == person.last_talked_at:
                return self._not_saved()
            self._did(What.TALKED, person)
            return self._line(Answer.ON_SCREEN)

        return await self._ask(
            f"note that the user talked to {person.name} today",
            note,
            line=self._line(Answer.TALKED, person),
            card={"what": "talked", "person": {"id": person.id, "name": person.name}},
        )

    async def call(self, person_id) -> Result:
        return await self._safely(lambda: self._call(person_id))

    async def _call(self, person_id) -> Result:
        """It only opens the call page, which decides again whether anyone may be rung."""
        if no := self._may_not():
            return no
        if isinstance(person := self._who(person_id), dict):
            return person
        person = await store.find_person(self.user.id, person.id) or person  # a stop may be new
        reason = why_not_call(person, datetime.now(UTC))
        # Nobody may learn the hours of someone with an account. The page only says "silent".
        if reason and reason is not Refusal.OUTSIDE_HOURS:
            return refused(_REFUSED[reason])
        who = {"id": person.id, "name": person.name, "connected": connected(person)}

        async def go() -> Result:
            self.show({"type": "go", "to": "call", "person": who})
            return {"status": "opened"}

        self.known.add(person.id)
        return await self._ask(
            f"call {person.name} now",
            go,
            line=self._line(Answer.CALL, person),
            card={"what": "call", "person": who},
        )

    async def open(self, page, person_id=None) -> Result:
        """Only opens it. What can't be done by voice is done there, by hand."""
        if page not in list(Page):
            return refused("there is no such page")
        page, who = Page(page), None
        if page is Page.PERSON:
            if person_id is None:
                page = Page.PEOPLE
            elif isinstance(person := self._who(person_id), dict):
                return person
            else:
                who = {"id": person.id, "name": person.name}
        self.show({"type": "go", "to": page, "person": who})
        return self._line(Answer.ON_SCREEN)

    async def take_back(self, n: int | None = None) -> Result:
        """The last thing, or the one whose button was pressed."""

        async def work() -> Result:
            at = next((i for i, one in enumerate(self.done) if one.n == n), None)
            if n is None and self.done:
                at = len(self.done) - 1
            if at is None:
                return {"status": "nothing_to_take_back"}
            one = self.done[at]
            await one.undo()
            self.done.pop(at)
            await self.look()
            if self.last not in {each.id for each in self.mine}:
                self.last = None  # "make it seven" can't be about one that is gone
            self.show({"type": "undone", "n": one.n})
            return self._line(Answer.TAKEN_BACK)

        return await self._safely(work)

    async def agreed(self, *, pressed: bool = False) -> Result:
        """Their yes. Said, it counts only in a later turn and if Prism heard one too."""

        async def work() -> Result:
            if self.asked is None:
                return {"status": "nothing_was_asked"}
            if not pressed:
                if no := self._may_not():
                    return no
                if self.turn <= self.asked.turn or not self.heard.agrees:
                    return {"status": "ask_first", "about": self.asked.about}
            asked = self.asked
            self._forget_ask()
            return await asked.do()

        return await self._safely(work)

    def new_words(self, heard: Heard) -> None:
        """The next thing they say is the yes, or the question is over, with its button."""
        if self.asked and self.turn > self.asked.turn and not heard.agrees:
            self._forget_ask()
