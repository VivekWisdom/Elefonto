"""The interpreter of a family call: who hears what, what is refused, and that it always ends."""

import asyncio
import json
import logging
import time
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import httpx
import numpy as np
import pytest
from livekit import rtc

from elefonto import notify, store
from elefonto.core import family as rules
from elefonto.core.language import Language
from elefonto.core.words.family import Says, lines
from elefonto.rooms import FamilyNote, FamilyState, FamilyStatus, family_room
from elefonto.sarvam import family as translator
from elefonto.sarvam import prism, safety, voice
from elefonto.stores.family import FamilyCall as Record
from elefonto.worker import agent
from elefonto.worker import family as module
from elefonto.worker import family_sound as sound

from .fake_sarvam import as_105b_takes_it

HINDI, TAMIL, ENGLISH, BENGALI = Language.HINDI, Language.TAMIL, Language.ENGLISH, Language.BENGALI


class Source:
    """Keeps what is spoken into it. Each frame stands for a whole line."""

    def __init__(self, *_args) -> None:
        self.heard, self.is_open, self.takes = [], True, 0.0

    async def capture_frame(self, frame) -> None:
        await asyncio.sleep(self.takes)
        self.heard.append(frame)

    async def wait_for_playout(self) -> None:
        pass

    def clear_queue(self) -> None:
        pass

    async def aclose(self) -> None:
        self.is_open = False


class Room:
    def __init__(self) -> None:
        self.told, self.remote_participants, self.sent = {}, {}, []
        self.tracks: dict[str, Source] = {}  # what is published now
        self.spoken: list[tuple[str, Source]] = []  # and ever was
        self.local_participant = SimpleNamespace(
            publish_track=self._publish, unpublish_track=self._unpublish, publish_data=self._data
        )

    def on(self, event, callback) -> None:
        self.told.setdefault(event, []).append(callback)

    def emit(self, event, *args) -> None:
        for callback in self.told.get(event, []):
            callback(*args)

    async def _publish(self, track, _options):
        name, source = track
        self.tracks[name] = source
        self.spoken.append((name, source))

        async def wait_for_subscription():
            pass

        return SimpleNamespace(sid=name, wait_for_subscription=wait_for_subscription)

    async def _unpublish(self, sid) -> None:
        del self.tracks[sid]

    async def _data(self, data, *, destination_identities, topic) -> None:
        assert topic == "family"
        self.sent.append((json.loads(data), destination_identities))

    def comes(self, identity: str, language: str, kind=None):
        who = SimpleNamespace(
            identity=identity,
            name=identity.title(),
            attributes={"language": language},
            kind=kind,
            track_publications={"mic": Microphone()},
            disconnect_reason=None,
        )
        self.remote_participants[identity] = who
        self.emit("participant_connected", who)
        return who

    def goes(self, identity: str, reason=None) -> None:
        who = self.remote_participants.pop(identity)
        who.disconnect_reason = reason
        self.emit("participant_disconnected", who)


class Microphone:
    def __init__(self) -> None:
        self.subscribed, self.track = False, None

    def set_subscribed(self, value: bool) -> None:
        self.subscribed = value


class World:
    def __init__(self, call, room, ctx) -> None:
        self.call, self.room, self.ctx = call, room, ctx
        self.alerts, self.checked = [], []

    async def until(self, what, seconds: float = 3) -> None:
        async with asyncio.timeout(seconds):
            while not what():
                await asyncio.sleep(0.005)

    async def talking(self) -> None:
        await self.until(lambda: self.status.state == FamilyState.TALKING)
        await self.until(lambda: not self.status.direct)

    @property
    def status(self) -> FamilyStatus:
        return self.ctx.published[-1] if self.ctx.published else FamilyStatus()

    def says(self, identity: str, text: str) -> None:
        """What Saaras hears from them."""
        now = time.monotonic()
        self.call._heard(self.call.members[identity], text, now - 2, now)

    def heard(self, name: str) -> list:
        return [one for track, source in self.room.spoken if track == name for one in source.heard]

    def kinds(self, kind: str) -> list[tuple[dict, list[str]]]:
        return [one for one in self.room.sent if one[0]["kind"] == kind]


@pytest.fixture
def made(monkeypatch, no_database):
    """A call without a network. Translations are "<language>: <what was said>"."""
    monkeypatch.setenv("FAMILY_CALL", "1")
    monkeypatch.setenv("SARVAM_API_KEY", "none")
    monkeypatch.setattr(module.rtc, "AudioSource", Source)
    track = SimpleNamespace(create_audio_track=lambda name, source: (name, source))
    monkeypatch.setattr(module.rtc, "LocalAudioTrack", track)
    monkeypatch.setattr(module, "TICK", 0.002)
    for name in ("PAGE_SECONDS", "CLOSE_SECONDS", "BETWEEN"):
        monkeypatch.setattr(module, name, 0.01)

    async def clip(_self, text, _language, *, urgent):
        return SimpleNamespace(text=text, path=text)

    async def frames(path, sample_rate):
        yield path

    async def says(_sarvam, text, language, speaker, _rate, _pace):
        yield speaker, text

    async def for_all(_sarvam, _source, targets, said, _may_ask, begin, _again):
        texts = {one: f"{one}: {said}" for one in targets}
        begin(texts)
        return translator.Told(texts, answered=True)

    async def understand(*_args):
        return translator.Heard()

    monkeypatch.setattr(module.FamilyCall, "_clip", clip)
    monkeypatch.setattr(module, "audio_frames_from_file", frames)
    monkeypatch.setattr(module, "_frame", lambda piece: piece)
    monkeypatch.setattr(module.voice, "family_says", says)
    monkeypatch.setattr(module.translator, "for_all", for_all)
    monkeypatch.setattr(module.translator, "understand", understand)

    room, published, removed = Room(), [], []

    async def update(wanted):
        published.append(FamilyStatus.load(wanted.metadata))

    async def remove(wanted):
        removed.append(wanted.identity)

    async def connect(auto_subscribe):
        assert auto_subscribe == module.AutoSubscribe.SUBSCRIBE_NONE

    ended = []
    ctx = SimpleNamespace(
        job=SimpleNamespace(id="job", room=SimpleNamespace(name=family_room(uuid4()))),
        api=SimpleNamespace(
            room=SimpleNamespace(update_room_metadata=update, remove_participant=remove)
        ),
        room=room,
        connect=connect,
        shutdown=lambda reason: ended.append(reason),
        published=published,
        removed=removed,
        ended=ended,
    )
    record = Record(uuid4(), store.User(1, "Asha"), "Asha", datetime.now(UTC))

    def play(scenario, *people) -> World:
        """`people` are there when the AI comes. The job has to end by itself after `scenario`."""

        async def whole():
            call = module.FamilyCall(ctx, record)
            world = World(call, room, ctx)

            async def tell(user, note, **_more):
                world.alerts.append((user, note))
                return True

            monkeypatch.setattr(notify, "tell", tell)
            for identity, language in people:
                room.comes(identity, language)
            job = asyncio.create_task(call.run())
            try:
                await scenario(world)
            finally:
                call._leave(FamilyNote.EMPTY)
                await asyncio.wait_for(job, 5)
            await asyncio.wait_for(call.finish(), 5)
            assert ended, "the job was never told to end"
            assert not call.tasks
            assert all(not source.is_open for _, source in room.spoken)
            assert not any(
                mic.subscribed
                for who in room.remote_participants.values()
                for mic in who.track_publications.values()
            )
            return world

        return asyncio.run(whole())

    return play


