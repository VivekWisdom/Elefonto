"""What the AI remembers of someone for longer than a few chats: what lasts, what never does, who may
see and change it, and that deleting is final. Everyone here is made up."""

import asyncio
import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from elefonto import lasting as job
from elefonto import store, switches
from elefonto.config import ROOT
from elefonto.core import asks, lasting
from elefonto.core.age import AgeGroup, is_adult
from elefonto.core.companion import Memory, instructions
from elefonto.core.flow import Outcome
from elefonto.core.language import Language
from elefonto.core.lasting import Line, Match, Note
from elefonto.core.recap import Kind
from elefonto.sarvam import lasting as models
from elefonto.sarvam import prism, translate
from elefonto.sarvam import recap as writer
from elefonto.stores import accounts
from elefonto.stores import lasting as kept
from elefonto.stores.admin import Kept
from elefonto.worker import agent

from .world import LOCK, invite

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
PUNE = "Kavita lives in Pune."
DELHI = "Kavita has moved to Delhi."
TRIP = "Going to Jaipur with Kavita in March."


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("LASTING_MEMORY", "1")
    monkeypatch.setenv("WORDS_KEY", LOCK)


class Home:
    """Rohan and his mother, with two models that say what a test wants."""

    def __init__(self, world, monkeypatch):
        self.world, self.db = world, world.db
        self.client = world.account("Rohan", language="en")
        self.user_row = world.user(self.client)
        past = (datetime.now(UTC) - timedelta(days=200)).isoformat()
        self.row = world.person(
            self.client, "Mammi", consent_at=past, memory_told_at=past, language="en"
        )
        self.path = f"/api/people/{self.row['id']}/remembers"
        self.matches: list[dict] | None = []
        self.scores: dict[str, float] = {}  # by the beginning of a question's name
        self.asked: list[tuple[dict, dict]] = []
        self.read: list[str] = []

        async def write(_sarvam, _system, text, _schema=None):
            self.read.append(text)
            if self.matches is None:
                raise writer.RecapError
            return {"matches": self.matches}

        async def ask(_seconds, _sarvam, questions, state):
            self.asked.append((questions, state))
            if self.scores.get("silent"):
                return None
            usual = {"lasts": 0.9, "touchy": 0.05, "match": 0.9} | self.scores
            return {key: {"noul": usual[key.split("_")[0]]} for key in questions}

        monkeypatch.setattr(writer, "_write", write)
        monkeypatch.setattr(prism, "ask_safely", ask)

    @property
    def user(self) -> store.User:
        return asyncio.run(store.find_user_by_id(self.user_row["id"]))

    @property
    def person(self):
        return asyncio.run(store.find_person(self.user_row["id"], self.row["id"]))

    def call(self) -> UUID:
        return asyncio.run(store.new_call(self.row["id"]))

    def note(self, text: str, kind: Kind = Kind.FACT, days: float = 0) -> dict:
        """One that a recap left."""
        at = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        row = {"person_id": self.row["id"], "call_id": None, "kind": kind, "text": text}
        return self.db._add("memories", row | {"created_at": at}, "", {})

    def learn(self) -> None:
        asyncio.run(job.learn(None, self.user, self.person))

    def lines(self) -> list[Line]:
        return asyncio.run(kept.of(self.user_row["id"], self.row["id"]))

    def texts(self) -> list[str]:
        return [one.text for one in self.lines()]

    def gets(self) -> list[Memory]:
        return asyncio.run(job.remembered(self.user, self.person))

    def told(self) -> list[str]:
        return [one.text for one in self.gets()]

    def shown(self) -> dict:
        answer = self.client.get(self.path)
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture
def home(world, monkeypatch, on):
    return Home(world, monkeypatch)


# --- the switch


@pytest.mark.parametrize(
    ("setting", "key", "works"), [("1", LOCK, True), ("", LOCK, False), ("1", "", False)]
)
def test_it_needs_the_setting_and_a_key(monkeypatch, setting, key, works):
    monkeypatch.setenv("LASTING_MEMORY", setting)
    monkeypatch.setenv("WORDS_KEY", key)
    assert lasting.is_on() is works


