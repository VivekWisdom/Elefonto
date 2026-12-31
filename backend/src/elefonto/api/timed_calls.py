"""Calls that the AI makes by itself at a time the user set. Off unless TIMED_CALLS=1 and all else is set.

The database's timer asks once a minute, and only when something is due (`run`). Each moment is claimed
before anything else, so it counts once. Then every rule is looked at again, and `ring_once` rings: the
same one that a press uses, with the same limits.
"""

import hmac
import logging
import os
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, HTTPException
from pydantic import AfterValidator, BaseModel, Field, model_validator

from .. import faults, notify, phone_line, phone_money, rings, store, switches, usage
from ..core import details, incoming, kept_words, limits, reminders, speaker, timed_calls
from ..core.bring_in import ASKS, Comes
from ..core.bring_in import opening as opening_that_brings
from ..core.language import Language
from ..core.prices import Feature as For
from ..core.reminders import Repeat
from ..core.ring_out import NoRing, knows_of
from ..core.rules import Person, Refusal, why_not_call
from ..core.timed_calls import NotChecked, NoTimer, Plan, Result
from ..core.ways import Way
from ..sarvam import ring_out, timed_message, translate, voice
from ..stores import lasting, numbers, own_number
from ..stores import ring_out as rung
from ..stores import timed_calls as kept
from ..stores import timed_words as words
from ..stores.timed_calls import Inside, Timed
from ..switches import Feature
from . import bring_in
from . import ring_out as ringing
from .help import MyUser
from .my_hours import _known
from .ring_out import MyPerson, SaidYes

logger = logging.getLogger("elefonto.timed_calls")
router = APIRouter()

LOOKS_BACK = timedelta(days=35)  # as far as a month in the calendar shows
NOT_HERE = "The AI makes no calls at set times here"
Before = Literal[5, 15, 30, 60]


class ToWrite(BaseModel, extra="forbid"):
    text: Annotated[str, Field(min_length=1, max_length=timed_calls.LONGEST)]
    better: bool = True  # False: these words as they are


class Written(BaseModel):
    says: str
    back: str | None  # in the language of the user's screens. None: it is that one
    approval: str


class ToSet(BaseModel, extra="forbid"):
    """The day and time are on the user's own clock."""

    phone: Annotated[str, Field(max_length=40)] | None = None  # None: the one that is kept
    date: date
    time: time
    timezone: Annotated[str, Field(max_length=64), AfterValidator(_known)]
    repeat: Repeat | None = None
    tell_before: Before | None = 5
    # Nothing at all: the usual question. Else what `write` gave back.
    wrote: Annotated[str, Field(max_length=timed_calls.LONGEST)] | None = None
    says: Annotated[str, Field(max_length=timed_calls.LONGEST_SAID)] | None = None
    approval: Annotated[str, Field(max_length=200)] = ""
    # How the user comes in, if they are free. None: the AI talks to them.
    comes: Comes | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        """A call that brings the user in has its own fixed question, and always a notice before it."""
        if self.comes and (self.wrote or self.says or self.tell_before is None):
            raise ValueError("not for a call that brings the user in")
        return self


class TimedView(BaseModel):
    id: UUID
    person_id: int
    name: str
    date: date
    time: str
    repeat: Repeat | None
    tell_before: int | None
    next_at: datetime | None  # None: over
    phone_ending: str | None
    wrote: str | None
    says: str | None  # everything they hear after the fixed first words
    result: Result | None
    result_at: datetime | None
    comes: Comes | None = None


class NoticedView(BaseModel):
    lines: list[str]
    made_at: datetime


class CallWords(BaseModel):
    call_id: UUID
    made_at: datetime


class Brings(BaseModel):
    """What the form needs for a call that brings the user in."""

    ways: list[Comes]
    asks: str  # what they hear after the fixed first words
    agreed: bool  # they said yes to being connected. Otherwise they are asked first
    own_ending: str | None  # of the user's own number


class PersonTimes(BaseModel):
    on: bool = False  # off: the screen shows nothing about it
    cannot: Refusal | NoRing | NoTimer | None = None
    begins: str = ""  # the fixed first words
    usual: str = ""  # what is asked when nothing is typed
    number: bool = False  # kept, so nothing has to be typed
    calls: list[TimedView] = []
    brings: Brings | None = None  # None: there are no such calls here
    noticed: NoticedView | None = None
    words: list[CallWords] = []


class LineView(BaseModel):
    by_person: bool
    text: str


# --- who may


