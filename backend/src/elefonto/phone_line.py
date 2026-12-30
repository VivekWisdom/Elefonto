"""After Sarvam Voice Agents has answered a call for the user: check it, write the recap, save it.

Off unless every setting is there. The agent runs on Sarvam's side, so nothing here can stop a call
halfway. Its own instructions handle a stop and an emergency on the call, and this checks both again.
"""

import asyncio
import hashlib
import logging
import os
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from . import budget, faults, notify, rings, store, switches, usage
from .core import decisions, guard, incoming, limits
from .core.flow import Event, Outcome, State
from .core.incoming import Finished, Via
from .core.kept_words import Private
from .core.language import Language
from .core.prices import Feature as For
from .core.rules import Person
from .sarvam import guard as stranger
from .sarvam import prism, recap, safety, voice
from .stores import admin, live
from .stores import help as alerts
from .stores import line as lines
from .stores.admin import Home
from .stores.line import Reached
from .switches import Feature

logger = logging.getLogger("elefonto.phone")

CHECK_SECONDS = 25  # nobody is waiting on the line, and a missed stop would matter
SECOND_SECONDS = 20  # for the second reader, if Prism is silent for all of that
AT_ONCE = 4
A_CALLER = "The caller"
HOME = "Asia/Kolkata"  # for a caller we know nothing about
SECRET_LENGTH = 24  # at least
NOBODY = 0  # no user has this ID


@dataclass(frozen=True)
class Settings:
    user_id: int  # whose line it is, as far as we know without asking: see `reach`
    hook_secret: str  # the agent shows it when it asks who is calling
    webhook_secret: str  # Sarvam signs finished calls with it
    phone_secret: str  # turns numbers into keys
    # The agent at Sarvam has the newer greeting and instructions (voice-agents/shared-line.md), so it
    # can turn someone away. Before that it would promise a summary that nobody writes.
    closes: bool = False
    shared: bool = False  # one number for everyone who switched it on, not only for `user_id`
    alerts: bool = False  # the user is told as soon as someone on their list is on the phone
    # The agent can put a caller through (voice-agents/join.md). It knows only one number for that, the
    # owner's, so never on the shared line.
    joins: bool = False
    number: str | None = None  # what Settings shows to those it is meant for
    via: Via = Via.FIRST
    on_server: int = NOBODY  # `LINE_USER_ID`, whatever the line was linked to since

    def puts_through(self, user_id: int) -> bool:
        """Whether Join is there for this account. The phone that it rings is set at Sarvam and
        belongs to the account on the server, so it can't follow the line to another one."""
        return self.joins and user_id == self.on_server


FIRST_NEEDS = ("LINE_USER_ID", "LINE_HOOK_SECRET", "LINE_WEBHOOK_SECRET", "PHONE_KEY_SECRET")
SECOND_NEEDS = ("SHARED_LINE_HOOK_SECRET", "SHARED_LINE_WEBHOOK_SECRET", "SHARED_LINE_NUMBER")
# The key for numbers stays exactly as it is set, also with a space. Any change to it would forget
# every number that was saved.
AS_IT_IS = ("LINE_USER_ID", "PHONE_KEY_SECRET")


def _value(name: str) -> str:
    """Whoever copies a secret easily takes a space or a line break along, which no request has."""
    value = os.environ.get(name) or ""
    return value if name in AS_IT_IS else value.strip()


def missing(via: Via) -> list[str]:
    """The settings that keep this number off: not there, too short, or a secret used twice. Only
    their names."""
    if via is Via.FIRST:
        user, *secrets = FIRST_NEEDS
        wrong = [] if _value(user).isdecimal() else [user]
        return wrong + [name for name in secrets if len(_value(name)) < SECRET_LENGTH]
    *secrets, number = SECOND_NEEDS
    # A request shows only its secret, so with the same one nobody could tell which number it is
    # about.
    firsts = {_value(name).strip() for name in FIRST_NEEDS}
    wrong = [n for n in secrets if len(_value(n)) < SECRET_LENGTH or _value(n) in firsts]
    if not _value(number):
        wrong.append(number)
    return wrong if os.environ.get("SHARED_LINE_ON") == "1" else [*wrong, "SHARED_LINE_ON"]


