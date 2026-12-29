"""The elephant in a live talk: he hears while he speaks, and works with tools.

He is in a room of his own with the user. Saaras hears, Sarvam 105B understands and picks a tool, and
Bulbul speaks. `hands.py` decides whether a tool may do anything. Every turn is read by Prism beside the
model, and nothing that the model says or picks gets any further before that answer is there. Only a
fixed line says that something was done. Nothing said is kept or logged.
"""

import asyncio
import json
import logging
import time
from uuid import uuid4

from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RunContext,
    StopResponse,
    function_tool,
    llm,
    room_io,
    stt,
)
from livekit.plugins import sarvam

from .. import faults, store, usage
from ..config import app_name
from ..core import answers, live_tell, today
from ..core.age import USUAL_PACE
from ..core.language import Language, code
from ..core.live_tell import Heard, given
from ..core.prices import Feature, Service, Unit
from ..core.words.shape import Answer
from ..hands import Hands, Say, refused
from ..rooms import ELEPHANT_TOPIC, SPEAKER
from ..sarvam import prism, voice
from .costs import count

logger = logging.getLogger("elefonto.elephant")

CHECK_SECONDS = 1.5
# What they say is looked through for danger. If that is slow or fails, it is asked once more beside it.
ASK_AGAIN_AFTER = 0.8
DANGER_SECONDS = 3
SHORT = 4  # words. "Yes, do it" needs no model, "yes, and then Papa" does
LAST_LINE_SECONDS = 12
LAST_WORDS_SECONDS = 2  # until Saaras has written down what they said as they closed him


def build_session(language: Language) -> AgentSession:
    session = AgentSession(
        stt=sarvam.STTRealtime(
            model="saaras:v4",
            language="auto",  # he follows them from one language to another
            mode="codemix",
            stream_type="fast",
            vad_min_silence_ms=live_tell.END_OF_TURN_MS,
        ),
        llm=sarvam.LLM(model="sarvam-105b", reasoning_effort="none", max_tokens=300),
        tts=sarvam.TTS(
            model=voice.COMPANION_MODEL,
            target_language_code=code(language),
            speaker=voice.COMPANION_VOICE[language],
            pace=USUAL_PACE,
        ),
        vad=None,  # Saaras detects speech itself
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"min_delay": 0.1},
            # As on calls: only Sarvam's models, and nothing said over him is lost.
            "interruption": {"mode": "vad", "discard_audio_if_uninterruptible": False},
        },
        aec_warmup_duration=None,
        user_away_timeout=live_tell.AWAY_SECONDS,
        max_tool_steps=4,
    )
    count(usage.current(), session.stt, session.llm, session.tts)
    return session


def _last_said(ctx: llm.ChatContext) -> tuple[str, int]:
    """All they said since he last spoke, and which turn it is."""
    parts, turn = [], 0
    for item in ctx.items:
        if item.type != "message":
            continue
        if item.role == "user":
            turn += 1
            parts.append(item.text_content or "")
        elif item.role == "assistant":
            parts = []
    return " ".join(parts).strip(), turn


def _written_down(event: stt.SpeechEvent) -> list[str]:
    if event.type != stt.SpeechEventType.FINAL_TRANSCRIPT or not event.alternatives:
        return []
    return [said] if (said := event.alternatives[0].text.strip()) else []


def _calls(chunk) -> list:
    return chunk.delta.tool_calls if isinstance(chunk, llm.ChatChunk) and chunk.delta else []


def _text(chunk) -> str:
    if isinstance(chunk, str):
        return chunk
    return (chunk.delta.content or "") if isinstance(chunk, llm.ChatChunk) and chunk.delta else ""


def _pick(tool: str) -> llm.ChatChunk:
    """As if the model had picked it. LiveKit runs it only once the turn is really over."""
    call = llm.FunctionToolCall(name=tool, arguments="{}", call_id=f"call_{uuid4().hex[:12]}")
    return llm.ChatChunk(
        id=call.call_id, delta=llm.ChoiceDelta(role="assistant", tool_calls=[call])
    )


