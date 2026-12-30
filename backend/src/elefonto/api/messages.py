"""Messages for one person: in the user's own cloned voice (off unless OWN_VOICE_MESSAGES=1), and
texts (off unless there is a chat, CHAT=1). Both need WORDS_KEY, because their words are locked.

The user types or says it, sees it in the other language, hears it, and only then can send it. The
person opens a link, hears the AI and then the message as one clip, and answers by talking. No sound
is kept on either side, and nothing here logs a word.

A text goes the same way without the voice. No AI reads or translates it. If the user says it instead
of typing, Sarvam Dictate writes it down first. Only the answer is checked, for a stop and an
emergency.
"""

import logging
import os
import secrets
import wave
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, Field

from .. import faults, notify, store, switches, usage
from ..core import decisions, incoming, kept_words, limits, message, speaker
from ..core.age import pace
from ..core.chat import needs_help
from ..core.flow import Event, State
from ..core.language import Language, in_language
from ..core.message import Message
from ..core.openings import pick_voice
from ..core.prices import Feature as For
from ..core.rules import Person, why_not_call, why_not_reach
from ..sarvam import dictate, prism, safety, translate, voice
from ..stores import direct_texts
from ..stores import messages as sent_ones
from ..switches import Feature
from . import chat
from .phone import fingerprint
from .who import MyPerson, MyUser

logger = logging.getLogger("elefonto.messages")
router = APIRouter(prefix="/api")

CHECK_SECONDS = 6  # they wait for this one, but a stop or an emergency must not be missed
APPROVAL = "X-Approval"
USED_UP = "link_used_up"  # the link, not somebody's day


def is_on() -> bool:
    return os.environ.get("OWN_VOICE_MESSAGES") == "1" and kept_words.has_key()


def only_if_on() -> None:
    if not is_on():
        raise HTTPException(404, "There are no messages")


def only_if_open() -> None:
    """For a new one. What was sent can still be heard, answered and read: an answer may ask for
    help."""
    only_if_on()
    if not switches.allows(Feature.OWN_VOICE):
        raise HTTPException(404, "There are no messages")


def _words(value: str) -> str:
    if not (cleaned := message.clean(value)):
        raise ValueError("nothing to say")
    return cleaned


Words = Annotated[str, Field(max_length=message.LONGEST), AfterValidator(_words)]


class Typed(BaseModel, extra="forbid"):
    text: Words


class SaidText(BaseModel):
    text: str


class Written(BaseModel, extra="forbid"):
    """Kept exactly as it was typed."""

    text: Annotated[str, Field(max_length=message.LONGEST), AfterValidator(message.exact)]


class Draft(BaseModel):
    """What the voice would say. Nothing is saved yet."""

    wrote: str
    says: str
    language: Language
    back: str | None  # `says` in the user's language again. None: it wasn't translated


class ToHear(BaseModel, extra="forbid"):
    wrote: Words
    # A translation can be longer than what was typed.
    says: Annotated[str, Field(max_length=3 * message.LONGEST), AfterValidator(_words)]


class ToSend(ToHear):
    approval: Annotated[str, Field(max_length=200)]


class Link(BaseModel):
    code: str
    language: Language


class SentView(BaseModel):
    id: UUID
    wrote: str
    created_at: datetime
    opened_at: datetime | None
    answer: str | None  # as they said it
    answer_shown: str | None  # in the language of the user's screens
    answered_at: datetime | None
    urgent: bool


class Answered(BaseModel):
    person_id: int
    name: str
    urgent: bool
    wrote: bool = False  # a text of their own, from their account, and no answer to a message


class Code(BaseModel, extra="forbid"):
    """In the body and never in the address, so that it is in no log."""

    code: Annotated[str, Field(min_length=1, max_length=200)]


class WrittenBack(Written, Code):
    pass


class Waiting(BaseModel):
    user_name: str
    language: Language
    in_voice: bool  # then it is asked for with `listen`
    can_open: bool  # or else it was opened too often. They can still answer
    can_answer: bool
    text: str | None = None


class Understood(BaseModel):
    text: str
    emergency: bool
    stopped: bool


