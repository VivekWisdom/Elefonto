"""The voice worker. It carries out the moves that core/flow.py decides."""

import asyncio
import logging
import math
import time
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Coroutine,
    Sequence,
)
from dataclasses import replace
from datetime import UTC, datetime
from functools import cached_property, partial
from uuid import UUID
from zoneinfo import ZoneInfo

import aiohttp
import numpy as np
from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    AutoSubscribe,
    JobContext,
    StopResponse,
    room_io,
    stt,
)
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import sarvam

from .. import faults, lasting, notify, store, switches, usage
from ..config import agent_name
from ..core import age, companion, details, interpreter, limits, lines, mammi, patience
from ..core import recap as recap_rules
from ..core.flow import Event, Flow, Line, Move, Outcome, State
from ..core.language import Language, code, in_language, live_code
from ..core.prices import Feature, Service, Unit
from ..core.rules import Person, may_leave_message, why_not_call
from ..logs import protect_logs
from ..rooms import (
    ACTOR,
    ANSWER_TOPIC,
    DECLINE,
    HOST,
    NO_TRANSLATION,
    RELATIVE,
    TRIAL,
    WATCHING,
    CallStatus,
    FamilyNote,
    FamilyStatus,
    call_id,
    family_call_id,
    is_elephants,
)
from ..sarvam import prism, recap, safety, voice
from ..store import StoreError
from ..stores import direct
from ..stores import words as saved_words
from ..switches import Feature as Switched
from . import elephant, warm
from .clips import Clips, NoClip
from .costs import count
from .guard import StrangerCall, for_guard
from .interpreter import Interpreter, Side
from .patience import Patience
from .unread import Turn, Unread
from .words import Words, for_call
from .words import forget as forget_words

logger = logging.getLogger("elefonto.worker")

THEY_COME_WITHIN = 30  # seconds after the AI is there. It comes first, and its place is wanted
JOIN_SECONDS = 25
WATCHED_FOR = 7  # seconds. The page says every four that the user has it in front of them
STILL_HOLDING_AFTER = 13
CHAT_LIMIT_SECONDS = 10 * 60
VISITOR_CHAT_LIMIT_SECONDS = limits.CHAT_MINUTES * 60
MAX_SILENCE_PROMPTS = 2
AFTER_LINE_SECONDS = 0.3  # gap before answering something said over a fixed line
OVERLAPPED_ANSWER_SECONDS = 1.0  # a "हाँ" this close to the end of our question answers it
LAST_WORDS_SECONDS = 8  # how long our goodbye waits for them to finish a sentence
LAST_QUIET_SECONDS = 0.5  # the transcript follows the end of speech
LAST_SENTENCE_SECONDS = 1.5  # for the end of what they said as they hung up
CHECKS_SECONDS = 6  # for turns still being read as the AI leaves. Longer than Prism and 105B take
# After the call, for turns that Prism didn't read during it. LiveKit allows five minutes in all.
UNREAD_SECONDS = 150  # which leaves room for the recap
NOBODY_READ_SECONDS = 250  # while no model has read one: then there is no recap to write anyway
SAVE_TRIES = 5
REPLIES_BEGUN = 4  # in one turn, before it is over: 105B answers about 40 requests a minute
PUBLISH_SECONDS = 1.5  # speech waits for this, so a slow answer is given up on
PUBLISH_TRIES = 2
SAMPLE_RATE = 24000
SILENT_BELOW = 200  # of 32768
# People switch to Hindi on a Bengali call. Without these, Saaras heard "don't phone" as nonsense.
LISTEN_FOR = {
    Language.BENGALI: [
        "फ़ोन मत करना",
        "फ़ोन मत करो",
        "फ़ोन मत कीजिए",
        "मत किया करो",
        "दोबारा मत करना",
        "बंद करो",
    ],
}

# After these a chat with the AI gets a recap.
GET_A_RECAP = (Outcome.COMPANION, Outcome.CONNECTED, Outcome.FAILED)
# States where we are waiting for the relative to speak.
LISTENING = {State.CHECKING_THEM, State.COMPANION, State.WRAP_UP}
# Questions they may answer early. Every other fixed line plays to the end.
INTERRUPTIBLE = {
    Line.ASK_AGAIN,
    Line.WHO_I_AM,
    Line.ASK_TIME,
    Line.STILL_THERE,
}

# No call starts without these: the disclosure, and the lines for a stop, an emergency, a fault and a
# goodbye. Each one more makes them wait longer after they answer.
SPOKEN_FIRST = (
    Line.OPENING,
    Line.STOP_CONFIRMED,
    Line.EMERGENCY,
    Line.TECHNICAL,
    Line.GOODBYE,
)
# Made next, in the six seconds or so that the opening plays. Then all the others.
SPOKEN_NEXT = (
    Line.HOLD,
    Line.ASK_AGAIN,
    Line.WHO_I_AM,
    Line.ASK_TIME,
    Line.WRONG_PERSON,
    Line.ANOTHER_TIME,
    Line.HANDOVER,
    Line.STILL_HOLDING,
    Line.COMPANION_INTRO,
)

server = AgentServer()
server.on("worker_started", lambda: warm.start(lambda: bool(server.active_jobs)))


def build_session(
    language: Language,
    waits: age.Waits = age.USUAL_WAITS,
    pace: float = age.USUAL_PACE,
    quick: bool = False,
) -> AgentSession:
    """`quick`: `Patience` decides when a turn is over, and the voice may begin before that. LiveKit
    plays nothing until Prism has read the turn."""
    early = {"preemptive_tts": True, "max_speech_duration": 60.0, "max_retries": REPLIES_BEGUN}
    session = AgentSession(
        stt=sarvam.STTRealtime(
            model="saaras:v4",
            language=live_code(language),
            mode="codemix",  # keeps the English words people mix in
            stream_type="fast",
            vad_min_silence_ms=patience.SHORT_MS if quick else waits.end_of_turn_ms,
            keyterms=LISTEN_FOR.get(language),
        ),
        # Reasoning off: with it on, the first word can take seconds.
        llm=sarvam.LLM(model="sarvam-105b", reasoning_effort="none", max_tokens=200),
        tts=sarvam.TTS(
            model=voice.COMPANION_MODEL,
            target_language_code=code(language),
            speaker=voice.COMPANION_VOICE[language],
            pace=pace,
        ),
        vad=None,  # Saaras detects speech itself
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"min_delay": 0.0 if quick else 0.2},
            "preemptive_generation": early if quick else {},
            # "vad" keeps LiveKit's own interruption model off: Sarvam models only.
            # By default LiveKit mutes the caller during lines that can't be interrupted. We need to
            # hear "stop calling me" or an emergency at any time.
            "interruption": {"mode": "vad", "discard_audio_if_uninterruptible": False},
        },
        aec_warmup_duration=None,  # this also mutes the caller, at the start of the call
        user_away_timeout=None,  # Call.watch_silence does this
    )
    count(usage.current(), session.stt, session.llm, session.tts)
    return session


