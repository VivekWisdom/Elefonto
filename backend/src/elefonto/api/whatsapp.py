"""Before their WhatsApp can ring: they are asked there, by WhatsApp, and answer there. And what Meta
tells us during a call.

A no there is a no here: nobody is asked again, unless they allow it by themselves. What we may ask, and
how often, is in core/whatsapp.py. All that depends on Meta's own form is in whatsapp.py.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from .. import notify, phone_line, phone_times, phones, store, switches
from .. import whatsapp as meta
from ..core import dial, incoming, last_net, limits
from ..core import whatsapp as rules
from ..core.language import Language, in_language
from ..core.rules import Person, Refusal
from ..core.whatsapp import NoWhatsApp, Permission, State
from ..stores import dialled, numbers
from ..stores import whatsapp as kept
from ..switches import Feature
from .help import MyUser

logger = logging.getLogger("elefonto.whatsapp")
router = APIRouter()

OFF = "not_here"  # why this way doesn't work, for whoever asks before a press
NOT_HERE = "Nobody is rung on WhatsApp here"
LARGEST_MESSAGE = 3_000_000  # bytes. Meta's own limit


class WhatsAppView(BaseModel):
    on: bool = False  # off: the screen shows nothing about it
    state: State = State.NOT_ASKED
    asked_at: datetime | None = None
    until: datetime | None = None  # of a yes for a time
    may_ask: bool = False


def may_use(user: store.User) -> bool:
    if not phones.whatsapp() or not phone_line.is_named(user) or user.expires_at is not None:
        return False
    return switches.allows(Feature.RING_OUT) and switches.allows(Feature.WHATSAPP)


def key_of(their_id: str, line: phone_line.Settings) -> str:
    return rules.key_of(their_id, line.phone_secret)


async def why_not_ring(user: store.User, person: Person, phone: str, now: datetime) -> str | None:
    if not dial.is_pretend(phone) and not dial.is_in_india(phone):
        return dial.NoDial.OTHER_COUNTRY
    phone_key = await kept.phone_key_of(user.id, person.id)
    try:
        mine = (await kept.of_number(phone_key)).get(user.id) if phone_key else None
    except store.Missing:
        return OFF
    return rules.why_not_ring(mine, now)


async def why_not_ask(person: Person, of_number: dict[int, Permission], now: datetime):
    """The same yes as for a ring: without it nobody gets a message from us, nor after a stop. Hours
    don't count, because a message rings nobody."""
    from .dial import why_not_them

    reason = await why_not_them(person, now)
    if reason and reason is not Refusal.OUTSIDE_HOURS:
        return reason
    return rules.why_not_ask(of_number.values(), now)


@router.get("/api/people/{person_id}/whatsapp")
async def read_whatsapp(user: MyUser, person_id: int) -> WhatsAppView:
    from .app import my_person

    person, now = await my_person(person_id, user), datetime.now(UTC)
    if not may_use(user):
        return WhatsAppView()
    phone_key = await kept.phone_key_of(user.id, person.id)
    try:
        of_number = await kept.of_number(phone_key) if phone_key else {}
    except store.Missing:
        return WhatsAppView()
    mine = of_number.get(user.id)
    state = mine.now(now) if mine else State.NOT_ASKED
    may_ask = state is not State.ALLOWED and await numbers.has(user.id, person.id)
    may_ask = may_ask and await why_not_ask(person, of_number, now) is None
    return WhatsAppView(
        on=True,
        state=state,
        asked_at=mine and mine.asked_at,
        until=mine and mine.until,
        may_ask=may_ask,
    )


