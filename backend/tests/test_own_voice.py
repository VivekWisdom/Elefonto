"""Only someone's own voice is copied, and whoever hears a copy can have it deleted."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from elefonto import faults
from elefonto.api import app as module
from elefonto.core import own_voice
from elefonto.core.language import Language
from elefonto.core.own_voice import Script, new_script, read_aloud, script_of, ticket_for

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=UTC)
WORDS = {language: own_voice._WORDS[language].split() for language in Language}


def of(language, *at) -> Script:
    return Script(language, tuple(WORDS[language][one] for one in at))


@pytest.mark.parametrize("language", Language)
def test_every_language_has_a_text_and_enough_different_words(language):
    assert len(set(WORDS[language])) == 12
    assert "AI" in new_script(language).text and "{" not in new_script(language).text


@pytest.mark.parametrize("language", Language)
def test_reading_the_text_counts_whatever_the_punctuation(language):
    script = of(language, 0, 6, 11)
    assert read_aloud(script.text, script)
    assert read_aloud(script.text.replace(",", "").replace(".", "").upper(), script)


@pytest.mark.parametrize("language", Language)
def test_an_older_recording_has_the_wrong_words(language):
    assert not read_aloud(of(language, 0, 6, 11).text, of(language, 3, 4, 9))


@pytest.mark.parametrize("language", Language)
def test_nobody_else_may_talk_in_the_recording(language):
    """Their voice would be copied too."""
    script, someone = of(language, 1, 2, 3), "kal shaam ko bazaar gaya tha aur bahut kuch kharida"
    assert not read_aloud(f"{someone} {script.text}", script)
    assert not read_aloud(f"{script.text} {someone}", script)
    assert not read_aloud(someone, script) and not read_aloud("", script)


def test_the_words_alone_or_half_the_text_are_not_enough():
    script = of(Language.ENGLISH, 0, 1, 2)
    assert not read_aloud(" ".join(script.words), script)
    assert not read_aloud(script.text[len(script.text) // 2 :], script)


def test_a_few_misheard_letters_do_not_matter():
    script = of(Language.ENGLISH, 0, 1, 2)
    assert read_aloud(script.text.replace("clone it", "klone it").replace("mango", "mengo"), script)


def test_a_ticket_is_for_one_user_and_for_a_short_time():
    script = new_script(Language.TAMIL)
    ticket = ticket_for(script, 1, NOW, "secret")
    assert script_of(ticket, 1, NOW, "secret") == script
    assert script_of(ticket, 2, NOW, "secret") is None
    assert script_of(ticket, 1, NOW, "another") is None
    assert (
        script_of(ticket, 1, NOW + own_voice.TICKET_LASTS + timedelta(seconds=1), "secret") is None
    )
    for broken in ("", ".", "ta.1-2-3.99999999999", ticket.replace("ta.", "hi.")):
        assert script_of(broken, 1, NOW, "secret") is None


# --- reporting


@pytest.fixture
def called(world, monkeypatch):
    """Someone with a copied voice, who called their person."""
    gone, told = [], []

    async def forget(_sarvam, voice_id):
        gone.append(voice_id)

    async def note(kind, times=1):
        told.append(kind)

    monkeypatch.setattr(module.voice, "client", lambda: None)
    monkeypatch.setattr(module.voice, "forget", forget)
    monkeypatch.setattr(faults, "note", note)
    caller = world.account("Asha", voice_consent_at=NOW.isoformat())
    person = world.person(caller, "Ravi")

    def call(**values) -> str:
        return world.db._add("calls", {"person_id": person["id"]} | values, "", {})["id"]

    def record() -> None:
        row = {"user_id": world.user(caller)["id"], "style": "warm", "voice_id": f"v-{uuid4()}"}
        world.db._add("voices", row | {"consent_at": NOW.isoformat()}, "", {})

    record()
    world.called = {"caller": caller, "call": call, "record": record, "gone": gone, "told": told}
    return world


def report(world, call_id) -> int:
    return world.browser().post(f"/api/calls/{call_id}/report-voice").status_code


def test_a_report_deletes_the_voice_at_once_and_tells_the_owner(called):
    known = called.called
    call_id = known["call"]()
    assert report(called, call_id) == 204
    assert len(known["gone"]) == 1 and called.db.rows("voices") == []
    user = called.user(known["caller"])
    assert (user["voice_reports"], user["voice_consent_at"]) == (1, None)
    assert known["told"] == [faults.Fault.VOICE]
    assert known["caller"].get("/api/me").json()["voice_reported"] == "deleted"


def test_one_call_counts_once_but_still_deletes_a_new_copy(called):
    known = called.called
    call_id = known["call"]()
    report(called, call_id)
    assert report(called, call_id) == 204  # nothing left to delete
    known["record"]()
    assert report(called, call_id) == 204
    assert called.db.rows("voices") == [] and len(known["gone"]) == 2
    assert called.user(known["caller"])["voice_reports"] == 1


def test_three_calls_reported_end_it_for_the_account(called):
    known = called.called
    for _ in range(3):
        known["record"]()
        report(called, known["call"]())
    assert known["caller"].get("/api/me").json()["voice_reported"] == "blocked"


def test_only_a_link_of_the_last_week_can_report(called):
    known = called.called
    old = (datetime.now(UTC) - timedelta(days=7, minutes=1)).isoformat()
    assert report(called, known["call"](created_at=old)) == 404
    assert report(called, uuid4()) == 404
    assert len(called.db.rows("voices")) == 1


def test_if_sarvam_does_not_delete_it_the_person_can_try_again(called, monkeypatch):
    known = called.called
    call_id = known["call"]()

    async def fails(_sarvam, _voice_id):
        raise module.ApiError(status_code=503)

    works = module.voice.forget
    monkeypatch.setattr(module.voice, "forget", fails)
    assert report(called, call_id) == 502
    assert called.user(known["caller"])["voice_reports"] == 0
    monkeypatch.setattr(module.voice, "forget", works)
    assert report(called, call_id) == 204