def settings() -> Settings | None:
    """The first number: the owner's own. Nothing works without it, because it brings the key that
    turns numbers into keys, and there must be only one."""
    if missing(Via.FIRST):
        return None
    user, *secrets = (_value(name) for name in FIRST_NEEDS)
    may = ("LINE_CLOSES", "LINE_SHARED", "LINE_ALERTS", "LINE_JOINS")
    closes, shared, alerts, joins = (os.environ.get(name) == "1" for name in may)
    shared = closes and shared
    return Settings(
        switches.account_of(Via.FIRST, int(user)),
        *secrets,
        closes=closes,
        shared=shared,
        alerts=alerts,
        joins=joins and not shared,
        number=os.environ.get("LINE_NUMBER") or None,
        on_server=int(user),
    )


def every_line() -> tuple[Settings, ...]:
    """The first number, and the shared one beside it if there is one."""
    first = settings()
    if first is None:
        return ()
    second = _beside(first)
    return (first, second) if second else (first,)


def _beside(first: Settings) -> Settings | None:
    """The second number. Off unless all of it is set, and nothing it has is the first one's."""
    if first.shared or missing(Via.SECOND):
        return None
    hook, webhook, number = (_value(name) for name in SECOND_NEEDS)
    return Settings(
        NOBODY,
        hook,
        webhook,
        first.phone_secret,
        closes=True,
        shared=True,
        alerts=os.environ.get("SHARED_LINE_ALERTS") == "1",
        number=number,
        via=Via.SECOND,
    )


def whose(every: Sequence[Settings], fits: Callable[[Settings], bool]) -> Settings | None:
    """The line a request belongs to. `fits` compares the secret or the signature that came with it.
    Each line is compared, so that the time it takes doesn't say which one it was."""
    right = [line for line in every if fits(line)]
    return right[0] if len(right) == 1 else None


def is_named(user: store.User) -> bool:
    """Who may use the shared number, and let the AI ring a phone. `lines.on_lists` asks the same."""
    return user.is_owner or user.phone_access


def _key(phone: str, line: Settings) -> str | None:
    try:
        return incoming.phone_key(phone, line.phone_secret)
    except ValueError:
        return None  # a hidden number


async def who_rang(phone: str, line: Settings) -> Person | None:
    key = _key(phone, line)
    return await store.find_by_phone(line.user_id, key) if key else None


class WhoseLine(store.StoreError):
    """The database has the link of a line, but it can't be read, and this server never knew it."""


async def reach(
    phone: str, line: Settings, *, waiting: bool = True
) -> tuple[store.User | None, Person | None]:
    """Whose this line is, and who rings. No user: that account is gone.

    A server that has just woken up doesn't know yet what the line is linked to, and the agent waits
    5 seconds. So everything is asked at once, also for the account in the server's settings, and
    that answer counts only if the line was never linked, or if that is what this server knew last.
    When it never knew, it fails: nothing about a call may go to an account that is only likely. Once
    the link has answered, nobody waits for the rest.

    `waiting` is False once the call is over: then there is time for a slow database."""
    otherwise = asyncio.gather(store.find_user_by_id(line.user_id), who_rang(phone, line))
    try:
        home = await switches.home_of(line.via, _key(phone, line), waiting=waiting)
        if isinstance(home, Home):
            return home.user, home.person
        if not switches.known():
            raise WhoseLine("nobody knows whose line this is")
        user, person = await otherwise
        return user, person
    finally:
        otherwise.cancel()
        await asyncio.gather(otherwise, return_exceptions=True)


# --- a line that was linked while someone was on it


async def _still_there(user_ids: Sequence[int]) -> list[store.User]:
    found = await asyncio.gather(*(store.find_user_by_id(each) for each in user_ids))
    return [each for each in found if each]


