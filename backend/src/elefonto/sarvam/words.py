"""Which lines of a chat may be written down. Runs after the call, right after the recap.

The recap already found out what is private. Here two models look at every line: Prism in groups,
and 105B at the whole chat. A line that either of them doubts goes, and any check that fails leaves
out what it was about. Nothing here logs a line, or how many went.
"""

import asyncio
from collections.abc import Sequence

from sarvamai import AsyncSarvamAI

from ..core import kept_words
from ..core.kept_words import Line, Private
from . import prism, recap
from .recap import Talk

CHECK_SECONDS = 15  # nobody waits, and one request has up to five questions about each line
GROUPS_AT_ONCE = 2  # calls that go on at the same time need Prism too

_LINES = recap.fields_of(lines={"type": "array", "items": {"type": "integer"}})


class Refused(Exception):
    """They asked in the chat that nothing is written down."""


def _prompt(talk: Talk, private: Private, no_mood: bool) -> str:
    named = "\n".join(f"- {one}" for one in private.subjects) or "- see the chat itself"
    avoid = "\n".join(f"- {one}" for one in private.avoid) or "- nothing"
    mood = (
        f"\n- says or shows how {talk.person} feels, or asks about it: they don't want that told"
        if no_mood
        else ""
    )
    return f"""You get a phone chat between {talk.person} and an AI, with a number before each line. \
The chat will be shown to {talk.user}. Find the lines that must not be shown.

They asked to keep private:
{named}

They don't want to talk about:
{avoid}

lines: the numbers of all lines, by either of the two, of which at least one is true. The line
- tells, repeats, asks about or hints at something {talk.person} asked to keep private, also when \
they asked for it only later in the chat
- asks not to tell, or promises not to tell
- is about something they don't want to talk about, or a person they don't know{mood}
When unsure, name the line. Leave out lines that are only about something else. Empty if there are \
none."""


async def _second_look(
    sarvam: AsyncSarvamAI, talk: Talk, lines: Sequence[Line], private: Private, no_mood: bool
) -> set[int] | None:
    """What 105B would leave out. None: it didn't answer."""
    written = "\n".join(
        f"{n}. {talk.person if line.by_person else 'AI'}: {line.text}"
        for n, line in enumerate(lines, 1)
    )
    try:
        found = await recap._write(sarvam, _prompt(talk, private, no_mood), written, _LINES)
    except recap.RecapError:
        return None
    return {n - 1 for n in found["lines"] if 1 <= n <= len(lines)}


async def may_write_down(
    sarvam: AsyncSarvamAI, talk: Talk, private: Private | None, *, no_mood: bool
) -> tuple[Line, ...]:
    """The lines that may be saved. Empty: nothing at all. Raises Refused, which also counts when
    there is nothing to save, because it is about their later calls too."""
    conversation = {"conversation": talk.written()}
    whole = await prism.ask_safely(CHECK_SECONDS, sarvam, kept_words.WHOLE_CHAT, conversation)
    refused = kept_words.refused_in_chat(whole)
    if refused:
        raise Refused
    if refused is None or private is None or private.everything:
        return ()
    lines = [Line(turn.by_person, turn.text) for turn in talk.turns if turn.text.strip()]
    names = [f"line_{n}" for n in range(1, len(lines) + 1)]
    said = dict(zip(names, (line.text for line in lines), strict=True))
    turns = asyncio.Semaphore(GROUPS_AT_ONCE)

    async def ask(questions: dict, state: dict[str, str]) -> dict | None:
        if not questions:
            return {}
        async with turns:
            return await prism.ask_safely(CHECK_SECONDS, sarvam, questions, state)

    async def check(group: Sequence[str]) -> tuple[set[str], bool]:
        """What goes, and whether something in it speaks of a secret."""
        shown = {name: said[name] for name in group}
        beside = kept_words.beside_the_chat(group, private)
        alone = kept_words.by_themselves(group, private, no_mood=no_mood)
        given = {
            key: "; ".join(found)
            for key, found in (("private_subjects", private.subjects), ("avoid", private.avoid))
            if found
        }
        one, other = await asyncio.gather(
            ask(beside, conversation | shown), ask(alone, given | shown)
        )
        gone = {
            name
            for name in group
            if kept_words.goes(name, beside, one) or kept_words.goes(name, alone, other)
        }
        return gone, kept_words.speaks_of_a_secret(group, one)

    async def nobody() -> set[int]:
        return set()

    careful = private.asked or bool(private.avoid) or no_mood
    size = kept_words.AT_ONCE
    second, *groups = await asyncio.gather(
        _second_look(sarvam, talk, lines, private, no_mood) if careful else nobody(),
        *(check(names[at : at + size]) for at in range(0, len(names), size)),
    )
    if second is None:
        return ()
    if not private.subjects and any(secret for _, secret in groups):
        return ()  # there is a secret, but nobody found out what it is
    marked = set().union(*(gone for gone, _ in groups))
    return kept_words.without(lines, second | {names.index(name) for name in marked})