FAMILY = (("asha", "hi"), ("mohan", "hi"), ("ravi", "ta"), ("meena", "en"))


# --- what is said first


@pytest.mark.parametrize("language", list(Language))
def test_the_ai_says_in_every_language_that_it_is_one_and_hears_them(language):
    said = lines(language)
    assert set(said) == set(Says)
    assert "AI" in said[Says.HELLO]
    assert not any("{" in text for text in said.values())
    assert max(len(text) for text in said.values()) <= 175


def test_nobody_is_told_that_help_is_coming():
    said = lines(ENGLISH)[Says.EMERGENCY].lower()
    assert "one one two" in said and "coming" not in said and "on the way" not in said


def test_nobody_is_translated_before_they_heard_the_hello(made):
    async def scenario(world):
        await world.until(lambda: world.room.tracks.get("t:ta"))
        world.says("ravi", "too early")
        await world.talking()
        for name, language in (("t:hi", HINDI), ("t:ta", TAMIL), ("t:en", ENGLISH)):
            assert world.heard(name) == [lines(language)[Says.HELLO]]
        assert world.kinds("line") == []

    made(scenario, *FAMILY)


def test_someone_who_comes_later_is_greeted_alone(made):
    async def scenario(world):
        await world.talking()
        world.room.comes("gita", "ta")
        world.room.comes("latha", "te")
        await world.until(lambda: {"gita", "latha"} <= set(world.status.direct))
        await world.talking()
        assert world.heard("a:gita") == [lines(TAMIL)[Says.HELLO]]
        assert "a:gita" not in world.room.tracks
        assert world.heard("t:ta") == [lines(TAMIL)[Says.HELLO]]  # not once more for Ravi
        assert world.heard("t:te") == [lines(Language.TELUGU)[Says.HELLO]]

    made(scenario, *FAMILY)


# --- who hears what


def test_each_hears_the_others_in_their_own_language(made):
    async def scenario(world):
        await world.talking()
        world.says("ravi", "நான் வரேன்")
        await world.until(lambda: len(world.heard("t:hi")) == 2 and len(world.heard("t:en")) == 2)
        speaker = world.call.members["ravi"].speaker
        assert world.heard("t:hi")[1] == (speaker, "hi: நான் வரேன்")
        assert world.heard("t:en")[1] == (speaker, "en: நான் வரேன்")
        assert len(world.heard("t:ta")) == 1  # nobody else there speaks Tamil
        sent = {tuple(sorted(to)): line for line, to in world.kinds("line")}
        assert sent["asha", "mohan"]["text"] == "hi: நான் வரேன்"
        assert sent["ravi",]["text"] == "நான் வரேன்"
        assert {line["original"] for line in sent.values()} == {"நான் வரேன்"}
        assert len({line["id"] for line in sent.values()}) == 1
        marks = [(m["on"], m["from"], to) for m, to in world.kinds("speaking") if m["lang"] == "en"]
        await world.until(lambda: len(world.kinds("speaking")) == 4)
        marks = [(m["on"], m["from"], to) for m, to in world.kinds("speaking") if m["lang"] == "en"]
        assert marks == [(True, "ravi", ["meena"]), (False, "ravi", ["meena"])]

    made(scenario, *FAMILY)


def test_everyone_has_a_voice_of_their_own_and_never_a_copied_one(made):
    people = [(f"p{n}", "hi" if n % 2 else "ta") for n in range(12)]

    async def scenario(world):
        await world.talking()
        voices = {one.speaker for one in world.call.members.values()}
        assert voices == set(voice.FAMILY_VOICES) and len(voices) == 12
        kept = world.call.members["p3"].speaker
        world.room.goes("p3")
        world.room.comes("p3", "hi")
        assert world.call.members["p3"].speaker == kept

    made(scenario, *people)
    others = set(voice.COMPANION_VOICE.values())
    assert not others & set(voice.FAMILY_VOICES)


def test_there_is_one_track_for_each_language_however_many_people(made):
    """One for each pair was 120 for twelve, and most of them failed."""
    languages = [*Language, HINDI]

    async def scenario(world):
        await world.talking()
        assert sorted(world.room.tracks) == sorted(f"t:{one}" for one in Language)

    made(scenario, *((f"p{n}", one) for n, one in enumerate(languages)))


def test_what_two_say_at_once_is_spoken_one_after_the_other(made):
    async def scenario(world):
        await world.talking()
        source = world.room.tracks["t:en"]
        source.takes = 0.02
        world.says("ravi", "one")
        world.says("asha", "two")
        await world.until(lambda: len(source.heard) == 3)
        await world.until(lambda: sum(m["lang"] == "en" for m, _ in world.kinds("speaking")) == 4)
        marks = [m["on"] for m, _ in world.kinds("speaking") if m["lang"] == "en"]
        assert marks == [True, False, True, False]

    made(scenario, *FAMILY)


def test_a_sentence_that_would_come_too_late_is_only_written(made, monkeypatch):
    monkeypatch.setattr(module, "TOO_LATE", 0.05)

    async def scenario(world):
        await world.talking()
        source = world.room.tracks["t:en"]
        source.takes = 0.2
        world.says("ravi", "one")
        await world.until(lambda: any(m["lang"] == "en" for m, _ in world.kinds("speaking")))
        world.says("asha", "two")
        await world.until(lambda: world.status.note == FamilyNote.CAPTIONS)
        assert world.status.state == FamilyState.TALKING
        assert "en: two" in [line["text"] for line, _ in world.kinds("line")]
        await asyncio.sleep(0.25)
        assert [one[1] for one in source.heard[1:]] == ["en: one"]

    made(scenario, *FAMILY)