async def meant_for_others(
    user: store.User, line: Settings, began: datetime, told: Mapping[str, object]
) -> list[store.User] | None:
    """None: this call is for the account that has the line now. Otherwise whom it may have been for,
    and then nothing of it may be saved for this one.

    When the line was linked decides. A call that began later is for this account, unless the caller
    heard the name of an earlier one: the agent says its own when we don't answer, or a server knew
    an older link. Any other name loses nothing: a neutral one, or theirs before they changed it. A
    call that seems to have begun before is for this account only if the caller heard its name, and
    no earlier one has the same."""
    linked = switches.linked_at(line.via)
    if linked is None:
        return None  # never linked on the page, so it had no other account
    name = str(told.get("user_name") or "").strip()
    is_theirs, later = incoming.same_name(user.name, name), linked <= began
    if later and (not name or is_theirs):
        return None
    since = None if later else began - live.LASTS
    had_it = await store.twice(partial(admin.had_line, line.via, since, began))
    # And the account on the server, whose name the agent may still have.
    ids = [each for each in dict.fromkeys([*had_it, line.on_server]) if each != user.id]
    others = await _still_there(ids)
    fitting = [each for each in others if incoming.same_name(each.name, name)]
    if later or is_theirs:
        return fitting or None
    # With a name that is nobody's, a stop or an emergency counts for each of them.
    return fitting or others


async def just_had_it(line: Settings, user: store.User) -> list[store.User]:
    """During a call. Whose line it was until a moment ago: the call may have begun before. Nearly
    always nobody, without asking.

    Nobody waits for this, and it may be about a call for help. So it asks twice, and if that fails
    too, it is taken to be the account on the server. An alert needs no more than its ID."""
    linked, since = switches.linked_at(line.via), datetime.now(UTC) - live.LASTS
    if line.shared or linked is None or linked < since:
        return []
    try:
        ids = await store.twice(partial(admin.had_line, line.via, since, datetime.now(UTC)))
    except store.StoreError as error:
        logger.warning("who had a line before wasn't found (%s)", type(error).__name__)
        ids = [line.on_server]
    try:
        return await store.twice(partial(_still_there, [each for each in ids if each != user.id]))
    except store.StoreError as error:
        logger.warning("an earlier account of a line wasn't found (%s)", type(error).__name__)
        ids = dict.fromkeys([*ids, line.on_server])
        return [store.User(each, "") for each in ids if each != user.id]


async def for_each(users: Sequence[store.User], phone: str, line: Settings) -> list[Reached]:
    """Who rings, on the list of each of them."""
    key = _key(phone, line)
    if key is None:
        return [Reached(user, None) for user in users]
    people = await asyncio.gather(*(store.find_by_phone(user.id, key) for user in users))
    return [Reached(user, who) for user, who in zip(users, people, strict=True)]


# --- before the agent speaks


@dataclass(frozen=True)
class Answer:
    """What the agent is told. Nothing about the caller, whose number can be faked."""

    mode: incoming.Mode
    user_name: str
    says: str | None = None  # which fixed line it greets with. None: the agent has only its own
    names: tuple[str, ...] = ()
    reached: Reached | None = None  # only when there is one user it can be for, and they know them


async def on_lists(phone: str, line: Settings) -> list[Reached]:
    """The shared number: everyone who has this caller on their list and switched it on. Also while
    the owner has switched the number off: a stop and an emergency still count."""
    key = _key(phone, line)
    return await lines.on_lists(key) if key else []


async def answer(user: store.User, person: Person | None, line: Settings) -> Answer:
    """On a line that belongs to one user."""
    reached = Reached(user, person) if person else None
    if not line.closes:
        return Answer(incoming.mode_for(person), user.name, reached=reached)
    if person is None and await only_my_people(user):
        return Answer(incoming.Mode.CLOSED, user.name, incoming.SAVED_ONLY)
    return Answer(incoming.mode_for(person), user.name, incoming.ONE, (user.name,), reached)


async def only_my_people(user: store.User) -> bool:
    return (await lines.switches(user.id)).only_my_people


async def answer_shared(phone: str, line: Settings) -> Answer:
    """On the shared number. Someone on no list is told so, and nothing is kept."""
    # The agent waits, so the daily limit gets half a second. After that the last answer counts.
    limit = budget.fresh(budget.CALL_WITHIN)
    found, *_ = await asyncio.gather(on_lists(phone, line), switches.fresh(), limit)
    if not switches.allows(Feature.SHARED_LINE):
        return Answer(incoming.Mode.CLOSED, "", incoming.OFF)
    if not found:
        return Answer(incoming.Mode.CLOSED, "", incoming.ON_NO_LIST)
    names = [each.user.name for each in found]
    if len(found) > 1 and incoming.cannot_choose(names):
        return Answer(incoming.Mode.CLOSED, "", incoming.UNCLEAR)
    if any(budget.is_reached(each.user) for each in found):
        return Answer(incoming.Mode.FULL, "", incoming.FULL)
    # Counted for each of them, because nobody knows yet whom it is for. If one has none left, the
    # others must not get a call that may be meant for that one. The money was looked at above.
    visitors = [each.user for each in found if each.user.is_visitor]
    used = await asyncio.gather(
        *(budget.use(limits.Kind.LINE, user, goes_on=True) for user in visitors)
    )
    if any(used):
        return Answer(incoming.Mode.FULL, "", incoming.FULL)
    if len(found) > 1:
        return Answer(incoming.Mode.CHOOSE, "", incoming.CHOOSE, tuple(names))
    name = incoming.first_name(names[0])
    return Answer(incoming.mode_for(found[0].person), name, incoming.ONE, (name,), found[0])


