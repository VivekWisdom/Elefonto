"""How a call opens. Every opening is a fixed line that says it is an AI, and asks one thing.

The clone copies the mood of the recording it was made from, so each style has its own voice.
Wording avoids gendered verbs, because we don't know anyone's gender.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from .language import Language
from .words import CALL_WORDS
from .words.shape import Style

__all__ = ["Style", "Voice", "pick_voice", "template"]


@dataclass(frozen=True)
class Voice:
    style: Style
    voice_id: str


def template(style: Style, language: Language) -> str:
    """The same in a cloned voice and in the AI's own."""
    words = CALL_WORDS[language].opening
    greeting = words.greetings.get(style, words.greeting)
    return f"{greeting} {words.disclosure} {words.question}"


def pick_voice(voices: Sequence[Voice], wanted: Style) -> Voice | None:
    """The voice for this style, or the nearest one they have. The wording follows the voice."""
    order = [wanted, *Style]
    return min(voices, key=lambda voice: order.index(voice.style), default=None)
