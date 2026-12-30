"""The AI rings an ordinary phone. Only while the server's settings allow it, and only for a press.

The number is the one saved for this person, which only an account that may use this has kept, locked
with the user's own key (`stores/numbers.py`). It goes to Sarvam and nowhere else.
"""

import hashlib
import hmac
import logging
import math
from collections.abc import Awaitable, Callable, Collection
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ValidationError

from .. import (
    budget,
    faults,
    notify,
    phone_line,
    phone_money,
    phones,
    store,
    switches,
    timed_words,
    usage,
)
from ..core import availability, details, incoming, limits, timed_calls
from ..core.bring_in import Comes
from ..core.flow import Event, Outcome
from ..core.language import OFFERED, Language, in_language
from ..core.prices import Feature as For
from ..core.prices import Service, Unit
from ..core.ring_out import (
    HEARD_WITHIN,
    OPENING,
    NoRing,
    can_be_asked,
    day_of,
    is_offered,
    is_unclear,
    knows_of,
    opening,
    used_today,
    why_not_ring,
)
from ..core.rules import Person, Refusal, why_not_call
from ..core.together import LONGEST, new_code
from ..core.ways import Way
from ..sarvam import recap, ring_out, voice
from ..stores import lasting, numbers, together
from ..stores import ring_out as rings
from ..stores import timed_calls as timed
from ..stores.together import Together
from ..switches import Feature
from .help import MyUser

logger = logging.getLogger("elefonto.ring_out")
router = APIRouter()

COUNTRY = "+91"  # calls stay inside India's network
NOT_HERE = "The AI doesn't ring phones here"
WEBHOOK = f"{notify.SITE}/api/line/rang"
THEM = "user"
ROLES = (THEM, "agent")  # whose words these are, in what Sarvam sends


Mark = Callable[[UUID], Awaitable[None]]
Placed = rings.Rung | Together  # a call that the AI placed, by either way


class RingView(BaseModel):
    on: bool = False  # off: the screen shows nothing about it
    # The message that asks for their yes has to speak of it, and that yes goes to `/phone-ring/yes`.
    asks: bool = False
    cannot: Refusal | NoRing | None = None
    # The one try today: null if it is still to come.
    state: Literal["ringing", "connected", "no_answer", "busy", "failed", "unknown"] | None = None
    number: bool = False  # kept, so nothing has to be typed


class RingThem(BaseModel, extra="forbid"):
    phone: Annotated[str, Field(max_length=40)] | None = None  # None: the one that is kept
    confirmed: bool = False  # the user knows it is outside the times that suit them


class SaidYes(BaseModel, extra="forbid"):
    agreed: Literal[True]
    # The message said that the AI may connect the two, and that the recording may go on then.
    connects: bool = False


class Rang(BaseModel):
    """What Sarvam tells us after the attempt."""

    class Webhook(BaseModel):
        metadata: dict | None = None

    class Said(BaseModel):
        role: str
        en_text: str | None = None
        indic_text: str | None = None

    attempt_id: str
    status: Literal["connected", "no_answer", "busy", "failed"]
    interaction_id: str | None = None
    duration: Any = None  # in seconds. Only for the costs, so nothing in it may refuse a call
    webhook_config: Webhook | None = None
    interaction_transcript: list[Said] | None = None


async def my_person(person_id: int, user: MyUser) -> Person:
    from . import app

    return await app.my_person(person_id, user)


MyPerson = Annotated[Person, Depends(my_person)]


def may_use(user: store.User) -> tuple[ring_out.Settings, phone_line.Settings] | None:
    """Both settings, or None while this is off. Only for accounts that the owner named, and never
    for a space that ends by itself."""
    using, line = ring_out.settings(), phone_line.settings()
    allowed = phone_line.is_named(user) and user.expires_at is None
    allowed = allowed and switches.allows(Feature.RING_OUT)
    return (using, line) if using and line and allowed else None


