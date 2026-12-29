"""A stranger's call, answered by the guard. It carries out what core/guard.py decides.

There is no chat model and no agent session: the guard only plays fixed lines, and hears with Saaras.
Every turn is checked as soon as it is there, while the caller may already go on. Nothing that is said is
kept or logged, but for the short message that the caller was told would be passed on.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import aiohttp
from livekit import api, rtc
from livekit.agents import APIError, AutoSubscribe, JobContext, stt
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import sarvam as models

from .. import faults, guarding, usage
from ..core import guard
from ..core.guard import Guard, Line, Move, Outcome, State, Why
from ..core.incoming import language_of
from ..core.interpreter import is_echo
from ..core.language import Language, live_code
from ..core.prices import Feature, Service, Unit
from ..core.words.guard import says
from ..rooms import ANSWER_TOPIC, DECLINE, HOST, RELATIVE, CallStatus
from ..sarvam import guard as checker
from ..sarvam import voice
from ..store import StoreError
from ..stores import guard as calls
from ..stores.guard import GuardCall
from .clips import Clips, NoClip
from .costs import count

logger = logging.getLogger("elefonto.worker")

SAMPLE_RATE = 24000
LISTEN_RATE = 16000
PAUSE_MS = 700  # of silence end a turn
GOES_ON_SECONDS = 4  # at most, that an answer waits for a caller who has begun to speak again
SILENCE_SECONDS = 7
PROMPTS = 2  # "are you still there?"
CALL_SECONDS = 4 * 60
HOLD_AGAIN_SECONDS = 12
LAST_WORDS_SECONDS = 6
LAST_QUIET_SECONDS = 0.5
LINE_SECONDS = 25
BREATH_SECONDS = 0.25  # between two lines
SAVE_TRIES = 4
PUBLISH_SECONDS = 1.5
SWITCHES = 2  # of the language, in one call

# Nobody is answered without these: what it is, 112, a fault and a goodbye.
SPOKEN_FIRST = (Line.HELLO, Line.WHO_AND_WHY, Line.IN_DANGER, Line.TECHNICAL, Line.GOODBYE)


def speaks_now(said: str, before: Language) -> Language:
    """The language of what was heard, by its letters. A word or two in Latin letters say nothing:
    people begin with "Hello" in every language."""
    found = language_of(said, before)
    if found is Language.ENGLISH and len(said.split()) < 3:
        return before
    return found


class StrangerCall:
    never_began = False  # as `agent.after_call` asks

    def __init__(self, ctx: JobContext, call: GuardCall) -> None:
        self.ctx, self.call = ctx, call
        self.meter = usage.begin(Feature.GUARD)
        self.meter.count_for(call.user)
        self.sarvam = voice.client()
        self.guard = Guard()
        self.language = call.language
        self.switches = 0
        self.clips = self.clips_in(self.language)
        self.stt = models.STTRealtime(
            model="saaras:v4",
            language="auto" if call.finds_language else live_code(call.language),
            mode="codemix",
            stream_type="fast",
            vad_min_silence_ms=PAUSE_MS,
        )
        count(self.meter, self.stt)
        self.source = rtc.AudioSource(SAMPLE_RATE, 1)
        self.track: str | None = None
        self.told_ai = asyncio.Event()  # that it is an AI, to the end of the line
        self.speaking = False  # the caller
        self.last_sound = time.monotonic()
        self.prompts = 0
        self.last_said = ""  # our last lines
        self.before = ""  # what the caller said until now
        self.played: deque[tuple[str, float]] = deque(maxlen=6)
        self.voice = asyncio.Lock()
        self.line = 0  # a newer one that is urgent cuts the one before short
        self.last_check: asyncio.Task | None = None
        self.deciding: asyncio.Task | None = None
        self.ringing: asyncio.Task | None = None
        self.tasks: set[asyncio.Task] = set()
        self.saves: set[asyncio.Task] = set()
        self.steps: list[dict] = []
        self.warned = False  # everyone was told of an emergency, during the call
        self.joined: float | None = None
        self.left = False
        self.over = asyncio.Event()  # nobody is there, or the guard has gone

    # --- setup

    def clips_in(self, language: Language) -> Clips:
        def maker(line: Line) -> Callable[[], Awaitable[voice.Clip]]:
            return lambda: voice.companion_clip(self.sarvam, says(line, language), language)

        order = dict.fromkeys((*SPOKEN_FIRST, *Line))
        return Clips({line: maker(line) for line in order})

    async def run(self) -> None:
        try:
            await self.clips.prepare(SPOKEN_FIRST)
        except NoClip:
            await self.give_up()
            return
        self.clips.prepare_rest()
        room = self.ctx.room
        room.on("track_published", self.on_published)
        room.on("track_subscribed", self.on_track)
        room.on("participant_connected", self.on_participant)
        room.on("participant_disconnected", self.on_left)
        room.on("data_received", self.on_data)
        # The parent's microphone is never subscribed to.
        await self.ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
        self.joined = time.monotonic()
        caller = await self.ctx.wait_for_participant(identity=RELATIVE)
        track = rtc.LocalAudioTrack.create_audio_track("guard", self.source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        self.track = (await room.local_participant.publish_track(track, options)).sid
        for publication in caller.track_publications.values():
            publication.set_subscribed(True)
        self.keep(self.watch())
        self.keep(self.perform(self.guard.begin()))

    async def give_up(self) -> None:
        logger.error("no guard without its first lines")
        self.guard.broken()
        self.left = True
        await self.publish()
        room = self.ctx.job.room.name
        try:
            await self.ctx.api.room.delete_room(api.DeleteRoomRequest(room=room))
        except (aiohttp.ClientError, api.ServerError) as error:
            logger.warning("hang up hit %s", type(error).__name__)
        self.ctx.shutdown(reason="the guard could not start")

    def keep(self, work) -> asyncio.Task:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    # --- hearing

    def on_published(self, publication, participant) -> None:
        if participant.identity == RELATIVE:
            publication.set_subscribed(True)

    def on_track(self, track, _publication, participant) -> None:
        if participant.identity == RELATIVE and track.kind == rtc.TrackKind.KIND_AUDIO:
            self.keep(self.listen(track))

    async def listen(self, track: rtc.Track) -> None:
        audio = rtc.AudioStream(track, sample_rate=LISTEN_RATE, num_channels=1)
        try:
            async with self.stt.stream() as heard:

                async def feed() -> None:
                    async for event in audio:
                        heard.push_frame(event.frame)
                    # They hung up. Saaras needs silence to end their last sentence.
                    heard.push_frame(rtc.AudioFrame.create(LISTEN_RATE, 1, LISTEN_RATE))
                    heard.end_input()

                feeding = self.keep(feed())
                try:
                    async for event in heard:
                        self.on_speech(event)
                finally:
                    feeding.cancel()
        except APIError as error:
            logger.warning("the guard can't hear (%s)", type(error).__name__)
            await self.broken()
        finally:
            await audio.aclose()

    def on_speech(self, event: stt.SpeechEvent) -> None:
        if event.type is stt.SpeechEventType.START_OF_SPEECH:
            self.speaking = True
            self.touch()
        elif event.type is stt.SpeechEventType.END_OF_SPEECH:
            self.speaking = False
            self.touch()
        elif event.type is stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
            self.speaking = False
            self.heard(event.alternatives[0].text.strip())

    def touch(self) -> None:
        self.last_sound, self.prompts = time.monotonic(), 0

    def heard(self, said: str) -> None:
        if not said or self.guard.state is State.CONNECTED:
            return
        if is_echo(said, self.played, time.monotonic()):
            logger.info("heard ourselves, ignored")
            return
        self.touch()
        self.last_check = self.keep(self.check(said, self.last_check))

    async def check(self, said: str, one_before: asyncio.Task | None) -> None:
        """Side by side with the others, but noted in the order in which they were said."""
        started, before = time.perf_counter(), self.before
        self.before = f"{before} {said}"[-2 * checker.EARLIER :]
        self.follow(said)
        found = await checker.hear(
            self.sarvam,
            said,
            self.language,
            asked=self.last_said,
            before=before,
            asked_to_check=self.guard.asks_to_check,
        )
        if one_before:
            await asyncio.wait({one_before})
        self.guard.note(found)
        logger.info("checked in %.2f s: %s", time.perf_counter() - started, found.checked)
        if self.over.is_set():
            return
        if self.guard.is_pressing:
            self.keep(self.act())  # 112 waits for nobody, not even for the end of a sentence
        else:
            if self.deciding:
                self.deciding.cancel()
            self.deciding = self.keep(self.decide_when_quiet())

    def follow(self, said: str) -> None:
        """Go on in the caller's language, if it is up to us to find that out."""
        if not self.call.finds_language or self.switches >= SWITCHES:
            return
        if (now := speaks_now(said, self.language)) != self.language:
            self.switches += 1
            self.language = now
            self.clips.stop()
            self.clips = self.clips_in(now)
            self.clips.prepare_rest()

    async def decide_when_quiet(self) -> None:
        """One answer for everything they say in one go."""
        await self.told_ai.wait()
        gives_up = time.monotonic() + GOES_ON_SECONDS
        while self.goes_on() and time.monotonic() < gives_up:
            await asyncio.sleep(0.05)
        self.deciding = None  # from here on it isn't cancelled any more
        await self.act()

    def goes_on(self) -> bool:
        """They are speaking again, or have said more than was checked."""
        return self.speaking or bool(self.last_check and not self.last_check.done())

    async def act(self) -> None:
        await self.told_ai.wait()
        if move := self.guard.decide():
            await self.perform(move)

    # --- carrying out moves

    async def perform(self, move: Move) -> None:
        if self.left:
            return
        logger.info("the guard: %s, %s", move.state, move.why)
        if self.ringing and move.state is not State.RINGING:
            self.ringing.cancel()
            self.ringing = None
        self.steps.append(self.step(move))
        self.save_now(rings_until=None) if move.state is State.MESSAGE else self.save_now()
        self.keep(self.publish())
        if move.why is Why.EMERGENCY:
            self.tell()  # now, not once the call is over
        try:
            await self.speak(move.lines, at_once=move.why is Why.EMERGENCY)
        except NoClip:
            if move.state not in (State.ENDED, State.CONNECTED):
                await self.broken()
                return
        except (RuntimeError, TimeoutError) as error:
            logger.warning("%s hit %s", move.state, type(error).__name__)
        finally:
            self.told_ai.set()
        self.last_sound = time.monotonic()
        if self.guard.state is not move.state:
            return  # something else happened meanwhile
        if move.state is State.RINGING:
            self.ringing = self.keep(self.ring())
        elif move.state is State.CONNECTED:
            await self.leave(hang_up=False)
        elif move.state is State.ENDED:
            await self.last_words()
            if self.guard.state is State.ENDED:
                await self.leave(hang_up=True)

    def step(self, move: Move) -> dict:
        """What the page shows of it: fixed names, and never a word that was said."""
        return {
            "why": move.why,
            "lines": list(move.lines),
            "state": move.state,
            "signs": self.guard.seen(),
        }

    async def speak(self, lines: tuple[Line, ...], *, at_once: bool = False) -> None:
        if not lines or RELATIVE not in self.ctx.room.remote_participants:
            return
        if at_once:
            self.line += 1
            self.source.clear_queue()
        line = self.line
        async with self.voice:
            texts = []
            for each in lines:
                clip = await self.clips.get(each)
                texts.append(clip.text)
                self.last_said = " ".join(texts)
                await asyncio.wait_for(self.play(clip, line), LINE_SECONDS)

    async def play(self, clip: voice.Clip, line: int) -> None:
        self.played.append((clip.text, time.monotonic()))
        async for frame in audio_frames_from_file(str(clip.path), sample_rate=SAMPLE_RATE):
            if line != self.line:
                return
            await self.source.capture_frame(frame)
        breath = int(BREATH_SECONDS * SAMPLE_RATE)
        await self.source.capture_frame(rtc.AudioFrame.create(SAMPLE_RATE, 1, breath))
        await self.source.wait_for_playout()
        self.played.append((clip.text, time.monotonic()))

    async def ring(self) -> None:
        """The parent's own phones, until somebody answers."""
        reason = guard.as_message(" ".join(self.guard.told), worrying=False)
        rings = await guarding.ring(self.call, reason)
        if rings:
            await asyncio.sleep(HOLD_AGAIN_SECONDS)
            try:
                await self.speak((Line.HOLD,))
            except (NoClip, RuntimeError, TimeoutError) as error:
                logger.warning("the wait hit %s", type(error).__name__)
            await asyncio.sleep(calls.RINGS_FOR.total_seconds() - HOLD_AGAIN_SECONDS)
        self.nobody_came()

    def nobody_came(self) -> None:
        if move := self.guard.nobody_came():
            ringing, self.ringing = self.ringing, None
            if ringing and ringing is not asyncio.current_task():
                ringing.cancel()
            self.keep(self.perform(move))

    async def last_words(self) -> None:
        """An emergency may come over our goodbye."""
        quiet_since = time.monotonic()
        deadline = quiet_since + LAST_WORDS_SECONDS
        while RELATIVE in self.ctx.room.remote_participants and time.monotonic() < deadline:
            if self.speaking:
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since >= LAST_QUIET_SECONDS:
                break
            await asyncio.sleep(0.05)
        if self.last_check:
            await asyncio.wait({self.last_check}, timeout=2)
        if self.guard.is_pressing:
            await self.act()

    async def broken(self) -> None:
        if move := self.guard.broken():
            await self.perform(move)

    async def watch(self) -> None:
        """Never leave the line open in silence, nor for ever."""
        ends = time.monotonic() + CALL_SECONDS

        def quiet_for() -> float:
            return time.monotonic() - self.last_sound

        while not self.over.is_set():
            await asyncio.sleep(0.25)
            busy = (
                self.speaking or self.voice.locked() or self.deciding or not self.told_ai.is_set()
            )
            if busy or self.guard.state not in (State.ASKING, State.MESSAGE):
                self.last_sound = time.monotonic()
            elif quiet_for() >= SILENCE_SECONDS and self.prompts < PROMPTS:
                self.prompts += 1
                self.last_sound = time.monotonic()
                try:
                    await self.speak((Line.STILL_THERE,))
                except (NoClip, RuntimeError, TimeoutError) as error:
                    logger.warning("a silence hit %s", type(error).__name__)
            elif (quiet_for() >= SILENCE_SECONDS or time.monotonic() > ends) and (
                move := self.guard.silent()
            ):
                await self.perform(move)

    async def leave(self, *, hang_up: bool) -> None:
        """The guard goes. When it has put somebody through, their call goes on without it."""
        if self.left:
            return
        self.left = True
        self.over.set()
        room = self.ctx.room
        try:
            for person in room.remote_participants.values():
                for publication in person.track_publications.values():
                    publication.set_subscribed(False)
            if self.track:
                await room.local_participant.unpublish_track(self.track)
            if hang_up:
                await self.send_away(RELATIVE)
        except (RuntimeError, rtc.participant.UnpublishTrackError) as error:
            logger.warning("leaving hit %s", type(error).__name__)
        finally:
            self.ctx.shutdown(reason="the guard left the call")

    async def send_away(self, identity: str) -> None:
        if identity not in self.ctx.room.remote_participants:
            return
        try:
            await self.ctx.api.room.remove_participant(
                api.RoomParticipantIdentity(room=self.ctx.room.name, identity=identity)
            )
        except (aiohttp.ClientError, api.ServerError) as error:
            logger.warning("hang up hit %s", type(error).__name__)

    async def publish(self) -> None:
        """The room's state, which the caller's own page can read: never a reason."""
        status = CallStatus(self.guard.state)
        wanted = api.UpdateRoomMetadataRequest(room=self.ctx.job.room.name, metadata=status.dump())
        try:
            async with asyncio.timeout(PUBLISH_SECONDS):
                await self.ctx.api.room.update_room_metadata(wanted)
        except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
            logger.warning("status %s hit %s", status.state, type(error).__name__)

    # --- what others do

    def on_participant(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity != HOST:
            return
        if move := self.guard.parent_joined():
            self.keep(self.perform(move))
        else:
            # Something was heard in the last moment. The parent is never left with this caller.
            self.keep(self.send_away(HOST))

    def on_left(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == RELATIVE:
            self.keep(self.hung_up())

    async def hung_up(self) -> None:
        if self.last_check:
            await asyncio.wait({self.last_check}, timeout=2)
        if self.guard.hung_up():
            self.save_now()
        self.keep(self.publish())
        await self.leave(hang_up=False)

    def on_data(self, packet: rtc.DataPacket) -> None:
        # Browsers can't publish data, so only our API can send this.
        if packet.participant is None and packet.topic == ANSWER_TOPIC and packet.data == DECLINE:
            self.nobody_came()

    # --- the database

    def save(self, write: Callable[[], Awaitable[None]]) -> asyncio.Task[bool]:
        """In the background, one after the other, trying again if the database doesn't answer."""
        before = list(self.saves)

        async def attempts() -> bool:
            if before:
                await asyncio.wait(before)
            for attempt in range(SAVE_TRIES):
                try:
                    await write()
                    return True
                except StoreError as error:
                    logger.warning("save failed, attempt %d (%s)", attempt + 1, error)
                    await asyncio.sleep(2**attempt / 2)
            await faults.note(faults.Fault.SAVE)
            return False

        task = asyncio.create_task(attempts())
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)
        return task

    def save_now(self, **values) -> None:
        now = {"state": self.guard.state, "signs": self.guard.seen(), "steps": list(self.steps)}
        self.save(lambda: calls.save(self.call.id, **now, **values))

    def tell(self) -> None:
        """Of an emergency, at once. The rows of the others are filled in when the call is over."""
        self.warned = True
        report = self.guard.report()
        task = asyncio.create_task(guarding.tell(self.call, report))
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)

    def stop_making_lines(self) -> None:
        self.clips.stop()

    async def finish(self) -> None:
        """After the guard has left the room. What it cost comes last."""
        self.over.set()
        for task in list(self.tasks):
            task.cancel()
        try:
            await self.stt.aclose()
            await self.source.aclose()
        except (RuntimeError, APIError) as error:
            logger.warning("closing hit %s", type(error).__name__)
        if self.joined is not None:
            minutes = (time.monotonic() - self.joined) / 60
            self.meter.add(Service.LIVEKIT, {Unit.MINUTES: minutes})
        try:
            report = self.guard.report()
            logger.info("the guard's call ended: %s", report["outcome"])
            now = datetime.now(UTC).isoformat()
            done = self.save(
                lambda: calls.save(
                    self.call.id,
                    state=self.guard.state,
                    steps=list(self.steps),
                    rings_until=None,
                    ended_at=now,
                    **report,
                )
            )
            if report["outcome"] is Outcome.FAILED:
                await faults.note(faults.Fault.CALL)
            await done
            if not self.warned or report["outcome"] is not Outcome.EMERGENCY:
                await guarding.tell(self.call, report)
            if self.saves:
                await asyncio.wait(self.saves)
        finally:
            await usage.save(self.meter)


async def for_guard(ctx: JobContext, call_id) -> StrangerCall | None:
    """None if this room is no call of the guard's, or not one that may go on."""
    if not guard.is_on():
        return None
    found = await calls.find(call_id)
    late = found and datetime.now(UTC) - found.created_at > calls.STARTS_WITHIN
    if found is None or found.ended or found.state != State.WAITING or late:
        return None
    return StrangerCall(ctx, found)