# --- the user


def refuse_if_not_allowed(person: Person) -> None:
    """Before a message is made and before it is sent, in a voice or as text."""
    from .app import hides_hours

    if person.is_practice:
        # Nobody asked them for a yes, and the user can give them any name. The link could reach anyone.
        raise HTTPException(409, "real_people_only")
    if not person.is_adult:
        raise HTTPException(409, "adults_only")
    reason = why_not_call(person, datetime.now(UTC))
    # A link rings nobody, and saying so would give away the hours they chose in their account.
    if reason and not hides_hours(person, reason):
        raise HTTPException(409, reason)


def the_message(user: store.User, person: Person, wrote: str, says: str) -> Message:
    """In the user's own voice, or not at all: there is no other voice for this."""
    chosen = pick_voice(user.voices, person.opening_style)
    if not chosen or not user.voice_consent_at:
        raise HTTPException(409, "no_voice")
    return Message(person.id, wrote, says, person.language, chosen.voice_id)


async def spoken(user: store.User, person: Person, wanted: Message) -> bytes:
    """The AI's fixed line and the message as one clip, so the line can't be left out."""
    name = in_language(user.name, wanted.language)
    speed = pace(person.speak_slower)
    usage.doing(For.MESSAGES)
    sarvam = voice.client()
    first = await voice.companion_clip(
        sarvam, message.before(name, wanted.language), wanted.language, speed
    )
    then = await voice.in_own_voice(sarvam, wanted, speed)
    try:
        return voice.joined(first.path.read_bytes(), then)
    except (ValueError, wave.Error):
        raise HTTPException(502, "The sound couldn't be read") from None


def sound(clip: bytes, **headers: str) -> Response:
    return Response(clip, media_type="audio/wav", headers={"Cache-Control": "no-store"} | headers)


@router.post("/people/{person_id}/messages/say")
async def write_it_down(request: Request, user: MyUser, person: MyPerson) -> Typed:
    """What the user said, for them to correct. It saves nothing."""
    from .app import spoken as said
    from .app import written_down

    only_if_open()
    refuse_if_not_allowed(person)
    found = await written_down(user, await said(request), [person.name], doing=For.MESSAGES)
    return Typed(text=message.clean(found.text)[: message.LONGEST])


@router.post("/people/{person_id}/messages/draft")
async def draft(user: MyUser, person: MyPerson, typed: Typed) -> Draft:
    from .app import allow

    only_if_open()
    refuse_if_not_allowed(person)
    theirs, mine = Language(person.language), Language(user.language)
    # Hindi and Marathi share an alphabet, so there the language of the screens decides.
    usual = mine if mine in (Language.HINDI, Language.MARATHI) else theirs
    written = incoming.language_of(typed.text, usual)
    unsure = speaker.may_not_be_english(typed.text, written, mine, theirs)
    as_it_is = Draft(wrote=typed.text, says=typed.text, language=theirs, back=None)
    if written is theirs and not unsure:
        return as_it_is
    await allow(limits.Kind.TRANSLATE, user)
    usage.doing(For.MESSAGES)
    sarvam = voice.client()
    if unsure and not await translate.is_english(sarvam, typed.text):
        raise HTTPException(422, "not_translated")
    if written is theirs:
        return as_it_is
    try:
        own = await translate.in_their_words(sarvam, written, theirs, typed.text, user.speaks_as)
    except translate.WhoSpeaks:
        raise HTTPException(422, "who_speaks") from None
    says = own and own.text  # already clean: these are the words that were checked
    back = says and await translate.message(sarvam, theirs, written, says, own.who)
    if not says or not back:
        # Without it in their own language, the user couldn't know what they approve.
        raise HTTPException(422, "not_translated")
    return Draft(wrote=typed.text, says=says, language=theirs, back=back)


