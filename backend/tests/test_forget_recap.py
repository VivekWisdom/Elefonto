"""The user deletes one note, or a whole recap, and what was made from it goes as well."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from elefonto import store
from elefonto.core import lasting
from elefonto.core.month import Choice
from elefonto.core.recap import IN_THE_NOTES, TELL_YOU_THEMSELVES, Kind
from elefonto.sarvam import month as chooser
from elefonto.sarvam import translate, voice
from elefonto.stores import lasting as kept_lines
from elefonto.stores import recaps

LOCK = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
PUNE, MANGO, SECRET = "Moved to Pune.", "Planted a mango tree.", "Won't talk about the shop."


class Home:
    def __init__(self, world) -> None:
        self.db = world.db
        self.meera = world.account("Meera")
        self.user = world.user(self.meera)
        self.kamla = world.person(self.meera, "Kamla")
        self.path = f"/api/people/{self.kamla['id']}"
        self.call, (self.pune, self.mango, self.secret) = self.recap()

    def add(self, table: str, **row) -> dict:
        return self.db._add(table, row, "", {})

    def recap(self, reason: str = f"{PUNE} {MANGO}") -> tuple[dict, list[dict]]:
        call = self.add(
            "calls",
            person_id=self.kamla["id"],
            outcome="companion",
            recap="ready",
            mood="bright",
            mood_reason=reason,
            mood_probability=0.9,
            question="Ask how Pune is.",
            better_time="In the evening",
            translations={"hi": {PUNE: "पुणे", MANGO: "आम", "Ask how Pune is.": "पूछिए"}},
        )
        about = {"person_id": self.kamla["id"], "call_id": call["id"]}
        kinds = ((Kind.FACT, PUNE), (Kind.STORY, MANGO), (Kind.AVOID, SECRET))
        return call, [self.add("memories", **about, kind=k, text=text) for k, text in kinds]

    def lasts(self, *notes: int, by_user: bool = False) -> str:
        row = {"id": str(uuid4()), "person_id": self.kamla["id"], "user_id": self.user["id"]}
        locked = {"nonce": "x", "ciphertext": "can't be opened"}
        return self.add("lasting_notes", **row, **locked, notes=list(notes), by_user=by_user)["id"]

    def made_from_it(self) -> None:
        about = {"person_id": self.kamla["id"]}
        self.add("months", **about, language="en", lines_key="k", picks=[0], title="Pune")
        for used in None, store._now():
            self.add("asks", **about, call_id=self.call["id"], english="A mango?", used_at=used)
        self.add("asks", **about, call_id=self.call["id"], english="-", used_at=store._now())

    def texts(self) -> list[str]:
        """Of all notes about her. The sample chats are about someone else."""
        return [row["text"] for row in self.rows("memories")]

    def rows(self, table: str) -> list[dict]:
        return [row for row in self.db.rows(table) if row["person_id"] == self.kamla["id"]]

    def ids(self, table: str) -> list:
        return [row["id"] for row in self.rows(table)]

    def forget(self, note: dict) -> int:
        return self.meera.delete(f"{self.path}/notes/{note['id']}").status_code

    def shown(self) -> list[dict]:
        return self.meera.get(self.path).json()["recaps"]


@pytest.fixture
def home(world):
    return Home(world)


def test_the_page_gets_the_number_of_each_note_and_nothing_of_what_they_avoid(home):
    [shown] = home.shown()
    assert [note["id"] for note in shown["notes"]] == [home.pune["id"], home.mango["id"]]
    assert SECRET not in str(shown)


def test_one_note_goes_and_the_others_stay(home):
    home.made_from_it()
    assert home.forget(home.pune) == 204
    assert home.texts() == [MANGO, SECRET]
    [shown] = home.shown()
    assert [note["text"] for note in shown["notes"]] == [MANGO]
    assert (shown["mood"], shown["mood_reason"], shown["question"]) == ("bright", MANGO, None)
    assert home.call["translations"] == {"hi": {MANGO: "आम"}}
    assert home.db.rows("months") == []
    assert [row["english"] for row in home.db.rows("asks")] == ["-"]  # not made again
    assert PUNE not in str(home.db.tables)
    assert PUNE not in [one.text for one in asyncio.run(store.remembered(home.kamla["id"]))]


def test_a_mood_goes_with_its_only_reason(home):
    home.call["mood_reason"] = PUNE
    assert home.forget(home.pune) == 204
    assert (home.call["mood"], home.call["mood_reason"]) == (None, None)


@pytest.mark.parametrize(
    ("reason", "after_one", "after_both"),
    [(IN_THE_NOTES, "bright", None), (TELL_YOU_THEMSELVES, "bright", "bright")],
)
def test_a_reason_that_the_app_wrote(home, reason, after_one, after_both):
    home.call["mood_reason"] = reason
    home.forget(home.pune)
    assert home.call["mood"] == after_one
    home.forget(home.mango)
    assert home.call["mood"] == after_both


def test_what_the_ai_remembers_of_it_goes_too_but_not_what_the_user_wrote(home):
    home.lasts(home.pune["id"], home.mango["id"])
    other, own = home.lasts(home.mango["id"]), home.lasts(by_user=True)
    home.forget(home.pune)
    assert home.ids("lasting_notes") == [other, own]
    assert home.mango["left_out_at"]  # it said the same, so the AI doesn't get it again


@pytest.mark.parametrize("whole", [True, False])
def test_it_works_before_the_other_tables_are_there(home, whole):
    home.db.missing |= {"lasting_notes", "saved_words", "timed_words"}
    if whole:
        answer = home.meera.delete(f"{home.path}/recaps/{home.call['id']}")
        assert answer.status_code == 204
    else:
        assert home.forget(home.pune) == 204


def test_a_whole_recap_goes_with_what_was_said(home):
    home.made_from_it()
    home.lasts(home.pune["id"])
    kept = {"call_id": home.call["id"], "person_id": home.kamla["id"], "user_id": home.user["id"]}
    other, notes = home.recap()
    home.add("saved_words", **kept)
    home.add("saved_words", **kept | {"call_id": other["id"]})
    home.add("timed_words", **kept)
    home.add("noticed", person_id=home.kamla["id"], user_id=home.user["id"])
    answer = home.meera.delete(f"{home.path}/recaps/{home.call['id']}")
    assert answer.status_code == 204
    assert [one["id"] for one in home.shown()] == [other["id"]]
    assert [row["call_id"] for row in home.db.rows("saved_words")] == [other["id"]]
    for table in "timed_words", "noticed", "lasting_notes", "months":
        assert home.db.rows(table) == [], table
    gone = ("mood", "mood_reason", "mood_probability", "question", "better_time", "suggested_at")
    assert [home.call[name] for name in gone] == [None] * len(gone)
    assert (home.call["recap"], home.call["translations"]) == ("none", {})
    assert home.call["outcome"] == "companion"  # that there was a call stays
    # What they'd rather not talk about counts on, and the user isn't told.
    assert home.ids("memories") == [home.secret["id"], *(note["id"] for note in notes)]
    assert "avoid" not in answer.text


def test_what_was_noticed_on_other_calls_stays(home):
    home.add("noticed", person_id=home.kamla["id"], user_id=home.user["id"])
    home.meera.delete(f"{home.path}/recaps/{home.call['id']}")
    assert len(home.db.rows("noticed")) == 1


def test_nobody_else_can_delete_it(world, home):
    tara = world.account("Tara")
    ravi = world.person(tara, "Ravi")
    before = str(home.db.tables)
    for person in home.kamla["id"], ravi["id"]:
        for path in f"notes/{home.pune['id']}", f"recaps/{home.call['id']}":
            assert tara.delete(f"/api/people/{person}/{path}").status_code == 404
            nobody = world.browser().delete(f"/api/people/{person}/{path}")
            assert nobody.status_code in (401, 404)
    assert str(home.db.rows("memories")) in before and home.call["recap"] == "ready"


def test_what_the_user_cannot_see_looks_as_if_it_was_not_there(home):
    assert home.forget(home.secret) == 404
    assert home.forget({"id": 9999}) == 404
    home.call["recap"] = "writing"
    assert home.forget(home.pune) == 404
    assert home.meera.delete(f"{home.path}/recaps/{home.call['id']}").status_code == 404
    assert len(home.texts()) == 3


def test_after_a_failure_the_note_is_still_there_to_press_again(home, monkeypatch):
    async def fails(*_args, **_more):
        raise store.StoreError("no")

    with monkeypatch.context() as broken:
        broken.setattr(store, "forget_asks", fails)
        with pytest.raises(store.StoreError):
            asyncio.run(recaps.forget_note(home.kamla["id"], home.pune["id"]))
    assert PUNE in home.texts()
    assert home.forget(home.pune) == 204


# --- what is being made from a note while the user deletes it


def at_the_last_moment(home, monkeypatch, happens) -> None:
    """Something is saved right before the note itself goes."""
    send = store._send

    async def sends(method, table, **more):
        if (method, table) == ("DELETE", "memories"):
            happens()
        return await send(method, table, **more)

    monkeypatch.setattr(store, "_send", sends)


@pytest.mark.parametrize("whole", [True, False])
def test_what_was_saved_right_before_the_note_goes_too(home, monkeypatch, whole):
    def happens() -> None:
        home.lasts(home.pune["id"])
        home.made_from_it()

    at_the_last_moment(home, monkeypatch, happens)
    path = f"recaps/{home.call['id']}" if whole else f"notes/{home.pune['id']}"
    assert home.meera.delete(f"{home.path}/{path}").status_code == 204
    assert not home.rows("lasting_notes") and not home.rows("months")
    assert [row["english"] for row in home.rows("asks")] == ["-"]


def test_a_line_that_comes_too_late_does_not_last(home, monkeypatch):
    """The model looked at the notes for a while, and the user deleted one of them meanwhile."""
    monkeypatch.setenv("WORDS_KEY", LOCK)
    notes = [
        lasting.Note(row["id"], Kind(row["kind"]), row["text"], datetime.now(UTC))
        for row in (home.pune, home.mango)
    ]
    home.forget(home.pune)
    change = lasting.Change(new=notes)
    asyncio.run(kept_lines.save(home.user["id"], home.kamla["id"], notes, [], change))
    assert [row["notes"] for row in home.rows("lasting_notes")] == [[home.mango["id"]]]


@pytest.mark.parametrize("whole", [True, False])
def test_a_translation_that_comes_too_late_is_not_kept(home, monkeypatch, whole):
    home.user["language"] = "ta"

    async def into(_sarvam, _language, _person, lines, _said):
        path = f"recaps/{home.call['id']}" if whole else f"notes/{home.pune['id']}"
        assert home.meera.delete(f"{home.path}/{path}").status_code == 204
        return dict.fromkeys(lines, "தமிழ்")

    monkeypatch.setattr(translate, "into", into)
    monkeypatch.setattr(voice, "client", lambda: None)
    home.shown()
    kept = home.call["translations"].get("ta", {})
    assert set(kept) == (set() if whole else {MANGO})


def test_a_title_that_comes_too_late_is_not_kept(home, monkeypatch):
    for text in ("Sings again.", "Has a new cat.", "Goes to the sea."):
        about = {"person_id": home.kamla["id"], "call_id": home.call["id"]}
        home.add("memories", **about, kind=Kind.STORY, text=text)

    async def choose(_sarvam, _lines, _language):
        home.forget(home.pune)
        return Choice((0, 1), "The Pune month")

    monkeypatch.setattr(chooser, "choose", choose)
    monkeypatch.setattr(voice, "client", lambda: None)
    assert home.meera.get("/api/month").status_code == 200
    assert not home.rows("months")