def may_use(user: store.User) -> tuple[ring_out.Settings, phone_line.Settings] | None:
    """Whoever may have a phone rung by a press, once this is on too. The agent is the same one, in the
    version that was written for these calls."""
    found = ringing.may_use(user)
    if not found or not timed_calls.is_on() or not switches.allows(Feature.TIMED_CALLS):
        return None
    using, line = found
    return ring_out.Settings(**(vars(using) | {"version": timed_calls.version()})), line


async def only_if_on(user: store.User, person: Person) -> rung.Told:
    """Also not before the migration."""
    if may_use(user) and (told := await rung.told(person.id)):
        return told
    raise HTTPException(404, NOT_HERE)


async def why_not(person: Person, told: rung.Told, now: datetime) -> str | None:
    """For the user, who is never shown the hours that someone chose."""
    unclear_at = await ringing.unclear_since(person, await rung.latest(person.id), now)
    reason = ringing.why_not_timed(person, told, unclear_at, now)
    return None if reason is Refusal.OUTSIDE_HOURS else reason


async def _refuse(person: Person, told: rung.Told) -> None:
    if reason := await why_not(person, told, datetime.now(UTC)):
        raise HTTPException(409, reason)


# --- what the user reads


async def view(one: Timed, user: store.User, person: Person) -> TimedView:
    inside = await kept.opened(one, user.id)
    language = Language(person.language)
    usual = _asks(user, language) if one.comes else timed_calls.usual(language)
    says = inside and (inside.says or usual)
    return TimedView(
        id=one.id,
        person_id=one.person_id,
        name=person.name,
        date=one.plan.on_date,
        time=f"{one.plan.at_time:%H:%M}",
        repeat=one.plan.repeat,
        tell_before=one.tell_before,
        next_at=one.next_at,
        phone_ending=inside and incoming.ending(inside.phone),
        wrote=inside and inside.wrote,
        says=says,
        result=one.result,
        result_at=one.result_at,
        comes=one.comes,
    )


def _asks(user: store.User, language: Language) -> str:
    return ASKS[language].format(user=timed_calls.named(user.name, language))


@router.get("/api/people/{person_id}/timed-calls")
async def read_theirs(user: MyUser, person: MyPerson) -> PersonTimes:
    """What was kept and noticed can be read and deleted also while no new call can be set."""
    now, told = datetime.now(UTC), None
    if may_use(user):
        told = await rung.told(person.id)
    if not told and not timed_calls.is_on():
        return PersonTimes()
    found = await words.read_noticed(user.id, person.id)
    seen = PersonTimes(
        noticed=found and NoticedView(lines=list(found.lines), made_at=found.made_at),
        words=[
            CallWords(call_id=call_id, made_at=at)
            for call_id, at in await words.which_have(user.id, person.id)
        ],
    )
    if not told:
        return seen
    language = Language(person.language)
    seen.on, seen.cannot = True, await why_not(person, told, now)
    seen.number = await numbers.has(user.id, person.id)
    seen.usual = timed_calls.usual(language)
    seen.begins = timed_calls.begins(user.name, language)
    if (ways := bring_in.ways()) and told.knows_connect:
        seen.brings = Brings(
            ways=list(ways),
            asks=_asks(user, language),
            agreed=knows_of(person, told.connect_at),
            own_ending=await own_number.ending(user.id),
        )
    seen.calls = [await view(one, user, person) for one in await kept.of_person(user.id, person.id)]
    return seen


def _was_due(one: kept.Timed) -> bool:
    if not one.result_at or one.result == Result.SKIPPED:
        return False
    return datetime.now(UTC) - one.result_at < LOOKS_BACK


@router.get("/api/timed-calls")
async def read_all(user: MyUser) -> list[TimedView]:
    """For the calendar and Today: those still to come, the soonest first, then those that were due in
    the last weeks. One that the user skipped is nothing to look back at."""
    if not may_use(user):
        return []
    people = {person.id: person for person, _ in await store.people_of(user.id)}
    try:
        found = [one for one in await kept.of_user(user.id) if one.next_at or _was_due(one)]
    except store.Missing:  # before the migration
        return []
    return [await view(one, user, people[one.person_id]) for one in found]


# --- their yes