@router.post("/people/{person_id}/messages/hear")
async def hear(user: MyUser, person: MyPerson, wanted: ToHear) -> Response:
    """Exactly what the person will hear. The approval comes with it, and only fits this."""
    from .app import allow

    only_if_open()
    refuse_if_not_allowed(person)
    found = the_message(user, person, wanted.wrote, wanted.says)
    await allow(limits.Kind.MESSAGE, user)
    clip = await spoken(user, person, found)
    approval = message.heard(os.environ["LIVEKIT_API_SECRET"], found, datetime.now(UTC))
    return sound(clip, **{APPROVAL: approval})


@router.post("/people/{person_id}/messages", status_code=201)
async def send(user: MyUser, person: MyPerson, wanted: ToSend) -> Link:
    """Makes the link, which the user sends themselves. Only for what they have just heard."""
    only_if_open()
    refuse_if_not_allowed(person)
    found = the_message(user, person, wanted.wrote, wanted.says)
    secret = os.environ["LIVEKIT_API_SECRET"]
    if not message.was_heard(secret, found, wanted.approval, datetime.now(UTC)):
        raise HTTPException(409, "hear_again")
    code = secrets.token_urlsafe(32)
    await sent_ones.add(user.id, found, fingerprint(code))
    return Link(code=code, language=found.language)


@router.post("/people/{person_id}/texts/say")
async def say_text(request: Request, user: MyUser, person: MyPerson) -> SaidText:
    """What the user said into the box of the chat, as text for them to read, correct and send. It
    saves and sends nothing, and needs no copy of their voice."""
    from .app import spoken as said
    from .app import written_down

    chat.only_if_open()
    refuse_if_not_allowed(person)
    found = await written_down(user, await said(request), [person.name], doing=For.MESSAGES)
    return SaidText(text=found.text)


@router.post("/people/{person_id}/texts", status_code=201)
async def send_text(user: MyUser, person: MyPerson, typed: Written) -> Link:
    """Makes the link, which the user sends themselves."""
    from .app import allow

    chat.only_if_open()
    refuse_if_not_allowed(person)
    await allow(limits.Kind.TEXT, user)
    code = secrets.token_urlsafe(32)
    made = Message(person.id, typed.text, typed.text, person.language, voice_id=None)
    await sent_ones.add(user.id, made, fingerprint(code))
    return Link(code=code, language=person.language)


@router.get("/people/{person_id}/messages")
async def read_sent(user: MyUser, person: MyPerson) -> list[SentView]:
    only_if_on()
    return [SentView(**row) for row in await sent_ones.sent_to(user.id, person.id)]


@router.delete("/people/{person_id}/messages/{message_id}", status_code=204)
async def take_back(person: MyPerson, message_id: UUID) -> None:
    """Its link stops working too."""
    await sent_ones.forget(person.id, message_id)


@router.delete("/people/{person_id}/messages/{message_id}/answer", status_code=204)
async def forget_answer(person: MyPerson, message_id: UUID) -> None:
    await sent_ones.forget_answer(person.id, message_id)


@router.get("/messages/answers")
async def new_answers(user: MyUser) -> list[Answered]:
    """For Today: who answered in the last two days, and whose texts the user hasn't seen."""
    if not is_on() and not chat.is_on():
        return []
    found: dict[int, Answered] = {}
    for row in await sent_ones.answered_lately(user.id, texts=chat.is_on()):
        who = row["people"]
        one = found.setdefault(
            who["id"], Answered(person_id=who["id"], name=who["name"], urgent=False)
        )
        one.urgent = one.urgent or needs_help(row["urgent_at"], who["last_talked_at"])
    for who in await direct_texts.unseen_from(user.id) if chat.is_on() else ():
        wrote = Answered(person_id=who["id"], name=who["name"], urgent=False, wrote=True)
        found.setdefault(who["id"], wrote)
    return list(found.values())


# --- the person who got it. The code from the link is all they need


async def of_link(code: str) -> sent_ones.Sent:
    if not chat.is_on():
        only_if_on()
    found = await sent_ones.find(fingerprint(code))
    if (
        found is None
        or found.user.expired
        or found.voice_is_gone
        or datetime.now(UTC) - found.created_at > message.LINK_LASTS
    ):
        raise HTTPException(404, "This link has expired")
    (chat.only_if_on if found.message.is_text else only_if_on)()
    return found