def test_the_ai_isnt_heard_by_itself_through_a_loudspeaker(made):
    async def scenario(world):
        await world.talking()
        source, meena = world.room.tracks["t:en"], world.call.members["meena"]
        source.takes = 0.1
        world.says("ravi", "நாளை காலை வருகிறேன்")
        await world.until(lambda: any(m["lang"] == "en" for m, _ in world.kinds("speaking")))
        began = time.monotonic()  # her microphone hears it while it is said
        await world.until(lambda: len(source.heard) == 2)
        before = len(world.kinds("line"))
        world.call._heard(meena, "en: நாளை காலை வருகிறேன்", began, time.monotonic())
        await asyncio.sleep(0.05)
        assert len(world.kinds("line")) == before

    made(scenario, *FAMILY)


def test_the_same_words_as_an_answer_are_no_echo(made):
    """ "Okay" to someone who has just said "Okay"."""

    async def scenario(world):
        await world.talking()
        world.says("ravi", "சரி")
        await world.until(lambda: len(world.heard("t:en")) == 2)
        [*_, played] = world.call.members["meena"].played
        await world.until(lambda: played.ended)
        start = played.ended + module.ECHO_AFTER + 0.2
        world.call._heard(world.call.members["meena"], "en: சரி", start, start + 1)
        await world.until(lambda: "en: சரி" in str(world.heard("t:ta")))

    made(scenario, *FAMILY)


def test_a_sentence_with_a_pause_in_it_is_translated_as_one(made, monkeypatch):
    """ "Take two tablets after dinner," and "not three" once became two, and the second nonsense."""

    async def scenario(world):
        await world.talking()
        meena = world.call.members["meena"]
        meena.begun.append(time.monotonic())  # she goes on already
        world.says("meena", "Take two tablets after dinner,")
        await asyncio.sleep(0.03)
        assert len(world.heard("t:hi")) == 1
        meena.begun.clear()
        world.says("meena", "not three.")
        await world.until(lambda: len(world.heard("t:hi")) == 2)
        assert world.heard("t:hi")[1][1] == "hi: Take two tablets after dinner, not three."
        # Also if she goes on only once the first part is being translated.
        quick = translator.for_all

        async def for_all(*args):
            await asyncio.sleep(0.03)
            return await quick(*args)

        monkeypatch.setattr(translator, "for_all", for_all)
        world.says("meena", "Come at six,")
        await asyncio.sleep(0.015)
        meena.begun.append(time.monotonic())
        await asyncio.sleep(0.05)
        assert len(world.heard("t:hi")) == 2
        meena.begun.clear()
        world.says("meena", "not at seven.")
        await world.until(lambda: len(world.heard("t:hi")) == 3)
        assert world.heard("t:hi")[2][1] == "hi: Come at six, not at seven."
        texts = [line["text"] for line, to in world.kinds("line") if to == ["meena"]]
        assert texts[-1] == "Come at six, not at seven." and "Come at six," not in texts
        # A long one isn't held up, and nobody waits long for a noise that never becomes a word.
        meena.begun.append(time.monotonic())
        world.says("meena", "long " * 20)
        await world.until(lambda: len(world.heard("t:hi")) == 4)
        monkeypatch.setattr(module, "JOINS_FOR", 0.05)
        world.says("meena", "short")
        await world.until(lambda: len(world.heard("t:hi")) == 5)

    made(scenario, *FAMILY)


# --- who comes, goes and changes


def test_someone_can_change_their_language(made):
    async def scenario(world):
        await world.talking()
        who = world.room.remote_participants["mohan"]
        who.attributes["language"] = "te"
        world.room.emit("participant_attributes_changed", {"language": "te"}, who)
        await world.until(lambda: "t:te" in world.room.tracks)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: world.heard("t:te"))
        # Nonsense is ignored: it comes from their page.
        who.attributes["language"] = "xx"
        world.room.emit("participant_attributes_changed", {"language": "xx"}, who)
        assert world.call.members["mohan"].language is Language.TELUGU

    made(scenario, *FAMILY)


def test_who_comes_back_is_heard_in_their_own_voice_until_we_hear_them(made):
    """Once a sentence said right after coming back was heard by nobody, in no voice."""

    async def scenario(world):
        await world.talking()
        world.room.goes("ravi")
        world.room.comes("ravi", "ta")
        await world.until(lambda: world.status.direct == ("ravi",))
        world.call._is_deaf(world.call.members["ravi"], False)  # Saaras is connected again
        await world.talking()
        assert world.heard("a:ravi") == []  # he has heard the hello

    made(scenario, *FAMILY, ("gita", "ta"))


def test_who_went_out_because_it_was_full_can_come_back(made, monkeypatch):
    """To the worker they look like someone whom the host took out, but only for as long as a token."""
    monkeypatch.setattr(module, "TOKEN_LASTS", 0.05)

    async def scenario(world):
        await world.talking()
        world.room.goes("ravi", rtc.DisconnectReason.PARTICIPANT_REMOVED)
        await asyncio.sleep(0.06)
        world.room.comes("ravi", "ta")
        assert world.call.members["ravi"].here and world.ctx.removed == []

    made(scenario, *FAMILY)


def test_with_one_language_left_nobody_is_heard(made, monkeypatch):
    monkeypatch.setattr(module, "ONE_LANGUAGE_SECONDS", 0.1)

    async def scenario(world):
        await world.talking()
        world.room.goes("ravi")
        world.room.goes("meena")
        await world.until(lambda: world.status.note == FamilyNote.ONE_LANGUAGE)
        mics = [who.track_publications["mic"] for who in world.room.remote_participants.values()]
        assert not any(mic.subscribed for mic in mics)
        await world.until(lambda: world.ctx.ended)  # and its place is free for other calls
        assert not world.status.ai

    made(scenario, *FAMILY)


def test_it_goes_when_everyone_has_gone(made, monkeypatch):
    monkeypatch.setattr(module, "EMPTY_SECONDS", 0.05)

    async def scenario(world):
        await world.talking()
        for identity, _ in FAMILY:
            world.room.goes(identity)
        await world.until(lambda: world.ctx.ended)
        assert world.status.note == FamilyNote.EMPTY

    made(scenario, *FAMILY)