async def turned_away(user: store.User) -> None:
    try:
        await lines.count_turned_away(user.id)
    except store.StoreError as error:
        logger.warning("a call wasn't counted (%s)", type(error).__name__)


# --- while they are on the phone


def _on_screen(person: Person, via: Via) -> str:
    """One notification for each person who rings a number: that they are on the phone, and then that
    they rang. We hear of a call's own ID only when it is over."""
    return f"{'line' if via is Via.FIRST else via}:{person.id}"


async def on_the_phone(reached: Reached, via: Via) -> None:
    """Tell the user at once. The agent has its answer by now. Never raises."""
    user, person = reached.user, reached.person
    try:
        live_id = await live.begin(user.id, person.id, via)
        tag = _on_screen(person, via)
        await asyncio.gather(
            notify.tell(user, notify.Note(notify.Kind.ON_LINE, person, str(live_id), tag)),
            rings.say_on_line(user, person, live_id, tag, notify.CALL_SECONDS),
        )
    except Exception as error:  # noqa: BLE001  the call matters more
        logger.warning("nobody was told of a call (%s)", type(error).__name__)


async def hung_up(phone: str, at: datetime | None, line: Settings, *, tell: bool) -> None:
    """The call that started then is over. `tell` if nothing else takes "They're on the phone now"
    out of the user's browsers, as when they said nothing. On their phones only this does. Never
    raises."""
    try:
        if line.shared:
            found = await on_lists(phone, line)
        else:
            user, who = await reach(phone, line, waiting=False)
            found = [Reached(user, who)] if who and user else []
            if user:
                before = await for_each(await just_had_it(line, user), phone, line)
                found += [each for each in before if each.person]
        if not found:
            return
        ended = await live.end([each.person.id for each in found], at, line.via)
        for user, person in ((each.user, each.person) for each in found):
            if person.id != ended:
                continue
            tag = _on_screen(person, line.via)
            telling = [rings.say_rang(user, person, tag)]
            if tell:
                note = notify.Note(notify.Kind.RANG, person, replaces=tag)
                telling.append(notify.tell(user, note))
            await asyncio.gather(*telling)
    except Exception as error:  # noqa: BLE001  its recap matters more
        logger.warning("the end of a call wasn't noted (%s)", type(error).__name__)


async def at_once(
    rest: Callable[[], Awaitable[None]] | None, *beside: Callable[[], Awaitable[None]]
) -> None:
    """`rest` has the check for an emergency, so it never waits for what is `beside` it, nor fails
    with it."""
    noting = [asyncio.create_task(each()) for each in beside]
    try:
        if rest:
            await rest()
    finally:
        await asyncio.gather(*noting, return_exceptions=True)


async def count_length(call_id: UUID, seconds: object) -> None:
    """Sarvam may deliver a call again, also one without a word or for nobody, which is saved nowhere.
    If nobody can tell whether it was counted, it isn't, and that is a fault. Never raises."""
    usage.doing(For.PHONE_LINE)
    try:
        if await lines.first_time(hashlib.sha256(call_id.bytes).hexdigest()):
            usage.on_the_phone(seconds)
    except Exception as error:  # noqa: BLE001
        logger.warning("the length of a call wasn't counted (%s)", type(error).__name__)
        usage.missed()


# --- after the call


# Beside the events of a call: a stop of which nobody is sure enough. It only pauses our calls.
MAY_STOP = "may_stop"