# --- the ticket: which ring it was, and proof that it is one of ours. Sarvam doesn't sign these.


def ticket_for(ring_id: UUID, line: phone_line.Settings) -> str:
    proof = hmac.new(line.hook_secret.encode(), f"ring:{ring_id}".encode(), hashlib.sha256)
    return f"{ring_id}.{proof.hexdigest()}"


def ring_of(ticket: object, line: phone_line.Settings) -> UUID | None:
    try:
        ring_id = UUID(str(ticket).partition(".")[0])
    except ValueError:
        return None
    right = hmac.compare_digest(ticket_for(ring_id, line).encode(), str(ticket).encode())
    return ring_id if right else None


async def ring_behind(ticket: object, line: phone_line.Settings) -> rings.Rung | None:
    """`line` is always the first one, because `may_use` makes tickets with its secret."""
    ring_id = ring_of(ticket, line)
    return await rings.find(ring_id) if ring_id else None


# --- the user's side


def unclear(last: rings.Ring | None, now: datetime) -> datetime | None:
    """When it was, if nobody knows how the last one went."""
    if last is None:
        return None
    # After a call that put the two together, Sarvam may tell us only once they have finished talking.
    within = HEARD_WITHIN + LONGEST if last.told_agent_at else HEARD_WITHIN
    if is_unclear(last.state, last.checked_at, last.created_at, now, within=within):
        return last.created_at
    return None


async def unclear_since(person: Person, last: rings.Ring | None, now: datetime) -> datetime | None:
    """The same, also of a call after which the two were to talk (`api/together.py`). Whichever it was,
    their phone waits until the user has asked them."""
    if found := unclear(last, now):
        return found
    return await together.unclear_at(person.id, now) if phones.puts_through() else None


def languages_for(user: store.User) -> Collection[Language]:
    """In which languages somebody can be asked for a yes to calls on their phone: those in which one
    of the ways to it speaks. A ring that only takes a message has fewer than a call that connects."""
    from .phones import may_call

    if may_call(user):
        return OFFERED
    return OPENING if may_use(user) else ()


def why_not(
    person: Person, told: rings.Told, unclear_at: datetime | None, now: datetime
) -> Refusal | NoRing | None:
    return why_not_ring(person, now, told_at=told.at, unclear_at=unclear_at)


def why_not_timed(
    person: Person, told: rings.Told, unclear_at: datetime | None, now: datetime
) -> str | None:
    return timed_calls.why_not(person, now, told_at=told.timed_at, unclear_at=unclear_at)


async def today_with(user: store.User, person: Person, told: rings.Told, now: datetime) -> RingView:
    last = await rings.latest(person.id)
    state = None
    if last and used_today(person, last.created_at, now):
        silent = last.state == "ringing" and now - last.created_at > HEARD_WITHIN
        state = "unknown" if silent else last.state
    cannot = why_not(person, told, await unclear_since(person, last, now), now)
    if cannot is Refusal.OUTSIDE_HOURS:
        cannot = None  # the hours they chose are theirs. A press says that their phone is silent
    return RingView(
        on=True,
        asks=is_offered(person, languages_for(user)),
        cannot=cannot,
        state=state,
        number=await numbers.has(user.id, person.id),
    )


@router.get("/api/people/{person_id}/phone-ring")
async def read_ring(user: MyUser, person: MyPerson) -> RingView:
    languages = languages_for(user)
    told = await rings.told(person.id) if languages else None
    if told is None:
        return RingView()
    if may_use(user):
        return await today_with(user, person, told, datetime.now(UTC))
    return RingView(asks=is_offered(person, languages))