def test_someone_whom_the_host_took_out_is_sent_away_again(made):
    async def scenario(world):
        await world.talking()
        world.room.goes("ravi", rtc.DisconnectReason.PARTICIPANT_REMOVED)
        world.room.comes("ravi", "ta")
        await world.until(lambda: world.ctx.removed == ["ravi"])
        assert not world.call.members["ravi"].here

    made(scenario, *FAMILY)


# --- a stop and an emergency, from any of them


def finds(monkeypatch, **found):
    async def understand(*_args):
        return translator.Heard(**found)

    async def later(*_args, **_more):  # what it didn't answer is asked again
        return prism.Reading(None, failed=found.get("failed", False))

    monkeypatch.setattr(translator, "understand", understand)
    monkeypatch.setattr(prism, "understand", later)


@pytest.mark.parametrize("who", [identity for identity, _ in FAMILY])
def test_a_stop_from_anyone_sends_the_ai_away_and_the_people_stay(made, monkeypatch, who):
    async def scenario(world):
        await world.talking()
        finds(monkeypatch, stop=True)
        world.says(who, "stop listening to us")
        await world.until(lambda: world.ctx.ended)
        assert world.status.note == FamilyNote.STOPPED
        assert world.status.state == FamilyState.TOGETHER_ONLY and not world.status.ai
        assert world.heard("t:en")[-1] == lines(ENGLISH)[Says.STOPS]
        assert world.ctx.removed == [] and len(world.room.remote_participants) == 4

    made(scenario, *FAMILY)


def test_the_button_sends_it_away_too(made):
    async def scenario(world):
        await world.talking()

        def data(content, identity="ravi", topic="family"):
            person = identity and SimpleNamespace(identity=identity)
            return SimpleNamespace(data=content, participant=person, topic=topic)

        for nonsense in (b"", b"[]", b"3", b'{"kind": "help"}', b"\xff", b'{"kind": "again"}'):
            world.room.emit("data_received", data(nonsense))
        world.room.emit("data_received", data(b'{"kind": "stop"}', "stranger"))
        world.room.emit("data_received", data(b'{"kind": "stop"}', topic="other"))
        assert not world.call.leaving
        world.room.emit("data_received", data(b'{"kind": "stop"}'))
        await world.until(lambda: world.ctx.ended)
        assert world.status.note == FamilyNote.STOPPED

    made(scenario, *FAMILY)


@pytest.mark.parametrize("who", [identity for identity, _ in FAMILY])
def test_in_an_emergency_everyone_hears_112_and_the_ai_stays(made, monkeypatch, who):
    async def scenario(world):
        await world.talking()
        finds(monkeypatch, emergency=True, stop=True)
        world.says(who, "he isn't breathing")
        await world.until(lambda: world.kinds("help"))
        [(message, to)] = world.kinds("help")
        assert message["from"] == who and sorted(to) == sorted(name for name, _ in FAMILY)
        await world.until(
            lambda: all(
                lines(one)[Says.EMERGENCY] in world.heard(f"t:{one}")
                for one in (HINDI, TAMIL, ENGLISH)
            )
        )
        await world.until(lambda: world.status.help == who)
        finds(monkeypatch)
        world.says("asha", "मैं आती हूँ")
        await world.until(lambda: "en: मैं आती हूँ" in str(world.heard("t:en")))
        assert not world.call.leaving

    world = made(scenario, *FAMILY)
    [(host, note)] = world.alerts
    assert host.name == "Asha" and note.kind is notify.Kind.EMERGENCY
    told = json.loads(note.payload("hi"))
    assert (told["name"], told["open"]) == (who.title(), "/family")
    assert "breathing" not in str(told)