class Unchecked(Exception):
    """Prism didn't answer, and no other reader could settle whether they asked us to stop. `events`
    is what was found or can't be ruled out. It still counts, but a stop that isn't sure only pauses our calls."""

    def __init__(self, events: Collection[Event] = (), sure_stop: bool = False) -> None:
        super().__init__()
        self.events, self.sure_stop = set(events), sure_stop


async def _said(sarvam, talk: recap.Talk) -> set[Event | str]:
    """Whether they asked us to stop, or described an emergency, anywhere in the call. And `MAY_STOP`."""
    gate = asyncio.Semaphore(AT_ONCE)
    questions = decisions.questions(State.OPENING, talk.language)  # the two safety questions
    unsettled = sure_stop = False

    async def check(at: int, turn: recap.Turn) -> set[Event]:
        nonlocal unsettled, sure_stop
        before = talk.turns[at - 1] if at else None
        asked = before.text if before and not before.by_person else ""
        async with gate:
            state = prism.turn(turn.text, talk.language, asked)
            found = await prism.ask_safely(CHECK_SECONDS, sarvam, questions, state)
            if found is None:
                other = await safety.without_prism(
                    sarvam, turn.text, asked, talk.language, SECOND_SECONDS
                )
                stops = other.stop or safety.leaves_doubt(other, turn.text)
                unsettled |= not other.read or stops
                events = {Event.STOP: stops, Event.EMERGENCY: other.emergency}
                return {event for event, is_there in events.items() if is_there}
        event = decisions.read(State.OPENING, found, talk.language, turn.text)
        # In one breath with an emergency, `read` gives only the emergency.
        stops = decisions.asks_to_stop(State.OPENING, found, talk.language, turn.text)
        if stops and not decisions.is_for_good(found):
            stops, event = False, None if event is Event.STOP else event
            return {each for each in (event, MAY_STOP) if each}
        sure_stop |= stops
        doubt = decisions.may_want_to_stop(State.OPENING, found, talk.language, turn.text)
        return {
            each
            for each in (event, Event.STOP if stops else None, MAY_STOP if doubt else None)
            if each
        }

    checks = [check(at, turn) for at, turn in enumerate(talk.turns) if turn.by_person]
    events = set().union(*await asyncio.gather(*checks))
    if unsettled:
        raise Unchecked(events, sure_stop)
    return events


async def _found(sarvam, talk: recap.Talk) -> tuple[set[Event], Unchecked | None]:
    """The events, and the error to raise once they have been acted on."""
    try:
        return await _said(sarvam, talk), None
    except Unchecked as unchecked:
        return unchecked.events, unchecked


async def _known(person: Person) -> Sequence[str]:
    return [memory.text for memory in await store.remembered(person.id)]


async def alert(call_id: UUID, user: store.User, person: Person | None, ending: str) -> None:
    """Tell the user at once that someone may need help, and only once for each call. It counts as
    sent when a browser was reached, so the check after the call tries again if none was. When the
    database doesn't answer, two alerts are better than none."""
    try:
        if not await alerts.begin(call_id, user.id, person, ending):
            return
    except store.StoreError as error:
        logger.warning("an alert couldn't be noted (%s)", type(error).__name__)
    await _send_alert(call_id, user, person)


def alert_id(call_id: UUID, user: store.User, line: Settings, *, before: bool = False) -> UUID:
    """One call to the shared number can alert several users, each once. So can one to a line that was
    just linked: `before` is for whoever had it until then."""
    each = uuid5(call_id, str(user.id)) if line.shared or before else call_id
    return incoming.marked(each, line.via)


async def alert_each(
    call_id: UUID, ending: str, found: Sequence[Reached], line: Settings, *, before: bool = False
) -> None:
    """During a call to the shared number, or to a line that was just linked. Everyone it may be for
    is told: a false alarm costs less than a miss."""
    ids = [alert_id(call_id, each.user, line, before=before) for each in found]
    await asyncio.gather(
        *(alert(id_, e.user, e.person, ending) for id_, e in zip(ids, found, strict=True))
    )


async def alert_who_had_it(call_id: UUID, phone: str, line: Settings, user: store.User) -> None:
    """The line was linked to `user` a moment ago, and this call may have begun before that."""
    before = await just_had_it(line, user)
    try:
        found = await for_each(before, phone, line)
    except store.StoreError as error:
        logger.warning("who needs help couldn't be looked up (%s)", type(error).__name__)
        found = [Reached(each, None) for each in before]
    await alert_each(call_id, incoming.ending(phone), found, line, before=True)