def test_without_the_setting_all_is_as_before(home, monkeypatch):
    monkeypatch.delenv("LASTING_MEMORY")
    for n in range(40):
        home.note(f"Grows kind {n} of beans.")
    home.learn()
    assert home.db.rows("lasting_notes") == [] and home.asked == []
    assert len(home.gets()) == 30
    assert home.client.get(home.path).status_code == 404
    assert home.client.get("/api/me").json()["lasts_memory"] is False


def test_before_the_migration_a_call_still_starts(home, monkeypatch):
    home.note(PUNE)

    async def missing(*_):
        raise store.Missing("no such column")

    monkeypatch.setattr(kept, "said_by", missing)
    assert home.told() == [PUNE]
    home.learn()  # doesn't raise


def test_switched_off_nothing_new_lasts_and_what_is_there_can_still_be_deleted(home):
    home.note(PUNE)
    home.learn()
    switches._heard(Kept(off=frozenset({"lasting_memory"})))
    home.note("Has a dog called Moti.")
    home.learn()
    assert home.texts() == [PUNE]
    shown = home.shown()
    assert shown["on"] is False and len(shown["lines"]) == 1
    assert home.client.delete(home.path).status_code == 204
    assert home.texts() == [] and PUNE not in home.told()


# --- it remembers


def test_after_twelve_chats_the_first_one_is_still_known(home):
    home.note(PUNE, days=100)
    home.learn()
    for chat in range(12):
        for n in range(4):
            home.note(f"Story {n} from chat {chat}.", Kind.STORY, days=90 - chat)
        home.learn()
    told = home.told()
    assert PUNE in told and len(told) == 1 + lasting.RECENT
    assert "Kavita lives in Pune." in instructions(
        "Rohan", "Mammi", Language.ENGLISH, home.gets(), datetime.now(UTC)
    )
    # Without it, the 30 newest notes had pushed it out.
    assert PUNE not in [one.text for one in asyncio.run(store.remembered(home.row["id"]))]


def test_a_line_is_the_note_word_for_word_and_said_once(home):
    home.note(PUNE)
    home.learn()
    assert home.texts() == [PUNE] and home.told() == [PUNE]


def test_what_changed_takes_the_place_of_the_old(home):
    first = home.note(PUNE, days=30)
    home.learn()
    home.matches = [{"new": 1, "known": 1, "how": "over"}]
    home.note(DELHI)
    home.learn()
    assert home.texts() == [DELHI] and home.told() == [DELHI]
    assert first["left_out_at"]


def test_a_plan_that_happened_is_over(home):
    home.note(TRIP, Kind.PLAN, days=20)
    home.learn()
    assert home.texts() == [TRIP]
    home.matches = [{"new": 1, "known": 1, "how": "over"}]
    home.note("Came back from Jaipur.", Kind.STORY)
    home.learn()
    assert home.texts() == [] and home.told() == ["Came back from Jaipur."]


def test_said_again_it_stays_one_line_and_counts_as_new(home):
    home.note(PUNE, days=30)
    home.learn()
    before = home.lines()[0]
    home.matches = [{"new": 1, "known": 1, "how": "same"}]
    second = home.note("Her daughter Kavita is in Pune.")
    home.learn()
    [line] = home.lines()
    assert line.text == PUNE and line.heard_at > before.heard_at
    assert second["id"] in line.notes and len(line.notes) == 2


def test_when_prism_doubts_a_match_the_old_line_stays(home):
    home.note(PUNE, days=30)
    home.learn()
    home.matches, home.scores = [{"new": 1, "known": 1, "how": "over"}], {"match": 0.4}
    home.note(DELHI)
    home.learn()
    assert home.texts() == [PUNE, DELHI]


def test_a_silent_model_changes_nothing_and_the_notes_wait(home):
    home.note(PUNE, days=30)
    home.learn()
    home.note(DELHI)
    home.matches = None
    home.learn()
    assert home.texts() == [PUNE]
    home.matches, home.scores = [], {"silent": 1}
    home.learn()
    assert home.texts() == [PUNE]
    home.scores = {}
    home.learn()
    assert home.texts() == [PUNE, DELHI]
    asked = len(home.asked)
    home.learn()  # each note is looked at once
    assert len(home.asked) == asked