class Elephant(Agent):
    def __init__(self, hands: Hands, client, show, on_danger, on_bye) -> None:
        super().__init__(instructions=live_tell.instructions(app_name()))
        self.hands, self.client, self.show = hands, client, show
        self.on_danger, self.on_bye = on_danger, on_bye
        self.checks: dict[tuple[str, str | None], asyncio.Task[Heard]] = {}
        self.unread: list[str] = []  # what they said, until the check of it has had its effect
        self.saying = ""  # what he says now, or said last
        self.model_asked = False  # whether that was a question of the model's own
        self.cut_in: asyncio.Task | None = None
        if hands:
            hands.has_agreed = self._has_agreed
        self.over = False

    # --- hearing

    async def stt_node(self, audio, model_settings):
        """ "Hmm" and "हाँ" while he talks don't stop him, unless he has just asked something."""
        async for event in Agent.default.stt_node(self, audio, model_settings):
            if isinstance(event, stt.SpeechEvent):
                self._make_room(event)
                said = _written_down(event)
                self.unread += said
                if await self._is_only_listening(event):
                    self.unread = [one for one in self.unread if one not in said]
                    self.show({"type": "loud"})
                    continue
            yield event

    def _make_room(self, event: stt.SpeechEvent) -> None:
        """He goes quiet at the first sound of theirs, long before there are words to stop for. A voice
        that goes on then is no "hmm", nor his own echo, which goes quiet with him: so he stops."""
        if event.type == stt.SpeechEventType.START_OF_SPEECH:
            if self.session.agent_state == "speaking":
                self.show({"type": "low"})
                self.cut_in = asyncio.create_task(self._stop_if_they_go_on())
        elif event.type == stt.SpeechEventType.END_OF_SPEECH:
            if self.cut_in:
                self.cut_in.cancel()
            self.show({"type": "loud"})

    async def _stop_if_they_go_on(self) -> None:
        await asyncio.sleep(live_tell.CUTS_IN_AFTER)
        if self.session.agent_state != "speaking":
            return
        try:
            await self.session.interrupt()
        except RuntimeError:
            pass  # the line about 112 is said to its end

    async def _is_only_listening(self, event: stt.SpeechEvent) -> bool:
        words = (
            stt.SpeechEventType.INTERIM_TRANSCRIPT,
            stt.SpeechEventType.PREFLIGHT_TRANSCRIPT,
            stt.SpeechEventType.FINAL_TRANSCRIPT,
        )
        if event.type not in words or not event.alternatives:
            return False
        said = event.alternatives[0].text.strip()
        if not said or self.session.agent_state != "speaking" or len(said.split()) > 3:
            return False
        if self.hands.asked or self.saying.rstrip().endswith("?") or live_tell.cuts_in(said):
            return False
        return await prism.is_only_listening(self.client, said, self.hands.language)

    def _check(self, said: str) -> asyncio.Task[Heard]:
        """One question for each thing said, also when LiveKit begins a reply twice."""
        about = self.hands.waiting()
        if (said, about) not in self.checks:
            self.checks[said, about] = asyncio.create_task(self._ask_prism(said, about))
        return self.checks[said, about]

    async def _ask_prism(self, said: str, about: str | None) -> Heard:
        state = prism.turn(said, self.hands.language, self.saying)
        if about:
            state["asked_about"] = about
        questions = live_tell.questions(about)

        def ask() -> asyncio.Task:
            return asyncio.create_task(
                prism.ask_safely(DANGER_SECONDS, self.client, questions, state)
            )

        asked = {ask()}
        try:
            done, _ = await asyncio.wait(asked, timeout=ASK_AGAIN_AFTER)
            if not done or done.pop().result() is None:
                asked.add(ask())
            for answer in asyncio.as_completed(asked):
                if (found := await answer) is not None:
                    return live_tell.read(found)
            return live_tell.read(None)
        finally:
            for one in asked:
                one.cancel()

    async def looked_through(self, said: str) -> Heard:
        """What they said last, with everything that he hasn't got to yet."""
        before = " ".join(self.unread)
        whole = before if said in before else f"{before} {said}".strip()
        waits = {one for one in self.checks.values() if not one.done()}
        if whole:
            waits.add(self._check(whole))
        found = await asyncio.gather(*waits)
        return Heard(danger=any(h.danger for h in found), checked=all(h.checked for h in found))

    async def _has_agreed(self, about: str) -> bool:
        """To a question that the model asked in its own words, before it used the tool."""
        if not self.model_asked or not self.hands.heard.checked:
            return False
        state = prism.turn(self.hands.said, self.hands.language, self.saying)
        found = await prism.ask_safely(
            CHECK_SECONDS, self.client, live_tell.AGREES_TO, state | {"asked_about": about}
        )
        return live_tell.read(found).agrees

    # --- thinking

    async def llm_node(self, chat_ctx, tools, model_settings):
        """The model and the check run side by side. What the model wants waits for the check."""
        if self.over:
            return
        said, turn = _last_said(chat_ctx)
        after_a_tool = bool(chat_ctx.items) and chat_ctx.items[-1].type == "function_call_output"
        if not said and not after_a_tool:
            return
        hands = self.hands
        if said and not after_a_tool:
            hands.language = live_tell.spoken_in(
                said, hands.language, Language(hands.user.language)
            )
        ctx = self._with_facts(chat_ctx)
        thinking = asyncio.create_task(self._think(ctx, tools, model_settings))
        try:
            if said and not after_a_tool:
                if not self.unread:
                    self.unread.append(said)
                # Whoever cuts him off ends this reply, never the check.
                heard = await asyncio.shield(self._check(said))
                self.unread = [one for one in self.unread if one not in said]
                hands.hears(said, turn, heard)
                hands.new_words(heard)
                if not heard.checked:
                    self.show({"type": "unchecked"})  # 112 stands on the screen beside him
                    missed = answers.text(Answer.MISSED, hands.language)
                    self._will_say(missed)
                    yield missed  # nothing is done or answered that nobody has looked through
                    return
                if heard.danger:
                    self.over = True
                    self.on_danger()
                    return
                if self.over:  # they closed him while this was looked through
                    return
                if heard.unfinished and not heard.agrees:
                    # If they go on, LiveKit drops this reply, and the next turn has all of it.
                    await asyncio.sleep(live_tell.MORE_TO_COME)
                if heard.agrees and hands.asked and len(said.split()) <= SHORT:
                    yield _pick("yes_do_it")
                    return
                if heard.harmful:
                    thinking.cancel()
                    thinking = asyncio.create_task(
                        self._think(self._with(ctx, _HARMFUL), [], model_settings)
                    )
            text, calls = await thinking
            if self.over:
                return
            if not calls and (better := await self._better(text)):
                logger.info("a reply wasn't fit, so the model is asked again")
                again = self._with(ctx, better.format(said=text))
                text, calls = await self._think(again, tools, model_settings)
                if not calls and (live_tell.says_a_number(text) or await self._claims(text)):
                    text = answers.text(Answer.MISSED, hands.language)
            if calls:  # words beside a tool would speak of what isn't done yet
                for chunk in calls:
                    yield chunk
            elif text.strip():
                self._will_say(text)
                self.model_asked = "?" in text
                yield text
        finally:
            thinking.cancel()

    async def _think(self, ctx, tools, model_settings) -> tuple[str, list[llm.ChatChunk]]:
        text, calls = [], []
        async for chunk in Agent.default.llm_node(self, ctx, tools, model_settings):
            if found := _calls(chunk):  # without the words that came with them
                delta = llm.ChoiceDelta(role="assistant", tool_calls=found)
                calls.append(llm.ChatChunk(id=chunk.id, delta=delta))
            text.append(_text(chunk))
        return "".join(text), calls

    async def _better(self, text: str) -> str | None:
        """What the model has to change before this can be said."""
        if live_tell.says_a_number(text):
            return _NO_NUMBERS
        if await self._claims(text):
            return _NOTHING_DONE
        if live_tell.shows_gender(text, live_tell.voice_of(text, self.hands.language)):
            return _NO_GENDER
        return None

    async def _claims(self, text: str) -> bool:
        if not live_tell.may_claim(text):
            return False
        state = {"assistant_said": text}
        return live_tell.claims(
            await prism.ask_safely(CHECK_SECONDS, self.client, live_tell.CLAIM, state)
        )

    def _with(self, ctx: llm.ChatContext, text: str) -> llm.ChatContext:
        more = ctx.copy()
        more.add_message(role="system", content=text)
        return more

    def _with_facts(self, ctx: llm.ChatContext) -> llm.ChatContext:
        """What is so now, behind the instructions. It isn't kept in the talk, so it is never old."""
        fresh = ctx.copy()
        at = next((n + 1 for n, one in enumerate(fresh.items) if _is_system(one)), 0)
        fresh.items.insert(at, llm.ChatMessage(role="system", content=[self.hands.facts()]))
        return self._with(fresh, live_tell.answer_in(self.hands.language))

    # --- speaking

    def _will_say(self, text: str) -> None:
        self.saying, self.model_asked = text, False
        self.hands.says(text)

    async def tts_node(self, text, model_settings):
        """Each reply in the voice of its own language."""
        whole = "".join([part async for part in text])
        language = live_tell.voice_of(whole, self.hands.language)
        if hasattr(self.session.tts, "update_options"):
            self.session.tts.update_options(
                target_language_code=code(language), speaker=voice.COMPANION_VOICE[language]
            )

        async def parts():
            yield whole

        async for frame in Agent.default.tts_node(self, parts(), model_settings):
            yield frame

    def finish(self, result) -> str:
        """A fixed line is said as it is. Anything else goes back to the model as facts."""
        if isinstance(result, Say):
            self._will_say(result.text)
            self.session.say(result.text)
            raise StopResponse
        if result == {"status": "opened"}:
            raise StopResponse
        return json.dumps(result, ensure_ascii=False)

    # --- his tools

    @function_tool
    async def set_reminder(
        self,
        _context: RunContext,
        person: str,
        day: str,
        time: str,
        note: str | None = None,
        repeat: str | None = None,
    ) -> str:
        """Make a new reminder for the user to call someone. Use it as soon as person, day and time are
        known.

        Args:
            person: Theirs in the list of people, such as p2.
            day: As they said it, in English: "today", "tomorrow", "day after tomorrow" or a weekday such
                as "sunday". Only for a day of a month YYYY-MM-DD. Empty if they didn't say one.
            time: As HH:MM, 24 hours. Empty if they didn't say one.
            note: What they want to talk about on the call, in the user's words. Only if they said so,
                never just that they want to call. Usually empty: never ask for it.
            repeat: "daily" or "weekly", only if they asked for every day or every week.
        """
        return self.finish(
            await self.hands.remind(
                self.hands.person_of(person), *map(given, (day, time, note, repeat))
            )
        )

    @function_tool
    async def change_reminder(
        self,
        _context: RunContext,
        reminder: str,
        day: str | None = None,
        time: str | None = None,
        note: str | None = None,
        repeat: str | None = None,
    ) -> str:
        """Change a reminder that is on the list, also one that was just made: "make it seven". Give
        only what changes.

        Args:
            reminder: Its number in the list of reminders, such as r1, or "last" for the one
                you have just set or changed.
            day: The new day, in English: "tomorrow", a weekday such as "sunday", or YYYY-MM-DD.
            time: The new time as HH:MM, 24 hours.
            note: The new note.
            repeat: "daily", "weekly" or "never".
        """
        return self.finish(
            await self.hands.move(
                self.hands.reminder_of(reminder), *map(given, (day, time, note, repeat))
            )
        )

    @function_tool
    async def delete_reminder(self, _context: RunContext, reminder: str) -> str:
        """Delete one reminder from the list. It asks for a yes first.

        Args:
            reminder: Its number in the list of reminders, such as r1, or "last" for the one
                you have just set or changed.
        """
        return self.finish(await self.hands.delete(self.hands.reminder_of(reminder)))

    @function_tool
    async def take_back(self, _context: RunContext) -> str:
        """Undo the last thing that was done in this talk: "undo that", "no, forget it"."""
        return self.finish(await self.hands.take_back())

    @function_tool
    async def not_today(self, _context: RunContext, person: str) -> str:
        """The user says that they won't call this person today: "not Papa today". Not for a no to a
        question of yours.

        Args:
            person: Theirs in the list of people, such as p2.
        """
        return self.finish(await self.hands.not_today(self.hands.person_of(person)))

    @function_tool
    async def we_talked(self, _context: RunContext, person: str) -> str:
        """The user says that they talked to this person today, outside the app.

        Args:
            person: Theirs in the list of people, such as p2.
        """
        return self.finish(await self.hands.talked(self.hands.person_of(person)))

    @function_tool
    async def call_someone(self, _context: RunContext, person: str) -> str:
        """The user wants to call this person now. It asks for a yes first.

        Args:
            person: Theirs in the list of people, such as p2.
        """
        return self.finish(await self.hands.call(self.hands.person_of(person)))

    @function_tool
    async def open_page(self, _context: RunContext, page: str, person: str | None = None) -> str:
        """Show a page of the app. "person" has their last talk, their consent and how to delete them.
        "settings" has the alerts and deleting everything, "voice" the user's own voice.

        Args:
            page: today, calendar, week, people, person, settings, voice or guide.
            person: Their number, only for the page "person".
        """
        return self.finish(await self.hands.open(given(page), self.hands.person_of(person)))

    @function_tool
    async def yes_do_it(self, _context: RunContext) -> str:
        """The user has agreed to what was just asked. Never use it before they have."""
        return self.finish(await self.hands.agreed())

    @function_tool
    async def goodbye(self, _context: RunContext) -> str | None:
        """The user is finished: "that's all", "bye", "stop listening". Not for a plain "no"."""
        if not self.hands.heard.finished:
            return self.finish(refused("they aren't finished. Answer what they said"))
        self.on_bye()
        raise StopResponse