async def waiting(code: str, *, text: bool | None = None) -> sent_ones.Sent:
    """`text`: only a text, or only a message in a voice."""
    found = await of_link(code)
    if text not in (None, found.message.is_text) or found.person.is_practice:
        raise HTTPException(404, "This link has expired")
    if reason := why_not_reach(found.person, datetime.now(UTC)):
        raise HTTPException(409, reason)
    if not found.person.is_adult:
        raise HTTPException(409, "adults_only")
    return found


@router.post("/messages/open", response_model_exclude_none=True)
async def open_it(sent: Code) -> Waiting:
    """Who it is from. A text is read here too, so that counts as opening it."""
    found = await waiting(sent.code)
    language, is_text = found.message.language, found.message.is_text
    if is_text:
        can_open = bool(found.message.wrote) and await sent_ones.take_open(found)
    else:
        can_open = found.opens < found.message.opens
    return Waiting(
        user_name=in_language(found.user.name, language),
        language=language,
        in_voice=not is_text,
        can_open=can_open,
        can_answer=found.answers < message.ANSWERS and found.tries < message.TRIES,
        text=found.message.wrote if is_text and can_open else None,
    )


@router.post("/messages/listen")
async def listen(sent: Code) -> Response:
    from .app import allow

    found = await waiting(sent.code, text=False)
    if message.fingerprint(found.message) != found.approved:
        logger.error("a message is not what its sender approved, so it isn't spoken")
        raise HTTPException(404, "This link has expired")
    # The link first, so that a used-up one can't take the day of somebody who needs help.
    if not await sent_ones.take_open(found):
        raise HTTPException(429, USED_UP)
    try:
        await allow(limits.Kind.HEARD, found.user)
    except Exception:
        await _quietly(sent_ones.give_back_open(found))
        raise
    usage.count_for(found.user)  # whoever sent it, never the one who listens
    return sound(await spoken(found.user, found.person, found.message))


@router.post("/messages/stop", status_code=204)
async def stop(sent: Code) -> None:
    """They pressed the button that ends messages and calls. As final as saying it, and nothing but
    a link that is over refuses it."""
    found = await of_link(sent.code)
    await store.stop_calls(found.person.id)


async def _quietly(work: Awaitable[object]) -> bool:
    """For what must not hide what went wrong before it, or an emergency."""
    try:
        await work
    except Exception as error:  # noqa: BLE001
        logger.error("something about an answer wasn't saved (%s)", type(error).__name__)
        return False
    return True


@asynccontextmanager
async def one_answer(found: sent_ones.Sent) -> AsyncIterator[None]:
    """Counts it. Whatever goes wrong before it is passed on gives it back, so that nobody loses the
    way to ask for help or to say stop because a check failed. `TRIES` still bounds the cost."""
    from .app import allow

    # The link first, so that a used-up one can't take the day of the user's other links.
    usage.count_for(found.user)  # whoever sent the message, never the one who answers
    if not await sent_ones.take_answer(found):
        raise HTTPException(429, USED_UP)
    allowed = False
    try:
        await allow(limits.Kind.HEARD, found.user)
        allowed = True
        yield
    except Exception:
        await _quietly(sent_ones.give_back_answer(found, cost_nothing=not allowed))
        raise


@router.post("/messages/answer")
async def answer(
    request: Request, x_code: Annotated[str, Header()], later: BackgroundTasks
) -> Understood:
    """Written down, checked, and passed on. The clip goes to Sarvam and is then dropped."""
    from .app import spoken as said

    found = await waiting(x_code)
    clip = await said(request)
    async with one_answer(found):
        usage.doing(For.MESSAGES)
        written = await dictate.write_down(clip, [found.person.name, found.user.name])
        if not written.text:
            raise voice.BadRecording(voice.Problem.SILENT, "We couldn't hear anything. Try again.")
        # They may switch.
        language = incoming.language_of(written.text, found.message.language)
        return await pass_on(found, written.text, language, later)