def test_made_up_numbers_match_nothing():
    found = [
        {"new": 1, "known": 9, "how": "over"},
        {"new": 0, "known": 1, "how": "over"},
        {"new": True, "known": 1, "how": "same"},
        {"new": 2, "known": 1, "how": "delete all"},
        {"new": 2, "known": 1, "how": "same"},
        {"new": 2, "known": 2, "how": "over"},
    ]
    assert lasting.matches(found, notes=2, lines=2) == [Match(1, 0, False)]


def test_there_is_room_for_only_so_many_and_the_longest_unheard_goes_first():
    lines = [
        Line(uuid4(), Kind.FACT, f"Fact {n}", NOW - timedelta(days=100 - n), by_user=n == 0)
        for n in range(lasting.FACTS)
    ]
    change = lasting.decide([Note(1, Kind.FACT, "New", NOW)], lines, {0}, (), NOW)
    assert change.gone == [lines[1].id]  # the first is the user's own


def test_an_old_plan_goes_by_itself():
    old = Line(uuid4(), Kind.PLAN, TRIP, NOW - lasting.PLAN_LASTS - timedelta(days=1))
    assert lasting.for_call([], [old], [], NOW) == []
    assert lasting.decide([], [old], set(), (), NOW).gone == [old.id]


# --- what never lasts


@pytest.mark.parametrize(
    "text",
    [
        "Her knee hurts.",
        "Feels lonely in the evenings.",
        "Owes the bank two lakh rupees.",
        "Had a quarrel with Kavita.",
        "Goes to the temple on Mondays.",
        "Will vote for the new party.",
    ],
)
def test_touchy_things_never_last_and_no_model_is_asked(home, text):
    home.note(text)
    home.learn()
    assert home.texts() == [] and home.asked == []


@pytest.mark.parametrize("scores", [{"touchy": 0.3}, {"lasts": 0.5}])
def test_in_doubt_nothing_lasts(home, scores):
    home.scores = scores
    home.note(PUNE)
    home.learn()
    assert home.texts() == []


def test_a_message_or_a_story_never_lasts(home):
    home.note("Bring the blue bag.", Kind.MESSAGE)
    home.note("Cooked payasam for everyone.", Kind.STORY)
    home.learn()
    assert home.texts() == []


def test_what_they_would_rather_not_talk_about_beats_every_line(home):
    home.note(PUNE)
    home.learn()
    home.note("Kavita", Kind.AVOID)
    assert home.texts() == [PUNE]  # the user isn't told why it never comes up
    assert home.told() == ["Kavita"]  # also not as one of the newest notes
    home.note("Kavita has a new job in a school.")
    home.learn()
    assert home.texts() == [PUNE]


def test_nothing_of_it_is_logged_or_saved_open(home, caplog):
    caplog.set_level(logging.DEBUG)
    home.note(PUNE)
    home.learn()
    [row] = home.db.rows("lasting_notes")
    assert "Kavita" not in str(row) and "Kavita" not in caplog.text


# --- who it may be about


@pytest.mark.parametrize(
    "values",
    [
        {"memory_told_at": None},
        {"consent_at": None},
        {"is_adult": False},
        {"is_practice": True},
        {"is_sample": True},
        {"stopped_at": NOW.isoformat()},
        {"stop_heard_at": NOW.isoformat()},
    ],
)
def test_only_of_a_real_adult_who_said_yes_to_it(home, values):
    home.row.update(values)
    home.note(PUNE)
    home.learn()
    assert home.db.rows("lasting_notes") == [] and home.read == []


def test_a_newer_yes_to_calls_alone_doesnt_count(home):
    home.row["consent_at"] = datetime.now(UTC).isoformat()
    home.note(PUNE)
    home.learn()
    assert home.texts() == [] and home.shown()["told"] is False


def test_nothing_from_before_they_were_told_lasts(home):
    home.row["memory_told_at"] = (datetime.now(UTC) - timedelta(days=5)).isoformat()
    home.row["consent_at"] = home.row["memory_told_at"]
    home.note(PUNE, days=6)
    home.note("Has a dog called Moti.", days=4)
    home.learn()
    assert home.texts() == ["Has a dog called Moti."]


def test_a_visitor_without_an_account_has_none(home):
    home.user_row["auth_user_id"] = None
    home.note(PUNE)
    home.learn()
    assert home.db.rows("lasting_notes") == []
    assert home.client.get(home.path).status_code == 403


