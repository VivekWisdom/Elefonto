"""A practice call that a made-up Mammi answers, played by an AI.

She joins the room as the relative, over a connection of her own, so the AI that rings treats her
like anyone it calls. If the visitor joins, that AI leaves and she talks with them herself. She is no
second agent for LiveKit: both live in the one job, which ends when she hangs up.
"""

import asyncio
import logging
import random
import time
from collections import deque
from collections.abc import AsyncIterable, Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from functools import partial
from typing import NamedTuple

import aiohttp
from livekit import api, rtc
from livekit.agents import APIError, JobContext, stt
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import sarvam as models

from .. import notify, store
from ..core import interpreter, mammi
from ..core.flow import Line, Outcome, State
from ..core.language import code, live_code
from ..core.mammi import Heard
from ..core.prices import Feature
from ..core.words.mammi import MAMMI
from ..rooms import HOST, RELATIVE, WAITING, CallStatus
from ..sarvam import mammi as model
from ..sarvam import voice
from .agent import SPOKEN_FIRST, Call
from .clips import Clips, NoClip
from .costs import count
from .interpreter import hear

logger = logging.getLogger("elefonto.mammi")

SAMPLE_RATE = 24000
TICK = 0.1
JOIN_TRIES = 2
PAUSE_SECONDS = 0.7  # after the AI has spoken, before she answers
PATIENCE_SECONDS = 8  # she goes on if the AI says nothing. It asks "are you there?" after 9

LONGEST_WITH_THE_AI = 5 * 60  # whatever happens
HANDOVER_SECONDS = 40  # for the AI to say goodbye to both and leave
SPARE_SECONDS = 45  # on top of TALK_SECONDS, for the end of a sentence and a goodbye
CLOSE_SECONDS = 3

QUIET_SECONDS = 7  # then she goes on by herself
LISTEN_TRIES = 3
MAX_FAILURES = 2  # in a row
END_OF_TURN_MS = 700  # visitors think before they answer a stranger

# She says nothing to a visitor before these are ready.
FIRST = ("hello", "an_ai", "emergency", "goodbye")


class Speech(NamedTuple):
    text: str
    frames: list[rtc.AudioFrame]


