"""What the public page plays and quotes is what the app really says, in a stock voice."""

import re
import subprocess
from pathlib import Path

import pytest

from elefonto.config import VISITOR_NAMES, app_name
from elefonto.core import lines
from elefonto.core.flow import Line
from elefonto.core.language import MADE_UP_NAMES, OFFERED, Language
from elefonto.core.words import CALL_WORDS
from elefonto.core.words.samples import ENGLISH, SAMPLES

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ["web/public/example-opening-en.mp3", "web/public/example-opening.mp3"]
AUDIO = ["wav", "mp3", "m4a", "ogg", "opus", "flac", "webm", "aac", "pcm"]


def shown(language: Language, name: str) -> list[str]:
    """What the page shows in one language. A single text is a list of one."""
    text = (ROOT / "web/components/landing/examples.ts").read_text(encoding="utf-8")
    block = re.search(rf"^  {language.value}: \{{\n(.*?)^  \}},", text, re.DOTALL | re.MULTILINE)[1]
    block = block.replace("${app.name}", app_name()).replace("’", "'")
    value = re.search(rf"^    {name}: (\[.*?^    \]|.*?),$", block, re.DOTALL | re.MULTILINE)[1]
    return ["".join(quoted) for quoted in re.findall(r'"(.*?)"|`(.*?)`', value)]


@pytest.mark.parametrize("language", Language)
def test_the_examples_say_what_a_call_says(language):
    user, person = MADE_UP_NAMES[language]
    assert " ".join(shown(language, "opening")) == lines.opening(user, person, language)
    words = CALL_WORDS[language]
    values = {"user": user, "name": words.companion}
    assert shown(language, "handover") == [words.lines[Line.HANDOVER].format(**values)]
    # The page leaves out the last sentence, about the button to talk without the AI.
    whole = words.lines[Line.TRANSLATING].format(**values)
    assert whole.startswith(" ".join(shown(language, "translator")) + " ")


@pytest.mark.parametrize("language", Language)
def test_the_example_recap_is_the_apps_own_sample(language):
    english = [shown(Language.ENGLISH, name)[0] for name in ("message", "shared", "next")]
    assert set(english) <= set(ENGLISH)
    if language is not Language.ENGLISH:
        here = [shown(language, name)[0] for name in ("message", "shared", "next")]
        assert here == [SAMPLES[language][line] for line in english]


def test_only_the_recorded_openings_can_be_played():
    """Hindi and English have a recording in a stock voice. The others must stay silent."""
    page = (ROOT / "web/components/landing/try-a-call.tsx").read_text(encoding="utf-8")
    words = (ROOT / "web/components/landing/words.ts").read_text(encoding="utf-8")
    sounds = dict(re.findall(r'^  (\w\w): \{ file: "(.+?)"', words, re.MULTILINE))
    assert sounds == {"hi": "/example-opening.mp3", "en": "/example-opening-en.mp3"}
    assert "const sound = SOUNDS[theirs];" in page
    assert tuple(MADE_UP_NAMES[Language.HINDI]) == tuple(VISITOR_NAMES)
    assert "if (!player || !sound) return;" in page


def test_the_web_app_names_the_same_languages_and_made_up_people():
    words = (ROOT / "web/lib/call-languages.ts").read_text(encoding="utf-8")
    shown = re.findall(
        r'^  (\w\w): \{.*?you: "(.+?)",\s+them: "(.+?)"', words, re.DOTALL | re.MULTILINE
    )
    assert {Language(code): (you, them) for code, you, them in shown} == MADE_UP_NAMES
    assert set(OFFERED) == set(MADE_UP_NAMES)  # the landing page says that all of them work


def test_no_other_audio_is_in_git():
    listed = subprocess.run(
        ["git", "ls-files", *(f"*.{kind}" for kind in AUDIO)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    # `test_practice_sounds.py` checks the files of the recorded practice call.
    others = [path for path in listed.stdout.split() if not path.startswith("web/public/practice/")]
    assert others == EXAMPLES


def test_every_line_of_the_example_has_a_start():
    words = (ROOT / "web/components/landing/words.ts").read_text(encoding="utf-8")
    every = [[float(n) for n in one.split(",")] for one in re.findall(r"starts: \[(.*?)\]", words)]
    assert len(every) == 2
    for starts in every:
        assert starts == sorted(starts) and starts[0] == 0
        for language in Language:
            assert len(starts) == len(shown(language, "opening"))


@pytest.mark.parametrize("page", ["privacy/page.tsx", "terms/page.tsx"])
def test_the_pages_show_the_address_to_write_to(page):
    assert "app.contact" in (ROOT / "web/app" / page).read_text(encoding="utf-8")


def test_privacy_says_what_the_app_keeps():
    page = " ".join((ROOT / "web/app/privacy/page.tsx").read_text(encoding="utf-8").split())
    for claim in (
        "full name and email address of that account, until you delete everything",
        "How messages in your voice speak of you, as a man or as a woman, only if you choose it",
        "for the maker of this app, or for one other account that the maker has linked it to",
        "for accounts that the maker has named, and only once you switch it on in Settings",
        "This is off for now. Join, only for the maker",
        "who it is and when it began and ended, until the daily clean-up once it’s a day old",
        "you press it on that alert, which we would keep with it",
        "Sarvam may record your talk too",
        "whether your account may use the phone line",
        "a club’s training and match times",
        "feedback and questions made from recaps",
        "without your name or email address",
        "Nobody sees the questions but you",
        "What you write to the maker of this app",
        "it is read on your device and never uploaded",
        "accounts that the maker has named",
        "our calls to you stop until that person has asked you",
        "three days after you open it",
        "it stays until you delete it",
    ):
        assert claim in page, claim
    assert "only your first name" not in page
    # Online since the switches are on, so the page may not call them off.
    assert "off for now" not in page.split("How messages in your voice")[0][-80:].lower()
    assert page.index("With “Only my people” switched on") < page.index("This is off for now. Join")
    # The shared number is on, so it stands apart from what is off.
    assert page.index("If you share the second phone number") < page.index(
        "This is off for now. Join"
    )
    assert "could do later" not in page.split("If you share the second phone number")[0]


def test_privacy_lists_the_alert_during_a_phone_call_with_what_is_on():
    page = (ROOT / "web/app/privacy/page.tsx").read_text(encoding="utf-8")
    assert page.count("You may get an alert while someone you saved is on the phone") == 1
    assert page.index("You may get an alert while") < page.index("This is off for now. Join")