def test_the_yes_is_only_added_to_one_for_calls(home):
    home.row.update(memory_told_at=None)
    yes = f"{home.path}/yes"
    assert home.client.post(yes, json={"agreed": False}).status_code == 422
    home.row["consent_at"] = None
    assert home.client.post(yes, json={"agreed": True}).status_code == 409
    home.row["consent_at"] = NOW.isoformat()
    home.row["stop_heard_at"] = NOW.isoformat()
    assert home.client.post(yes, json={"agreed": True}).status_code == 409
    home.row["stop_heard_at"] = None
    before = dict(home.row)
    assert home.client.post(yes, json={"agreed": True}).status_code == 204
    assert {key for key in before if before[key] != home.row[key]} == {"memory_told_at"}


def test_an_edit_that_crosses_18_deletes_it(home):
    home.note(PUNE)
    home.learn()
    young = next(one for one in AgeGroup if not is_adult(one))
    answer = home.client.patch(f"/api/people/{home.row['id']}", json={"age_group": young})
    assert answer.status_code == 204, answer.text
    assert home.db.rows("lasting_notes") == []


# --- the user reads, puts right and deletes


def test_nobody_else_can_read_or_change_it(home):
    home.note(PUNE)
    home.learn()
    [line] = home.shown()["lines"]
    other = home.world.account("Tara")
    one = f"{home.path}/{line['id']}"
    assert other.get(home.path).status_code == 404
    assert other.put(one, json={"text": "x"}).status_code == 404
    assert other.delete(one).status_code == 404 and other.delete(home.path).status_code == 404
    # Nor through a person of their own.
    theirs = home.world.person(other, "Didi", consent_at=NOW.isoformat())
    assert other.delete(f"/api/people/{theirs['id']}/remembers/{line['id']}").status_code == 404
    assert home.texts() == [PUNE]


def test_a_row_moved_to_another_user_cant_be_opened(home):
    home.note(PUNE)
    home.learn()
    other = home.world.user(home.world.account("Tara"))
    home.db.rows("lasting_notes")[0]["user_id"] = other["id"]
    assert asyncio.run(kept.of(other["id"], home.row["id"])) == []


def test_what_the_user_puts_right_wins_over_every_model(home):
    first = home.note("Her daughter is called Kabita.", days=30)
    home.learn()
    [line] = home.shown()["lines"]
    right = "Her daughter is called Kavita."
    path = f"{home.path}/{line['id']}"
    assert home.client.put(path, json={"text": f"  {right} "}).status_code == 204
    assert first["left_out_at"] and home.told() == [right]
    assert home.shown()["lines"][0]["by_user"] is True
    # The AI hears the wrong name again. Prism is sure, and once it is in doubt.
    home.matches = [{"new": 1, "known": 1, "how": "over"}]
    for score in (0.9, 0.2):
        home.scores = {"match": score}
        home.note("Kabita is her daughter.")
        home.learn()
        assert home.texts() == [right]
    prompt = instructions("Rohan", "Mammi", Language.ENGLISH, home.gets(), datetime.now(UTC))
    assert "What Rohan wrote about them" in prompt


@pytest.mark.parametrize("text", ["", "   ", "x" * 161])
def test_a_correction_has_to_be_one_short_line(home, text):
    home.note(PUNE)
    home.learn()
    path = f"{home.path}/{home.lines()[0].id}"
    assert home.client.put(path, json={"text": text}).status_code == 422
    assert home.texts() == [PUNE]


def test_a_deleted_line_never_comes_back(home):
    home.note(PUNE)
    home.learn()
    assert home.client.delete(f"{home.path}/{home.lines()[0].id}").status_code == 204
    home.learn()
    assert home.texts() == [] and home.told() == []
    # Also not when the feature is switched off, or their yes no longer counts.
    switches._heard(Kept(off=frozenset({"lasting_memory"})))
    assert home.told() == []


def test_deleting_all_also_drops_what_waited(home):
    home.note(PUNE)
    home.learn()
    home.note("Has a dog called Moti.")
    assert home.client.delete(home.path).status_code == 204
    home.learn()
    assert home.texts() == []