@router.post("/api/people/{person_id}/timed-calls/yes", status_code=204)
async def they_agreed(user: MyUser, person: MyPerson, said_yes: SaidYes) -> None:
    """To the message that speaks of all of this. It covers a ring by a press too, and it ends the pause
    after a call that nobody could check, because the user asked them just now."""
    from . import app

    connects = ringing.connects_too(person, await only_if_on(user, person), said_yes)
    if person.is_practice or not person.may_chat:
        raise HTTPException(404, NOT_HERE)
    if person.linked_user_id is None:
        app.check_yes(person)
        lasts = await lasting.goes_on(person)
        await rung.they_agreed(person.id, timed=True, connects=connects)
        if lasts:
            await lasting.they_agreed(person.id)
        return
    # They said yes to the rest themselves, in their account. That yes stays as it is.
    reason = why_not_call(person, datetime.now(UTC))
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        raise HTTPException(409, reason)
    if details.missing(person):
        raise HTTPException(409, app.DETAILS_MISSING)
    await rung.also_by_phone(person.id, timed=True, connects=connects)


# --- what is said


@router.post("/api/people/{person_id}/timed-calls/write")
async def write(user: MyUser, person: MyPerson, wanted: ToWrite) -> Written:
    """The user's words, written better or as they are, checked. Nothing is saved."""
    from .app import allow

    await _refuse(person, await only_if_on(user, person))
    text = timed_calls.clean(wanted.text)
    if not text:
        raise HTTPException(422, "Nothing to say")
    call, screens = Language(person.language), Language(user.language)
    usual = screens if screens in (Language.HINDI, Language.MARATHI) else call
    typed_in = incoming.language_of(text, usual)
    await allow(limits.Kind.TIMED_MESSAGE, user)
    usage.doing(For.RING_OUT)
    sarvam = voice.client()
    unsure = speaker.may_not_be_english(text, typed_in, screens, call)
    if not wanted.better and unsure and not await translate.is_english(sarvam, text):
        raise HTTPException(422, "not_written")
    try:
        found = await timed_message.ready(
            sarvam,
            user=timed_calls.named(user.name, call),
            person=person.name,
            text=text,
            written=typed_in,
            call=call,
            screens=screens,
            better=wanted.better,
            speaks_as=user.speaks_as,
        )
    except timed_message.NotAllowed as error:
        raise HTTPException(422, error.why) from None
    except timed_message.WhoSpeaks:
        raise HTTPException(422, "who_speaks") from None
    except timed_message.NotWritten:
        raise HTTPException(422, "not_written") from None
    except NotChecked:
        raise HTTPException(503, "not_checked") from None
    secret = os.environ["LIVEKIT_API_SECRET"]
    seal = timed_calls.shown(secret, person, found.says, datetime.now(UTC))
    return Written(says=found.says, back=found.back, approval=seal)


# --- setting one


async def _inside(
    user: store.User, person: Person, wanted: ToSet, line: phone_line.Settings, old: Timed | None
) -> Inside:
    before = await kept.opened(old, user.id) if old else None
    # Also the one it has: the number on their page may be another by now.
    typed = wanted.phone or (before and before.phone)
    phone = await ringing.their_number(user, person, typed, line)
    if wanted.says is None:
        return Inside(phone, None, None)
    if before and (before.wrote, before.says) == (wanted.wrote, wanted.says):
        return Inside(phone, before.wrote, before.says)  # approved before, and nothing changed
    secret, now = os.environ["LIVEKIT_API_SECRET"], datetime.now(UTC)
    if not timed_calls.was_shown(secret, person, wanted.says, wanted.approval, now):
        raise HTTPException(409, "approve_again")
    return Inside(phone, wanted.wrote, wanted.says)


async def _set(user: store.User, person: Person, wanted: ToSet, old: Timed | None = None) -> UUID:
    told = await only_if_on(user, person)
    await _refuse(person, told)
    if wanted.comes and wanted.comes not in bring_in.ways():
        raise HTTPException(409, "not_here")
    if wanted.comes and not knows_of(person, told.connect_at):
        raise HTTPException(409, NoRing.NOT_TOLD)
    _, line = may_use(user)
    now, zone = datetime.now(UTC), wanted.timezone
    plan = Plan(wanted.date, wanted.time.replace(second=0, microsecond=0), zone, wanted.repeat)
    if wanted.date > now.astimezone(ZoneInfo(zone)).date() + timedelta(days=reminders.LAST_DAY):
        raise HTTPException(422, "too_far")
    moment = timed_calls.next_at(plan, now + timed_calls.SOONEST)
    if moment is None:
        raise HTTPException(422, "too_soon")
    ahead = [one for one in await kept.of_user(user.id) if one.next_at]
    if old is None and len(ahead) >= timed_calls.MOST:
        raise HTTPException(429, limits.TooMany.YOURS)
    await _has_room(
        user, person, plan, moment, [one for one in ahead if not old or one.id != old.id]
    )
    inside = await _inside(user, person, wanted, line, old)
    if wanted.comes is Comes.PHONE and (mine := await own_number.of(user.id)) in (
        None,
        inside.phone,
    ):
        raise HTTPException(409, "same_number" if mine else "no_own_number")
    return await kept.save(
        *(user.id, person.id, plan, moment, wanted.tell_before, inside),
        old=old,
        comes=wanted.comes,
    )


