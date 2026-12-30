"""Notes, moods and kept lines, locked with the user's own key (`core/locked.py`)."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from elefonto import store
from elefonto.core import kept_words, locked
from elefonto.core.month import Choice
from elefonto.core.recap import Kind, Mood, MoodNote, Note, Recap
from elefonto.stores import asks, lasting, lock_old, recaps

from .world import LOCK

PUNE, SHOP, LOW = "Moved to Pune.", "Won't talk about the shop.", "Misses the garden."
ASK, SONG = "Ask how Pune is.", "She sang the old song."
SECRETS = (PUNE, SHOP, LOW, ASK, SONG, "पुणे", '"low"', "'low'", "Our Pune month", "Ring me back")


def run(work):
    return asyncio.run(work)


class Home:
    def __init__(self, world) -> None:
        self.db = world.db
        self.meera = world.account("Meera")
        self.user_id = world.user(self.meera)["id"]
        self.kamla = world.person(self.meera, "Kamla")["id"]
        self.path = f"/api/people/{self.kamla}"

    def person_and_user(self):
        user = run(store.find_user_by_id(self.user_id))
        return run(store.find_person(self.user_id, self.kamla)), user

    def recap(self) -> UUID:
        """As the worker saves one."""
        call = run(store.find_call(run(store.new_call(self.kamla))))
        notes = (Note(Kind.FACT, PUNE), Note(Kind.STORY, LOW), Note(Kind.AVOID, SHOP))
        found = Recap(
            notes=notes, mood=MoodNote(Mood.LOW, LOW, 0.9), question=ASK, suggested_at=None
        )
        run(store.save_notes(call, found))
        run(store.save_recap(call, found))
        run(store.finish_call(call.id, "companion"))
        run(store.save_translations(self.user_id, str(call.id), {"hi": {PUNE: "पुणे"}}))
        return call.id

    def everything(self) -> UUID:
        call_id = self.recap()
        run(store.keep_moment(self.kamla, SONG, False, SONG))
        run(asks.save(self.kamla, str(call_id), [(ASK, {"hi": "पुणे"})]))
        run(store.keep_choice(self.kamla, "en", "k", Choice((0, 1), "Our Pune month")))
        other = uuid4()
        run(store.someone_rang(other, self.user_id, datetime.now(UTC), "1234"))
        run(store.finish_other(other, [Note(Kind.MESSAGE, "Ring me back")]))
        return call_id

    def saved(self) -> str:
        """The tables as they stand, without the made-up samples."""
        samples = {row["id"] for row in self.db.rows("calls") if row["is_sample"]}
        names = ("memories", "calls", "moments", "asks", "months", "other_calls")
        return str(
            [
                row
                for name in names
                for row in self.db.rows(name)
                if row["id"] not in samples and row.get("call_id") not in samples
            ]
        )

    def reads(self, call_id: UUID) -> None:
        """Everybody who may read it gets the words."""
        [shown] = self.meera.get(self.path).json()["recaps"]
        assert [note["text"] for note in shown["notes"]] == [PUNE, LOW]
        assert (shown["mood"], shown["mood_reason"], shown["question"]) == ("low", LOW, ASK)
        assert run(store.read_recap(call_id))["translations"] == {"hi": {PUNE: "पुणे"}}
        assert {one.text for one in run(store.remembered(self.kamla))} == {PUNE, LOW, SHOP}
        assert run(store.unwanted(self.kamla)) == [SHOP]
        assert run(store.recent_moods(self.kamla, store._now())) == [Mood.LOW]
        [past] = run(store.latest_calls(self.kamla))
        assert (past.mood, past.question) == (Mood.LOW, ASK)
        mine = [calls for person, calls in run(store.people_of(self.user_id)) if calls]
        assert ASK in [call.question for calls in mine for call in calls]
        [kept] = run(store.moments_of(self.kamla))
        assert (kept.text, kept.for_jumbo) == (SONG, SONG)
        assert [one.text for one in run(store.for_jumbo(self.kamla))] == [SONG]
        [ask] = run(asks.of(self.kamla))
        assert (ask.english, ask.texts) == (ASK, {"hi": "पुणे"})
        [other] = run(store.other_calls_of(self.user_id))
        assert other["notes"] == ["Ring me back"]


@pytest.fixture
def home(world):
    return Home(world)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("WORDS_KEY", LOCK)
    monkeypatch.setenv("LOCK_NOTES", "1")


@pytest.mark.parametrize(("setting", "key", "works"), [("1", LOCK, 1), ("", LOCK, 0), ("1", "", 0)])
def test_it_needs_the_setting_and_a_key(monkeypatch, setting, key, works):
    monkeypatch.setenv("LOCK_NOTES", setting)
    monkeypatch.setenv("WORDS_KEY", key)
    assert locked.is_on() is bool(works)


def test_off_it_is_saved_and_read_as_before(home):
    home.reads(home.everything())
    assert PUNE in home.saved() and home.db.rows("word_keys") == []


def test_no_word_and_no_mood_stands_in_the_database(home, on):
    call_id = home.everything()
    for secret in SECRETS:
        assert secret not in home.saved(), secret
    home.reads(call_id)
    assert run(store.chosen_before(home.kamla, "en", "k")) == Choice((0, 1), "Our Pune month")


def test_what_is_locked_is_read_also_when_it_is_off_again(home, on, monkeypatch):
    call_id = home.everything()
    monkeypatch.delenv("LOCK_NOTES")
    home.reads(call_id)


def test_the_lasting_lines_read_locked_notes_too(home, on):
    home.recap()
    assert {one.text for one in run(lasting.told(home.kamla, 30))} == {PUNE, LOW}
    assert [one.text for one in run(lasting.avoided(home.kamla))] == [SHOP]
    new = run(lasting.new_notes(home.kamla, datetime(2026, 1, 1, tzinfo=UTC)))
    assert PUNE in [one.text for one in new]


def test_without_the_right_key_nothing_is_passed_off_as_empty(home, on, monkeypatch):
    call_id = home.recap()
    monkeypatch.setenv("WORDS_KEY", "eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg=")
    for read in store.read_recap(call_id), store.unwanted(home.kamla), store.remembered(home.kamla):
        with pytest.raises(store.StoreError):
            run(read)


def test_a_row_cannot_be_read_in_the_place_of_another(home, on):
    first, second = home.recap(), home.recap()
    rows = {row["id"]: row for row in home.db.rows("calls")}
    for name in "recap_nonce", "recap_ciphertext":
        rows[str(first)][name] = rows[str(second)][name]
    with pytest.raises(store.StoreError):
        run(store.read_recap(first))


def test_if_the_key_cannot_be_read_nothing_is_saved_without_it(home, on, monkeypatch):
    async def fails(*_args, **_more):
        raise kept_words.Unreadable

    from elefonto.stores import words

    monkeypatch.setattr(words, "_key", fails)
    with pytest.raises(store.StoreError):
        home.recap()
    assert PUNE not in home.saved()


def test_a_note_and_a_recap_can_be_deleted_when_locked(home, on):
    call_id = home.everything()
    [note] = [one for one in run(store.read_recap(call_id))["memories"] if one["text"] == LOW]
    assert run(recaps.forget_note(home.kamla, note["id"]))
    row = run(store.read_recap(call_id))
    assert [one["text"] for one in row["memories"]] == [PUNE]
    assert (row["mood"], row["mood_reason"], row["question"]) == (None, None, None)
    assert row["translations"] == {"hi": {PUNE: "पुणे"}}
    assert run(asks.of(home.kamla)) == []
    assert run(recaps.forget_recap(home.kamla, call_id))
    assert run(store.past_recaps(home.kamla)) == []
    assert run(store.unwanted(home.kamla)) == [SHOP]


def test_taking_a_line_back_from_the_ai(home, on):
    run(store.keep_moment(home.kamla, SONG, False, SONG))
    [kept] = run(store.moments_of(home.kamla))
    run(store.let_ai(home.kamla, kept.id, None))
    assert run(store.for_jumbo(home.kamla)) == []
    run(store.let_ai(home.kamla, kept.id, "A song"))
    assert [one.text for one in run(store.for_jumbo(home.kamla))] == ["A song"]
    assert SONG not in home.saved() and "A song" not in home.saved()


def test_two_pages_that_translate_a_question_never_undo_each_other(home, on):
    call_id = home.recap()
    run(asks.save(home.kamla, str(call_id), [(ASK, {})]))
    [ask] = run(asks.of(home.kamla))
    assert run(asks.claim_text(ask.id, "hi")) and not run(asks.claim_text(ask.id, "hi"))
    assert run(asks.claim_text(ask.id, "ta"))
    run(asks.set_text(ask.id, "hi", "पुणे"))
    [ask] = run(asks.of(home.kamla))
    assert ask.texts == {"hi": "पुणे", "ta": ""}


# --- what was saved before


def lock_old_rows(home, *, only_count=False) -> dict:
    return dict(run(lock_old.lock_all_of(home.user_id, only_count=only_count)))


def test_old_rows_are_locked_once_and_say_the_same(home, monkeypatch):
    call_id = home.everything()
    monkeypatch.setenv("WORDS_KEY", LOCK)
    monkeypatch.setenv("LOCK_NOTES", "1")
    before = home.saved()
    counted = lock_old_rows(home, only_count=True)
    assert home.saved() == before and home.db.rows("word_keys") == []
    assert counted == {
        "memories": 3,
        "recaps": 1,
        "translations": 1,
        "moments": 1,
        "for_jumbo": 1,
        "asks": 1,
        "months": 1,
        "other_calls": 1,
    }
    assert lock_old_rows(home) == counted
    for secret in SECRETS:
        assert secret not in home.saved(), secret
    home.reads(call_id)
    assert lock_old_rows(home) == {}


def test_there_can_be_more_than_one_page_of_them(home, monkeypatch):
    monkeypatch.setattr(lock_old, "PAGE", 2)
    home.recap(), home.recap(), home.recap()
    monkeypatch.setenv("WORDS_KEY", LOCK)
    monkeypatch.setenv("LOCK_NOTES", "1")
    assert lock_old_rows(home)["memories"] == 9
    assert PUNE not in home.saved()
    assert home.user_id in run(lock_old.users())


def test_a_line_taken_back_meanwhile_is_not_given_to_the_ai_again(home, monkeypatch):
    run(store.keep_moment(home.kamla, SONG, False, SONG))
    monkeypatch.setenv("WORDS_KEY", LOCK)
    monkeypatch.setenv("LOCK_NOTES", "1")
    real = lock_old._lock

    async def taken_back_first(table, who, part, row, *rest):
        if part is locked.FOR_JUMBO:
            await store.let_ai(home.kamla, row["id"], None)
        return await real(table, who, part, row, *rest)

    monkeypatch.setattr(lock_old, "_lock", taken_back_first)
    lock_old_rows(home)
    assert run(store.for_jumbo(home.kamla)) == []


def test_sample_chats_stay_as_they_are(home, on):
    run(store.practice_person(home.person_and_user()[1]))
    lock_old_rows(home)
    samples = [row for row in home.db.rows("calls") if row["is_sample"]]
    assert samples and all(row["mood"] and row["recap_ciphertext"] is None for row in samples)