def test_deleting_the_person_or_the_account_deletes_it(home):
    home.note(PUNE)
    home.learn()
    assert home.client.delete(f"/api/people/{home.row['id']}").status_code == 204
    assert home.db.rows("lasting_notes") == []


def test_it_is_translated_once_for_the_screens(home, monkeypatch):
    home.user_row["language"] = "hi"
    asked = []

    async def into(_sarvam, language, _person, lines, said=()):
        asked.append(list(lines))
        return {PUNE: "कविता पुणे में रहती है।"}

    monkeypatch.setattr(translate, "into", into)
    home.note(PUNE)
    home.note("Has a dog called Moti.")
    home.learn()
    for _ in range(2):
        shown = [one["text"] for one in home.shown()["lines"]]
        assert sorted(shown) == ["Has a dog called Moti.", "कविता पुणे में रहती है।"]
    assert asked == [[PUNE, "Has a dog called Moti."], ["Has a dog called Moti."]]
    assert home.told()[0] == PUNE  # the AI's notes stay English


# --- the person themselves


def on_the_call(home, call_id: UUID) -> str:
    return f"/api/calls/{call_id}/remembers"


def test_they_can_have_all_of_it_forgotten_and_the_user_isnt_told(home):
    home.note(PUNE)
    home.learn()
    home.note("Their sister", Kind.AVOID)
    path, page = on_the_call(home, home.call()), home.world.browser()
    assert page.get(path).json() == {"remembers": True, "refused": False}
    proof = page.post(f"{path}/forget").json()["proof"]
    assert home.db.rows("lasting_notes") == []
    assert home.told() == ["Their sister"]  # only what it must leave alone
    home.note("Has a dog called Moti.")
    home.learn()
    assert home.texts() == [] and home.told() == ["Their sister"]
    assert home.shown() == {"on": True, "told": True, "lines": []}
    # The recaps are the user's, and stay.
    assert PUNE in [row["text"] for row in home.db.rows("memories")]
    # Whoever has only the link sees nothing of it, and can't take it back. Nor can a new yes.
    assert page.get(path).json() == {"remembers": True, "refused": False}
    assert page.post(f"{path}/allow", json={"proof": "made up"}).status_code == 403
    home.client.post(f"{home.path}/yes", json={"agreed": True})
    home.learn()
    assert home.texts() == []
    mine = {"X-Memory-Proof": proof}
    assert page.get(path, headers=mine).json() == {"remembers": False, "refused": True}
    assert page.post(f"{path}/allow", json={"proof": proof}).status_code == 204
    home.note("Grows tomatoes on the balcony.")
    home.learn()
    assert "Grows tomatoes on the balcony." in home.texts() and PUNE not in home.told()


def test_a_no_while_a_call_is_being_looked_at_leaves_nothing(home, monkeypatch):
    home.note(PUNE)
    real = kept.save

    async def meanwhile(*given):
        await kept.refuse(home.row["id"])
        await real(*given)

    monkeypatch.setattr(kept, "save", meanwhile)
    home.learn()
    assert home.db.rows("lasting_notes") == []


def test_only_a_call_by_link_to_a_real_adult_has_that_page(home):
    page = home.world.browser()
    assert page.get(on_the_call(home, uuid4())).status_code == 404
    call = home.call()
    home.row["is_practice"] = True
    assert page.post(f"{on_the_call(home, call)}/forget").status_code == 404
    home.row.update(is_practice=False, is_adult=False)
    assert page.get(on_the_call(home, call)).status_code == 404


def test_someone_with_an_account_can_delete_it_in_their_settings(home, monkeypatch):
    monkeypatch.setenv("KEEP_WORDS", "1")
    other = home.world.account("Meera", language="en")
    invite(home.client, home.world.person(home.client, "Didi", timezone="Asia/Kolkata"))
    home.row["linked_user_id"] = home.world.user(other)["id"]
    home.note(PUNE)
    home.learn()
    assert other.get("/api/words/about-me").json() == {"any": True}
    assert other.delete("/api/words/about-me").status_code == 204
    assert home.db.rows("lasting_notes") == [] and home.told() == []


# --- in the prompt


def test_the_two_models_are_never_given_a_conversation_or_a_name_of_the_user(home):
    home.note(PUNE)
    home.learn()
    home.note(DELHI)
    home.learn()
    seen = str(home.asked) + str(home.read)
    assert "Rohan" not in seen and "conversation" not in seen