async def without_a_silent_start(
    frames: AsyncIterable[rtc.AudioFrame],
) -> AsyncIterator[rtc.AudioFrame]:
    begun = skipped = False
    async for frame in frames:
        if not begun:
            samples = np.abs(np.frombuffer(frame.data, np.int16).astype(np.int32))
            loud = np.flatnonzero(samples > SILENT_BELOW)
            if not loud.size and not skipped:
                skipped = True  # one frame at most, so that a quiet voice is never lost
                continue
            begun = True
            first = int(loud[0]) // frame.num_channels if loud.size else 0
            first = max(first - frame.sample_rate // 100, 0)  # keeps its soft start
            if first:
                kept = np.frombuffer(frame.data, np.int16)[first * frame.num_channels :]
                left = frame.samples_per_channel - first
                frame = rtc.AudioFrame(kept.tobytes(), frame.sample_rate, frame.num_channels, left)
        yield frame


class Companion(Agent):
    def __init__(self, call: "Call", instructions: str) -> None:
        super().__init__(instructions=instructions)
        self._call = call

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        """Prism reads every turn first. The chat model answers only in the companion state."""
        said = new_message.text_content or ""
        self._call.turns.append(said)
        # LiveKit may give up on this turn, but what they said must still be read.
        quiet = await asyncio.shield(self._call.check(said))
        if self._call.took_back:
            # LiveKit copied the instructions before the check, and may have begun a reply with
            # them. A changed copy makes it start again, without what the user kept.
            turn_ctx.items = self.chat_ctx.copy().items
        if quiet:
            # LiveKit forgets a turn that gets no reply. Keep it, so she never asks about it again.
            self._call.turns.remove(said)
            history = self.chat_ctx.copy()
            history.items.append(new_message)
            await self.update_chat_ctx(history)
            raise StopResponse()

    async def stt_node(self, audio, model_settings):
        """Leave out "हाँ" and "अच्छा" said while she talks, so that she carries on."""

        async def speech():
            async for event in Agent.default.stt_node(self, audio, model_settings):
                if isinstance(event, stt.SpeechEvent) and await self._call.is_only_listening(event):
                    continue
                yield event

        waits = self._call.patience
        async for event in waits.hold(speech()) if waits else speech():
            yield event

    async def tts_node(self, text, model_settings):
        """Bulbul begins with a few hundredths of a second of silence."""
        spoken = Agent.default.tts_node(self, text, model_settings)
        async for frame in without_a_silent_start(spoken) if self._call.patience else spoken:
            yield frame


class Call:
    ended_well = notify.Kind.CHATTED  # what the user is told after a chat
    words: Words | None = None  # set when this chat may be written down for the user
    alerted = False  # the user knows that they may need help
    said_stop = False  # or may have
    doubted_since: datetime | None = (
        None  # when it first sounded like a stop, and Prism wasn't sure
    )
    trial = False  # only to try the app: see `api/places.py`. With a made-up Mammi, `acted` says it
    may_hurry = True  # when replies may be quick at all
    patience: Patience | None = None  # None: the old waits
    early: tuple[tuple, asyncio.Task[prism.Reading]] | None = None  # of a turn that may go on
    nobody_read = False  # so there is no recap, and the user has to ask them how it was
    joined: float | None = None  # when the AI came into the room
    tells_free = True  # whether the user may be told that they are free
    watched_at = -math.inf  # when the page of this call last said that it is in front of the user
    said_free = False  # and they were

    def __init__(
        self,
        ctx: JobContext,
        record: store.Call,
        memories: list,
        kept: list[store.Allowed],
        person: Person | None = None,
    ) -> None:
        self.ctx = ctx
        self.record = record
        # Who is on the line. The user may know them by another name: that is `record.person`.
        self.person, self.user = person or record.person, record.user
        self.language = Language(self.person.language)
        self.user_name = in_language(self.user.name, self.language)
        self.memories = memories  # from earlier calls, never anything private
        self.kept = kept  # what the user kept and lets the AI bring up
        self.took_back = False  # they may not know the user, so none of it is for them
        self.companion: Companion | None = None
        self.mood_wanted = self.person.mood_allowed and self.person.knows_of_mood
        self.talk: list[recap.Turn] = []  # the companion chat, kept only until the recap is written
        self.saves: set[asyncio.Task] = set()
        self.meter = usage.begin(Feature.CALL)  # before anything that asks Sarvam
        self.meter.count_for(self.payer)
        self.sarvam = voice.client()
        self.translates = interpreter.wanted(self.person, self.user.language)
        self.flow = Flow(may_chat=self.person.may_chat, translate=self.translates)
        self.interpreter: Interpreter | None = None  # in place of the session, once they talk
        self.interpreter_lines: list[tuple[str, Line]] = []  # who hears it, and which
        self.interpreter_clips: dict[Line, dict[str, voice.Clip]] = {}  # by who hears it
        self.waits = age.waits(self.person.wait_longer)
        self.pace = age.pace(self.person.speak_slower)
        if self.may_hurry and patience.may_be_quick(self.person):
            self.patience = Patience(
                self.quiet_for, lambda: self.flow.state is State.COMPANION and not self.left
            )
        quick = self.patience is not None
        self.session = build_session(self.language, self.waits, self.pace, quick)
        self.clips = Clips({})
        self.last_said = ""
        self.note: str | None = None
        self.last_activity = time.monotonic()
        self.silence_prompts = 0
        self.action: asyncio.Task | None = None
        self.timers: list[asyncio.Task] = []
        self.watcher: asyncio.Task | None = None
        self.left = False
        self.never_began = False  # nobody came, so there is nothing to save
        self.turns: list[str] = []  # turns that came through the agent's own hook
        self.owed: asyncio.Task | None = None  # a reply waiting for them to finish
        self.listening_sound = ("", 0.0)  # the last one, and when
        self.checks: set[asyncio.Task] = set()  # turns Prism is reading
        self.disclosed = asyncio.Event()  # set once the opening has played in full

    @cached_property
    def unread(self) -> Unread:
        return Unread(self.sarvam, self.language, self.looked, self.read_late)

    # --- setup

    async def run(self) -> None:
        try:
            await self.prepare_lines()
        except NoClip:
            await self.give_up()
            return
        room = self.ctx.room
        room.on("track_published", self.on_track)
        room.on("participant_connected", self.on_participant)
        room.on("participant_disconnected", self.on_participant_left)
        room.on("data_received", self.on_data)
        # Subscribe to nothing by default, so the AI never receives the user's microphone.
        await self.ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
        self.joined = time.monotonic()
        if (relative := await self.they_come()) is None:
            return
        for publication in relative.track_publications.values():
            self.on_track(publication, relative)

        self.session.on("conversation_item_added", self.on_item)
        self.session.on("user_state_changed", self.on_user_state)
        self.session.on("agent_state_changed", self.on_agent_state)
        self.session.on("error", self.on_error)
        self.companion = Companion(self, self.instructions())
        await self.session.start(
            agent=self.companion,
            room=room,
            room_options=room_io.RoomOptions(
                participant_identity=RELATIVE, close_on_disconnect=False
            ),
            record=False,  # never upload audio, transcripts or traces
        )
        self.watcher = asyncio.create_task(self.watch_silence())
        self.action = asyncio.create_task(self.open())

    async def they_come(self) -> rtc.RemoteParticipant | None:
        """Whoever answered the link is on their way. None if they didn't come, and then all is over."""
        try:
            async with asyncio.timeout(THEY_COME_WITHIN):
                return await self.ctx.wait_for_participant(identity=RELATIVE)
        except TimeoutError:
            await self.nobody_came()
            return None

    @property
    def opening_voices(self) -> Sequence[store.Voice]:
        return self.user.voices

    @property
    def returning(self) -> bool:
        """Whether there is something from an earlier chat to go back to."""
        return any(
            one.kind is not recap_rules.Kind.AVOID and not one.by_user for one in self.memories
        )

    def instructions(self) -> str:
        return companion.instructions(
            self.user_name,
            self.person.name,
            self.language,
            [one for one in self.memories if not (self.took_back and one.by_user)],
            self.local_time(),
            details.relation_told(self.person),
            self.person.age_group,
            () if self.took_back else [one.text for one in self.kept],
            written=self.is_written,
            knows_time=not details.missing(self.person),
        )

    @property
    def is_written(self) -> bool:
        return self.words is not None and not self.words.off

    async def write_nothing(self) -> None:
        """They said no before the chat began, so the AI must not say that it writes it down."""
        text = lines.companion_lines(self.user_name, self.language, returning=self.returning)[
            Line.COMPANION_INTRO
        ]
        self.clips.change(
            Line.COMPANION_INTRO,
            partial(voice.companion_clip, self.sarvam, text, self.language, self.pace),
        )
        await self.companion.update_instructions(self.instructions())

    async def take_back(self, said: str) -> None:
        """Someone who doesn't know the user mustn't hear what the user kept. In tests the prompt
        alone let it out twice in nine chats, so it is taken away, for the rest of the call."""
        own = self.kept or any(one.by_user for one in self.memories)
        if not own or self.took_back:
            return
        if await prism.knows_user(self.sarvam, said, self.last_said, self.user_name, self.language):
            return
        self.took_back = True
        try:
            await self.companion.update_instructions(self.instructions())
        except RuntimeError as error:  # the session is closing. The turn must still be read
            logger.warning("instructions hit %s", type(error).__name__)

    def lines_to_speak(self) -> Clips:
        """Every fixed line of this call, in the order they are likely to be needed."""
        texts = lines.companion_lines(
            self.user_name,
            self.language,
            returning=self.returning,
            written=self.words is not None,
        )
        makers = {
            Line.OPENING: partial(
                voice.opening_clip,
                self.sarvam,
                self.user_name,
                self.person.name,
                self.opening_voices,
                self.person.opening_style,
                self.language,
                self.pace,
            )
        }
        order = [*SPOKEN_FIRST[1:], *SPOKEN_NEXT, *texts]
        for line in dict.fromkeys(order):
            makers[line] = partial(
                voice.companion_clip, self.sarvam, texts[line], self.language, self.pace
            )
        if self.translates:
            theirs = Language(self.user.language)
            to_them, to_me = lines.interpreter_lines(self.user_name, self.language, theirs)
            for who, said, language, pace in (
                (RELATIVE, to_them, self.language, self.pace),
                (HOST, to_me, theirs, age.USUAL_PACE),
            ):
                for line, text in said.items():
                    makers[who, line] = partial(
                        voice.companion_clip, self.sarvam, text, language, pace
                    )
                    self.interpreter_lines.append((who, line))
        return Clips(makers)

    async def prepare_lines(self) -> None:
        """No call starts without the disclosure and the lines for a stop, an emergency or a fault.
        The rest are made while the opening plays. Raises NoClip."""
        self.clips = self.lines_to_speak()
        started = time.perf_counter()

        def log(which: str) -> None:
            seconds = time.perf_counter() - started
            made = (len(self.clips.ready), self.clips.new)
            logger.info("%s lines ready in %.2f s: %d, of which %d new", which, seconds, *made)

        await self.clips.prepare(SPOKEN_FIRST)
        log("first")
        self.clips.prepare_rest().add_done_callback(lambda rest: rest.cancelled() or log("all"))

    async def nobody_came(self) -> None:
        """Their microphone was blocked, or they changed their mind. Without a room, answering the
        same link again starts afresh. It was no call, so nothing about it is saved."""
        logger.info("nobody came")
        self.left = self.never_began = True
        try:
            await close_room(self.ctx)
        except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
            # LiveKit closes it a minute after it was opened.
            logger.warning("closing the room hit %s", type(error).__name__)
        self.ctx.shutdown(reason="nobody came")

    async def give_up(self) -> None:
        """The call can't start. Say so on both screens, instead of leaving them waiting."""
        logger.error("no call without its first lines")
        self.left = True
        self.flow.handle(Event.SERVICE_ERROR)
        await self.publish(CallStatus(self.flow.state, self.flow.outcome))
        await self.hang_up()
        self.ctx.shutdown(reason="the call could not start")

    async def hang_up(self) -> None:
        room = self.ctx.job.room.name
        leaving = api.RoomParticipantIdentity(room=room, identity=RELATIVE)
        try:
            await self.ctx.api.room.remove_participant(leaving)
        except (aiohttp.ClientError, api.ServerError) as error:  # they may have gone already
            logger.warning("hang up hit %s", type(error).__name__)

    # --- carrying out moves

    def dispatch(self, event: Event, *, unsure_since: datetime | None = None) -> bool:
        """Give the event to the state machine and carry out its move. False if ignored.
        `unsure_since`: when they said what may have been a stop request."""
        # First, whatever else is going on: also once the two are talking, or the AI has left.
        if event is Event.STOP:
            self.keep_stop(unsure_since)
        elif event is Event.EMERGENCY:
            self.alert()
        move = self.flow.handle(event)
        if move is None or self.left:
            return False
        logger.info("%s -> %s", event, move.state)
        if self.patience:
            self.patience.let_go()
        if move.state in (State.CONNECTED, State.HELP, State.TRANSLATING) and not self.interpreter:
            self.session.input.set_audio_enabled(False)  # stop listening at this moment
        for timer in self.timers:
            timer.cancel()
        self.timers.clear()
        self.cancel_owed_reply()
        if self.action and self.action is not asyncio.current_task():
            self.action.cancel()
        self.action = asyncio.create_task(self.perform(move))
        return True

    async def open(self) -> None:
        await self.publish(CallStatus(State.OPENING))
        try:
            await self.play(Line.OPENING)  # can't be talked over or skipped
        except (RuntimeError, TimeoutError) as error:
            # Nobody may be asked anything before the disclosure, so say sorry and hang up.
            logger.warning("the opening hit %s", type(error).__name__)
            self.dispatch(Event.SERVICE_ERROR)
        else:
            self.dispatch(Event.OPENING_DONE)
        finally:
            # Also when they hung up during it: what they said until then is read now.
            self.disclosed.set()

    async def perform(self, move: Move) -> None:
        if move.state is State.TRANSLATING or self.interpreter:
            await self.perform_translating(move)
            return
        try:
            await self.session.interrupt(force=True)
            if move.state is State.CHECKING_ME:
                join_by = time.time() + JOIN_SECONDS
                await self.publish(CallStatus(move.state, join_by=join_by))
                self.after(JOIN_SECONDS, Event.I_TIMED_OUT)
                self.timers.append(asyncio.create_task(self.keep_holding()))
                self.timers.append(asyncio.create_task(self.say_free()))
            else:
                await self.publish(CallStatus(move.state, move.outcome, self.note))
            if move.state is State.COMPANION:
                visiting = self.user.is_visitor
                limit = VISITOR_CHAT_LIMIT_SECONDS if visiting else CHAT_LIMIT_SECONDS
                self.after(limit, Event.TIME_LIMIT)
            if move.line and RELATIVE in self.ctx.room.remote_participants:
                try:
                    await self.play(move.line)
                except NoClip:
                    if await self.go_on_without(move):
                        return
                if move.line is Line.COMPANION_INTRO:
                    self.introduced()
            if move.state is State.ENDED:
                await self.catch_last_words()
        except (RuntimeError, TimeoutError, api.ServerError) as error:
            logger.warning("move to %s hit %s", move.state, type(error).__name__)
        self.touch()
        here = RELATIVE in self.ctx.room.remote_participants
        if move.outcome is Outcome.EMERGENCY and here and self.dispatch(Event.TOLD_112):
            return  # The AI goes, but the line stays open for the user
        if move.state in (State.CONNECTED, State.HELP, State.ENDED):
            await self.leave(hang_up=move.state is State.ENDED)

    async def go_on_without(self, move: Move) -> bool:
        """Sarvam couldn't speak this line, even when asked again. True if the call ends now."""
        if move.state is State.ENDED:
            await self.play(Line.GOODBYE)
        elif move.state is not State.CONNECTED:
            # An unanswered silence, or a chat without its introduction, is worse than an apology.
            self.dispatch(Event.SERVICE_ERROR)
            return True
        elif Line.HANDOVER in self.clips.ready:
            await self.play(Line.HANDOVER)
        return False

    async def perform_translating(self, move: Move) -> None:
        """Moves from the moment the user joins, when the interpreter stays."""
        try:
            await self.publish(CallStatus(move.state, move.outcome))
            if move.state is State.TRANSLATING:
                await self.start_translating()
                minutes = limits.CHAT_MINUTES if self.user.is_visitor else interpreter.MINUTES
                self.after(minutes * 60, Event.TIME_LIMIT)
                await self.interpreter.say(self.interpreter_clips[Line.TRANSLATING])
                if self.flow.state is State.TRANSLATING:  # they may have stopped it meanwhile
                    self.interpreter.begin()
            elif move.line:
                here = self.ctx.room.remote_participants
                clips = self.interpreter_clips.get(move.line, {})
                await self.interpreter.say({who: clips[who] for who in clips if who in here})
        except (RuntimeError, TimeoutError, rtc.participant.PublishTrackError) as error:
            logger.warning("translating, %s hit %s", move.state, type(error).__name__)
            if move.state is State.TRANSLATING:
                self.dispatch(Event.SERVICE_ERROR)
        if move.state is State.ENDED:
            await asyncio.sleep(LAST_SENTENCE_SECONDS)
        if move.state is not State.TRANSLATING:
            await self.finish_checks()
            await self.leave(hang_up=move.state is State.ENDED)

    async def start_translating(self) -> None:
        # All of them first: a stop or an emergency can come at any moment. Without them, the two
        # are simply connected.
        for who, line in self.interpreter_lines:
            self.interpreter_clips.setdefault(line, {})[who] = await self.clips.get((who, line))
        them = Side(RELATIVE, self.language, False, self.pace, self.waits.end_of_turn_ms)
        me = Side(HOST, Language(self.user.language), True)
        for side in (them, me):
            count(self.meter, side.stt, side.tts)
        self.interpreter = Interpreter(
            self.ctx.room,
            self.sarvam,
            (them, me),
            details.relation_told(self.person),
            self.said_while_translating,
            lambda: self.dispatch(Event.SERVICE_ERROR),
            self.interpreter_clips[Line.SAY_AGAIN],
        )
        # `dispatch` already switched off the companion's hearing, so nothing they say can reach it
        # or the recap. Closing it takes 2 seconds, and they shouldn't have to wait for that.
        self.session.interrupt(force=True)
        self.closing = asyncio.create_task(self.session.aclose())
        await self.interpreter.start()

    def said_while_translating(self, side: Side, said: str) -> None:
        """A stop request or an emergency still counts. Nothing else is looked at or kept."""

        async def check() -> bool:
            if side.identity != RELATIVE:
                return True
            reading = await prism.understand(
                self.sarvam, State.TRANSLATING, said, "", self.language
            )
            if reading.failed:
                self.unread.add(Turn(State.TRANSLATING, said, ""))
            else:
                self.unread.prism_answers()
                self.keep_doubt(reading)
                self.act_on_safety(reading)
            return True

        task = asyncio.create_task(check())
        self.checks.add(task)
        task.add_done_callback(self.checks.discard)

    def introduced(self) -> None:
        """The introduction has played in full."""
        # Unless they are already talking, begin with something they told her before.
        waiting = self.owed or self.checks or self.session.user_state == "speaking"
        if self.returning and not waiting:
            begin = companion.recall(
                self.language,
                self.memories,
                self.local_time(),
                knows_time=not details.missing(self.person),
            )
            self.session.generate_reply(instructions=begin)

    async def catch_last_words(self) -> None:
        """Someone may say "don't call me again" over our goodbye, or say it and hang up."""
        quiet_since = time.monotonic()
        deadline = quiet_since + LAST_WORDS_SECONDS
        speaking = self.session.user_state == "speaking"
        # After the 112 line only a sentence already begun is waited for: the user must get in.
        may_begin = self.flow.outcome is not Outcome.EMERGENCY
        while RELATIVE in self.ctx.room.remote_participants:
            if time.monotonic() - quiet_since >= LAST_QUIET_SECONDS:
                break
            await asyncio.sleep(0.05)
            speaking = self.session.user_state == "speaking" and (speaking or may_begin)
            if speaking and time.monotonic() < deadline:
                quiet_since = time.monotonic()
        else:
            # With no more audio coming, Saaras needs silence to end the turn. LiveKit adds it only
            # once the input is off.
            self.session.input.set_audio_enabled(False)
            said = await self.session.commit_user_turn(
                transcript_timeout=2, stt_flush_duration=1.0, skip_reply=True
            )
            self.check(said)
        await self.finish_checks()

    async def finish_checks(self) -> None:
        if self.checks:
            await asyncio.wait(self.checks, timeout=CHECKS_SECONDS)

    async def play(self, line: Line) -> None:
        clip = await self.clips.get(line)
        frames = audio_frames_from_file(str(clip.path), sample_rate=SAMPLE_RATE)
        speech = self.session.say(
            clip.text, audio=frames, allow_interruptions=line in INTERRUPTIBLE
        )
        await asyncio.wait_for(speech.wait_for_playout(), timeout=25)

    async def publish(self, status: CallStatus) -> None:
        """Tell the user's page. Never raises: the person on the line comes first."""
        # It is all that `places.py` sees of this call, so it goes on saying whether it is a trial.
        status = replace(status, trial=self.trial, notice=self.said_free)
        room = self.ctx.job.room.name  # ctx.room has no name until the AI has joined
        wanted = api.UpdateRoomMetadataRequest(room=room, metadata=status.dump())
        for attempt in range(PUBLISH_TRIES):
            try:
                update = self.ctx.api.room.update_room_metadata(wanted)
                await asyncio.wait_for(update, timeout=PUBLISH_SECONDS)
                return
            except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
                name = type(error).__name__
                logger.warning("status %s, attempt %d hit %s", status.state, attempt + 1, name)

    async def leave(self, *, hang_up: bool = True) -> None:
        """The AI goes. When connecting two people, their call carries on without it."""
        if self.left:
            return
        self.left = True
        if self.patience:
            self.patience.let_go()
        if self.watcher:
            self.watcher.cancel()
        self.cancel_owed_reply()
        try:
            if self.interpreter:
                await self.interpreter.aclose()
                await asyncio.wait({self.closing}, timeout=1)  # it hears nothing by now
            else:
                await self.session.aclose()
            if hang_up and RELATIVE in self.ctx.room.remote_participants:
                await self.ctx.api.room.remove_participant(
                    api.RoomParticipantIdentity(room=self.ctx.room.name, identity=RELATIVE)
                )
        except api.ServerError as error:
            logger.warning("hang up hit %s", type(error).__name__)
        finally:
            self.ctx.shutdown(reason="AI left the call")

    # --- the database

    def local_time(self) -> datetime:
        return datetime.now(ZoneInfo(self.person.timezone))

    def tell(self, kind: notify.Kind, *, joinable: bool = True) -> asyncio.Task[bool]:
        """A notification for the user, in the background. The worker waits for it at the end."""
        note = notify.Note(kind, self.record.person, str(self.record.id), joinable=joinable)
        task = asyncio.create_task(notify.tell(self.record.user, note))
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)
        return task

    def in_background(self, work: Coroutine) -> None:
        """The worker waits for it at the end."""
        task = asyncio.create_task(work)
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)

    def count(self, fault: faults.Fault) -> None:
        """In the background: writing the recap can't wait for it."""
        self.in_background(faults.note(fault))

    def save(self, write: Callable[[], Awaitable[None]]) -> asyncio.Task[bool]:
        """Save in the background, trying again if the database doesn't answer."""

        async def attempts() -> bool:
            for attempt in range(SAVE_TRIES):
                try:
                    await write()
                    return True
                except StoreError as error:
                    logger.warning("save failed, attempt %d (%s)", attempt + 1, error)
                    await asyncio.sleep(2**attempt / 2)
            logger.error("gave up on a save")
            await faults.note(faults.Fault.SAVE)
            return False

        task = asyncio.create_task(attempts())
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)
        return task

    def keep_decision(self, write: Callable[[], Awaitable[None]]) -> None:
        """What the person on the line asked for or was told. It counts for every later call."""
        self.save(write)

    def saved_as(self, outcome: Outcome) -> str:
        return outcome

    def stop_making_lines(self) -> None:
        self.clips.stop()

    @property
    def payer(self) -> store.User:
        """Whose call it is. What they talk to the AI costs is counted for them alone."""
        return self.record.user

    async def finish(self) -> None:
        """After the AI has left the call. What it cost comes last, so that nothing waits for it."""
        if self.joined is not None:
            minutes = (time.monotonic() - self.joined) / 60
            self.meter.add(Service.LIVEKIT, {Unit.MINUTES: minutes})
        self.meter.feature = Feature.RECAP
        try:
            await self.write_down()
        finally:
            await usage.save(self.meter)

    async def write_down(self) -> None:
        """Save how it went, then write the recap."""
        await self.finish_checks()  # the last thing they said may be what must not be told
        # First, whatever this round was: they may have talked on the same link before.
        gone = await forget_words(self.record)
        outcome, chatted = await self.save_outcome()
        if self.unread.turns:
            await self.read_the_rest()
            outcome, chatted = await self.save_outcome()
        if outcome is not Outcome.COMPANION or not gone:
            self.words = None  # the user came in, or it broke off: there is only the recap
        saved = self.saved_as(outcome)
        if outcome is Outcome.FAILED:
            self.count(faults.Fault.CALL)
        if saved == Outcome.CONNECTED:  # not with a made-up Mammi
            self.save(lambda: store.they_talked(self.person.id))
        if self.note:
            when = await recap.when_to_call(
                self.sarvam, self.note, self.local_time(), self.language
            )
            if when:
                suggested = when.isoformat()
                self.save(lambda: store.finish_call(self.record.id, saved, suggested_at=suggested))
        await self.note_what_was_told()
        told_more = outcome is Outcome.COMPANION and (chatted or self.nobody_read)
        asked = outcome is Outcome.BUSY and self.note
        await self.free_is_over(outcome, more=bool(told_more or asked))
        if chatted:
            await self.write_recap()
        self.talk.clear()
        if self.saves:
            await asyncio.wait(self.saves)
        # Last, so that what they open is already there.
        if told_more:
            await self.tell(self.ended_well)
        elif asked:
            await self.tell(notify.Kind.ASKED)
        if chatted and self.record.kind != "direct":
            await lasting.learn(self.sarvam, self.payer, self.person)

    async def save_outcome(self) -> tuple[Outcome, bool]:
        """How it went, and whether there was a chat to write a recap of."""
        outcome = self.flow.outcome or Outcome.FAILED
        chatted = outcome in GET_A_RECAP and any(turn.by_person for turn in self.talk)
        if self.said_stop or self.alerted:  # it may have been found only after the call
            chatted = False
            self.note = None  # what sounded like a good time may be what they said
            if self.words:
                self.words.never = True
        values: dict = {"recap": "writing" if chatted else "failed" if self.nobody_read else "none"}
        if self.note and not self.unread.turns:
            values["better_time"] = self.note
        await self.save(lambda: store.finish_call(self.record.id, self.saved_as(outcome), **values))
        return outcome, chatted

    async def read_the_rest(self) -> None:
        """What Prism didn't read during the call gets much more time now. Where no model answers at
        all, we can't know if they asked us to stop, so our calls pause until the user asks them."""
        # The practice person gets a recap all the same, so theirs needs the room.
        longest = UNREAD_SECONDS if self.person.is_practice else NOBODY_READ_SECONDS
        await self.unread.read_the_rest(UNREAD_SECONDS, longest)
        left = self.unread.turns
        if not left:
            return
        logger.error("%d turns were never read by Prism", len(left))
        if any(turn.in_chat for turn in left):
            self.mood_wanted = False  # they may have said no to it
        if self.words:
            self.words.unsure = True  # and to this
        if any(
            turn.state is State.WRAP_UP and (turn.written or not turn.is_known) for turn in left
        ):
            self.note = None
        doubtful = [turn for turn in left if turn.leaves_doubt]
        # The user plays the practice person, so there only alarming words pause anything.
        if doubtful and not self.said_stop and not self.person.is_practice:
            self.keep_stop(doubtful[0].at)
            self.nobody_read = True
        if doubtful:
            self.count(faults.Fault.CALL)

    async def note_what_was_told(self) -> None:
        """So that a later call doesn't tell it again."""
        said = [turn.text for turn in self.talk if not turn.by_person]
        if not self.kept or not said:
            return
        notes = [one.text for one in self.kept]
        found = await prism.which_were_told(self.sarvam, notes, said)
        if ids := [self.kept[at].id for at in found]:
            self.save(lambda: store.told(self.person.id, ids))

    def shown(self, found: recap.Recap) -> recap.Recap:
        """What of a recap the user gets."""
        return found

    async def write_recap(self) -> None:
        talk = recap.Talk(
            user=self.user_name,
            person=self.record.person.name,
            turns=self.talk,
            now=self.local_time(),
            language=self.language,
            known=[
                *(memory.text for memory in self.memories),
                *(one.text for one in self.kept),
            ],
            mood=self.mood_wanted,
            rang=self.ended_well is notify.Kind.RANG,
        )
        try:
            if self.words:
                found, private = await recap.write_both(self.sarvam, talk)
            else:
                found, private = await recap.write(self.sarvam, talk), None
            found = self.shown(found)
        except recap.RecapError:
            self.save(lambda: store.recap_failed(self.record.id))
            self.count(faults.Fault.RECAP)
            return
        # Two saves, so that trying one again can't store the notes twice.
        if await self.save(lambda: store.save_notes(self.record, found)):
            if self.words:  # before the recap is there to be opened, so that both are
                await self.words.keep(self.sarvam, talk, private)
            done = self.save(lambda: store.save_recap(self.record, found))
            if self.words and not await done:
                await self.words.forget()
        else:
            self.save(lambda: store.recap_failed(self.record.id))

    # --- timers

    def after(self, seconds: float, event: Event) -> None:
        async def wait() -> None:
            await asyncio.sleep(seconds)
            self.timers.remove(asyncio.current_task())
            self.dispatch(event)

        self.timers.append(asyncio.create_task(wait()))

    async def say_free(self) -> None:
        """They said yes, and the user has 25 seconds. A notice for them, unless they look at the page of
        this very call. Whatever the call does next ends this wait, also when the user comes."""
        if not (self.tells_free and notify.says_free()):
            return
        await switches.fresh()
        if not switches.allows(Switched.FREE_NOTICE):
            return
        while (left := self.watched_at + WATCHED_FOR - time.monotonic()) > 0:
            await asyncio.sleep(left)
        self.said_free = True
        self.in_background(
            self.about_free(notify.Kind.FREE_NOW, str(self.record.id), notify.FREE_FOR)
        )

    def about_free(self, kind: notify.Kind, call_id: str = "", waits: int | None = None, **where):
        user, person, tag = self.record.user, self.record.person, str(self.record.id)
        return notify.about_free(user, person, kind, tag, call_id=call_id, waits=waits, **where)

    async def free_is_over(self, outcome: Outcome, *, more: bool) -> None:
        """The notice changes to how it went. `more`: browsers get another one about this call. While the
        two talk nothing is over: then `api/by_link.py` does it, once they have hung up."""
        if not self.said_free or outcome is Outcome.CONNECTED:
            return
        free = outcome in (Outcome.COMPANION, Outcome.MISSED, Outcome.HUNG_UP)
        free = free and not (self.said_stop or self.alerted)
        kind = notify.Kind.WAS_FREE if free else notify.Kind.CALL_OVER
        await self.about_free(kind, browsers=not (more or self.alerted))

    async def keep_holding(self) -> None:
        await asyncio.sleep(STILL_HOLDING_AFTER)
        try:
            await self.play(Line.STILL_HOLDING)
        except (RuntimeError, TimeoutError) as error:
            logger.warning("the wait hit %s", type(error).__name__)

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    async def watch_silence(self) -> None:
        """Ask if they are still there, then hang up. Never leave the line open in silence."""
        while True:
            await asyncio.sleep(0.5)
            talking = self.session.user_state == "speaking" or self.session.agent_state in (
                "speaking",
                "thinking",
            )
            if talking or self.flow.state not in LISTENING:
                self.touch()
            elif time.monotonic() - self.last_activity >= self.waits.silence:
                self.touch()
                if self.silence_prompts >= MAX_SILENCE_PROMPTS:
                    self.dispatch(Event.NO_ANSWER)
                else:
                    self.silence_prompts += 1
                    try:
                        await self.play(Line.STILL_THERE)
                    except (RuntimeError, TimeoutError) as error:
                        logger.warning("silence prompt hit %s", type(error).__name__)

    # --- what happens around us

    def check(self, said: str, *, over_line: bool = False) -> asyncio.Task[bool]:
        """Start reading a turn, and keep track of it so that we never leave halfway."""
        task = asyncio.create_task(self.heard(said, over_line=over_line))
        self.checks.add(task)
        task.add_done_callback(self.checks.discard)
        return task

    def begin_reading(self, state: State, said: str, alone: str | None) -> asyncio.Task:
        """Before the turn is over. `heard` uses it if nothing was added."""
        asked, written = self.last_said, self.words is not None

        async def read() -> prism.Reading:
            whole = prism.understand(
                self.sarvam, state, said, asked, self.language, written, quick=True
            )
            if alone is None:
                return await whole
            # It used to be a turn of its own. A long story before it must not hide a stop.
            only_safety = State.TRANSLATING
            return prism.joined(
                *await asyncio.gather(
                    whole, prism.understand(self.sarvam, only_safety, alone, "", self.language)
                )
            )

        task = asyncio.create_task(read())
        self.early = ((state, said.split(), asked, written), task)
        return task

    async def quiet_for(self, said: str, alone: str | None) -> float:
        """How much silence ends this turn."""
        state = self.flow.state
        if state not in (State.CHECKING_THEM, State.COMPANION) or not self.disclosed.is_set():
            return patience.quiet_for(state, said, None, None, None)
        # Shielded: they may go on, but `heard` may need it.
        found = await asyncio.shield(self.begin_reading(state, said, alone))
        return patience.quiet_for(
            state, said, found.event, found.breaks_off, found.more, hurried=self.patience.hurried
        )

    async def heard(self, said: str, *, over_line: bool = False) -> bool:
        """Work out what a turn means. True if the chat model should stay quiet."""
        if not said.strip():
            return True
        self.cancel_owed_reply()  # they went on, so one reply will cover it all
        # "Hello?" said over the opening isn't an answer to its question.
        safety_only = over_line and not self.disclosed.is_set()
        await self.disclosed.wait()  # nothing cuts the AI disclosure short
        state = self.flow.state
        started = time.perf_counter()
        # "Don't tell him any of this" may well be the last thing they say, over our last line or
        # just as the user joins. From then on the AI hears nothing, so this was said to it. Half a
        # sentence at that moment comes once the session closes: LiveKit then ends the turn.
        chat_over = self.flow.chatted and self.flow.outcome in GET_A_RECAP
        in_chat = state is State.COMPANION or chat_over
        if in_chat:
            self.talk.append(recap.Turn(True, said.strip()))
        asked_in = State.ENDED if chat_over else state
        asked = self.last_said
        written = self.words is not None
        early, self.early = self.early, None
        if waited := early is not None and early[0] == (asked_in, said.split(), asked, written):
            understanding = early[1]
        else:
            understanding = prism.understand(
                self.sarvam, asked_in, said, asked, self.language, written
            )
        reading, _ = await asyncio.gather(understanding, self.take_back(said))
        event, unfinished = reading.event, reading.unfinished
        logger.info("Prism %.2f s in %s: %s", time.perf_counter() - started, state, event)
        missed = None
        if reading.failed:
            missed = self.unread.add(Turn(asked_in, said, asked, in_chat=in_chat, written=written))
        else:
            self.unread.prism_answers()
        was_off = self.words is None or self.words.off
        self.keep_wishes(reading, in_chat=in_chat)
        chat_may_come = not in_chat and event not in (Event.STOP, Event.EMERGENCY)
        if self.words and self.words.off and not was_off and chat_may_come:
            await self.write_nothing()
        if missed:
            await self.unread.look_first(missed)
        if safety_only or self.flow.state is not state:
            # Not an answer, or the call moved on while it was being read. Only safety matters.
            self.act_on_safety(reading)
            return True
        unsure_since = datetime.now(UTC) if reading.ask_them else None
        if event is Event.EMERGENCY and reading.stops:
            self.keep_stop(unsure_since)
        if state is State.WRAP_UP and event is None:
            refused = reading.no_words or (self.words and self.words.refused)
            if not refused:  # the user would read it, and is never told of a no
                self.note = said.strip()[:200]
            event = Event.GAVE_TIME
        if event and self.dispatch(event, unsure_since=unsure_since):
            return True
        if state is not State.COMPANION:
            return True
        if over_line:
            self.owe_reply(AFTER_LINE_SECONDS)
        elif (unfinished and not waited) or self.session.user_state == "speaking":
            self.owe_reply(self.waits.mid_sentence)
            return True
        return False

    def keep_stop(self, unsure_since: datetime | None = None) -> None:
        """No later call may come from us. If nobody is sure that they said it, our calls pause until
        the user has asked them."""
        self.said_stop = True
        if unsure_since:
            self.keep_decision(lambda: store.may_have_stopped(self.person.id, unsure_since))
        else:
            self.keep_decision(lambda: store.stop_calls(self.person.id))

    def keep_doubt(self, reading: prism.Reading) -> None:
        """Our words heard a stop and Prism wasn't sure. The first time, our calls pause until the user
        has asked them, and the call goes on: it may have been about something else. Whoever says it
        twice means it."""
        if not reading.may_stop:
            return
        again, self.doubted_since = self.doubted_since, self.doubted_since or datetime.now(UTC)
        if self.words:
            self.words.unsure = True  # so nothing of this call is written down
        if again:
            self.dispatch(Event.STOP, unsure_since=again)
        elif not self.said_stop:
            since = self.doubted_since
            self.keep_decision(lambda: store.may_have_stopped(self.person.id, since))

    def alert(self) -> None:
        """The user is told at once, and once."""
        if not self.alerted:
            self.alerted = True
            # When it is found only after the call, nobody is on the line to join.
            self.tell(notify.Kind.EMERGENCY, joinable=not self.left)

    def keep_wishes(self, reading: prism.Reading, *, in_chat: bool) -> None:
        """What must not be noted or written down, whenever it is read."""
        self.keep_doubt(reading)
        if reading.refuses_mood:  # for later calls too, whether or not this one notes a mood
            self.mood_wanted = False
            self.keep_decision(lambda: store.refuse_mood(self.person.id))
        if self.words and self.words.heard(reading, in_chat=in_chat):
            self.save(lambda: saved_words.refuse(self.person.id))

    def act_on_safety(self, reading: prism.Reading, said_at: datetime | None = None) -> None:
        unsure_since = (said_at or datetime.now(UTC)) if reading.ask_them else None
        if reading.event is Event.EMERGENCY and reading.stops:
            # Only the emergency decides what the AI does next, but the stop counts too.
            self.keep_stop(unsure_since)
        if reading.event in (Event.STOP, Event.EMERGENCY):
            self.dispatch(reading.event, unsure_since=unsure_since)

    def read_late(self, turn: Turn, reading: prism.Reading) -> None:
        """Prism has read a turn that it didn't answer for at first."""
        self.keep_wishes(reading, in_chat=turn.in_chat)
        if reading.no_words and turn.state is State.WRAP_UP:
            self.note = None
        self.act_on_safety(reading, turn.at)

    def looked(self, turn: Turn, found: safety.Found) -> None:
        """105B or the word lists have looked at a turn that Prism didn't read."""
        if found.stop and found.emergency:
            self.keep_stop(turn.at)
        if found.emergency:
            self.dispatch(Event.EMERGENCY)
        elif found.stop:
            self.dispatch(Event.STOP, unsure_since=turn.at)

    def owe_reply(self, quiet_for: float) -> None:
        """Answer once nobody has spoken for a moment, unless another turn arrives first."""

        async def wait() -> None:
            quiet_since = time.monotonic()
            while time.monotonic() - quiet_since < quiet_for:
                await asyncio.sleep(0.05)
                if "speaking" in (self.session.user_state, self.session.agent_state):
                    quiet_since = time.monotonic()
            self.owed = None
            if self.flow.state is State.COMPANION and not self.left:
                self.session.generate_reply()

        self.cancel_owed_reply()
        self.owed = asyncio.create_task(wait())

    def cancel_owed_reply(self) -> None:
        if self.owed:
            self.owed.cancel()
            self.owed = None

    async def is_only_listening(self, event: stt.SpeechEvent) -> bool:
        """Whether these words, said while the companion talks, are just "हाँ" or "अच्छा"."""
        words = (
            stt.SpeechEventType.INTERIM_TRANSCRIPT,
            stt.SpeechEventType.PREFLIGHT_TRANSCRIPT,
            stt.SpeechEventType.FINAL_TRANSCRIPT,
        )
        if event.type not in words or not event.alternatives:
            return False
        said = event.alternatives[0].text.strip()
        speech = self.session.current_speech
        talking = self.session.agent_state == "speaking" and speech and speech.allow_interruptions
        if not said or not talking or self.flow.state is not State.COMPANION:
            return False
        if self.unread.turns:  # Prism has more important things to answer
            return False
        if not await prism.is_only_listening(self.sarvam, said, self.language):
            return False
        if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT:
            logger.info("listening sound, carrying on")
            self.listening_sound = (said, time.monotonic())
            if self.session.agent_state != "speaking":  # she finished while Prism was reading
                self.answer_overlap()
        return True

    def answer_overlap(self) -> None:
        said, when = self.listening_sound
        self.listening_sound = ("", 0.0)
        recent = time.monotonic() - when < OVERLAPPED_ANSWER_SECONDS
        if said and recent and self.flow.state is State.COMPANION and not self.left:
            self.turns.append(said)
            self.talk.append(recap.Turn(True, said))
            self.session.generate_reply(user_input=said)

    def on_item(self, event) -> None:
        item = event.item
        role = getattr(item, "role", None)
        if role == "assistant":
            self.last_said = item.text_content or ""
            if self.flow.state is State.COMPANION and self.last_said:
                self.talk.append(recap.Turn(False, self.last_said))
        elif role == "user":
            said = item.text_content or ""
            if said in self.turns:  # already read. LiveKit may give the message a new ID
                self.turns.remove(said)
            else:
                # Spoken over a line that can't be interrupted, so it skipped the agent's hook.
                self.check(said, over_line=True)
        metrics = getattr(item, "metrics", None) or {}
        if "e2e_latency" in metrics:
            logger.info(
                "reply %.2f s (first word %.2f, first audio %.2f)",
                metrics["e2e_latency"],
                metrics.get("llm_node_ttft", 0),
                metrics.get("tts_node_ttfb", 0),
            )

    def on_user_state(self, event) -> None:
        self.touch()
        if event.new_state == "speaking":
            self.silence_prompts = 0

    def on_agent_state(self, event) -> None:
        self.touch()
        if event.old_state == "speaking" and self.session.user_state != "speaking":
            self.answer_overlap()

    def on_error(self, event) -> None:
        if self.interpreter:
            return  # the session is closing, and the interpreter reports its own trouble
        logger.warning("%s error", type(event.source).__name__)
        if not getattr(event.error, "recoverable", False):
            self.dispatch(Event.SERVICE_ERROR)

    def on_track(self, publication, participant) -> None:
        # The user's microphone is heard only to translate it, and only once both were told.
        if participant.identity == RELATIVE or (participant.identity == HOST and self.interpreter):
            publication.set_subscribed(True)

    def on_participant(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == HOST:
            self.dispatch(Event.I_JOINED)

    def on_participant_left(self, participant: rtc.RemoteParticipant) -> None:
        if participant.identity == RELATIVE:
            self.dispatch(Event.HUNG_UP)
        elif participant.identity == HOST:
            self.dispatch(Event.I_LEFT)

    def on_data(self, packet: rtc.DataPacket) -> None:
        # Browsers can't publish data, so only our API can send this.
        if packet.participant is None and packet.topic == ANSWER_TOPIC:
            if packet.data == DECLINE:
                self.dispatch(Event.I_DECLINED)
            elif packet.data == NO_TRANSLATION:
                self.dispatch(Event.NO_TRANSLATION)
            elif packet.data == WATCHING:
                self.watched_at = time.monotonic()


running: dict[str, Call | StrangerCall] = {}  # by job ID


async def close_room(ctx: JobContext) -> None:
    await ctx.api.room.delete_room(api.DeleteRoomRequest(room=ctx.job.room.name))


async def after_call(ctx: JobContext) -> None:
    """LiveKit allows five minutes here, long after the people have gone."""
    if await elephant.after_talk(ctx):
        return
    call = running.pop(ctx.job.id, None)
    await ctx.room.disconnect()  # the AI is out of the room before any of this work
    if call:
        call.stop_making_lines()
        if opening := call.clips.ready.get(Line.OPENING):
            voice.drop(opening)
        if not call.never_began:
            await call.finish()


async def message_call(ctx: JobContext, record: store.Call) -> Call | None:
    """For someone who rang another account and got no answer. None if it may not go ahead."""
    from .message import MessageCall, on_the_line

    try:
        rang = await direct.for_message(record.id)
    except StoreError as error:
        logger.error("no message without the database (%s)", error)
        return None
    if rang is None or not may_leave_message(record.person, datetime.now().astimezone()):
        return None
    person = on_the_line(rang.caller.user, rang.caller.person, record.person)
    return MessageCall(ctx, record, person, rang.caller.user)


def acted_call(ctx: JobContext, record: store.Call) -> Call | None:
    """A made-up Mammi answers. None for anyone real, whatever the API says."""
    from .mammi import ActedCall

    return ActedCall(ctx, record) if mammi.may_answer(record.person) else None


async def join_family(ctx: JobContext) -> None:
    """A call for up to twelve. If the AI can't come, they go on talking without it."""
    from .family import family_call

    found = await family_call(ctx)
    if found:
        running[ctx.job.id] = found
        await found.run()
        return
    status = FamilyStatus(note=FamilyNote.FAILED).dump()
    wanted = api.UpdateRoomMetadataRequest(room=ctx.job.room.name, metadata=status)
    try:
        await ctx.api.room.update_room_metadata(wanted)
    except (TimeoutError, aiohttp.ClientError, api.ServerError) as error:
        logger.warning("a family's room hit %s", type(error).__name__)  # it may be gone
    ctx.shutdown(reason="no such family call")


@server.rtc_session(agent_name=agent_name(), on_session_end=after_call)
async def call(ctx: JobContext) -> None:
    protect_logs()
    if is_elephants(ctx.job.room.name):
        await elephant.talk(ctx)
        return
    if family_call_id(ctx.job.room.name):
        await join_family(ctx)
        return
    try:
        record = await store.find_call(UUID(call_id(ctx.job.room.name)))
        if not record and (stranger := await for_guard(ctx, UUID(call_id(ctx.job.room.name)))):
            running[ctx.job.id] = stranger
            await stranger.run()
            return
        memories, kept = [], []
        if record:
            memories, kept = await asyncio.gather(
                lasting.remembered(record.user, record.person), store.for_jumbo(record.person.id)
            )
    except StoreError as error:
        logger.error("no call without the database (%s)", error)
        record = None
    if record and record.kind == "direct":
        made = await message_call(ctx, record)
    elif record and not why_not_call(record.person, datetime.now().astimezone()):
        acted = ctx.job.metadata == ACTOR
        if record.kind == "phone":
            from .by_phone import phone_call

            made = await phone_call(ctx, record, memories, kept)
        else:
            made = acted_call(ctx, record) if acted else Call(ctx, record, memories, kept)
    else:
        made = None
    # The API refuses these too, but a stop can arrive after the link was opened.
    if made is None:
        await close_room(ctx)
        ctx.shutdown(reason="this call is not allowed")
        return
    made.trial = ctx.job.metadata == TRIAL
    # Nothing a made-up Mammi says is written down, and on a phone no page tells them that it would be.
    if ctx.job.metadata != ACTOR and made.record.kind != "phone":
        made.words = await for_call(made.record, made.person, made.memories)
    running[ctx.job.id] = made
    await running[ctx.job.id].run()