_HARMFUL = (
    "What they just asked could hurt, trick or pester someone. Say in a few kind words that you won't "
    "help with that. Offer nothing instead."
)
_NOTHING_DONE = (
    'You were about to say "{said}", but nothing was done. Use the right tool now if everything it '
    "needs is known. If something is missing, ask for it. If no tool can do it, say that you can't."
)

_NO_NUMBERS = (
    'You were about to say "{said}". The numbers of the lists are only for the tools. Look the person '
    "up yourself and use the tool, or ask for them by name."
)
_NO_GENDER = (
    'You were about to say "{said}". Say the same, but so that nothing shows whether you or the user '
    "is a man or a woman, as in 'यह मुझसे नहीं होगा' or 'अभी फ़ोन करें?'."
)


def _is_system(item) -> bool:
    return item.type == "message" and item.role in ("system", "developer")


class Talk:
    """One live talk, from the press to its end."""

    def __init__(self, ctx: JobContext, user: store.User, zone: str) -> None:
        self.ctx, self.user = ctx, user
        self.meter = usage.begin(Feature.ELEPHANT)  # before anything that asks Sarvam
        self.meter.count_for(user)
        self.client = voice.client()
        language = Language(user.language)
        self.hands = Hands(user, zone, self.show, language)
        self.session = build_session(language)
        self.elephant = Elephant(self.hands, self.client, self.show, self.danger, self.bye)
        self.tasks: set[asyncio.Task] = set()
        self.joined: float | None = None
        self.ending = False
        self.closing: asyncio.Task[Heard] | None = None
        self.lost = False  # his line broke while they spoke, or before all was looked through

    def run_beside(self, work) -> None:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def show(self, event: dict) -> None:
        """To their screen only, in order."""
        self.run_beside(self._show(json.dumps(event, ensure_ascii=False)))

    async def _show(self, event: str) -> None:
        try:
            await self.ctx.room.local_participant.publish_data(
                event, reliable=True, topic=ELEPHANT_TOPIC
            )
        except Exception as error:  # noqa: BLE001  the page is gone, and what was saved stays saved
            logger.warning("the page didn't get something (%s)", type(error).__name__)

    async def run(self) -> None:
        await asyncio.gather(self.hands.look(), self.ctx.connect())
        self.hands.known |= self.suggested()
        self.joined = time.monotonic()
        me = self.ctx.room.local_participant
        me.register_rpc_method("press", self.pressed)
        self.session.on("user_state_changed", self.on_user_state)
        self.session.on("error", self.on_error)
        self.session.on("close", lambda _event: self.leave())
        self.session.on("conversation_item_added", self.on_item)
        await self.session.start(
            agent=self.elephant,
            room=self.ctx.room,
            room_options=room_io.RoomOptions(participant_identity=SPEAKER, text_input=False),
            record=False,  # never upload audio, transcripts or traces
        )
        self.show({"type": "ready"})
        self.run_beside(self.not_for_ever())

    def suggested(self) -> set[int]:
        best = today.suggest(self.hands.people, self.hands.now()) if self.hands.people else None
        return {best.person.id} if best else set()  # "not today" is about them

    async def pressed(self, data: rtc.RpcInvocationData) -> str:
        """A button beside what he asked or did."""
        if data.caller_identity != SPEAKER:
            return "no"
        what, _, n = data.payload.partition(":")
        if what == "close":
            return await self.closed()
        if what == "yes":
            result = await self.hands.agreed(pressed=True)
        elif what == "undo" and n.isdigit():
            result = await self.hands.take_back(int(n))
        else:
            return "no"
        if isinstance(result, Say):
            self.elephant._will_say(result.text)
            self.session.say(result.text)
        return "ok" if isinstance(result, Say) or result["status"] == "opened" else "no"

    # --- the end

    async def closed(self) -> str:
        """They closed him, perhaps in the middle of a sentence. Nothing more is answered or done, but the
        page waits for this: someone may be in danger."""
        if self.ending:
            return "unchecked" if self.lost else "ok"  # 112 is on the screen if it has to be
        heard = await self.last_words()
        self.leave(after=0.3)
        return "danger" if heard.danger else "ok" if heard.checked else "unchecked"

    async def last_words(self) -> Heard:
        """Asked twice at the same moment, it looks once."""
        self.closing = self.closing or asyncio.create_task(self._last_words())
        return await asyncio.shield(self.closing)

    async def _last_words(self) -> Heard:
        self.elephant.over = True
        spoke = self.session.user_state == "speaking"
        try:
            self.session.interrupt()
            self.session.input.set_audio_enabled(False)  # so that LiveKit ends the sentence itself
            said = await self.session.commit_user_turn(
                transcript_timeout=LAST_WORDS_SECONDS, stt_flush_duration=1, skip_reply=True
            )
        except RuntimeError as error:
            logger.warning("the end of a talk hit %s", type(error).__name__)
            said = ""
        if spoke and not said:
            return Heard(checked=False)  # there was a voice, and nobody knows what it said
        return await self.elephant.looked_through(said)

    def danger(self) -> None:
        """First on the screen, then said to its end, and then he goes."""
        self.show({"type": "danger"})
        self.run_beside(self.say_112())

    async def say_112(self) -> None:
        self.ending = True
        line = answers.text(Answer.DANGER, self.hands.language)
        try:
            async with asyncio.timeout(LAST_LINE_SECONDS):
                await self.session.interrupt(force=True)
                await self.session.say(line, allow_interruptions=False)
        except (RuntimeError, TimeoutError) as error:
            logger.warning("the line about 112 hit %s", type(error).__name__)
        self.leave()

    def bye(self) -> None:
        self.show({"type": "bye"})
        self.leave(after=0.3)

    async def not_for_ever(self) -> None:
        await asyncio.sleep(live_tell.MINUTES * 60)
        if self.ending or self.closing:
            return
        heard = await self.last_words()  # they may be in the middle of a sentence
        if heard.danger:
            return self.danger()
        if not heard.checked:
            self.show({"type": "unchecked"})
        self.bye()

    def leave(self, after: float = 0) -> None:
        async def go() -> None:
            await asyncio.sleep(after)
            self.ctx.shutdown(reason="the talk is over")

        self.ending = self.elephant.over = True
        self.run_beside(go())

    def on_user_state(self, event) -> None:
        if event.new_state == "away" and not self.ending:
            self.bye()

    def on_error(self, event) -> None:
        logger.warning("%s error", type(event.source).__name__)
        if not getattr(event.error, "recoverable", False):
            self.lost = self.session.user_state == "speaking" or bool(self.elephant.unread)
            self.show({"type": "broken"})
            self.leave(after=0.3)

    def on_item(self, event) -> None:
        metrics = getattr(event.item, "metrics", None) or {}
        if "e2e_latency" in metrics:
            logger.info(
                "reply %.2f s (model and check %.2f, first sound %.2f)",
                metrics["e2e_latency"],
                metrics.get("llm_node_ttft", 0),
                metrics.get("tts_node_ttfb", 0),
            )

    async def finish(self) -> None:
        """After he has left the room."""
        if self.joined is not None:
            minutes = (time.monotonic() - self.joined) / 60
            self.meter.add(Service.LIVEKIT, {Unit.MINUTES: minutes})
        await usage.save(self.meter)


talks: dict[str, Talk] = {}  # by job ID


async def talk(ctx: JobContext) -> None:
    """The room was opened by our API, which has checked who it is for and the limits."""
    try:
        given = json.loads(ctx.job.metadata)
        user = await store.find_user_by_id(int(given["user"]))
    except (ValueError, KeyError, store.StoreError) as error:
        logger.error("no talk with the elephant (%s)", type(error).__name__)
        user = None
    if user is None or user.expired:
        await ctx.api.room.delete_room(api.DeleteRoomRequest(room=ctx.job.room.name))
        ctx.shutdown(reason="this talk is not allowed")
        return
    made = talks[ctx.job.id] = Talk(ctx, user, given["zone"])
    try:
        await made.run()
    except store.StoreError:
        await faults.note(faults.Fault.CALL)
        ctx.shutdown(reason="no database")


async def after_talk(ctx: JobContext) -> bool:
    """True if it was one of his."""
    made = talks.pop(ctx.job.id, None)
    if made is None:
        return False
    await ctx.room.disconnect()
    await made.finish()
    return True
