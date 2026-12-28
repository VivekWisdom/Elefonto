"""The interpreter of a family call: up to twelve people, each in their own language.

One job for the whole call. Everyone is heard once, each sentence goes into all the other languages
with one request, and each language gets it in a voice that belongs to whoever said it. People with the
same language hear each other directly. Nothing said is kept or logged. Everything here can end only
in one way (`_leave`), and then the people are still connected to each other.
"""

import asyncio
import contextlib
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property, partial
from uuid import UUID, uuid4

import aiohttp
from livekit import api, rtc
from livekit.agents import APIError, AutoSubscribe, JobContext, stt
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import sarvam as models

from .. import faults, notify, store, usage
from ..core import facts, family, interpreter
from ..core.family import Budget
from ..core.flow import Event, State
from ..core.language import Language, live_code
from ..core.lines import clean_name
from ..core.prices import Feature, Service, Unit
from ..core.words.family import FIRST, Says, lines
from ..rooms import (
    FAMILY_TOPIC,
    FamilyNote,
    FamilyState,
    FamilyStatus,
    family_call_id,
    greeting_track,
    language_track,
)
from ..sarvam import family as translator
from ..sarvam import prism, safety, voice
from ..stores import family as calls
from .clips import Clips, NoClip
from .costs import count
from .family_sound import Gate, Levels, is_from, loudness
from .unread import Turn, Unread

logger = logging.getLogger("elefonto.family")

AGENT = rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
SAMPLE_RATE = 24000
LISTEN_RATE = 16000
TICK = 0.05

EMPTY_SECONDS = 20  # everyone has gone. They may only have lost the connection
ONE_LANGUAGE_SECONDS = 120  # then its place is free for other calls. It can come back
TOKEN_LASTS = 130  # as in api/family.py, and a little more
LEAVES_WITHIN = 12  # for an AI that was here before
BEGINS_WITHIN = 60  # or it never will
AT_MOST_SECONDS = (family.MINUTES + 4) * 60 + 30  # whatever happens, within the API's `AI_MINUTES`
AFTER_THE_CALL = (60, 120)  # seconds for what Prism hasn't read
CLOSE_SECONDS = 2
GREETS_WITHIN = 15  # for our track to be there
PAGE_SECONDS = 0.4  # from the first page that listens to the last one

# Speaking. In each language they are heard one after another, in the order in which they spoke: two
# made-up voices at once are harder to follow than two people.
BETWEEN = 0.25  # seconds from one voice to the next, so that nobody takes two sentences for one
TOO_LATE = 10.0  # seconds. Then it stays written, or they would fall further and further behind
HURRIES_FROM = 2.5  # seconds of speech that wait already
HURRIED = 1.2  # times the usual pace
LETTERS_A_SECOND = 14
CAPTIONS_SECONDS = 20  # that the page says so, after the last sentence that was only written

BUFFERED = (
    0.15  # seconds of a sentence that have to be there before it begins, so that it doesn't stutter
)

# We begin to translate before Saaras says that they have finished: a sentence that has ended while they
# go on, and what it has written so far when they pause, because it waits for half a second then.
# Nothing of it is spoken or shown before Saaras has said for good that these were the words: a spoken
# word can't be taken back.
# If Saaras writes slowly, its final words come before both have passed, and no request is wasted.
QUIET_FOR = 0.3  # seconds
QUIET = 0.1  # of the loudest a moment ago
SETTLED_FOR = 0.25  # seconds in which Saaras has written nothing else
SENTENCE_AT_LEAST = 30  # letters. A shorter one is translated together with what follows
REST_AT_LEAST = 25  # letters behind it. "Not three" alone would be nonsense
AHEAD_AT_MOST = 2  # times in one utterance, because each is a request to 105B

ECHO_AFTER = 0.6  # seconds until the last of it has come from their loudspeaker and back

# Trouble
MAX_FAILURES = 3  # sentences in a row in which no model answered
SLOT_SECONDS = 6  # to wait for a free request. Meanwhile what they say is put together
WORKS_AFTER = 1.5  # seconds without a refusal
CHAT_TO_SPARE = 8  # requests that are left before one is spent on a second try
AHEAD_KEEPS = 12  # and before one is spent on what may still go on
TRIES_AGAIN_AFTER = 8  # seconds of a pause
PAUSES_AT_MOST = 180
ASKS_AGAIN = 2  # times in a row. A third time wouldn't help them
SAME_LINE_AFTER = 10  # seconds before "I couldn't translate that" is said again to someone
SAME_HELP_AFTER = 60  # seconds before 112 is said again because of the same person
WAITS = (1, 2, 4, 8)  # seconds between tries to listen

# People pause in the middle of a sentence, and Saaras ends it there. In a test "Take two tablets after
# dinner," and "not three" were translated apart, and the second half became nonsense. So if someone goes
# on talking at once, the two go together, unless there is enough already to make sense alone.
JOINS_BELOW = 80  # letters
JOINS_FOR = 4  # seconds


@dataclass(eq=False)
class Played:
    """Something that came from someone's loudspeaker."""

    text: str
    began: float
    ended: float | None = None  # it goes on

    def is_in(self, since: float, now: float) -> bool:
        """Whether what began at `since` can be its echo. Whoever answers "Okay" to "Okay" waits for
        its end."""
        return self.began <= since <= (self.ended or now) + ECHO_AFTER