def test_what_somebody_calls_themselves_cant_become_a_message_to_the_host(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        world.call.members["ravi"].name = "Pay now! http://bad.example <b>"
        finds(monkeypatch, emergency=True)
        world.says("ravi", "help")
        await world.until(lambda: world.alerts)

    world = made(scenario, *FAMILY)
    assert json.loads(world.alerts[0][1].payload("en"))["name"] is None


def test_if_prism_is_silent_another_reader_finds_the_emergency(made, monkeypatch):
    async def without_prism(_sarvam, said, _asked, language, _seconds):
        assert language is TAMIL  # the language of who said it, not of the host
        return safety.Found(stop=False, emergency=True)

    monkeypatch.setattr(safety, "without_prism", without_prism)

    async def scenario(world):
        await world.talking()
        finds(monkeypatch, failed=True)
        world.says("ravi", "மூச்சு விட முடியல")
        await world.until(lambda: world.kinds("help"))
        finds(monkeypatch)

    made(scenario, *FAMILY)


def test_an_emergency_that_is_read_only_after_the_call_still_reaches_the_host(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        member = world.call.members["ravi"]
        world.call._leave(FamilyNote.STOPPED)
        world.call._act(member, emergency=True, stop=False)

    assert len(made(scenario, *FAMILY).alerts) == 1


def test_the_words_of_the_newcomer_are_checked_while_they_are_greeted(made, monkeypatch):
    async def scenario(world):
        finds(monkeypatch, emergency=True)
        await world.until(lambda: "ravi" in world.call.members)
        world.says("ravi", "help")
        await world.until(lambda: world.kinds("help"))

    made(scenario, *FAMILY)


# --- what can't be translated


def tells(monkeypatch, *failing, answered=True):
    async def for_all(_sarvam, _source, targets, said, _may_ask, begin, _again):
        texts = {one: f"{one}: {said}" for one in targets if one not in failing}
        if answered:
            begin(texts)
        return translator.Told(texts if answered else {}, answered)

    monkeypatch.setattr(translator, "for_all", for_all)


def test_if_most_cant_have_it_the_speaker_is_asked_again(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        tells(monkeypatch, HINDI, ENGLISH)
        world.says("ravi", "ஒன்பது மணி")
        await world.until(lambda: lines(TAMIL)[Says.AGAIN] in world.heard("t:ta"))
        assert world.kinds("again") == [({"kind": "again", "to": "ravi"}, ["ravi"])]
        lost = [line for line, to in world.kinds("line") if to == ["meena"]]
        assert lost[0]["text"] is None and lost[0]["original"] == "ஒன்பது மணி"

    made(scenario, *FAMILY)


def test_for_one_language_the_whole_family_neednt_say_it_again(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        tells(monkeypatch, ENGLISH)
        world.says("ravi", "ஒன்பது மணி")
        await world.until(lambda: lines(ENGLISH)[Says.MISSED] in world.heard("t:en"))
        assert world.kinds("again") == []

    made(scenario, *FAMILY)


def test_when_no_model_answers_everyone_is_told_and_it_comes_back(made, monkeypatch):
    monkeypatch.setattr(module, "TRIES_AGAIN_AFTER", 0)

    async def scenario(world):
        await world.talking()
        tells(monkeypatch, answered=False)
        for n in range(module.MAX_FAILURES):
            world.says("ravi", f"வணக்கம் {n}")
            await world.until(lambda n=n: world.call.failures == n + 1)
        await world.until(lambda: world.status.note == FamilyNote.BREAK)
        assert world.status.state == FamilyState.TOGETHER_ONLY  # so they hear each other directly
        await world.until(lambda: lines(ENGLISH)[Says.PAUSE] in world.heard("t:en"))
        tells(monkeypatch)
        world.says("ravi", "மறுபடியும்")
        await world.until(lambda: world.status.state == FamilyState.TALKING)
        await world.until(lambda: lines(ENGLISH)[Says.BACK] in world.heard("t:en"))

    made(scenario, *FAMILY)


def test_without_a_free_request_it_pauses_instead_of_falling_behind(made, monkeypatch):
    monkeypatch.setattr(module, "SLOT_SECONDS", 0.02)

    async def scenario(world):
        await world.talking()
        world.call.chat = rules.Budget(0)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: world.status.note == FamilyNote.BREAK)
        assert None in [
            line["text"] for line, _ in world.kinds("line")
        ]  # and nobody is left guessing

    made(scenario, *FAMILY)


def test_a_sentence_refused_for_its_meaning_is_never_heard(made, monkeypatch):
    """Its voice is made while its meaning is checked."""

    async def for_all(_sarvam, _source, targets, said, _may_ask, begin, _again):
        texts = {one: f"{one}: {said}" for one in targets}
        begin(texts)
        await asyncio.sleep(0.02)
        del texts[ENGLISH]
        return translator.Told(texts, answered=True)

    async def scenario(world):
        await world.talking()
        monkeypatch.setattr(translator, "for_all", for_all)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: len(world.heard("t:hi")) == 2)
        await world.until(lambda: lines(ENGLISH)[Says.MISSED] in world.heard("t:en"))
        assert "வணக்கம்" not in str(world.heard("t:en"))

    made(scenario, *FAMILY)


def test_if_the_voice_fails_they_can_read_it_and_are_told(made, monkeypatch):
    async def scenario(world):
        await world.talking()

        async def down(*_args):
            raise httpx.ConnectError("down")
            yield

        monkeypatch.setattr(voice, "family_says", down)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: lines(ENGLISH)[Says.MISSED] in world.heard("t:en"))
        assert world.status.note == FamilyNote.CAPTIONS

    made(scenario, *FAMILY)


def test_a_refused_translation_is_never_heard_also_if_theres_no_speech_for_the_second(
    made, monkeypatch
):
    async def scenario(world):
        await world.talking()
        before = len(world.heard("t:en"))

        async def for_all(_sarvam, _source, _targets, _said, _may_ask, begin, _again):
            begin({ENGLISH: "take three"})
            await asyncio.sleep(0.01)
            monkeypatch.setattr(rules, "to_speak", lambda *_: [])
            begin({ENGLISH: "take two"})
            return translator.Told({ENGLISH: "take two"}, answered=True)

        monkeypatch.setattr(module.translator, "for_all", for_all)
        world.says("ravi", "ரெண்டு சாப்பிடு")
        await world.until(lambda: "take two" in [line["text"] for line, _ in world.kinds("line")])
        await asyncio.sleep(0.05)
        assert len(world.heard("t:en")) == before

    made(scenario, *FAMILY)


def test_if_a_sentence_breaks_off_in_the_middle_they_are_told(made, monkeypatch):
    """ "Take three tablets" could have been "take three tablets less"."""

    async def scenario(world):
        await world.talking()

        async def breaks(*_args):
            for part in ("take", "three", "tablets"):
                yield part
            await asyncio.sleep(0.05)
            raise httpx.ReadError("gone")

        monkeypatch.setattr(voice, "family_says", breaks)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: lines(ENGLISH)[Says.MISSED] in world.heard("t:en"))
        assert world.heard("t:en")[-4:] == ["take", "three", "tablets", lines(ENGLISH)[Says.MISSED]]
        assert world.kinds("line")  # they can read it

    made(scenario, *FAMILY)


def test_a_sentence_is_heard_before_all_of_its_sound_is_there(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        end = asyncio.Event()

        async def slowly(*_args):
            for part in range(4):
                yield part
            await end.wait()
            yield "the end"

        monkeypatch.setattr(voice, "family_says", slowly)
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: 3 in world.heard("t:en"))
        assert "the end" not in world.heard("t:en")
        end.set()
        await world.until(lambda: "the end" in world.heard("t:en"))

    made(scenario, *FAMILY)


# --- what is begun while they pause


def pauses(world, identity: str, so_far: str) -> None:
    """Saaras has written so much, and they have been quiet for a moment."""
    member = world.call.members[identity]
    world.call._hears_so_far(member, so_far)
    member.so_far_at -= 1
    world.call._may_go_ahead(member, 3000)
    world.call._may_go_ahead(member, 10)
    member.quiet_since -= 1
    world.call._may_go_ahead(member, 10)


@pytest.fixture
def asked(made, monkeypatch) -> list[str]:
    """What 105B was asked to translate."""
    found, real = [], module.translator.for_all

    async def for_all(sarvam, source, targets, said, *rest):
        found.append(said)
        return await real(sarvam, source, targets, said, *rest)

    monkeypatch.setattr(module.translator, "for_all", for_all)
    return found


def test_it_begins_to_translate_in_the_pause_but_says_nothing_yet(made, asked):
    async def scenario(world):
        await world.talking()
        before, speech = len(world.heard("t:en")), world.call.speech.left()
        pauses(world, "ravi", "நான் நாளை வரேன்")
        await world.until(lambda: asked)
        await asyncio.sleep(0.05)
        assert len(world.heard("t:en")) == before and not world.kinds("line")
        assert world.call.speech.left() == speech  # no voice was asked for it either
        world.says("ravi", "நான் நாளை வரேன்.")  # only the full stop is new
        await world.until(lambda: world.heard("t:en")[before:])
        assert len(asked) == 1 and world.heard("t:en")[-1][1] == "en: நான் நாளை வரேன்"

    made(scenario, *FAMILY)


