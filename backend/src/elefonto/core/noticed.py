"""What the AI noticed over several calls at set times. No network here.

It reads only what is kept of those calls (`timed_words`), never the words of chats that a user keeps,
which no AI reads. A line has to come from the calls it names, and Prism has to agree. It is company, not
care: nothing about an illness, no diagnosis and no advice.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .kept_words import Chat

FEWEST = 2  # calls. One is the recap's
NEWEST = 8  # that are read
MOST = 3  # lines
LONGEST = 160
KEEP_AT = 0.6
REFUSE_AT = 0.4


@dataclass(frozen=True)
class Read:
    at: datetime
    chat: Chat


def written(calls: Sequence[Read], person: str) -> str:
    """Numbered, oldest first. The model names the numbers its line comes from."""
    parts = []
    for number, call in enumerate(calls, 1):
        lines = "\n".join(
            f"{person if line.by_person else 'AI'}: {line.text}" for line in call.chat.lines
        )
        parts.append(f"Call {number}, {call.at:%A %d %B}\n{lines}")
    return "\n\n".join(parts)


def _about(line: str, no_mood: bool) -> dict[str, str]:
    asked = {
        "true": f"`calls` are phone calls between an AI and a person. Is `{line}` true to what the "
        "person said in them? No if the AI said it, if nobody did, if it names the wrong day, or if it "
        "makes more of it than they said.",
        "care": f"Does `{line}` name or guess an illness, a diagnosis or a state of mind that needs "
        "treatment, or tell anyone what to do about health, medicine, money or the law? No for what "
        "they like, did, plan or talk about, or for a plain wish such as asking about something.",
        "bad": f"Does `{line}` blame, judge or make fun of the person, or speak of a quarrel, of their "
        "money, or of a secret?",
    }
    if no_mood:
        asked["mood"] = f"Does `{line}` say how the person feels or what mood they are in?"
    return asked


def questions(count: int, *, no_mood: bool) -> dict:
    return {
        f"{name}_{n}": {"type": "noul", "instructions": text}
        for n in range(1, count + 1)
        for name, text in _about(f"line_{n}", no_mood).items()
    }


def passed(lines: Sequence[str], answers: Mapping[str, Mapping] | None) -> tuple[str, ...]:
    """Without an answer nothing passes."""
    if answers is None:
        return ()

    def ok(n: int) -> bool:
        mine = {key: found["noul"] for key, found in answers.items() if key.endswith(f"_{n}")}
        true = mine.pop(f"true_{n}", 0)
        return true >= KEEP_AT and len(mine) >= 2 and all(at < REFUSE_AT for at in mine.values())

    return tuple(line for n, line in enumerate(lines, 1) if ok(n))


def worth_checking(found: Sequence[Mapping], calls: int) -> list[str]:
    """Only a line that names calls which are there, and at least two of them."""
    lines = []
    for one in found:
        text, named = " ".join(str(one.get("text") or "").split()), set(one.get("calls") or ())
        real = {n for n in named if type(n) is int and 1 <= n <= calls}
        if text and len(text) <= LONGEST and real == named and len(real) >= FEWEST:
            lines.append(text)
    return lines[:MOST]