@router.post("/api/people/{person_id}/whatsapp/ask", status_code=204)
async def ask(user: MyUser, person_id: int) -> None:
    """One press, one message. WhatsApp asks them, and they answer there."""
    from .app import allow, my_person
    from .dial import why_no_number

    person, now = await my_person(person_id, user), datetime.now(UTC)
    if not may_use(user):
        raise HTTPException(404, NOT_HERE)
    phone = await numbers.of(user.id, person.id)
    phone_key = await kept.phone_key_of(user.id, person.id)
    if phone is None or phone_key is None:
        raise HTTPException(409, await why_no_number(person))
    if not dial.is_pretend(phone) and not dial.is_in_india(phone):
        raise HTTPException(409, dial.NoDial.OTHER_COUNTRY)
    try:
        of_number = await kept.of_number(phone_key)
    except store.Missing:
        raise HTTPException(404, NOT_HERE) from None
    mine = of_number.get(user.id)
    if reason := await why_not_ask(person, of_number, now):
        raise HTTPException(409, reason)
    if mine and mine.now(now) is State.ALLOWED:
        return  # they needn't be asked again
    await allow(limits.Kind.WHATSAPP_ASK, user)
    if not await kept.claim(user.id, phone_key, mine, now):  # pressed twice at once
        raise HTTPException(409, NoWhatsApp.ASKED_LATELY)
    # Read again: they may have asked us to stop meanwhile.
    person = await store.find_person(user.id, person.id)
    if person is None or (reason := await why_not_ask(person, {}, datetime.now(UTC))):
        await kept.give_back(user.id, phone_key, mine)
        raise HTTPException(409 if person else 404, reason if person else "Gone")
    language = Language(person.language)
    name = incoming.first_name(in_language(user.name, language))
    try:
        sent = await meta.ask(phone, name, language)
    except meta.NotAsked as error:
        logger.warning("WhatsApp didn't ask them (%s)", error)
        if error.surely:
            await kept.give_back(user.id, phone_key, mine)
        raise HTTPException(502, "WhatsApp couldn't ask them") from None
    await kept.sent(user.id, phone_key, key_of(sent, phone_line.settings()))


# --- Meta's side


@router.get("/api/whatsapp/webhook")
async def prove(
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    word: Annotated[str, Query(alias="hub.verify_token")] = "",
    challenge: Annotated[str, Query(alias="hub.challenge", max_length=200)] = "",
) -> Response:
    """Meta asks this once, when the address is entered there."""
    if not phones.whatsapp():
        raise HTTPException(404, NOT_HERE)
    if mode != "subscribe" or not meta.is_verify_word(word):
        raise HTTPException(403, "Not allowed")
    return Response(challenge, media_type="text/plain")


@router.post("/api/whatsapp/webhook")
async def from_meta(request: Request) -> Response:
    """Also while it is switched off on /admin: a no, a stop and the end of a call always count. If the
    database fails, Meta gets an error and sends it again."""
    from .app import body_of

    if not phones.whatsapp():
        raise HTTPException(404, NOT_HERE)
    body = await body_of(request, LARGEST_MESSAGE)
    if not meta.is_from_meta(body, request.headers.get("x-hub-signature-256") or ""):
        raise HTTPException(403, "Not allowed")
    line = phone_line.settings()
    for event in meta.read(body):
        match event:
            case meta.Connects():
                await meta.connect(event)
            case meta.Goes():
                await it_goes(event, line)
            case meta.Answers():
                await they_answered(event, line)
            case meta.Says():
                await they_wrote(event, line)
    return Response()


async def it_goes(event: meta.Goes, line: phone_line.Settings) -> None:
    ours = event.ours or await dialled.behind(key_of(event.call, line))
    if ours is None:
        return
    await dialled.reached(ours, event.step)
    if event.step in (dial.Step.OVER, dial.Step.FAILED):
        await phone_times.they_left(ours)
        await meta.hang_up(event.call, by_them=True)


def _phone_key(phone: str, line: phone_line.Settings) -> str | None:
    try:
        return incoming.phone_key(phone, line.phone_secret)
    except ValueError:
        return None


async def they_answered(event: meta.Answers, line: phone_line.Settings) -> None:
    phone_key = await kept.number_asked(key_of(event.asked, line)) if event.asked else None
    if (
        phone_key is None and event.phone
    ):  # they changed it by themselves, without a message of ours
        phone_key = _phone_key(event.phone, line)
    if phone_key is None:
        logger.warning("an answer on WhatsApp belongs to nobody we know")
    elif event.yes:
        await kept.allowed(phone_key, event.until, by_hand=event.by_hand)
    elif event.by_hand:
        await kept.refused(phone_key)
    else:
        await kept.ended(phone_key, datetime.now(UTC))


async def they_wrote(event: meta.Says, line: phone_line.Settings) -> None:
    """Nobody reads what is written to our number, and it is neither kept nor logged. Only the word
    lists look at it: for a stop, which pauses our calls until the user has asked them, and for a call
    for help, of which the user is told."""
    stop = last_net.may_be_a_stop(event.text)
    danger = last_net.may_be_an_emergency(event.text)
    phone_key = _phone_key(event.phone, line) if stop or danger else None
    if phone_key is None:
        return
    for user_id in await kept.of_number(phone_key):
        person = await store.find_by_phone(user_id, phone_key)
        user = person and await store.find_user_by_id(user_id)
        if not user:
            continue
        if danger:
            await notify.tell(user, notify.Note(notify.Kind.EMERGENCY, person, joinable=False))
        if stop:
            await store.may_have_stopped(person.id, datetime.now(UTC))