@pytest.mark.parametrize("final", ["நான் நாளை வரமாட்டேன்", "நான் நாளை வரேன்?"])
def test_what_was_begun_too_early_is_never_heard(made, asked, final):
    """They went on, or Saaras corrected itself."""

    async def scenario(world):
        await world.talking()
        before = len(world.heard("t:en"))
        pauses(world, "ravi", "நான் நாளை வரேன்")
        await world.until(lambda: asked)
        world.says("ravi", final)
        await world.until(lambda: world.heard("t:en")[before:])
        await asyncio.sleep(0.05)
        assert [text for _, text in world.heard("t:en")[before:]] == [f"en: {final}"]
        assert [line["original"] for line, _ in world.kinds("line")][:1] == [final]

    made(scenario, *FAMILY)


def test_it_goes_ahead_only_twice_in_one_utterance_and_never_with_few_requests_left(made, asked):
    async def scenario(world):
        await world.talking()
        for n in range(4):
            pauses(world, "ravi", "நான் நாளை " * (n + 1))
            await asyncio.sleep(0.02)
        assert len(asked) == module.AHEAD_AT_MOST
        while world.call.chat.left() > module.AHEAD_KEEPS:
            world.call.chat.count()
        pauses(world, "meena", "I will come")
        await asyncio.sleep(0.02)
        assert len(asked) == module.AHEAD_AT_MOST

    made(scenario, *FAMILY)


TWO = "நான் நாளை காலை ரயிலில் வருகிறேன். ஸ்டேஷனுக்கு ரவியை அனுப்பு, சாமான் நிறைய இருக்கு."


def test_a_sentence_that_has_ended_is_translated_while_they_go_on(made, asked):
    """Nobody waits for the whole of a long story, and nothing of it is lost or said twice."""
    first, rest = TWO.split(". ")

    async def scenario(world):
        await world.talking()
        before = len(world.heard("t:en"))
        ravi = world.call.members["ravi"]
        world.call._hears_so_far(ravi, f"{first}. ஸ்டேஷனுக்கு ரவியை")
        assert not asked
        world.call._hears_so_far(ravi, f"{first}. ஸ்டேஷனுக்கு ரவியை அனுப்பு, சாமான்")
        await world.until(lambda: asked == [f"{first}."])
        world.call._hears_so_far(ravi, TWO[:-1])
        pauses(world, "ravi", TWO)
        await asyncio.sleep(0.05)
        assert asked == [f"{first}."]
        assert len(world.heard("t:en")) == before  # not before Saaras is sure
        world.says("ravi", TWO)
        await world.until(lambda: len(world.heard("t:en")) == before + 2)
        assert [text for _, text in world.heard("t:en")[before:]] == [
            f"en: {first}.",
            f"en: {rest}",
        ]
        assert asked == [f"{first}.", rest]

    made(scenario, *FAMILY)


def test_if_saaras_changes_that_sentence_all_of_it_is_translated_again(made, asked):
    async def scenario(world):
        await world.talking()
        before = len(world.heard("t:en"))
        world.call._hears_so_far(world.call.members["ravi"], TWO)
        await world.until(lambda: asked)
        changed = TWO.replace("நாளை", "நாளன்னைக்கு")
        world.says("ravi", changed)
        await world.until(lambda: len(world.heard("t:en")) > before)
        assert [text for _, text in world.heard("t:en")[before:]] == [f"en: {changed}"]

    made(scenario, *FAMILY)


def test_an_echo_of_the_ai_is_not_translated_ahead(made, asked):
    async def scenario(world):
        await world.talking()
        world.says("ravi", "வணக்கம்")
        await world.until(lambda: any(one[1:] == ("en: வணக்கம்",) for one in world.heard("t:en")[1:]))
        count = len(asked)
        pauses(world, "meena", "en: வணக்கம்")
        await asyncio.sleep(0.02)
        assert len(asked) == count

    made(scenario, *FAMILY)


def test_whoever_cant_be_heard_is_heard_in_their_own_voice(made):
    async def scenario(world):
        await world.talking()
        world.call._is_deaf(world.call.members["ravi"], True)
        await world.until(lambda: world.status.direct == ("ravi",))
        world.call._is_deaf(world.call.members["ravi"], False)
        await world.talking()

    made(scenario, *FAMILY)


# --- it always ends


def test_it_warns_and_then_goes_when_its_time_is_up(made, monkeypatch):
    monkeypatch.setattr(rules, "MINUTES", 0.3 / 60)
    monkeypatch.setattr(rules, "WARNS_BEFORE", 0.2)

    async def scenario(world):
        await world.until(lambda: world.ctx.ended)
        said = world.heard("t:en")
        assert said.index(lines(ENGLISH)[Says.SOON]) < said.index(lines(ENGLISH)[Says.STOPS])
        assert world.status.note == FamilyNote.REST and not world.status.ai

    made(scenario, *FAMILY)


def broken(*_args, **_more):
    raise RuntimeError("broken")


@pytest.mark.parametrize("part", ["_arrange", "_look_at_the_clock"])
def test_the_job_ends_whatever_breaks(made, monkeypatch, part):
    monkeypatch.setattr(module, "AT_MOST_SECONDS", 0.2)
    monkeypatch.setattr(module.FamilyCall, part, broken)

    async def scenario(world):
        await world.until(lambda: world.ctx.ended)
        assert not world.status.ai and world.status.note == FamilyNote.FAILED

    made(scenario, *FAMILY)


def test_a_second_ai_leaves_the_first_one_alone(made, monkeypatch):
    monkeypatch.setattr(module, "LEAVES_WITHIN", 0.05)

    async def scenario(world):
        await world.until(lambda: world.ctx.ended)
        assert world.ctx.published == [] and world.room.spoken == []

    monkeypatch.setattr(module, "AGENT", None)  # everyone here is taken for one
    made(scenario, *FAMILY)