async def _send_alert(call_id: UUID, user: store.User, person: Person | None) -> None:
    if await notify.tell(user, notify.Note(notify.Kind.EMERGENCY, person, str(call_id))):
        try:
            await alerts.sent(call_id)
        except store.StoreError as error:
            logger.warning("an alert couldn't be marked (%s)", type(error).__name__)


async def _alert_after(
    call: Finished, user: store.User, person: Person | None, alert: UUID | None
) -> None:
    """In case the agent never told us, or nobody was reached then."""
    alert = alert or call.id
    try:
        new = await alerts.begin(alert, user.id, person, incoming.ending(call.phone))
        if not new and await alerts.was_sent(alert):
            return
    except store.StoreError as error:
        logger.warning("an alert couldn't be looked up (%s)", type(error).__name__)
    await _send_alert(alert, user, person)


async def take_shared(
    call: Finished, line: Settings, told: Mapping[str, object]
) -> Callable[[], Awaitable[None]] | None:
    """What is left to do after a call to the shared number. Nothing for someone on no list."""
    found = await on_lists(call.phone, line)
    if not found:
        return None
    at = incoming.chosen([each.user.name for each in found], told)
    if at is None:
        return partial(only_safety, call, found, line)
    user, person = found[at].user, found[at].person
    if not await store.they_rang(call.id, person.id, call.at):
        return None
    return partial(take, call, user, person, alert_id(call.id, user, line))


async def only_safety(
    call: Finished, found: Sequence[Reached], line: Settings, *, before: bool = False
) -> None:
    """Nobody can be sure whom the call was for, so nobody gets a message. A stop and an emergency
    still count, for everyone it may have been for."""
    usage.doing(For.PHONE_LINE)
    said = " ".join(text for by_caller, text in call.turns if by_caller)
    turns = [recap.Turn(*turn) for turn in call.turns]
    talk = recap.Talk("", A_CALLER, turns, call.at, incoming.language_of(said))
    try:
        events, unchecked = await _found(voice.client(), talk)
        for each in found:
            if Event.EMERGENCY in events:  # first, so that nothing can hold it up
                alert = alert_id(call.id, each.user, line, before=before)
                await _alert_after(call, each.user, each.person, alert)
        for each in found:
            if events & {Event.STOP, MAY_STOP} and each.person:
                await store.may_have_stopped(each.person.id, call.at)
        if unchecked:
            raise unchecked
    except (Unchecked, store.StoreError) as error:
        logger.error("a phone call wasn't checked (%s)", type(error).__name__)


async def after_a_link(
    call: Finished, line: Settings, others: Sequence[store.User]
) -> Callable[[], Awaitable[None]]:
    """What is left to do after a call that was answered for an account that no longer has the line:
    whoever has it now gets nothing of it, not even that someone rang. Its message is lost, so it is
    counted as a fault, with nothing about the call."""
    found = await for_each(others, call.phone, line)
    usage.belongs_to(None)

    async def rest() -> None:
        await only_safety(call, found, line, before=True)
        await faults.note(faults.Fault.LINE)

    return rest


async def take(
    call: Finished,
    user: store.User,
    person: Person | None,
    alert: UUID | None = None,
    found: list[tuple[recap.Talk, Private]] | None = None,
) -> None:
    """Everything after the call. It is already saved by now, marked as being written. `found`: gets
    what `timed_words.py` needs, and stays empty unless a recap was saved."""
    usage.count_for(user)
    usage.doing(For.RING_OUT if call.by_us else For.PHONE_LINE)
    # Also when it can't be written.
    kind: notify.Kind | None = notify.Kind.CHATTED if call.by_us else notify.Kind.RANG
    try:
        if await _write(call, user, person, alert, found):
            kind = None
    except (Unchecked, recap.RecapError, store.StoreError) as error:
        logger.error("a phone call has no recap (%s)", type(error).__name__)
        try:
            await (store.recap_failed if person else store.other_failed)(call.id)
        except store.StoreError:
            logger.error("and it couldn't be marked either")
        await faults.note(faults.Fault.RECAP)
    if kind:
        via = incoming.via_of(call.id)
        tag = _on_screen(person, via) if person and not call.by_us else ""
        await notify.tell(user, notify.Note(kind, person, str(call.id), tag))