async def _has_room(
    user: store.User, person: Person, plan: Plan, first: datetime, ahead: list[Timed]
) -> None:
    """Refuses one that the day's limits would stop when its time comes, now or in a year."""
    until = datetime.now(UTC) + timedelta(days=reminders.LAST_DAY + 1)
    last = await rung.latest(person.id)
    theirs: list[datetime] = []
    others = await store.when_used(limits.Kind.RING_OUT, user.id)
    for one in ahead:
        found = theirs if one.person_id == person.id else others
        found += timed_calls.moments(one.plan, one.next_at, until)
    taken = timed_calls.Taken(theirs, others, last and last.created_at)
    most = limits.a_day(limits.Kind.RING_OUT)[0] * user.times
    if timed_calls.fits(timed_calls.moments(plan, first, until), taken, person, most):
        return
    free = timed_calls.free_day(plan, first, until, taken, person, most)
    raise HTTPException(409, {"why": "day_full", "free": free and free.isoformat()})


async def _mine(user: store.User, timed_id: UUID) -> Timed:
    found = await kept.one_of(user.id, timed_id) if timed_calls.is_on() else None
    if found is None:
        raise HTTPException(404, "No such call")
    return found


@router.post("/api/people/{person_id}/timed-calls", status_code=201)
async def set_one(user: MyUser, person: MyPerson, wanted: ToSet) -> dict[str, UUID]:
    return {"id": await _set(user, person, wanted)}


@router.put("/api/timed-calls/{timed_id}", status_code=204)
async def change(user: MyUser, timed_id: UUID, wanted: ToSet) -> None:
    old = await _mine(user, timed_id)
    person = await store.find_person(user.id, old.person_id)
    if person is None:
        raise HTTPException(404, "No such call")
    await _set(user, person, wanted, old)


@router.post("/api/timed-calls/{timed_id}/skip", status_code=204)
async def skip(user: MyUser, timed_id: UUID) -> None:
    """Only the next one. Taken by the timer already: then it rings, and the page shows that."""
    one = await _mine(user, timed_id)
    if one.next_at is None or not await kept.go_on(one, one.next_at, Result.SKIPPED):
        raise HTTPException(409, "too_late")


@router.delete("/api/timed-calls/{timed_id}", status_code=204)
async def forget(user: MyUser, timed_id: UUID) -> None:
    await kept.forget((await _mine(user, timed_id)).id)


# --- what was kept


@router.get("/api/timed-calls/words/{call_id}")
async def read_words(user: MyUser, call_id: UUID) -> list[LineView]:
    found = await words.of_call(user.id, call_id) if kept_words.has_key() else None
    if found is None:
        raise HTTPException(404, "Nothing is kept of that call")
    return [LineView(by_person=line.by_person, text=line.text) for line in found.chat.lines]


@router.delete("/api/people/{person_id}/timed-calls/words", status_code=204)
async def forget_words(person: MyPerson) -> None:
    """All of them, and with them what the AI noticed."""
    await words.forget_person(person.id)


# --- the timer


@router.post("/api/timed-calls/run")
async def run(authorization: Annotated[str, Header()] = "") -> dict[str, int]:
    """Whatever goes wrong with one doesn't keep the others waiting."""
    secret = (os.environ.get("TIMER_SECRET") or "").strip()
    if not secret or not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(403, "Not allowed")
    if not timed_calls.is_on():
        return {"rang": 0}
    await switches.fresh()
    now, rang = datetime.now(UTC), 0
    for one, user_id in await kept.due(now):
        try:
            rang += await _its_time(one, user_id, now)
        except Exception as error:  # noqa: BLE001  its text could hold a number
            logger.error("a call at a set time failed (%s)", type(error).__name__)
            await faults.note(faults.Fault.SAVE)
    return {"rang": rang}