def test_the_prompt_asks_105b_only_for_numbers():
    fields = models._MATCHES["properties"]["matches"]["items"]["properties"]
    assert set(fields) == {"new", "known", "how"}


def test_a_line_of_the_user_goes_in_apart_and_never_as_something_they_said():
    told = Memory(Kind.FACT, PUNE, NOW)
    right = replace(told, text="Kavita has two sons.", by_user=True)
    prompt = instructions("Rohan", "Mammi", Language.ENGLISH, [told, right], NOW)
    before, after = prompt.split("What Rohan wrote about them")
    assert PUNE in before and "two sons" not in before and "two sons" in after


# --- beside everything else


def test_a_later_yes_to_calls_renews_one_that_counted_and_never_makes_one(home):
    path = f"/api/people/{home.row['id']}/consent"
    assert home.client.post(path, json={"agreed": True}).status_code == 204
    assert home.shown()["told"] is True
    home.row["memory_told_at"] = None
    assert home.client.post(path, json={"agreed": True}).status_code == 204
    assert home.row["memory_told_at"] is None and home.shown()["told"] is False


def test_when_an_account_goes_what_others_have_of_it_goes_too(home):
    other = home.world.account("Meera")
    home.row["linked_user_id"] = home.world.user(other)["id"]
    home.note(PUNE)
    home.learn()
    assert home.db.rows("lasting_notes")
    asyncio.run(accounts.leave_all(home.world.user(other)["id"]))
    assert home.db.rows("lasting_notes") == []


@pytest.mark.parametrize(
    ("kind", "outcome", "learns"),
    [
        ("jumbo", Outcome.COMPANION, True),
        ("direct", Outcome.COMPANION, False),
        ("jumbo", Outcome.STOPPED, False),
        ("jumbo", Outcome.EMERGENCY, False),
    ],
)
def test_it_is_learned_last_after_the_recap_and_the_notice(monkeypatch, kind, outcome, learns):
    done = []

    class Fake(SimpleNamespace):
        def __getattr__(self, name):
            async def nothing(*_, **__):
                done.append(name)

            return nothing

        def save(self, _write):
            done.append("save")

    async def learn(*_):
        done.append("learn")

    async def gone(_):
        return True

    monkeypatch.setattr(job, "learn", learn)
    monkeypatch.setattr(agent, "forget_words", gone)
    chatted = outcome is Outcome.COMPANION
    call = Fake(
        record=SimpleNamespace(kind=kind),
        unread=SimpleNamespace(turns=[]),
        words=None,
        note=None,
        nobody_read=False,
        talk=[],
        saves=set(),
        sarvam=None,
        payer=None,
        person=None,
        ended_well=None,
        saved_as=lambda found: found,
    )

    async def save_outcome():
        return outcome, chatted

    call.save_outcome = save_outcome
    asyncio.run(agent.Call.write_down(call))
    assert ("learn" in done) is learns
    if learns:
        assert done[-3:] == ["write_recap", "tell", "learn"]


def test_after_they_had_it_forgotten_the_ai_doesnt_speak_of_an_earlier_chat():
    avoid = Memory(Kind.AVOID, "Their sister", NOW)
    for memories, back in ([avoid], False), ([avoid, Memory(Kind.FACT, PUNE, NOW)], True):
        assert agent.Call.returning.fget(SimpleNamespace(memories=memories)) is back


def test_the_made_up_notes_to_score_are_whole():
    cases = json.loads((ROOT / "backend" / "evals" / "lasting.json").read_text("utf-8"))
    assert len({case["name"] for case in cases}) == len(cases) > 12
    for case in cases:
        notes = [one.split(": ", 1) for one in case["new"]]
        assert all(Kind(kind) in lasting.LOOKED_AT for kind, _ in notes), case["name"]
        there = [*case["known"], *(text for _, text in notes)]
        assert set(case["stays"]) | set(case.get("gone", ())) <= set(there), case["name"]
        if "never" not in case:  # code alone mustn't decide what the models are scored on
            wanted = [text for text in case["stays"] if text not in case["known"]]
            assert not [text for text in wanted if asks.touches(text)], case["name"]
