"""The recorded practice call: its fixed lines are those of a real call, and how its sound is made."""

import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from elefonto.config import app_name
from elefonto.core import lines
from elefonto.core.flow import Line
from elefonto.core.language import MADE_UP_NAMES, Language
from elefonto.core.words import CALL_WORDS
from elefonto.core.words.samples import ENGLISH, SAMPLES
from elefonto.sarvam import voice

from .scripts import script

ROOT = Path(__file__).resolve().parents[2]
sounds = script("practice_sounds")
CAST = json.loads((ROOT / "web/lib/practice/cast.json").read_text(encoding="utf-8"))


def shown(language: Language) -> dict[str, str]:
    text = (ROOT / f"web/lib/practice/lines/{language}.json").read_text(encoding="utf-8")
    return json.loads(text.replace("{app}", app_name()).replace("’", "'"))


@pytest.mark.parametrize("language", Language)
def test_the_ai_says_what_it_says_on_a_call(language):
    user, person = MADE_UP_NAMES[language]
    real = lines.companion_lines(user, language, returning=True)
    said = shown(language)
    fixed = {
        "opening": lines.opening(user, person, language),
        "hold": real[Line.HOLD],
        "handover": real[Line.HANDOVER],
        "intro": real[Line.COMPANION_INTRO],
        "chat_over": real[Line.CHAT_OVER],
    }
    assert {key for key, who in CAST.items() if who == "ai"} == set(fixed)
    assert {key: said[key] for key in fixed} == fixed
    # The companion's own words, as the lines and the example in its instructions have them.
    assert real[Line.TIME_NOTED].startswith(said["will_tell"])
    assert CALL_WORDS[language].chat.keeps_a_secret.startswith(said["wont"])


@pytest.mark.parametrize("language", Language)
def test_the_recap_is_the_sample(language):
    said = shown(language)
    recap = [said[key] for key, who in CAST.items() if who == "recap"]
    known = ENGLISH if language is Language.ENGLISH else SAMPLES[language].values()
    assert len(recap) == 4
    assert set(recap) <= {line.replace("’", "'") for line in known}


def test_every_language_has_every_line():
    for language in Language:
        assert list(shown(language)) == list(CAST)


class StandIn:
    def __init__(self):
        self.asked = []

    async def _parts(self):
        yield b"so"
        yield b"und"

    def speak(self, one):
        self.asked.append(one)
        return self._parts()


@pytest.fixture
def web(tmp_path, monkeypatch):
    """The real lines, but the sound goes elsewhere."""
    (tmp_path / "lib/practice").mkdir(parents=True)
    for name in ("lines", "cast.json"):
        (tmp_path / "lib/practice" / name).symlink_to(ROOT / "web/lib/practice" / name)
    monkeypatch.setattr(sounds, "WEB", tmp_path)
    monkeypatch.setattr(sounds, "APART", 0)
    return tmp_path


def test_it_makes_only_what_is_missing_or_changed(web):
    first = StandIn()
    asyncio.run(sounds.main([Language.HINDI], first))
    spoken = [key for key, who in CAST.items() if who in ("ai", "companion", "mammi")]
    assert [one.line for one in first.asked] == spoken
    files = sorted(path.name for path in (web / "public/practice/hi").iterdir())
    assert files == sorted(f"{key}.mp3" for key in spoken)
    assert (web / "public/practice/hi/opening.mp3").read_bytes() == b"sound"

    again = StandIn()
    asyncio.run(sounds.main([Language.HINDI], again))
    assert again.asked == []

    (web / "public/practice/hi/beta.mp3").unlink()
    done = json.loads(sounds.made().read_text())
    sounds.made().write_text(json.dumps(done | {"hi/yes": "of another text"}))
    asyncio.run(sounds.main([Language.HINDI], again))
    assert [one.line for one in again.asked] == ["yes", "beta"]


def test_pretending_makes_nothing_and_says_what_it_costs(web, capsys):
    asyncio.run(sounds.main(list(Language), None))
    assert not (web / "public").exists()
    letters = sum(len(one.text) for language in Language for one in sounds.wanted(language))
    assert f"all: {letters} letters, about Rs {letters * 2 / 1000:.2f}" in capsys.readouterr().out


def test_only_stock_voices_speak_and_mammi_has_her_own():
    for language in Language:
        assert sounds.MAMMI_VOICE[language] != voice.COMPANION_VOICE[language]
        for one in sounds.wanted(language):
            voices = sounds.MAMMI_VOICE if CAST[one.line] == "mammi" else voice.COMPANION_VOICE
            assert one.speaker == voices[language]


def test_a_sound_in_git_says_what_the_screen_shows():
    listed = subprocess.run(
        ["git", "ls-files", "web/public/practice"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    every = {
        str(one.path.relative_to(ROOT)) for language in Language for one in sounds.wanted(language)
    }
    assert set(listed) <= every
    # A language has its whole call, or it would be silent halfway.
    for language in {Path(path).parent.name for path in listed}:
        assert not sounds.missing(Language(language))