@router.post("/messages/write-back")
async def write_back(sent: WrittenBack, later: BackgroundTasks) -> Understood:
    """The same for an answer that they typed under a text."""
    found = await waiting(sent.code, text=True)
    async with one_answer(found):
        language = message.language_typed(sent.text, found.message.language)
        return await pass_on(found, sent.text, language, later)


async def pass_on(
    found: sent_ones.Sent, said: str, language: Language, later: BackgroundTasks
) -> Understood:
    """Checked first, whichever way they answered."""
    is_text = found.message.is_text
    # Without what they were asked, if that was a text: no AI reads it.
    checked, by_prism = await _safety(said, language, "" if is_text else found.message.says)
    emergency, stopped = checked.emergency, checked.stop

    async def keep_the_stop() -> None:
        if by_prism:
            await store.stop_calls(found.person.id)
        else:  # nobody is sure, so our calls pause until the user has asked them
            await store.may_have_stopped(found.person.id, datetime.now(UTC))

    if emergency:
        # Before anything is saved, so that nothing can hold it up.
        about = notify.Note(notify.Kind.EMERGENCY, found.person, str(found.id), joinable=False)
        await _quietly(notify.tell(found.user, about))
        keep = keep_the_stop if stopped else None
        stopped = await _after_emergency(found, said, language, keep, later)
        return Understood(text=said, emergency=True, stopped=stopped)
    if stopped:
        await keep_the_stop()
    saved = await sent_ones.save_answer(found, said, urgent=False)
    if saved is None:
        raise HTTPException(404, "This link has expired")  # the user has just deleted it
    await notify.tell(found.user, notify.Note(notify.Kind.ANSWERED, found.person, str(found.id)))
    await _translate(found, saved, language)
    return Understood(text=said, emergency=False, stopped=stopped)


async def _after_emergency(
    found: sent_ones.Sent,
    said: str,
    language: Language,
    keep_the_stop: Callable[[], Awaitable[None]] | None,
    later: BackgroundTasks,
) -> bool:
    """Whatever fails here, their screen has to say 112. What fails is tried once more afterwards,
    and the translation comes afterwards too. Whether a stop was saved."""

    async def once_more(work: Callable[[], Awaitable[object]]) -> None:
        if not await _quietly(work()):
            await faults.note(faults.Fault.SAVE)

    async def save() -> None:
        if saved := await sent_ones.save_answer(found, said, urgent=True):
            later.add_task(_translate, found, saved, language)

    done = {}
    for work in filter(None, (keep_the_stop, save)):
        done[work] = await _quietly(work())
        if not done[work]:
            later.add_task(once_more, work)
    return done.get(keep_the_stop, False)


async def _translate(found: sent_ones.Sent, saved: sent_ones.Saved, language: Language) -> None:
    """The answer is passed on already, so it doesn't matter if this fails. Two people who write to
    each other chose a language that both read."""
    theirs = Language(found.user.language)
    if found.message.is_text or theirs is language:
        return

    usage.doing(For.MESSAGES)

    async def shown() -> None:
        if text := await translate.message(voice.client(), language, theirs, saved.answer):
            await sent_ones.save_translation(found, saved, text)

    await _quietly(shown())


async def _safety(text: str, language: Language, asked: str) -> tuple[safety.Found, bool]:
    """Whether they may need help, and whether they asked us to stop. Both can be true. And whether
    Prism read it, because only then is a stop final. Without Prism only what is alarming counts:
    the others weren't asked about "never write to me", so an answer that looks harmless isn't passed
    on, and they are asked to say it again."""
    usage.doing(For.MESSAGES)
    answers = await prism.ask_safely(
        CHECK_SECONDS,
        voice.client(),
        decisions.answer_questions(language),
        prism.turn(text, language, asked),
    )
    if answers is None:
        found = await safety.without_prism(voice.client(), text, asked, language)
        if not (found.stop or found.emergency):
            raise HTTPException(502, "It couldn't be checked")
        return found, False
    event = decisions.read(State.OPENING, answers, language, text)
    stops = decisions.asks_to_stop(State.OPENING, answers, language, text)
    return safety.Found(stops, event is Event.EMERGENCY), True