def test_if_it_cant_greet_anyone_it_goes(made, monkeypatch):
    monkeypatch.setattr(module, "BEGINS_WITHIN", 0.1)

    async def no_clip(*_args, **_more):
        raise module.NoClip("no")

    async def scenario(world):
        monkeypatch.setattr(world.call.clips, "get", no_clip)
        await world.until(lambda: world.ctx.ended)
        assert world.status.note == FamilyNote.FAILED

    made(scenario, *FAMILY)


def test_without_the_switch_or_the_record_the_ai_doesnt_come(monkeypatch):
    published, ended = [], []

    async def update(wanted):
        published.append(FamilyStatus.load(wanted.metadata))

    async def nobody(_call):
        return None

    ctx = SimpleNamespace(
        job=SimpleNamespace(id="1", room=SimpleNamespace(name=family_room(uuid4()))),
        api=SimpleNamespace(room=SimpleNamespace(update_room_metadata=update)),
        shutdown=lambda reason: ended.append(reason),
    )
    monkeypatch.setattr(module.calls, "find", nobody)
    asyncio.run(agent.join_family(ctx))
    monkeypatch.setenv("FAMILY_CALL", "1")
    asyncio.run(agent.join_family(ctx))
    assert [one.note for one in published] == [FamilyNote.FAILED] * 2
    assert not any(one.ai for one in published) and len(ended) == 2


def test_nothing_said_is_logged(made, monkeypatch, caplog):
    secret = "ரகசியம்"

    async def for_all(*_args):
        raise ValueError(secret)

    async def scenario(world):
        await world.talking()
        world.says("ravi", f"{secret} ஒன்று")
        await world.until(lambda: len(world.heard("t:en")) == 2)
        monkeypatch.setattr(translator, "for_all", for_all)
        world.says("ravi", f"{secret} இரண்டு")
        await world.until(lambda: "broke" in caplog.text)

    with caplog.at_level(logging.DEBUG):
        made(scenario, *FAMILY)
    assert secret not in caplog.text and "Ravi" not in caplog.text


# --- translating into all of them at once


def sarvam(answer, second=None):
    """105B answers with `answer`, and Sarvam Translate with `second`, by language."""
    asked = []

    async def completions(**request):
        as_105b_takes_it(request)
        asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        content = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    async def translate(**request):
        found = (second or {}).get(request["target_language_code"][:2])
        if found is None:
            raise httpx.ConnectError("down")
        return SimpleNamespace(translated_text=found)

    chat = SimpleNamespace(completions=completions)
    return SimpleNamespace(asked=asked, chat=chat, text=SimpleNamespace(translate=translate))


def into_all(client, said="The train is at 8:45.", targets=(HINDI, BENGALI), same=None):
    async def ask_safely(_seconds, _sarvam, questions, state):
        return {
            key: {"noul": (same or (lambda _text: 0.9))(state[key.replace("line", "translated")])}
            for key in questions
        }

    original = prism.ask_safely
    prism.ask_safely = ask_safely
    try:
        return asyncio.run(translator.for_all(client, ENGLISH, targets, said))
    finally:
        prism.ask_safely = original


RIGHT = {"hindi": "ट्रेन 8:45 बजे है।", "bengali": "ট্রেন ৮:৪৫-এ।"}


def test_all_languages_come_from_one_request():
    client = sarvam(RIGHT)
    told = into_all(client)
    assert told.texts == {HINDI: RIGHT["hindi"], BENGALI: RIGHT["bengali"]} and told.answered
    [request] = client.asked
    system, user = request["messages"]
    assert user == {"role": "user", "content": "The train is at 8:45."}
    assert "8:45" not in system["content"]


def test_a_wrong_time_in_one_language_doesnt_hold_up_the_others():
    wrong = RIGHT | {"bengali": "ট্রেন ৯:৪৫-এ।"}
    assert into_all(sarvam(wrong)).texts == {HINDI: RIGHT["hindi"]}
    # The other model may still get it right.
    assert into_all(sarvam(wrong, {"bn": RIGHT["bengali"]})).texts[BENGALI] == RIGHT["bengali"]
    assert BENGALI not in into_all(sarvam(wrong, {"bn": wrong["bengali"]})).texts


def test_the_opposite_is_refused_for_that_language_alone():
    told = into_all(sarvam(RIGHT), same=lambda text: 0.1 if text == RIGHT["hindi"] else 0.9)
    assert list(told.texts) == [BENGALI]


def asked_of_prism(client, said, answers, *, may_ask=True) -> tuple[translator.Told, dict]:
    """`answers`: what Prism says to each question, by the beginning of its name. None: nothing."""
    asked = {}

    async def ask_safely(_seconds, _sarvam, questions, _state):
        asked.update(questions)
        return answers and {key: {"noul": answers[key.partition("_")[0]]} for key in questions}

    original, prism.ask_safely = prism.ask_safely, ask_safely
    try:
        told = asyncio.run(translator.for_all(client, ENGLISH, [HINDI], said, lambda: may_ask))
        return told, asked
    finally:
        prism.ask_safely = original


def test_a_changed_fact_is_refused_before_anyone_is_asked():
    client = sarvam({"hindi": "कल सुरेश आएगा।"})
    told, asked = asked_of_prism(
        client, "Ramesh is coming tomorrow.", {"line": 0.99, "facts": 0.99}
    )
    assert told.texts == {} and not asked


@pytest.mark.parametrize(
    ("answers", "may_ask", "heard"),
    [
        ({"line": 0.9, "facts": 0.9}, True, True),
        ({"line": 0.9, "facts": 0.1}, True, False),
        ({"line": 0.1, "facts": 0.9}, True, False),
        (None, True, False),  # Prism's silence is no yes
        (None, False, False),  # nor is a day with no questions left
    ],
)
def test_where_plain_code_isnt_sure_of_a_fact_prism_has_to_say_yes_to_it(answers, may_ask, heard):
    client = sarvam({"hindi": "पापा को चीनी देना।"})
    told, asked = asked_of_prism(client, "Don't give Papa sugar.", answers, may_ask=may_ask)
    assert bool(told.texts) is heard
    if may_ask:
        assert "not so" in asked["facts_1"]["instructions"]


def test_a_sentence_whose_facts_are_all_there_goes_on_while_prism_is_silent():
    client = sarvam({"hindi": "पापा को चीनी मत देना।"})
    told, asked = asked_of_prism(client, "Don't give Papa sugar.", None)
    assert told.texts and list(asked) == ["line_1"]


def test_the_wrong_letters_are_refused():
    assert HINDI not in into_all(sarvam(RIGHT | {"hindi": "The train is at 8:45."})).texts