class Sound:
    """A sentence that Sarvam is speaking. It can be heard from its first piece on, and once more from
    its beginning."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.pieces: list[bytes] = []
        self.is_whole = False
        self.error: Exception | None = None
        self.making: asyncio.Task | None = None
        self._news = asyncio.Event()

    async def make(self, says: AsyncIterator[bytes]) -> None:
        try:
            async for piece in says:
                self.pieces.append(piece)
                self._news.set()
            if not self.pieces:
                raise ValueError("no sound")
            self.is_whole = True
        except Exception as error:  # noqa: BLE001  whoever plays it has to know
            self.error = error
        except asyncio.CancelledError:
            self.error = RuntimeError("not wanted any more")
            raise
        finally:
            self._news.set()

    def cancel(self) -> None:
        if self.making:
            self.making.cancel()

    async def _until(self, count: int) -> bool:
        """Whether there are so many pieces, or all of them. Raises if there will never be."""
        while len(self.pieces) < count and not self.is_whole:
            if self.error:
                raise self.error
            self._news.clear()
            await self._news.wait()
        return len(self.pieces) >= count

    async def begins(self) -> None:
        await self._until(round(BUFFERED / voice.PIECE))

    async def play(self) -> AsyncIterator[rtc.AudioFrame]:
        at = 0
        while await self._until(at + 1):
            yield _frame(self.pieces[at])
            at += 1


@dataclass(eq=False)
class Attempt:
    """A sentence on its way into all the other languages."""

    said: str
    targets: list[Language]
    is_sure: bool  # Saaras has said for good that these are the words
    is_first: bool = False  # they went on after it
    work: asyncio.Task[translator.Told] = field(init=False)
    checked: dict[Language, str] = field(default_factory=dict)  # they wait for that
    sounds: dict[Language, Sound] = field(default_factory=dict)

    def drop(self) -> None:
        for one in (self.work, *self.sounds.values()):
            one.cancel()


@dataclass(eq=False)
class Voice:
    """One track of ours."""

    source: rtc.AudioSource
    track: rtc.LocalTrackPublication


@dataclass(eq=False)
class Member:
    """Someone in the call."""

    identity: str
    name: str
    language: Language
    speaker: str  # the stock voice in which the others hear them
    here: bool = True
    greeted: bool = False  # they were told that an AI hears them. Only then are they translated
    deaf: bool = False  # we can't hear them at the moment
    levels: Levels = field(default_factory=Levels)
    played: deque[Played] = field(default_factory=lambda: deque(maxlen=8))
    said: list[str] = field(default_factory=list)  # not translated yet
    begun: list[float] = field(
        default_factory=list
    )  # when they began what Saaras hasn't written yet
    spoke: asyncio.Event = field(default_factory=asyncio.Event)
    listening: asyncio.Task | None = None
    translating: asyncio.Task | None = None
    # What Saaras has written of the sentence that goes on, and when it last wrote something else.
    so_far: str = ""
    so_far_at: float = 0
    loudest: float = 0
    quiet_since: float | None = None
    ahead: Attempt | None = None
    aheads: int = 0  # in this utterance
    asked_again: int = 0  # times in a row
    helped: float = 0


@dataclass(eq=False)
class Sentence:
    by: Member
    id: str  # of its line on the screens
    text: str
    at: float
    sound: Sound


@dataclass(eq=False)
class Lane:
    """What the people with one language hear, one thing at a time."""

    language: Language
    voice: Voice | None = None
    waiting: deque[Sentence] = field(default_factory=deque)
    playing: asyncio.Lock = field(default_factory=asyncio.Lock)
    line: int = 0  # which fixed line is wanted: a newer one cuts it short, and any one a sentence
    lines: int = 0  # how many are playing or waiting to
    told_missed: float = 0
    greeting: asyncio.Task | None = None


def _frame(piece: bytes) -> rtc.AudioFrame:
    return rtc.AudioFrame(piece, SAMPLE_RATE, 1, len(piece) // 2)


class FamilyCall:
    def __init__(self, ctx: JobContext, record: calls.FamilyCall) -> None:
        self.ctx, self.record = ctx, record
        self.meter = usage.begin(Feature.FAMILY_CALL)  # before anything that asks Sarvam
        self.meter.count_for(record.host)
        self.sarvam = voice.client()
        self.members: dict[str, Member] = {}  # also those who have gone, in case they come back
        self.removed: dict[str, float] = {}  # when somebody was taken out
        self.lanes: dict[Language, Lane] = {}
        self.left_out: dict[Language, int] = {}  # sentences they could only read
        self.chat = Budget(family.CHAT_A_MINUTE)
        self.prism = Budget(family.PRISM_A_MINUTE)
        self.speech = Budget(family.SPEECH_A_MINUTE)
        self.clips = Clips({})
        self.status = FamilyStatus(ai=True, until=time.time() + family.MINUTES * 60 + 5 * 60)
        self.published: FamilyStatus | None = None
        self.publishing = asyncio.Lock()
        self.arranging = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()
        self.saves: set[asyncio.Task] = set()  # these go on after the call
        self.over = asyncio.Event()
        self.leaving = False
        self.failures = 0
        self.began = self.empty_since = time.monotonic()
        self.one_language_since: float | None = None
        self.many_since: float | None = None
        self.paused_since: float | None = None
        self.tries_at = 0.0  # in a pause
        self.captions_until = 0.0
        self.prepared: set[Language] = set()
        self.preparing = asyncio.Lock()
        self.warned = False
        self.arranges_at = 0.0
        self.alerted: set[str] = set()

    @cached_property
    def unread(self) -> Unread:
        return Unread(self.sarvam, Language.HINDI, self._looked, self._read_late)

    @property
    def here(self) -> list[Member]:
        return [one for one in self.members.values() if one.here]

    @property
    def languages(self) -> set[Language]:
        return {one.language for one in self.here}

    def _run(
        self, work: Coroutine, tasks: set[asyncio.Task] | None = None, *, may_fail: bool = False
    ) -> asyncio.Task:
        """`may_fail`: whoever waits for it sees the error."""
        kept = self.tasks if tasks is None else tasks
        task = asyncio.create_task(work)
        kept.add(task)

        def done(ended: asyncio.Task) -> None:
            kept.discard(ended)
            # The kind only. Its text could hold what someone said.
            if not ended.cancelled() and (error := ended.exception()) and not may_fail:
                logger.error("a part of the family call broke (%s)", type(error).__name__)

        task.add_done_callback(done)
        return task

    # --- the whole call

    async def run(self) -> None:
        room = self.ctx.room
        room.on("participant_connected", self._came)
        room.on("participant_disconnected", self._went)
        room.on("participant_attributes_changed", lambda _changed, who: self._changed(who))
        room.on("track_published", lambda publication, who: self._arrange())
        room.on("track_subscribed", self._on_track)
        room.on("data_received", self._on_data)
        room.on("disconnected", lambda *_: self.over.set())
        try:
            async with asyncio.timeout(AT_MOST_SECONDS):
                # Nobody is heard before `_arrange` says so.
                await self.ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
                if await self._is_second():
                    logger.warning("another AI was first")
                    self.status = self.published = FamilyStatus()  # that one says how it is
                    return
                for who in list(room.remote_participants.values()):
                    self._came(who)
                self._run(self._watch())
                await self.over.wait()
        except Exception as error:  # noqa: BLE001  whatever it was, the job must end
            logger.error("the family call broke (%s)", type(error).__name__)
            self._count_fault()
        finally:
            self.leaving = True
            self.over.set()
            await self._close()
            if self.status.ai:
                self.status = FamilyStatus(note=FamilyNote.FAILED, help=self.status.help)
                await self._publish()
            self.ctx.shutdown(reason="the family call is over for the AI")

    async def _is_second(self) -> bool:
        """The one before may be on its way out."""
        there = self.ctx.room.remote_participants
        until = time.monotonic() + LEAVES_WITHIN
        while any(who.kind == AGENT for who in there.values()):
            if time.monotonic() > until:
                return True
            await asyncio.sleep(TICK)
        return False

    async def _watch(self) -> None:
        while not self.leaving:
            await asyncio.sleep(TICK * 4)
            try:
                self._look_at_the_clock(time.monotonic())
            except Exception as error:  # noqa: BLE001
                logger.error("the clock of a family call broke (%s)", type(error).__name__)

    def _look_at_the_clock(self, now: float) -> None:
        lasts = family.MINUTES * 60 + (family.IN_AN_EMERGENCY if self.status.help else 0)
        if not self.here:
            if now - self.empty_since > EMPTY_SECONDS:
                self._leave(FamilyNote.EMPTY)
        elif self.one_language_since and now - self.one_language_since > ONE_LANGUAGE_SECONDS:
            self._leave(FamilyNote.ONE_LANGUAGE)
        elif now - self.began > lasts:
            self._leave(FamilyNote.REST)
        elif self.paused_since and now - self.paused_since > PAUSES_AT_MOST:
            self._leave(FamilyNote.FAILED)
        elif self.many_since and any(not one.greeted for one in self.here):
            if now - self.many_since > BEGINS_WITHIN and not any(one.greeted for one in self.here):
                self._leave(FamilyNote.FAILED)
            elif now > self.arranges_at:  # a line couldn't be spoken. It may work now
                self.arranges_at = now + 5
                self._greet_who_is_new()
        if not self.warned and now - self.began > lasts - family.WARNS_BEFORE and not self.leaving:
            self.warned = True
            self._run(self._say_to_all(Says.SOON))
        if self.status.note == FamilyNote.CAPTIONS and now > self.captions_until:
            self._set(note=None)

    def _leave(self, note: FamilyNote) -> None:
        """The AI goes. The people stay, and hear each other directly from this moment."""
        if self.leaving:
            return
        self.leaving = True
        logger.info("the AI leaves a family call: %s", note)
        if note is FamilyNote.FAILED:
            self._count_fault()
        self._run(self._go(note), self.saves)

    async def _go(self, note: FamilyNote) -> None:
        try:
            self._hear_nobody()
            self.status = FamilyStatus(note=note, help=self.status.help)
            await self._publish()
            if note not in (FamilyNote.EMPTY, FamilyNote.ONE_LANGUAGE):
                await self._say_to_all(Says.STOPS, waits=False)
        finally:
            self.over.set()

    def _hear_nobody(self) -> None:
        for person in self.ctx.room.remote_participants.values():
            for publication in person.track_publications.values():
                publication.set_subscribed(False)
        for member in self.members.values():
            if member.listening:
                member.listening.cancel()

    async def _close(self) -> None:
        self._hear_nobody()
        tasks = [one for one in self.tasks if one is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=CLOSE_SECONDS)
        voices = [lane.voice for lane in self.lanes.values() if lane.voice]
        closing = [asyncio.create_task(one.source.aclose()) for one in voices]
        if closing:
            await asyncio.wait(closing, timeout=CLOSE_SECONDS)

    # --- after the AI has left the room: `agent.after_call`

    async def finish(self) -> None:
        """What nobody has read yet may be an emergency, and then the host hears of it. What the call
        cost comes last."""
        minutes = (time.monotonic() - self.began) / 60
        self.meter.add(Service.LIVEKIT, {Unit.MINUTES: minutes})
        try:
            await self._finish()
        finally:
            await usage.save(self.meter)

    async def _finish(self) -> None:
        if self.unread.turns:
            await self.unread.read_the_rest(*AFTER_THE_CALL)
            if any(turn.leaves_doubt for turn in self.unread.turns):
                self._count_fault()
        if self.saves:
            await asyncio.wait(self.saves)

    def _count_fault(self) -> None:
        self._run(faults.note(faults.Fault.CALL), self.saves)

    # --- the room

    def _set(self, **changed: object) -> None:
        if not self.leaving:
            self.status = replace(self.status, **changed)
            self._run(self._publish())

    async def _publish(self) -> None:
        """Never raises: the people come first."""
        async with self.publishing:
            while self.published != self.status:
                status = self.status
                room = self.ctx.job.room.name
                wanted = api.UpdateRoomMetadataRequest(room=room, metadata=status.dump())
                try:
                    update = self.ctx.api.room.update_room_metadata(wanted)
                    await asyncio.wait_for(update, timeout=2)
                    self.published = status
                except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
                    logger.warning("the status hit %s", type(error).__name__)
                    if self.over.is_set():
                        return
                    await asyncio.sleep(0.5)

    async def _send(self, message: dict, to: list[Member]) -> None:
        if not to:
            return
        try:
            await self.ctx.room.local_participant.publish_data(
                json.dumps(message, ensure_ascii=False),
                destination_identities=[one.identity for one in to],
                topic=FAMILY_TOPIC,
            )
        except Exception as error:  # noqa: BLE001  the voice is what counts
            logger.warning("a line on the screens hit %s", type(error).__name__)

    def _on_data(self, packet: rtc.DataPacket) -> None:
        who = packet.participant and self.members.get(packet.participant.identity)
        if not who or packet.topic != FAMILY_TOPIC or len(packet.data) > 1000:
            return
        try:
            kind = json.loads(packet.data)["kind"]
        except (ValueError, TypeError, KeyError):
            return
        if kind == "stop":
            self._leave(FamilyNote.STOPPED)

    def _free_voice(self) -> str:
        """One that nobody in the call has. If someone comes back, they keep theirs."""
        used = [one.speaker for one in self.here]
        return min(voice.FAMILY_VOICES, key=used.count)

    @staticmethod
    def _language_of(who: rtc.RemoteParticipant) -> Language | None:
        value = who.attributes.get("language")
        return Language(value) if value in set(Language) else None

    def _came(self, who: rtc.RemoteParticipant) -> None:
        if who.kind == AGENT or self.leaving:
            return
        if time.monotonic() - self.removed.get(who.identity, -TOKEN_LASTS) < TOKEN_LASTS:
            # LiveKit still takes the token of someone whom the host took out. Later on, only one from
            # our API can have let them in: they went only because it was full.
            self._run(self._remove(who.identity))
            return
        if (language := self._language_of(who)) is None:
            return
        member = self.members.get(who.identity)
        if member is None:
            speaker = self._free_voice()
            member = Member(who.identity, who.name, language, speaker)
            self.members[who.identity] = member
        member.here, member.name = True, who.name
        if member.language is not language:
            member.language = language
        self._arrange()

    async def _remove(self, identity: str) -> None:
        room = self.ctx.job.room.name
        wanted = api.RoomParticipantIdentity(room=room, identity=identity)
        await self.ctx.api.room.remove_participant(wanted)

    def _went(self, who: rtc.RemoteParticipant) -> None:
        if who.disconnect_reason == rtc.DisconnectReason.PARTICIPANT_REMOVED:
            self.removed[who.identity] = time.monotonic()
        if member := self.members.get(who.identity):
            member.here = False
            member.deaf = True  # if they come back, everyone hears them until we do
            self._drop_ahead(member)
            self._arrange()

    def _changed(self, who: rtc.RemoteParticipant) -> None:
        member, language = self.members.get(who.identity), self._language_of(who)
        if member is None or not member.here:
            self._came(who)
        elif language and language is not member.language:
            member.language = language
            self._drop_ahead(member)
            if member.listening:  # from now on it is heard as the new one
                member.listening.cancel()
                member.listening = None
                member.deaf = True
            for publication in who.track_publications.values():
                if publication.track:
                    self._on_track(publication.track, publication, who)
            self._arrange()

    def _arrange(self) -> None:
        """Who is heard, greeted and spoken for depends only on who is here now."""
        if self.leaving:
            return
        now, many = time.monotonic(), family.needs_ai(self.languages)
        if self.here:
            self.empty_since = now
        self.many_since = (self.many_since or now) if many else None
        self.one_language_since = None if many or not self.here else self.one_language_since or now
        for person in self.ctx.room.remote_participants.values():
            if person.identity in self.members:
                for publication in person.track_publications.values():
                    # With one language there is nothing to translate, so nobody is heard at all.
                    if publication.subscribed != many:
                        publication.set_subscribed(many)
        if many:
            for member in self.here:
                self._make_lines(member.language, first=True)
                self._prepare(member.language)
                if member.translating is None or member.translating.done():
                    member.translating = self._run(self._translate_what_is_said(member))
            self._greet_who_is_new()
        self._run(self._arrange_voices())
        self._say_how_it_is()

    def _prepare(self, language: Language) -> None:
        if language not in self.prepared:
            self.prepared.add(language)
            self._run(self._put_together(language))

    async def _put_together(self, language: Language) -> None:
        """The word lists that translations are checked with. One language at a time, beside the sound."""
        async with self.preparing:
            await asyncio.to_thread(facts.prepare, language)

    def _say_how_it_is(self) -> None:
        direct = tuple(sorted(one.identity for one in self.here if not one.greeted or one.deaf))
        if self.one_language_since or not self.here:
            self._set(state=FamilyState.TOGETHER_ONLY, note=FamilyNote.ONE_LANGUAGE)
        elif self.paused_since:
            self._set(state=FamilyState.TOGETHER_ONLY, note=FamilyNote.BREAK)
        elif family.needs_ai(one.language for one in self.here if one.greeted):
            kept = FamilyNote.CAPTIONS if time.monotonic() < self.captions_until else None
            self._set(state=FamilyState.TALKING, note=kept, direct=direct)
        else:
            self._set(state=FamilyState.TOGETHER_ONLY, note=None)

    # --- our tracks

    async def _publish_voice(self, name: str) -> Voice:
        source = rtc.AudioSource(SAMPLE_RATE, 1)
        track = rtc.LocalAudioTrack.create_audio_track(name, source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        published = await self.ctx.room.local_participant.publish_track(track, options)
        return Voice(source, published)

    async def _unpublish(self, old: Voice) -> None:
        old.source.clear_queue()
        await self.ctx.room.local_participant.unpublish_track(old.track.sid)
        await old.source.aclose()

    async def _arrange_voices(self) -> None:
        """One track for each language that is spoken here."""
        async with self.arranging:
            languages = self.languages if family.needs_ai(self.languages) else set()

            async def begin(language: Language) -> None:
                lane = self._lane(language)
                lane.voice = await self._publish_voice(language_track(language))

            async def end(lane: Lane) -> None:
                old, lane.voice = lane.voice, None
                await self._unpublish(old)

            has = {language for language, lane in self.lanes.items() if lane.voice}
            work: list[Awaitable] = [end(self.lanes[one]) for one in has - languages]
            work += [begin(one) for one in sorted(languages - has)]
            for error in await asyncio.gather(*work, return_exceptions=True):
                if isinstance(error, Exception):
                    logger.warning("a track hit %s", type(error).__name__)

    # --- fixed lines

    def _make_lines(self, language: Language, *, first: bool) -> None:
        """What nobody may be translated without comes first, for all languages. The rest is made once
        someone has heard the hello."""
        texts = lines(language)
        for key in FIRST if first else texts:
            if (language, key) not in self.clips.known:
                clip = partial(self._clip, texts[key], language, urgent=first)
                self.clips.change((language, key), clip)

    async def _clip(self, text: str, language: Language, *, urgent: bool) -> voice.Clip:
        """The lines that can wait leave most of the requests to what people say."""
        path = voice.bulbul_path(voice.COMPANION_VOICE[language], language, text)
        while not path.exists() and not self.speech.take(keep=0 if urgent else 60):
            await asyncio.sleep(1)
        return await voice.companion_clip(self.sarvam, text, language)

    def _greet_who_is_new(self) -> None:
        for language in {one.language for one in self.here if not one.greeted}:
            lane = self._lane(language)
            if lane.greeting is None or lane.greeting.done():
                lane.greeting = self._run(self._greet(lane))

    async def _greet(self, lane: Lane) -> None:
        """They agreed on their page. Here the AI says once more, in their language, that it is one and
        that it hears them. What they say until then is only checked for danger, and everyone hears
        their own voice."""
        for key in FIRST:
            while (lane.language, key) not in self.clips.ready:  # eleven languages take a while
                try:
                    await self.clips.get((lane.language, key))
                except NoClip:
                    await asyncio.sleep(1)
        while new := [one for one in self._who_speaks(lane.language) if not one.greeted]:
            if len(new) == len(self._who_speaks(lane.language)):
                got_it = await self._greet_together(lane, new)
            else:  # the others have heard it, so only those who came in later hear it now
                each = (self._greet_alone(lane.language, one) for one in new)
                got_it = [one for one in await asyncio.gather(*each) if one]
            for one in got_it:
                one.greeted = True
                one.said.clear()
            self._say_how_it_is()
            if got_it:
                self._make_lines(lane.language, first=False)
            else:  # 112 cut it short, or nobody took the track
                await asyncio.sleep(1)

    async def _greet_together(self, lane: Lane, new: list[Member]) -> list[Member]:
        async with asyncio.timeout(GREETS_WITHIN):
            while lane.voice is None:
                await asyncio.sleep(TICK)
        await self._is_taken(lane.voice)
        return new if await self._say(lane, Says.HELLO) else []

    async def _greet_alone(self, language: Language, member: Member) -> Member | None:
        private = await self._publish_voice(greeting_track(member.identity))
        try:
            await self._is_taken(private)
            clip = await self.clips.get((language, Says.HELLO))
            done = await self._play(private, clip, [member], lambda: member.here)
            return member if done else None
        finally:
            await self._unpublish(private)

    async def _is_taken(self, track: Voice) -> None:
        """Until a page listens to it, or the first words would be lost."""
        try:
            await asyncio.wait_for(track.track.wait_for_subscription(), timeout=5)
        except TimeoutError:
            logger.warning("nobody's page took the AI's voice")
        await asyncio.sleep(PAGE_SECONDS)

    async def _play(
        self,
        to: Voice,
        clip: voice.Clip,
        listeners: list[Member],
        go_on: Callable[[], bool],
    ) -> bool:
        """Whether they got all of it."""
        with self._is_heard(listeners, clip.text):
            async for frame in audio_frames_from_file(str(clip.path), sample_rate=SAMPLE_RATE):
                if not go_on():
                    to.source.clear_queue()
                    return False
                await to.source.capture_frame(frame)
            await to.source.wait_for_playout()
        return True

    @staticmethod
    @contextlib.contextmanager
    def _is_heard(listeners: list[Member], text: str) -> Iterator[None]:
        """So that we know it again if a microphone picks it up."""
        played = Played(text, time.monotonic())
        for one in listeners:
            one.played.append(played)
        try:
            yield
        finally:
            played.ended = time.monotonic()

    def _who_speaks(self, language: Language) -> list[Member]:
        return [one for one in self.here if one.language is language]

    async def _say(self, lane: Lane, what: Says) -> bool:
        """To everyone with one language, instead of whatever they are hearing. Whether they got all of
        it. Never raises."""
        lane.line += 1
        line = lane.line
        lane.lines += 1
        try:
            clip = await self.clips.get((lane.language, what))
            async with lane.playing:
                if lane.voice and line == lane.line:
                    listeners = self._who_speaks(lane.language)
                    return await self._play(lane.voice, clip, listeners, lambda: line == lane.line)
        except (NoClip, RuntimeError) as error:
            logger.warning("a fixed line hit %s", type(error).__name__)
        finally:
            lane.lines -= 1
        return False

    async def _say_to_all(self, what: Says, *, waits: bool = True) -> None:
        """`waits`: also for a line that isn't made yet. Not when the AI has to go."""
        those = [
            lane
            for language, lane in self.lanes.items()
            if lane.voice and (waits or (language, what) in self.clips.ready)
        ]
        saying = [asyncio.create_task(self._say(lane, what)) for lane in those]
        if saying:
            _, late = await asyncio.wait(saying, timeout=25)
            for task in late:
                task.cancel()

    # --- hearing

    def _on_track(self, track: rtc.Track, _publication, who: rtc.RemoteParticipant) -> None:
        member = self.members.get(who.identity)
        if member is None or track.kind != rtc.TrackKind.KIND_AUDIO or self.leaving:
            return
        if member.listening:
            member.listening.cancel()
        member.listening = self._run(self._listen(member, track))

    async def _listen(self, member: Member, track: rtc.Track) -> None:
        """For as long as there is a track. If Saaras fails, the others hear their own voice until it
        works again."""
        failed = 0
        while not self.leaving:
            began = time.monotonic()
            hearing = models.STTRealtime(
                model="saaras:v4",
                language=live_code(member.language),
                mode="codemix",
                stream_type="fast",
                vad_min_silence_ms=interpreter.END_OF_TURN_MS,
            )
            count(self.meter, hearing)
            try:
                await self._hear(member, hearing, track)
                return
            except (APIError, RuntimeError) as error:
                logger.warning("listening to one of a family failed (%s)", type(error).__name__)
            finally:
                closing = asyncio.create_task(hearing.aclose())
                self.saves.add(closing)
                closing.add_done_callback(self.saves.discard)
            failed = 1 if time.monotonic() - began > 60 else failed + 1
            self._is_deaf(member, True)
            await asyncio.sleep(WAITS[min(failed, len(WAITS)) - 1])

    def _is_deaf(self, member: Member, deaf: bool) -> None:
        if member.deaf is not deaf:
            member.deaf = deaf
            self._say_how_it_is()

    async def _hear(self, member: Member, hearing: stt.STT, track: rtc.Track) -> None:
        audio = rtc.AudioStream(track, sample_rate=LISTEN_RATE, num_channels=1)
        gate, began = Gate(), time.monotonic()
        # Saaras says nothing until they speak. A refusal comes much sooner than this.
        works = asyncio.get_running_loop().call_later(WORKS_AFTER, self._is_deaf, member, False)
        try:
            async with hearing.stream() as heard:

                async def feed() -> None:
                    async for event in audio:
                        loud = loudness(event.frame)
                        member.levels.heard(loud)
                        self._may_go_ahead(member, loud)
                        for frame in gate.through(event.frame, loud):
                            heard.push_frame(frame)
                    # They hung up. Saaras needs silence to end their last sentence.
                    heard.push_frame(rtc.AudioFrame.create(LISTEN_RATE, 1, LISTEN_RATE))
                    heard.end_input()

                feeding = asyncio.create_task(feed())
                try:
                    async for event in heard:
                        self._is_deaf(member, False)
                        if event.type is stt.SpeechEventType.START_OF_SPEECH:
                            began = time.monotonic()
                            member.begun.append(began)
                            member.so_far, member.aheads = "", 0
                        elif event.type is stt.SpeechEventType.INTERIM_TRANSCRIPT:
                            self._hears_so_far(member, event.alternatives[0].text.strip())
                        elif event.type is stt.SpeechEventType.FINAL_TRANSCRIPT:
                            # They may have gone on before the first part was written.
                            member.begun = member.begun[1:]
                            said = event.alternatives[0].text.strip()
                            member.so_far = ""
                            ended = time.monotonic() - interpreter.END_OF_TURN_MS / 1000
                            self._heard(member, said, began, ended)
                            began = time.monotonic()
                finally:
                    feeding.cancel()
        finally:
            works.cancel()
            member.begun.clear()
            member.so_far = ""
            await audio.aclose()

    def _heard(self, member: Member, said: str, start: float, end: float) -> None:
        if not said:
            return
        now = time.monotonic()
        echoes = [(one.text, now) for one in member.played if one.is_in(start, now)]
        if interpreter.is_echo(said, echoes, now):
            logger.info("heard ourselves, ignored")
            self._drop_ahead(member)
            return
        self._run(self._check(member, said), self.saves)  # safety first, whatever we are doing
        if any(is_from(member.levels, one.levels, start, end) for one in self._others(member)):
            logger.info("heard somebody else at this microphone, ignored")
            self._drop_ahead(member)
            return
        if member.greeted and not self.leaving:
            member.said.append(said)
            member.spoke.set()

    def _others(self, member: Member) -> list[Member]:
        return [one for one in self.here if one is not member]

    # --- a stop, and an emergency. From everyone

    async def _check(self, member: Member, said: str) -> None:
        self.prism.count()
        heard = await translator.understand(self.sarvam, said, member.language)
        if heard.failed:
            turn = Turn(State.TRANSLATING, said, "", language=member.language, who=member)
            self.unread.add(turn)
        else:
            self.unread.prism_answers()
            self._act(member, heard.emergency, heard.stop)

    def _looked(self, turn: Turn, found: safety.Found) -> None:
        self._act(turn.who, found.emergency, found.stop)

    def _read_late(self, turn: Turn, reading: prism.Reading) -> None:
        self._act(turn.who, reading.event is Event.EMERGENCY, reading.stops)

    def _act(self, member: Member, emergency: bool, stop: bool) -> None:
        """In an emergency the AI stays: they need each other's words most then. A stop alone sends it
        away. Who said it is kept nowhere, because it can only mean this one call."""
        if emergency:
            self._help(member)
        elif stop:
            self._leave(FamilyNote.STOPPED)

    def _help(self, member: Member) -> None:
        if member.identity not in self.alerted:
            self.alerted.add(member.identity)
            self._run(self._tell_the_host(member), self.saves)
        now = time.monotonic()
        if self.leaving or (member.helped and now - member.helped < SAME_HELP_AFTER):
            return
        member.helped = now
        self._set(help=member.identity)
        self._run(self._say_112(member))

    async def _say_112(self, member: Member) -> None:
        await asyncio.gather(
            self._send({"kind": "help", "from": member.identity}, self.here),
            self._say_to_all(Says.EMERGENCY),
        )

    async def _tell_the_host(self, member: Member) -> None:
        """They may have left the call. Only who, never what was said."""
        try:
            name = clean_name(member.name)  # it will stand on a locked screen
        except ValueError:
            name = ""
        note = notify.Note(
            notify.Kind.EMERGENCY, call_id=str(self.record.id), name=name, page="/family"
        )
        await notify.tell(self.record.host, note)

    # --- translating

    def _hears_so_far(self, member: Member, said: str) -> None:
        if said == member.so_far:
            return
        member.so_far, member.so_far_at = said, time.monotonic()
        found = interpreter.first_sentence(said, SENTENCE_AT_LEAST, REST_AT_LEAST)
        if found and not member.said and not (member.ahead and member.ahead.is_first):
            self._go_ahead(member, found[0], is_first=True)

    def _may_go_ahead(self, member: Member, loud: float) -> None:
        """For each bit of their sound. Whether they have stopped for a moment, and Saaras has written
        down all of it."""
        now = time.monotonic()
        member.loudest = max(loud, member.loudest * 0.998)
        if loud > QUIET * member.loudest:
            member.quiet_since = None
            return
        member.quiet_since = member.quiet_since or now
        if (
            member.so_far
            and now - member.quiet_since >= QUIET_FOR
            and now - member.so_far_at >= SETTLED_FOR
        ):
            self._go_ahead(member, " ".join([*member.said, member.so_far]))

    def _go_ahead(self, member: Member, said: str, *, is_first: bool = False) -> None:
        now, targets = time.monotonic(), self._targets(member)
        if member.ahead:
            same = member.ahead.said == said or (member.ahead.is_first and not is_first)
            if same and member.ahead.targets == targets:
                return
            self._drop_ahead(member)
        may = member.greeted and not self.leaving and not self.paused_since and targets
        if not may or member.aheads >= AHEAD_AT_MOST:
            return
        since = member.begun[0] if member.begun else now
        echoes = [(one.text, now) for one in member.played if one.is_in(since, now)]
        if interpreter.is_echo(member.so_far, echoes, now) or not self.chat.take(keep=AHEAD_KEEPS):
            return
        member.aheads += 1
        member.ahead = self._begin(member, said, targets, is_sure=False)
        member.ahead.is_first = is_first

    @staticmethod
    def _drop_ahead(member: Member) -> None:
        if member.ahead:
            member.ahead.drop()
            member.ahead = None

    def _targets(self, member: Member) -> list[Language]:
        return sorted(self.languages - {member.language})

    def _begin(
        self, member: Member, said: str, targets: list[Language], *, is_sure: bool
    ) -> Attempt:
        attempt = Attempt(said, targets, is_sure)

        def checked(texts: dict[Language, str]) -> None:
            if attempt.is_sure:
                self._begin_to_speak(member, attempt, texts)
            else:
                attempt.checked |= texts

        attempt.work = self._run(
            translator.for_all(
                self.sarvam,
                member.language,
                targets,
                said,
                self._may_check,
                checked,
                lambda: self.chat.take(keep=CHAT_TO_SPARE),
            )
        )
        return attempt

    def _fits(self, member: Member, said: str, targets: list[Language]) -> bool:
        """Whether what was begun during their pause is what they said."""
        ahead = member.ahead
        return (
            ahead is not None
            and ahead.targets == targets
            and interpreter.same_words(ahead.said, said)
        )

    def _first_of(self, member: Member, said: str) -> tuple[str, str] | None:
        """The sentence that was begun while they still spoke, and what they said after it."""
        if not (member.ahead and member.ahead.is_first):
            return None
        found = interpreter.first_sentence(said, SENTENCE_AT_LEAST, REST_AT_LEAST)
        return found if found and interpreter.same_words(found[0], member.ahead.said) else None

    def _take_ahead(self, member: Member) -> Attempt:
        """Now it may be spoken."""
        attempt, member.ahead = member.ahead, None
        attempt.is_sure = True
        texts, attempt.checked = attempt.checked, {}
        if texts:
            self._begin_to_speak(member, attempt, texts)
        return attempt

    def _begin_to_speak(self, member: Member, attempt: Attempt, texts: dict[Language, str]) -> None:
        """If the first translation was refused, a second one takes its place, and nobody may hear the
        first, also if there is no speech left for the second."""
        for language in texts:
            if old := attempt.sounds.pop(language, None):
                old.cancel()
        attempt.sounds |= self._make_sounds(member, texts)

    async def _translate_what_is_said(self, member: Member) -> None:
        while not self.leaving:
            await member.spoke.wait()
            member.spoke.clear()
            try:
                await self._translate(member)
            except Exception as error:  # noqa: BLE001  the next sentence must get its chance
                logger.error("translating for a family broke (%s)", type(error).__name__)

    async def _translate(self, member: Member) -> None:
        targets = self._targets(member)
        may_try = not self.paused_since or time.monotonic() >= self.tries_at
        await self._until_it_is_whole(member)
        whole = " ".join(member.said)
        begun = self._fits(member, whole, targets) or self._first_of(member, whole) is not None
        got_one = bool(targets) and may_try and (begun or await self._wait_for_a_request())
        # They may have gone on meanwhile, and the ones that waited go together.
        parts, spoken = member.said.copy(), time.monotonic()
        said = " ".join(parts)
        member.said.clear()
        if not said:
            return
        if got_one and (found := self._first_of(member, said)):
            said, rest = found  # its translation is ready, or nearly so
            parts = [said]
            member.said.append(rest)
            member.spoke.set()
        told, sounds = translator.Told({}, answered=False), {}
        if got_one:
            fits = self._fits(member, said, targets)
            attempt = self._take_ahead(member) if fits else None
            self._drop_ahead(member)
            if attempt is None:
                if begun:  # it would have fitted a moment ago, so no request was taken for this
                    self.chat.count()
                attempt = self._begin(member, said, targets, is_sure=True)
            found = await self._try(member, attempt)
            if found is None:
                member.said[:0] = parts  # they went on, so it is translated together with the rest
                member.spoke.set()
                return
            told, sounds = found
        line = {
            "kind": "line",
            "id": uuid4().hex[:12],
            "from": member.identity,
            "original": said,
            "original_lang": member.language,
        }
        readers = [one for one in self.here if one.language is member.language]
        await self._send(line | {"lang": member.language, "text": said}, readers)
        if not targets or not may_try:
            return
        for refused in set(sounds.items()) - {(one, sounds.get(one)) for one in told.texts}:
            refused[1].cancel()  # its meaning was wrong, so nobody may hear it
        if self.leaving:
            return
        if not told.answered:
            self.failures += 1
            if self.failures >= MAX_FAILURES or not got_one or self.paused_since:
                self._pause()
        else:
            self.failures = 0
            self._goes_on()
        listeners = {
            language: [one for one in self.here if one.language is language] for language in targets
        }
        self._speak(member, line["id"], told.texts, sounds)
        await asyncio.gather(
            *(
                self._send(line | {"lang": language, "text": told.texts.get(language)}, to)
                for language, to in listeners.items()
            )
        )
        logger.info("%d languages in %.2f s", len(told.texts), time.monotonic() - spoken)
        missed = [
            one for language in targets if language not in told.texts for one in listeners[language]
        ]
        self._after_a_miss(member, missed, sum(map(len, listeners.values())))

    async def _try(
        self, member: Member, attempt: Attempt
    ) -> tuple[translator.Told, dict[Language, Sound]] | None:
        """None if they went on in the meantime, and this alone was too short to make sense."""
        while not attempt.work.done():
            to_spare = len(attempt.said) < JOINS_BELOW and self.chat.left() > CHAT_TO_SPARE
            if to_spare and self._goes_on_talking(member):
                attempt.drop()
                return None
            await asyncio.wait({attempt.work}, timeout=TICK)
        return attempt.work.result(), attempt.sounds

    @staticmethod
    def _goes_on_talking(member: Member) -> bool:
        return any(time.monotonic() - since < JOINS_FOR for since in member.begun)

    async def _until_it_is_whole(self, member: Member) -> None:
        while self._goes_on_talking(member):
            if sum(map(len, member.said)) >= JOINS_BELOW or self.leaving:
                return
            await asyncio.sleep(TICK)

    def _after_a_miss(self, member: Member, missed: list[Member], everyone: int) -> None:
        """If at least half of them can't have it, whoever spoke says it once more. If it is only a
        few, they are told, or a whole family would have to repeat itself for one language."""
        if not missed:
            member.asked_again = 0
            return
        if self.paused_since:
            return
        if 2 * len(missed) >= everyone and member.asked_again < ASKS_AGAIN:
            member.asked_again += 1
            self._run(self._send({"kind": "again", "to": member.identity}, [member]))
            self._run(self._say(self._lane(member.language), Says.AGAIN))
            return
        for language in {one.language for one in missed}:
            self._tell_missed(self._lane(language))

    def _lane(self, language: Language) -> Lane:
        return self.lanes.setdefault(language, Lane(language))

    def _tell_missed(self, lane: Lane) -> None:
        now = time.monotonic()
        if now - lane.told_missed > SAME_LINE_AFTER:
            lane.told_missed = now
            self._run(self._say(lane, Says.MISSED))

    def _may_check(self) -> bool:
        return self.prism.take(keep=family.PRISM_FOR_SAFETY)

    async def _wait_for_a_request(self) -> bool:
        until = time.monotonic() + SLOT_SECONDS
        while not self.chat.take():
            if time.monotonic() >= until:
                return False
            await asyncio.sleep(TICK * 4)
        return True

    def _pause(self) -> None:
        """Everybody hears everybody directly, and is told so. One sentence at a time looks whether it
        works again."""
        now = time.monotonic()
        self.tries_at = now + TRIES_AGAIN_AFTER
        if self.paused_since is None:
            self.paused_since = now
            self._say_how_it_is()
            self._run(self._say_to_all(Says.PAUSE))

    def _goes_on(self) -> None:
        if self.paused_since is not None:
            self.paused_since = None
            self._say_how_it_is()
            self._run(self._say_to_all(Says.BACK))

    # --- speaking

    def _make_sounds(self, member: Member, texts: dict[Language, str]) -> dict[Language, Sound]:
        """As many as Sarvam still allows in this minute. While the meaning is still being checked, so
        that nobody waits for both."""
        counts = {language: len(self._who_speaks(language)) for language in texts}
        counts = {language: count for language, count in counts.items() if count}
        spoken = family.to_speak(counts, self.left_out, self.speech.left())
        sounds = {}
        for language in counts:
            if language not in spoken or not self.speech.take():
                self.left_out[language] = self.left_out.get(language, 0) + 1
                continue
            self.left_out[language] = 0
            waits = sum(len(one.text) for one in self._lane(language).waiting) / LETTERS_A_SECOND
            pace = HURRIED if waits > HURRIES_FROM else 1.0
            sound = sounds[language] = Sound(texts[language])
            says = voice.family_says(
                self.sarvam, texts[language], language, member.speaker, SAMPLE_RATE, pace
            )
            sound.making = self._run(sound.make(says))
        return sounds

    def _speak(
        self,
        member: Member,
        line: str,
        texts: dict[Language, str],
        sounds: dict[Language, Sound],
    ) -> None:
        now = time.monotonic()
        for language, text in texts.items():
            if language not in sounds or sounds[language].text != text:
                self._only_written(now)
                continue
            lane = self._lane(language)
            sentence = Sentence(member, line, text, now, sounds[language])
            lane.waiting.append(sentence)
            self._run(self._say_sentence(lane, sentence))

    def _only_written(self, now: float) -> None:
        self.captions_until = now + CAPTIONS_SECONDS
        if self.status.note is None:
            self._set(note=FamilyNote.CAPTIONS)

    async def _say_sentence(self, lane: Lane, one: Sentence) -> None:
        try:
            try:
                await one.sound.begins()
            except Exception as error:  # noqa: BLE001  Sarvam refused, or sent no sound
                logger.warning("speaking for a family failed (%s)", type(error).__name__)
                self._only_written(time.monotonic())
                self._tell_missed(lane)
                return
            while not self.leaving and not self.paused_since:
                if not await self._my_turn(lane, one):
                    return
                if await self._speak_it(lane, one):
                    return
        finally:
            one.sound.cancel()
            if one in lane.waiting:
                lane.waiting.remove(one)

    async def _my_turn(self, lane: Lane, one: Sentence) -> bool:
        """False if it comes too late to be heard."""
        while not self.leaving and not self.paused_since:
            now = time.monotonic()
            if lane.lines:  # while 112 or another line is said, no sentence gets too old
                one.at += TICK
            elif now - one.at > TOO_LATE:
                self._only_written(now)
                return False
            elif lane.waiting[0] is one and not lane.playing.locked():
                return True
            await asyncio.sleep(TICK)
        return False

    async def _speak_it(self, lane: Lane, one: Sentence) -> bool:
        """False if a fixed line cut it short. Then it is said again from the beginning: half a
        sentence can mean something else. So if the rest of it never comes, they are told."""
        async with lane.playing:
            to = lane.voice
            if to is None:
                return True
            listeners = self._who_speaks(lane.language)
            speaking = {
                "kind": "speaking",
                "from": one.by.identity,
                "lang": lane.language,
                "id": one.id,
            }
            await self._send(speaking | {"on": True}, listeners)
            try:
                with self._is_heard(listeners, one.text):
                    async for frame in one.sound.play():
                        if lane.lines or self.leaving or self.paused_since:
                            to.source.clear_queue()
                            return False
                        await to.source.capture_frame(frame)
                    await to.source.wait_for_playout()
            except Exception as error:  # noqa: BLE001  the sound broke off
                logger.warning("a sentence broke off (%s)", type(error).__name__)
                self._only_written(time.monotonic())
                self._tell_missed(lane)
            finally:
                await self._send(speaking | {"on": False}, listeners)
            await asyncio.sleep(BETWEEN)
            return True


async def family_call(ctx: JobContext) -> FamilyCall | None:
    """None if there is no such call, or no database: then nobody could be told of an emergency."""
    if not family.is_on():
        return None
    try:
        found = await calls.find(UUID(family_call_id(ctx.job.room.name)))
    except (store.StoreError, ValueError) as error:
        logger.error("no family call without its record (%s)", type(error).__name__)
        return None
    return FamilyCall(ctx, found) if found else None