async def _look_for_fraud(call: Finished, language: Language, sarvam) -> None:
    """Of a number that isn't on the user's list. It only puts a warning beside the message, and never
    hides or holds one back. Off with the guard, also on the admin page. Never raises, and has a task of its own, so that what
    it uses is counted for the guard."""
    if not guard.is_on() or not switches.allows(Feature.GUARD):
        return
    usage.doing(For.GUARD)
    try:
        if found := await stranger.look_back(sarvam, call.turns, language):
            await store.warn_of_other(call.id, found)
    except Exception as error:  # noqa: BLE001  the message matters more
        logger.error("a message wasn't looked at for fraud (%s)", type(error).__name__)
        await faults.note(faults.Fault.SAVE)


async def _may_note_mood(sarvam, talk: recap.Talk, person: Person) -> bool:
    """Only after a call at a set time. In doubt not, and a no counts for later calls too."""
    if not person.mood_allowed:
        return False
    gate, asked = asyncio.Semaphore(AT_ONCE), decisions.mood_questions(talk.language)

    async def refuses(text: str) -> bool | None:
        async with gate:
            state = prism.turn(text, talk.language)
            found = await prism.ask_safely(CHECK_SECONDS, sarvam, asked, state)
        return None if found is None else decisions.refuses_mood(found)

    answers = await asyncio.gather(*(refuses(text) for text in talk.said))
    if True in answers:
        await store.refuse_mood(person.id)
    return not any(answer is None or answer for answer in answers)


async def _write(
    call: Finished,
    user: store.User,
    person: Person | None,
    alert: UUID | None,
    kept: list[tuple[recap.Talk, Private]] | None = None,
) -> bool:
    """Whether the user was alerted instead of getting a recap."""
    said = " ".join(text for by_caller, text in call.turns if by_caller)
    talk = recap.Talk(
        user=user.name,
        person=person.name if person else A_CALLER,
        turns=[recap.Turn(*turn) for turn in call.turns],
        now=call.at.astimezone(ZoneInfo(person.timezone if person else HOME)),
        language=incoming.language_of(said, person.language if person else None),
        mood=False,
        rang=not call.by_us,
    )
    sarvam = voice.client()
    events, unchecked = await _found(sarvam, talk)
    if Event.EMERGENCY in events:
        # Before anything is saved, so that nothing can hold it up.
        await _alert_after(call, user, person, alert)
    # Both count when they said both.
    if Event.STOP in events and person:
        if call.by_us and (not unchecked or unchecked.sure_stop):
            # We rang their own number, so nobody can have faked it: no more calls.
            await store.stop_calls(person.id)
        else:
            # Nobody can ask them now whether they meant it, so it only pauses our calls. What they
            # said is still written down: they rang to say it.
            await store.may_have_stopped(person.id, call.at)
    elif MAY_STOP in events and person:
        await store.may_have_stopped(person.id, call.at)
    if Event.EMERGENCY in events:
        if person:
            await store.finish_call(call.id, Outcome.EMERGENCY, recap="none")
        else:
            await store.finish_other(call.id, (), urgent=True)
            await asyncio.create_task(_look_for_fraud(call, talk.language, sarvam))
        return True
    if unchecked:
        raise unchecked
    if person:
        talk = replace(talk, known=await _known(person))
        if call.timed:
            talk = replace(talk, mood=await _may_note_mood(sarvam, talk, person))
            written, private = await recap.write_both(sarvam, talk)
        else:
            written, private = await recap.write(sarvam, talk), None
    else:
        # Side by side, and saved before the message, so that nobody reads it without the warning.
        looking = asyncio.create_task(_look_for_fraud(call, talk.language, sarvam))
        try:
            written, private = await recap.write(sarvam, talk), None
        finally:
            await looking
    found = incoming.may_see(written, person, mood=talk.mood)
    if not person:
        await store.finish_other(call.id, found.notes)
        return False
    record = store.Call(call.id, call.at, person, user)
    await store.save_notes(record, found)
    await store.save_recap(record, found)
    if kept is not None and private and not events & {Event.STOP, MAY_STOP}:
        kept.append((talk, private))
    return False