class Voice:
    """Her microphone. Like a real one it never stops sending: between her words, silence."""

    def __init__(self) -> None:
        self.source = rtc.AudioSource(SAMPLE_RATE, 1, queue_size_ms=400)
        self._waiting: deque[rtc.AudioFrame] = deque()
        self._said = asyncio.Event()

    async def run(self) -> None:
        silence = rtc.AudioFrame.create(SAMPLE_RATE, 1, SAMPLE_RATE // 50)
        while True:
            if self._waiting:
                frame = self._waiting.popleft()
            else:
                self._said.set()
                frame = silence
            await self.source.capture_frame(frame)

    async def say(self, frames: list[rtc.AudioFrame]) -> None:
        """Returns once all of it has been heard, or `hush` cut it short."""
        self._waiting.extend(frames)
        self._said.clear()
        await self._said.wait()
        await asyncio.sleep(self.source.queued_duration)

    def hush(self) -> None:
        self._waiting.clear()
        self.source.clear_queue()


class Mammi:
    def __init__(self, call: "ActedCall") -> None:
        self.call, self.language = call, call.language
        self.words = MAMMI[call.language]
        self.chat = mammi.chat(call.language, random.Random())
        self.room = rtc.Room()
        self.voice = Voice()
        self.gone = asyncio.Event()  # the visitor has left, or she was hung up on
        self.answering: asyncio.Task | None = None
        self.sending: asyncio.Task | None = None
        # Only while she talks with the visitor. None of it is kept or logged.
        self.stt: models.STTRealtime | None = None
        self.tts: models.TTS | None = None
        self.listener: asyncio.Task | None = None
        self.said: asyncio.Queue[str] = asyncio.Queue()
        self.played: deque[tuple[str, float]] = deque(maxlen=6)
        self.talk: deque[tuple[bool, str]] = deque(maxlen=mammi.KEEPS_IN_MIND)
        self.they_speak = self.was_heard = self.may_cut = False

    # --- her fixed lines

    def makers(self) -> dict[str, Callable[[], Awaitable[voice.Clip]]]:
        """The ones needed soonest come first."""
        words = self.words
        texts = {"free.0": words.free[0]} | {key: getattr(words, key) for key in FIRST}
        texts |= {f"chat.{n}": text for n, text in enumerate(self.chat)}
        for key in ("going", "no_advice", "say_again", "cant_hear"):
            texts[key] = getattr(words, key)
        texts |= {f"alone.{n}": text for n, text in enumerate(words.alone)}
        texts |= {"free.1": words.free[1], "better_time": words.better_time}
        speaker = voice.MAMMI_VOICE[self.language]
        return {
            f"mammi.{key}": partial(
                voice.companion_clip, self.call.sarvam, text, self.language, speaker=speaker
            )
            for key, text in texts.items()
        }

    async def _clip(self, key: str) -> Speech:
        clip = await self.call.clips.get(f"mammi.{key}")
        frames = audio_frames_from_file(str(clip.path), sample_rate=SAMPLE_RATE)
        return Speech(clip.text, [frame async for frame in frames])

    # --- the room

    async def join(self) -> None:
        """Picks up. Raises NoClip if she can't, which ends the call with an apology."""
        self.room.on("disconnected", lambda *_: self.gone.set())
        self.room.on("participant_connected", self._on_joined)
        self.room.on("participant_disconnected", self._on_left)
        self.room.on("track_published", self._on_published)
        name = self.call.ctx.job.room.name
        grants = api.VideoGrants(
            room_join=True,
            room=name,
            can_publish_sources=["microphone"],
            can_publish_data=False,
        )
        for attempt in range(JOIN_TRIES):
            try:
                token = await self.call.ctx.create_participant_token(
                    identity=RELATIVE, grants=grants, ttl=timedelta(minutes=2)
                )
                options = rtc.RoomOptions(auto_subscribe=False)
                await self.room.connect(self.call.ctx._info.url, token, options)
                break
            except (rtc.ConnectError, aiohttp.ClientError) as error:
                logger.warning("joining, try %d hit %s", attempt + 1, type(error).__name__)
        else:
            raise NoClip("mammi")
        self.sending = asyncio.create_task(self.voice.run())
        track = rtc.LocalAudioTrack.create_audio_track("mammi", self.voice.source)
        microphone = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        try:
            await self.room.local_participant.publish_track(track, microphone)
        except rtc.participant.PublishTrackError as error:
            logger.warning("her microphone hit %s", type(error).__name__)
            self.sending.cancel()
            await self.room.disconnect()
            raise NoClip("mammi") from None
        # From here on `_answer` hangs up, whatever goes wrong.
        self.answering = asyncio.create_task(self._answer())

    def _on_joined(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == HOST:  # they must hear first who she is
            self.voice.hush()

    def _on_left(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == HOST:
            self.gone.set()

    async def _answer(self) -> None:
        """All she does, from picking up to hanging up."""
        talking = asyncio.create_task(self._talk())
        gone = asyncio.create_task(self.gone.wait())
        try:
            await asyncio.wait({talking, gone}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            gone.cancel()
            talking.cancel()
            (error,) = await asyncio.gather(talking, return_exceptions=True)
            if isinstance(error, Exception):
                logger.warning("her part ended with %s", type(error).__name__)
            await self._hang_up()

    async def _talk(self) -> None:
        async with asyncio.timeout(LONGEST_WITH_THE_AI):
            await self._talk_to_the_ai()
        if self.call.flow.state is not State.CONNECTED:
            # It says goodbye and hangs up on her, as on anyone.
            await asyncio.wait_for(self.gone.wait(), HANDOVER_SECONDS)
            return
        async with asyncio.timeout(HANDOVER_SECONDS):
            while not self.call.left:
                await asyncio.sleep(TICK)
        if HOST in self.room.remote_participants:
            async with asyncio.timeout(mammi.TALK_SECONDS + SPARE_SECONDS):
                await self._talk_to_them()

    async def _hang_up(self) -> None:
        """For the visitor too, so the room is empty and closes."""
        if HOST in self.room.remote_participants:
            try:
                visitor = api.RoomParticipantIdentity(
                    room=self.call.ctx.job.room.name, identity=HOST
                )
                await asyncio.wait_for(
                    self.call.ctx.api.room.remove_participant(visitor), CLOSE_SECONDS
                )
            except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
                logger.warning("hang up hit %s", type(error).__name__)
        open_ones = [self.room.disconnect()]
        if self.listener:
            self.listener.cancel()
        self.sending.cancel()
        open_ones += [one.aclose() for one in (self.stt, self.tts) if one]
        # Sarvam can take ten seconds to confirm the end of a connection.
        closing = [asyncio.create_task(one) for one in open_ones]
        await asyncio.wait(closing, timeout=CLOSE_SECONDS)
        self.talk.clear()
        logger.info("Mammi has hung up")

    async def finished(self) -> None:
        """The AI has gone. She stays only if the visitor is with her."""
        if self.answering is None:
            return
        if self.call.flow.state is not State.CONNECTED:
            self.gone.set()
        await asyncio.wait({self.answering})

    # --- with the AI that rings

    def _lines(self) -> dict[str, list[str]]:
        """What she says in each state of the call. In the others she only listens."""
        return {
            "checking_them": ["free.0", "free.1", "free.0"],
            "companion": [f"chat.{n}" for n in range(len(self.chat))] + ["going", "going"],
            "wrap_up": ["better_time", "better_time"],
        }

    def _ai_is_busy(self) -> bool:
        call = self.call
        moving = call.action is not None and not call.action.done()
        waiting = call.checks or call.owed
        return bool(moving or waiting or call.session.agent_state in ("speaking", "thinking"))

    async def _talk_to_the_ai(self) -> None:
        """Until the visitor has joined, or the call is over."""
        lines = self._lines()
        state, owes, quiet_since, entered = None, False, time.monotonic(), 0.0
        while self.call.flow.state not in (State.CONNECTED, State.ENDED, State.HELP):
            await asyncio.sleep(TICK)
            now = time.monotonic()
            if self.call.flow.state is not state:
                state, owes, quiet_since, entered = self.call.flow.state, True, now, now
            if self._ai_is_busy():
                owes = owes or self.call.session.agent_state == "speaking"
                quiet_since = now
                continue
            if state not in lines or now - quiet_since < (
                PAUSE_SECONDS if owes else PATIENCE_SECONDS
            ):
                continue
            left = lines[state]
            if state is State.COMPANION and now - entered > mammi.CHAT_SECONDS:
                left[:] = [key for key in left if key == "going"]
            if not left:
                return  # she has said all she can, so she hangs up
            await self._say_to_the_ai(left.pop(0), state)
            owes, quiet_since = False, time.monotonic()

    async def _say_to_the_ai(self, key: str, state: State) -> None:
        try:
            speech = await self._clip(key)
        except NoClip:
            return  # after a silence she tries the next one
        saying = asyncio.create_task(self.voice.say(speech.frames))
        try:
            while not saying.done():
                await asyncio.wait({saying}, timeout=TICK)
                if self.call.flow.state is not state:
                    self.voice.hush()
        finally:
            saying.cancel()

    # --- with the visitor

    async def _talk_to_them(self) -> None:
        for key in FIRST:
            await self.call.clips.get(f"mammi.{key}")
        self._start_listening()
        deadline = time.monotonic() + mammi.TALK_SECONDS
        alone = ["cant_hear", *(f"alone.{n}" for n in range(len(self.words.alone)))]
        failures = 0
        await self._say("hello")
        while time.monotonic() < deadline:
            said = await self._next_words(deadline)
            if said is None:
                if self.was_heard and "cant_hear" in alone:
                    alone.remove("cant_hear")
                if not alone or time.monotonic() >= deadline:
                    break
                await self._say(alone.pop(0), may_cut=True)
                continue
            said, heard, speech = await self._think(said)
            self.talk.append((True, said))
            failures = failures + 1 if heard is Heard.NOT_CHECKED else 0
            if heard is Heard.EMERGENCY:
                await self._say("emergency")
                return
            if heard is Heard.GOODBYE or failures >= MAX_FAILURES:
                break
            if speech:
                await self._speak(speech, may_cut=True)
            else:
                await self._say(_ANSWERS[heard])
        await self._say("goodbye")
        await self._last_words()

    async def _last_words(self) -> None:
        """Said over her goodbye, or as the time ran out. Only an emergency still gets an answer."""
        if said := self._all_said():
            asked = self._asked()
            heard = await model.understand(self.call.sarvam, said, asked, self.language)
            if heard is Heard.EMERGENCY:
                await self._say("emergency")

    async def _say(self, key: str, *, may_cut: bool = False) -> None:
        """A fixed line. The ones about herself and about 112 are never cut short."""
        try:
            speech = await self._clip(key)
        except NoClip:
            speech = await self._clip("an_ai")  # always there, and never wrong
        await self._speak(speech, may_cut=may_cut)

    async def _speak(self, speech: Speech, *, may_cut: bool) -> None:
        self.talk.append((False, speech.text))
        self.played.append((speech.text, time.monotonic()))
        self.may_cut = may_cut
        await self.voice.say(speech.frames)
        self.may_cut = False
        self.played.append((speech.text, time.monotonic()))  # an echo can come at the end too

    # --- hearing the visitor

    def _start_listening(self) -> None:
        """Only the visitor, and only now that the AI has gone."""
        self.stt = models.STTRealtime(
            model="saaras:v4",
            language=live_code(self.language),
            mode="codemix",
            stream_type="fast",
            vad_min_silence_ms=END_OF_TURN_MS,
        )
        self.tts = models.TTS(
            model=voice.COMPANION_MODEL,
            target_language_code=code(self.language),
            speaker=voice.MAMMI_VOICE[self.language],
            speech_sample_rate=SAMPLE_RATE,
        )
        count(self.call.meter, self.stt, self.tts)
        self.room.on("track_subscribed", self._on_track)
        visitor = self.room.remote_participants[HOST]
        for publication in visitor.track_publications.values():
            self._on_published(publication, visitor)

    def _on_published(self, publication, participant: rtc.RemoteParticipant) -> None:
        """The AI plays nothing until someone on the line can hear it. The visitor has to wait."""
        if participant.identity != HOST or self.stt:
            publication.set_subscribed(True)

    def _on_track(self, track: rtc.Track, _publication, participant) -> None:
        if participant.identity != HOST or track.kind != rtc.TrackKind.KIND_AUDIO:
            return
        if self.listener:
            self.listener.cancel()
        self.listener = asyncio.create_task(self._listen(track))

    async def _listen(self, track: rtc.Track) -> None:
        """If Sarvam stops hearing them for good, she says so and carries the talk alone."""
        for attempt in range(LISTEN_TRIES):
            try:
                await hear(self.stt, track, self._on_speech)
                return
            except APIError as error:
                logger.warning("listening, try %d hit %s", attempt + 1, type(error).__name__)
                self.they_speak = False

    def _on_speech(self, event: stt.SpeechEvent) -> None:
        if event.type is stt.SpeechEventType.START_OF_SPEECH:
            self.they_speak = True
        elif event.type is stt.SpeechEventType.END_OF_SPEECH:
            self.they_speak = False
        final = event.type is stt.SpeechEventType.FINAL_TRANSCRIPT
        text = event.alternatives[0].text.strip() if event.alternatives else ""
        if not text or self._is_echo(text, unfinished=not final):
            return
        if final:
            self.was_heard = True
            self.said.put_nowait(text)
        if self.may_cut and len(text.split()) > 1:  # not for a mere "yes"
            self.voice.hush()

    def _is_echo(self, text: str, *, unfinished: bool) -> bool:
        if unfinished and any(text.rstrip(".?!।") in line for line, _ in self.played):
            return True
        return interpreter.is_echo(text, self.played, time.monotonic())

    def _all_said(self) -> str:
        found = []
        while not self.said.empty():
            found.append(self.said.get_nowait())
        return " ".join(found)

    async def _next_words(self, deadline: float) -> str | None:
        """None after a silence, or when the time is up."""
        quiet_since = time.monotonic()
        while (now := time.monotonic()) < deadline:
            if said := self._all_said():
                return said
            if self.they_speak:
                quiet_since = now
            elif now - quiet_since >= QUIET_SECONDS:
                return None
            await asyncio.sleep(TICK)
        return None

    # --- her answer

    def _asked(self) -> str:
        return next((text for by_visitor, text in reversed(self.talk) if not by_visitor), "")

    async def _think(self, said: str) -> tuple[str, Heard, Speech | None]:
        """What they mean and what she answers. If they go on meanwhile, she starts again."""
        thinking = asyncio.create_task(self._compose(said))
        try:
            while not thinking.done():
                await asyncio.wait({thinking}, timeout=TICK)
                if more := self._all_said():
                    thinking.cancel()
                    said = f"{said} {more}"
                    thinking = asyncio.create_task(self._compose(said))
            return said, *thinking.result()
        finally:
            thinking.cancel()

    async def _compose(self, said: str) -> tuple[Heard, Speech | None]:
        started = time.perf_counter()
        sarvam = self.call.sarvam
        writing = asyncio.create_task(
            model.write(sarvam, self.language, [*self.talk, (True, said)])
        )
        try:
            heard = await model.understand(sarvam, said, self._asked(), self.language)
            if heard is not Heard.TALK:
                return heard, None
            text = await writing
        finally:
            writing.cancel()
        if text is None:
            return Heard.NOT_CHECKED, None
        verdict, frames = await asyncio.gather(model.check(sarvam, text), self._voiced(text))
        logger.info("an answer in %.2f s: %s", time.perf_counter() - started, verdict)
        if verdict is not Heard.TALK:
            return verdict, None
        return (Heard.TALK, Speech(text, frames)) if frames else (Heard.NOT_CHECKED, None)

    async def _voiced(self, text: str) -> list[rtc.AudioFrame]:
        """Made while Prism checks it, played only afterwards, and never saved."""
        try:
            async with asyncio.timeout(PATIENCE_SECONDS), self.tts.synthesize(text) as spoken:
                return [event.frame async for event in _events(spoken)]
        except (APIError, TimeoutError) as error:
            logger.warning("speaking failed (%s)", type(error).__name__)
            return []


_ANSWERS = {
    Heard.IS_SHE_REAL: "an_ai",
    Heard.ADVICE: "no_advice",
    Heard.NOT_CHECKED: "say_again",
}


async def _events(spoken: AsyncIterable):
    async for event in spoken:
        yield event


class NobodyWaits(Exception):
    """The visitor went on to the recorded call before she could pick up."""


class ActedCall(Call):
    """The real call, except that nothing it learns from Mammi counts as someone's own decision."""

    may_hurry = False  # nobody is there to wait for an answer
    tells_free = False  # the visitor made this call a moment ago, and nobody real waits

    def __init__(self, ctx: JobContext, record: store.Call) -> None:
        # No notes from earlier calls, and nothing the user kept: it would be marked as told.
        # Nobody needs a translator for someone made up.
        super().__init__(ctx, record, [], [], replace(record.person, translate_calls=False))
        self.mammi = Mammi(self)

    def lines_to_speak(self) -> Clips:
        """Hers as well, so that all of them share the few requests that Sarvam allows at once."""
        theirs, hers = super().lines_to_speak()._makers, self.mammi.makers()
        soon = (*SPOKEN_FIRST, "mammi.free.0", Line.HOLD, *(f"mammi.{key}" for key in FIRST))
        every = theirs | hers
        return Clips({key: every[key] for key in dict.fromkeys((*soon, *every))})

    async def run(self) -> None:
        try:
            await super().run()
        except NobodyWaits:
            self.clips.stop()
            await self.nobody_came()

    async def prepare_lines(self) -> None:
        """She picks up once the AI can speak."""
        # The first call in a language takes ten seconds and more until its lines are made. The page
        # waits that long only once it knows that someone is here who can play her.
        await self.publish(CallStatus(WAITING))
        await super().prepare_lines()
        if not await self.is_waited_for():
            raise NobodyWaits
        await self.mammi.join()

    async def is_waited_for(self) -> bool:
        """The page gives up after some seconds and deletes the call. Without this look, the two AIs
        would open its room again and talk to each other."""
        try:
            return await store.find_call(self.record.id) is not None
        except store.StoreError:
            return True

    def keep_decision(self, write: Callable[[], Awaitable[None]]) -> None:
        """Her lines are ours, so a stop in them would only be Prism's mistake."""

    def tell(self, kind: notify.Kind, **more: bool) -> asyncio.Task[bool] | None:
        return None if kind is notify.Kind.EMERGENCY else super().tell(kind, **more)

    async def publish(self, status: CallStatus) -> None:
        """Her part keeps the worker busy when the AI has gone, so the room still takes a place."""
        await super().publish(replace(status, acted=True))

    def saved_as(self, outcome: Outcome) -> str:
        return mammi.saved_as(outcome)

    def stop_making_lines(self) -> None:
        """Not yet: she may still be talking."""

    async def write_down(self) -> None:
        """What it cost is saved after this, so that her own words are in it."""
        try:
            await super().write_down()
        finally:
            self.meter.feature = Feature.CALL  # no longer the recap
            await self.mammi.finished()
            self.clips.stop()