async def _its_time(one: Timed, user_id: int, now: datetime) -> bool:
    user = await store.find_user_by_id(user_id)
    person = user and await store.find_person(user_id, one.person_id)
    if not user or not person:
        return False  # deleted a moment ago, and the row with them
    usage.count_for(user)
    if one.next_at is None:
        return False
    if user.is_deactivated:
        # Left out without a word: every page of theirs says that nobody is rung.
        if one.next_at <= now:
            await kept.go_on(one, now, Result.NOT_RUNG)
        return False
    if one.next_at > now:
        # They have talked today, so it will be left out. A notice would only worry the user.
        if await kept.claim_notice(one) and not timed_calls.talked_that_day(
            person, one.plan.timezone, one.next_at
        ):
            await _tell_soon(user, person, one, now)
        return False
    # Opened before it is claimed: with the last time, the number goes from the database.
    inside = await kept.opened(one, user_id)
    result = _left_out(one, person, now)
    if not await kept.go_on(one, now, result or Result.RINGING):
        return False
    news = notify.Kind.NOT_REACHED
    if result is None:
        if (failed := await _ring(one, inside, user, person)) is None:
            return True
        result, news = Result.NOT_RUNG, failed
        await kept.ended(one.id, result)
    if person.stopped_at:
        await kept.end_all(person.id)
    if result is not Result.TALKED:
        await tell_not_reached(user, person, one.id, news)
    return False


def _left_out(one: Timed, person: Person, now: datetime) -> Result | None:
    if timed_calls.talked_that_day(person, one.plan.timezone, now):
        return Result.TALKED
    return Result.LATE if timed_calls.is_late(one.next_at, now) else None


async def _ring(
    one: Timed, inside: Inside | None, user: store.User, person: Person
) -> notify.Kind | None:
    """None: it rings. Otherwise what the user is told."""
    if not inside or not (found := may_use(user)):
        return notify.Kind.NOT_REACHED
    using, line = found
    language = Language(person.language)
    says = timed_calls.opening(user.name, language, inside.says)
    if one.comes:
        says = opening_that_brings(user.name, language)
    try:
        phone = await ringing.their_number(user, person, inside.phone, line)
        await ringing.ring_once(
            *(user, person, phone, says, using, line), timed_call=one.id, comes=one.comes
        )
    except HTTPException as error:
        # The reason is no secret of anyone's, but which hours someone chose is: so it isn't shown.
        # A limit is none either: it is looked at before those hours, so it says nothing about them.
        logger.info("a call at a set time wasn't made (%s)", error.status_code)
        # The user's own minutes and number come before the hours too.
        if error.status_code == 429:
            return notify.Kind.DAY_FULL
        own = (notify.Kind.NO_MINUTES, notify.Kind.NO_OWN_NUMBER)
        return next((kind for kind in own if kind == error.detail), notify.Kind.NOT_REACHED)
    return None


async def _missing(user: store.User, person: Person, one: Timed) -> notify.Kind | None:
    """What only the user can put right before the call. In doubt nothing: it is looked at again."""
    if one.comes is Comes.PHONE and not await own_number.of(user.id):
        return notify.Kind.NO_OWN_NUMBER
    try:
        poor = await phone_money.why_not(user, person, Way.AGENT)
    except store.StoreError:
        return None
    return notify.Kind.NO_MINUTES if poor == notify.Kind.NO_MINUTES else None


def _tag(timed_id: UUID) -> str:
    return f"timed:{timed_id}"


async def _tell_soon(user: store.User, person: Person, one: Timed, now: datetime) -> None:
    left = max(60, int((one.next_at - now).total_seconds()))
    kind = await _missing(user, person, one)
    if kind or one.comes:
        kind = kind or notify.Kind.TIMED_BRINGS
        note = notify.Note(kind, person, replaces=_tag(one.id), lasts=left)
        await notify.tell(user, note)
        await rings.say_brought(user, person, kind, _tag(one.id), waits=left)
        return
    note = notify.Note(notify.Kind.TIMED, person, replaces=_tag(one.id), lasts=left)
    await notify.tell(user, note)
    await rings.say_timed(user, person, _tag(one.id), left)


async def tell_not_reached(
    user: store.User,
    person: Person,
    timed_id: UUID,
    news: notify.Kind = notify.Kind.NOT_REACHED,
) -> None:
    """Why only if it was the day's limit. Anything else may be the hours that someone chose."""
    await notify.tell(user, notify.Note(news, person, replaces=_tag(timed_id)))
    if news in (notify.Kind.NO_MINUTES, notify.Kind.NO_OWN_NUMBER):
        await rings.say_brought(user, person, news, _tag(timed_id))
        return
    full = news is notify.Kind.DAY_FULL
    await rings.say_not_reached(user, person, _tag(timed_id), day_full=full)