@router.post("/api/people/{person_id}/phone-ring/yes", status_code=204)
async def they_know_and_agree(user: MyUser, person: MyPerson, said_yes: SaidYes) -> None:
    """Their yes, to the message that also speaks of these calls. The user asked them just now, so it
    also ends the pause after a call that nobody could check."""
    from . import app

    may_ask = can_be_asked(person, languages_for(user))
    told = await rings.told(person.id) if may_ask else None
    if told is None:
        raise HTTPException(404, NOT_HERE)
    # Calls at set times go on too, if they had said yes to those. This never makes a first yes to them.
    timed = knows_of(person, told.timed_at)
    connects = connects_too(person, told, said_yes)
    if person.linked_user_id is None:
        app.check_yes(person)
        lasts = await lasting.goes_on(person)
        await rings.they_agreed(person.id, timed=timed, connects=connects)
        if lasts:
            await lasting.they_agreed(person.id)
        return
    # They said yes to the rest themselves, in their account. That yes stays as it is.
    reason = why_not_call(person, datetime.now(UTC))
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        raise HTTPException(409, reason)
    if details.missing(person):
        raise HTTPException(409, app.DETAILS_MISSING)
    await rings.also_by_phone(person.id, timed=timed, connects=connects)


def connects_too(person: Person, told: rings.Told, said_yes: SaidYes) -> bool:
    """Whoever knew that the AI may connect the two still does. Without its migration it isn't saved."""
    return told.knows_connect and (said_yes.connects or knows_of(person, told.connect_at))