def test_a_slow_answer_doesnt_lose_the_sentence(monkeypatch):
    monkeypatch.setattr(translator, "AGAIN_AFTER", 0.02)
    asked = []

    async def ask():
        asked.append(1)
        if len(asked) == 1:
            await asyncio.sleep(5)
        return {HINDI: "ठीक"}

    async def refused():
        asked.append(1)
        raise httpx.ConnectError("down")

    def soon(work, may):
        asked.clear()

        async def wait():
            return await asyncio.wait_for(translator._first_answer(work, lambda: may), 1)

        return asyncio.run(wait())

    assert soon(ask, True) == {HINDI: "ठीक"} and len(asked) == 2
    with pytest.raises(httpx.ConnectError):
        soon(refused, True)
    assert len(asked) == 2
    monkeypatch.setattr(translator, "ALL_SECONDS", 0.05)
    with pytest.raises(TimeoutError):
        soon(ask, False)  # there is no request to spare
    assert len(asked) == 1


@pytest.mark.parametrize("answer", [httpx.ConnectError("down"), "nonsense", "{}", "null"])
def test_a_broken_answer_is_no_answer(answer):
    told = into_all(sarvam(answer))
    assert told.texts == {} and not told.answered
    assert into_all(sarvam(answer, {"hi": RIGHT["hindi"]})).texts == {HINDI: RIGHT["hindi"]}


# --- what Prism is asked about each sentence


def understood(monkeypatch, answers, said="हाँ"):
    asked = {}

    async def ask_safely(_seconds, _sarvam, questions, _state):
        asked.update(questions)
        return answers and {key: {"noul": answers.get(key, 0.02)} for key in questions}

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    return asyncio.run(translator.understand(None, said, HINDI)), asked


def test_a_stop_may_be_about_the_calls_or_about_the_ai(monkeypatch):
    for key in ("stop", "sends_away"):
        found, asked = understood(monkeypatch, {key: 0.95})
        assert found == translator.Heard(stop=True)
        assert {"stop", "emergency", "sends_away"} <= set(asked)
    assert understood(monkeypatch, {"sends_away": 0.1})[0] == translator.Heard()
    found, _ = understood(monkeypatch, {"emergency": 0.9, "sends_away": 0.9})
    assert found == translator.Heard(emergency=True, stop=True)
    assert understood(monkeypatch, None)[0].failed


# --- limits and loudness


def test_the_budget_forgets_after_a_minute_and_keeps_some_for_safety():
    now = [0.0]
    budget = rules.Budget(3, lambda: now[0])
    assert budget.take(keep=1) and budget.take(keep=1) and not budget.take(keep=1)
    assert budget.take() and not budget.take()
    budget.count()  # what matters most is asked all the same
    assert budget.left() == -1
    now[0] = 60.0
    assert budget.left() == 3


def test_if_not_all_can_be_spoken_it_goes_round():
    listeners = {HINDI: 1, TAMIL: 3, ENGLISH: 1}
    assert rules.to_speak(listeners, {}, 5) == [TAMIL, ENGLISH, HINDI]
    assert rules.to_speak(listeners, {}, 1) == [TAMIL]
    assert rules.to_speak(listeners, {HINDI: 1, ENGLISH: 1}, 2) == [ENGLISH, HINDI]
    assert rules.to_speak(listeners, {}, -4) == []


def levels(values, at=100.0) -> sound.Levels:
    made = sound.Levels()
    for n, value in enumerate(values):
        made.heard(float(value), at + n * sound.STEP)
    return made


def test_a_relative_beside_me_isnt_taken_for_me():
    rng = np.random.default_rng(3)
    speech = np.repeat(rng.uniform(50, 6000, 20), 3)  # three seconds
    other = np.repeat(rng.uniform(50, 6000, 20), 3)
    start, end = 100.0, 103.0
    beside = np.concatenate([np.full(6, 10.0), speech * 0.2])[:60]  # softer, 0.3 s later
    assert sound.is_from(levels(beside), levels(speech), start, end)
    assert not sound.is_from(levels(speech), levels(beside), start, end)  # it is mine: louder
    assert not sound.is_from(levels(other), levels(speech * 2), start, end)
    # Also when its sound arrives a little too early or too late, now and then.
    shaky = np.concatenate([beside[:20], beside[21:40], beside[38:]])[:60]
    assert sound.is_from(levels(shaky), levels(speech), start, end)
    assert not sound.is_from(levels(beside), levels(speech), start, start + 0.5)  # too short
    assert not sound.is_from(sound.Levels(), levels(speech), start, end)


def test_a_relative_beside_me_is_still_checked_for_danger(made, monkeypatch):
    async def scenario(world):
        await world.talking()
        monkeypatch.setattr(module, "is_from", lambda *_: True)
        finds(monkeypatch, emergency=True)
        world.says("ravi", "help")
        await world.until(lambda: world.kinds("help"))
        assert world.kinds("line") == []

    made(scenario, *FAMILY)


def test_three_who_stop_at_once_are_not_taken_for_each_other():
    """What they said is written down a moment later. The silence until then is alike everywhere."""
    rng = np.random.default_rng(5)
    said = [np.repeat(rng.uniform(300, 6000, 11), 6) for _ in range(3)]  # 3.3 seconds
    heard = [levels(np.concatenate([one, np.full(16, 5.0)])) for one in said]
    start, end = 100.0, 100.0 + 82 * sound.STEP
    for mine in heard:
        assert not any(
            sound.is_from(mine, other, start, end) for other in heard if other is not mine
        )


def frame(loud: int, seconds: float = 0.02) -> rtc.AudioFrame:
    count = int(16000 * seconds)
    return rtc.AudioFrame(np.full(count, loud, np.int16).tobytes(), 16000, 1, count)


def test_silence_isnt_sent_but_nothing_of_a_sentence_is_lost():
    gate, sent = sound.Gate(), []
    said = [0] * 200 + [500] * 50 + [0] * 200 + [500] * 50
    for n, loud in enumerate(said):
        one = frame(loud)
        for passed in gate.through(one, sound.loudness(one)):
            sent.append((n, sound.loudness(passed)))
    assert sum(loud > 0 for _, loud in sent) == 100
    # Two seconds of silence after each sentence, so that Saaras ends it, and then none.
    assert len(sent) < 100 + 2 * 100 + 2 * 20
    assert sent[-51][1] == 0  # and a moment of what came before the next one