@router.post("/api/people/{person_id}/phone-ring", status_code=204)
async def ring_their_phone(user: MyUser, person: MyPerson, wanted: RingThem) -> None:
    """One press, one call, one try."""
    from .app import OUTSIDE_THEIR_TIMES

    if not (found := may_use(user)) or not (told := await rings.told(person.id)):
        raise HTTPException(404, NOT_HERE)
    using, line = found
    now, last = datetime.now(UTC), await rings.latest(person.id)
    reason = why_not(person, told, await unclear_since(person, last, now), now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        raise HTTPException(409, reason)
    if availability.suits_now(person, now) is False and not wanted.confirmed:
        raise HTTPException(409, OUTSIDE_THEIR_TIMES)
    phone = await their_number(user, person, wanted.phone, line)
    says = opening(user.name, Language(person.language))
    await ring_once(user, person, phone, says, using, line)


async def ring_once(
    user: store.User,
    person: Person,
    phone: str,
    says: str,
    using: ring_out.Settings,
    line: phone_line.Settings,
    *,
    timed_call: UUID | None = None,
    comes: Comes | None = None,
) -> None:
    """The only way to somebody's ordinary phone: for a press, and for a call at a time that the user
    set (`api/timed_calls.py`), whose own yes counts then. `comes`: how that call brings the user in,
    which needs a yes that speaks of it. Raises when nothing rang."""
    from . import bring_in

    def refusal(them: Person, told: rings.Told, now: datetime) -> str | None:
        if comes and not knows_of(them, told.connect_at):
            return why_not_call(them, now) or NoRing.NOT_TOLD
        if timed_call:
            return why_not_timed(them, told, unclear_at, now)
        return why_not(them, told, unclear_at, now)

    now, last = datetime.now(UTC), await rings.latest(person.id)
    unclear_at = await unclear_since(person, last, now)
    told = await rings.told(person.id)
    if not told:
        raise HTTPException(404, NOT_HERE)
    reason = refusal(person, told, now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        raise HTTPException(409, reason)
    # First the day's one try, then the limits: whatever fails from here on, nobody is rung twice.
    if last and used_today(person, last.created_at, now):
        raise HTTPException(409, "rang_today")
    if reason:
        # The limit comes first, as it would at any other hour: once nothing can ring any more, the
        # answer must not tell the hours they chose.
        if full := await budget.used_up(limits.Kind.RING_OUT, user):
            raise HTTPException(429, full)
        if poor := await _money(phone_money.why_not(user, person, Way.AGENT)):
            raise HTTPException(409, poor)  # first too, for the same reason
        raise HTTPException(409, "silent")  # as for a call in the app
    code = new_code() if comes else None
    if comes and (
        comes not in bring_in.ways() or not await bring_in.goes_to(user, comes, phone, code)
    ):
        raise HTTPException(409, "no_own_number" if comes in bring_in.ways() else "not_here")
    brings = {"comes": comes, "code": code} if comes else {}
    ring_id = await rings.claim(person.id, day_of(person, now), timed_call, **brings)
    if ring_id is None:  # pressed twice at once
        raise HTTPException(409, "rang_today")

    async def nothing_rings(status: int, why: str) -> HTTPException:
        await rings.give_back(ring_id)
        await phone_money.release(ring_id)
        return HTTPException(status, why)

    # What the call may cost at most is set aside, and given back if nothing rings.
    try:
        poor = await _money(phone_money.hold(user, person, ring_id, Way.AGENT))
    except HTTPException as error:
        raise await nothing_rings(error.status_code, error.detail) from None
    if poor:
        raise await nothing_rings(409, poor)
    # `allow` lets the owner through. These calls have a limit for everyone.
    if reason := await budget.use(limits.Kind.RING_OUT, user):
        raise await nothing_rings(429, reason)
    # Read again: all of this took a while, and they may have asked us to stop meanwhile.
    person = await store.find_person(user.id, person.id)
    told = person and await rings.told(person.id)
    if not told or (reason := refusal(person, told, datetime.now(UTC))):
        if not told:
            raise await nothing_rings(404, NOT_HERE)
        raise await nothing_rings(409, "silent" if reason is Refusal.OUTSIDE_HOURS else reason)
    language = Language(person.language)
    name = incoming.first_name(in_language(user.name, language))
    ticket = ticket_for(ring_id, line)
    # Where to isn't said yet: the agent gets that only with the word to connect (`api/bring_in.py`).
    more = {"version": bring_in.ways()[comes]} if comes else {}
    try:
        attempt = await ring_out.place(using, phone, language, says, name, ticket, WEBHOOK, **more)
    except ring_out.NotPlaced as error:
        logger.warning("a phone wasn't rung (%s)", error)
        await rings.end(ring_id, "failed")
        await phone_money.release(ring_id)
        raise HTTPException(502, "It couldn't be rung") from None
    if attempt:
        await rings.placed(ring_id, attempt)


async def _money(asked: Awaitable[str | None]) -> str | None:
    """Without an answer about the minutes nothing rings: a call must never be free by mistake."""
    try:
        return await asked
    except store.StoreError:
        raise HTTPException(503, "Try again") from None


async def their_number(
    user: store.User, person: Person, typed: str | None, line: phone_line.Settings
) -> str:
    """Only the number saved for this very person, so that a slip can't ring a stranger."""
    typed = typed or await numbers.of(user.id, person.id) or ""
    try:
        phone = incoming.clean_phone(typed)
    except ValueError:
        raise HTTPException(422, "Not a phone number") from None
    known = await store.find_by_phone(user.id, incoming.phone_key(phone, line.phone_secret))
    if known is None or known.id != person.id:
        raise HTTPException(409, "other_number")
    if not phone.startswith(COUNTRY):
        raise HTTPException(409, "other_country")
    return phone


# --- Sarvam's side


@router.post("/api/line/rang", status_code=204, response_model=None)
async def it_rang(request: Request, tasks: BackgroundTasks) -> Response | None:
    """How it went. Read once, and never logged or kept."""
    from . import bring_in
    from .app import body_of, the_line

    line, body = the_line(), await body_of(request)
    try:
        sent = Rang.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Not a finished call") from None  # its text would repeat the call
    metadata = (sent.webhook_config and sent.webhook_config.metadata) or {}
    ring = await ring_behind(metadata.get("ring"), line)
    if ring is None or ring.attempt_id not in (None, sent.attempt_id):
        raise HTTPException(403, "Not allowed")
    turns, whole = said_in(sent)
    if sent.status == "connected":
        # Before the ring is marked: if this fails, Sarvam's next delivery can still bring it.
        interaction = sent.interaction_id or sent.attempt_id
        if ring.comes:
            await they_spoke_and_were_free(ring, interaction, turns, tasks, whole=whole)
        else:
            await they_spoke(ring, interaction, turns, tasks, whole=whole)
    new = await rings.end(ring.id, sent.status)
    if new and ring.timed_call:
        tasks.add_task(timed_call_ended, ring, sent.status)
    if new and sent.status == "connected":
        usage.count_for(ring.user)
        usage.doing(For.RING_OUT)
        if ring.comes:
            agent, talk = await bring_in.lengths(ring, length_of(sent))
            usage.on_the_phone(agent)
            if talk and ring.comes == Comes.PHONE:
                usage.note(Service.PUT_THROUGH, {Unit.PULSES: math.ceil(talk / 30)})
        else:
            usage.on_the_phone(sent.duration)
        if not whole:
            # Someone picked up, and nobody can check whether they asked us to stop or needed help.
            logger.error("a phone we rang was answered, but not all that was said came")
            tasks.add_task(faults.note, faults.Fault.RECAP)
    if ring.comes:
        await bring_in.sarvam_is_done(ring)
    if sent.status != "connected":
        await phone_money.release(ring.id)
        return None
    parts = {"agent_seconds": length_of(sent) or 0}
    if ring.comes:
        agent, talk = await bring_in.lengths(ring, length_of(sent))
        parts = {"agent_seconds": agent, "talk_seconds": talk}
    if not await phone_money.settle(ring.id, **parts):
        # Everything else is done, and counts once. Sarvam sends the news again.
        return Response(status_code=503)
    return None


def said_in(sent: Rang) -> tuple[list[tuple[bool, str]], bool]:
    """Who said what, and whether nothing of theirs is missing. Their words have to be there, or there is
    nothing that could be checked. A line that names nobody we know may be theirs."""
    said = [
        (each.role, (each.indic_text or each.en_text or "").strip())
        for each in sent.interaction_transcript or []
    ]
    turns = [(role == THEM, text) for role, text in said if text]
    whole = bool(turns) and all(role in ROLES and (text or role != THEM) for role, text in said)
    return turns, whole


def length_of(sent: Rang) -> float | None:
    """It comes from outside, so it may be anything."""
    found = sent.duration
    if isinstance(found, bool) or not isinstance(found, int | float):
        return None
    return float(found) if math.isfinite(found) and found >= 0 else None


async def they_spoke(
    ring: Placed,
    interaction: str,
    turns: list[tuple[bool, str]],
    tasks: BackgroundTasks,
    *,
    whole: bool = False,
    mark: Mark | None = None,
) -> None:
    """What was said on a call that the AI placed. Written up once, however often it reaches us. `mark`
    notes that it was looked at, for a call of `api/together.py`, which has a table of its own.
    `whole`: no words of theirs are missing. Only such words, once they were really read, make the
    call count as checked."""
    if not any(by_them for by_them, _ in turns):
        # They said nothing, so there was no stop. Only the first delivery can say that: an earlier
        # one may have had words that nobody could read.
        if whole and mark is None and ring.state == "ringing":
            await rings.checked(ring.id)
        return
    call = incoming.Finished(
        id=incoming.id_for(interaction, incoming.Via.RING_OUT),
        phone=ring.person.phone_ending or "",
        at=ring.created_at,
        turns=turns,
        by_us=True,
        timed=mark is None and ring.timed_call is not None,
    )
    if await rings.they_answered(call.id, ring.person.id, call.at):
        found = []
        more = {"found": found} if call.timed else {}
        tasks.add_task(phone_line.take, call, ring.user, ring.person, **more)
        if whole:
            tasks.add_task(note_checked, ring.id, call.id, mark or rings.checked)
        if call.timed:  # last, because it takes longest and nothing waits for it
            tasks.add_task(keep_words, call, ring, found)
    elif whole and ring.checked_at is None:
        tasks.add_task(look_again, ring, call, mark or rings.checked)


async def they_spoke_and_were_free(
    ring: rings.Rung,
    interaction: str,
    turns: list[tuple[bool, str]],
    tasks: BackgroundTasks,
    *,
    whole: bool,
) -> None:
    """On a call that brings the user in. What the two said to each other is theirs: should any of it
    reach us, it is looked at for a stop and an emergency, and goes nowhere else."""
    from . import bring_in

    before, all_of_it = bring_in.before_the_two(ring, turns)
    await they_spoke(ring, interaction, before, tasks, whole=whole and all_of_it)
    call_id = incoming.id_for(interaction, incoming.Via.RING_OUT)
    if any(theirs for theirs, _ in before):
        await bring_in.link(ring, call_id)
    if not all_of_it and ring.checked_at is None:
        call = incoming.Finished(
            call_id, ring.person.phone_ending or "", ring.created_at, turns, by_us=True
        )
        tasks.add_task(look_again, ring, call, rings.checked if whole else _not_checked)


async def _not_checked(_ring_id: UUID) -> None:
    """Something of what they said is missing, so nobody can say that all of it was looked at."""


async def keep_words(call: incoming.Finished, ring: rings.Rung, found: list) -> None:
    """What was said on a call at a set time, once its recap is saved."""
    if found:
        talk, private = found[0]
        await timed_words.keep(call.id, talk, private, ring.user, call.at, ring.person)


async def timed_call_ended(ring: rings.Rung, status: str) -> None:
    """The user isn't looking when nobody pressed, so they are told if the two didn't talk."""
    from . import timed_calls as timing

    try:
        await timed.ended(ring.timed_call, timed_calls.Result(status))
    except store.StoreError as error:
        logger.warning("how a call at a set time went wasn't noted (%s)", type(error).__name__)
    if status != "connected":
        await timing.tell_not_reached(ring.user, ring.person, ring.timed_call)


async def look_again(ring: Placed, call: incoming.Finished, mark: Mark) -> None:
    """All their words, for a call that is saved already but was never checked as a whole. The recap
    stays as it is. A stop and an emergency count."""
    usage.count_for(ring.user)
    usage.doing(For.RING_OUT)
    said = " ".join(text for by_them, text in call.turns if by_them)
    turns = [recap.Turn(*turn) for turn in call.turns]
    language = incoming.language_of(said, ring.person.language)
    talk = recap.Talk(ring.user.name, ring.person.name, turns, call.at, language)
    try:
        events, unchecked = await phone_line._found(voice.client(), talk)
        if Event.EMERGENCY in events:  # before anything that could fail
            await phone_line._alert_after(call, ring.user, ring.person, None)
        if Event.STOP in events:
            if unchecked and not unchecked.sure_stop:
                await store.may_have_stopped(ring.person.id, call.at)
            else:
                await store.stop_calls(ring.person.id)
        elif phone_line.MAY_STOP in events:
            await store.may_have_stopped(ring.person.id, call.at)
        if Event.EMERGENCY in events:
            await store.finish_call(call.id, Outcome.EMERGENCY)
        if unchecked:
            raise unchecked
        await mark(ring.id)
    except (phone_line.Unchecked, store.StoreError) as error:
        logger.error("a phone we rang still isn't checked (%s)", type(error).__name__)


async def note_checked(ring_id: UUID, call_id: UUID, mark: Mark) -> None:
    """After `take`. Whatever goes wrong here or there leaves the call unchecked, and then their phone
    doesn't ring again before the user has asked them."""
    try:
        if await rings.was_checked(call_id):
            await mark(ring_id)
    except store.StoreError as error:
        logger.warning("a phone we rang wasn't marked as checked (%s)", type(error).__name__)
