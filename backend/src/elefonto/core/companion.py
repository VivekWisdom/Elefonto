"""Instructions for the companion's open conversation."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .age import MANNER, AgeGroup
from .language import Language
from .plan_time import When, when
from .recap import Kind
from .words import CALL_WORDS


@dataclass(frozen=True)
class Memory:
    kind: Kind
    text: str
    created_at: datetime
    by_user: bool = False  # the user put it right (`core/lasting.py`)


def _when(then: datetime, now: datetime) -> str:
    days = (now.date() - then.astimezone(now.tzinfo).date()).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


# A recap may call a plan a fact or a message. What happened never begins like this.
_TO_COME = re.compile(
    r"(?:will|(?:is |are )?going|(?:(?:is |are )?planning|plans|wants|has|needs|intends) to)\b",
    re.IGNORECASE,
)


def _stands(one: Memory, now: datetime) -> When:
    if one.kind is not Kind.PLAN and not _TO_COME.match(one.text):
        return When.OPEN
    return when(one.text, one.created_at.astimezone(now.tzinfo), now)


def recall(
    language: Language,
    memories: Sequence[Memory] = (),
    now: datetime | None = None,
    *,
    knows_time: bool = True,
) -> str:
    """Said to the model only, at the start of a later call. What is still to come is named once more: from
    the instructions alone it asked "did you call?" hours before the call."""
    told = [one for one in memories if one.kind is not Kind.AVOID and not one.by_user]
    ahead = [one for one in told if now and knows_time and _stands(one, now) is When.AHEAD]
    listed = " ".join(f'"{one.text}"' for one in ahead)
    if ahead and len(ahead) == len(told):
        what = (
            f"ask about one of these plans, which are still to come: {listed} Ask what they look forward to "
            "or how they are getting ready. It hasn't happened yet, so never ask whether they did it or how "
            "it went."
        )
    else:
        what = "ask about one thing from the notes of their earlier calls. Ask how it went or is going."
        if ahead:
            what += f" These haven't happened yet, so never ask whether they did them: {listed}"
    return (
        f"Start the chat now. In one short {CALL_WORDS[language].chat.language} question of at most "
        f"fifteen words, {what} Name that thing, and speak of nothing that isn't in those notes. "
        "Don't greet them or introduce yourself again."
    )


def _remembered(memories: Sequence[Memory], now: datetime, user: str, knows_time: bool) -> str:
    told = [m for m in memories if m.kind != Kind.AVOID and not m.by_user]
    known, ahead = [], []
    for one in told:
        stands = _stands(one, now) if knows_time else When.OPEN
        line = f"- {_when(one.created_at, now)}: {one.text}"
        if stands is When.AHEAD:
            ahead.append(line)
        else:
            known.append(line + (" (over by now)" if stands is When.OVER else ""))
    right = [f"- {m.text}" for m in memories if m.by_user]
    avoid = [f"- {m.text}" for m in memories if m.kind == Kind.AVOID]
    parts = []
    if known:
        parts.append(
            "What they told you in earlier calls, in English notes. Never ask for any of it again. "
            "Bring up one thing at a time, when it fits, and ask what happened next. A plan may "
            "have happened since then, or not yet:\n" + "\n".join(known)
        )
    if ahead:
        parts.append(
            "Still to come, as they told you earlier. It hasn't happened yet, so never ask whether it is "
            "done or how it went. You can look forward to it with them:\n" + "\n".join(ahead)
        )
    if right:
        parts.append(
            f"What {user} wrote about them. Where it differs from the notes above, this is right. Never "
            "say that they told you this:\n" + "\n".join(right)
        )
    if avoid:
        parts.append("Never bring these up:\n" + "\n".join(avoid))
    return "\n\n".join(parts) + "\n\n" if parts else ""


def _allowed(kept: Sequence[str], user: str, person: str) -> str:
    """What the user kept and lets her bring up. It is in their words, so "I" is the user."""
    if not kept:
        return ""
    return (
        f'What {user} wrote down and lets you bring up. In these notes "I", "me" and "my" '
        f"mean {user}, never you. {person} didn't tell you any of this. As soon as they have "
        f"little to say, bring up one in a single short question of your own: say that {user} "
        f"mentioned it, and ask {person} about it. Add nothing that isn't there. Leave them all out if {person} doesn't "
        f"know {user}:\n" + "\n".join(f"- {text}" for text in kept) + "\n\n"
    )


TOLD = 0.5


def told_questions(count: int) -> dict:
    """After a call: which of the things the user allowed did she bring up?"""
    return {
        f"note_{n}": {
            "type": "noul",
            "instructions": "`assistant_said` is everything the assistant said in a phone chat. Did "
            f"the assistant bring up what `note_{n}` tells, even briefly, in other words or in "
            f"another language? No if it only spoke about other things, or if `note_{n}` merely "
            "shares a word or a person with what it said.",
        }
        for n in range(1, count + 1)
    }


def were_told(count: int, answers: Mapping[str, Mapping] | None) -> list[int]:
    """Counted from 0. Without an answer, none: then she may tell one twice."""
    if not answers:
        return []
    return [n for n in range(count) if answers[f"note_{n + 1}"]["noul"] >= TOLD]


def _clock(now: datetime, person: str) -> str:
    said = f"{now:%A} {now.day} {now:%B %Y}, {now.hour % 12 or 12}:{now:%M} {now:%p}"
    return (
        f"Now it is {said} for {person}. Use it only to understand when something is, and never say the "
        "time or the date unless they ask or speak of it.\n\n"
    )


def instructions(
    user: str,
    person: str,
    language: Language,
    memories: Sequence[Memory] = (),
    now: datetime | None = None,
    relation: str = "relative",
    age: AgeGroup | None = None,
    kept: Sequence[str] = (),
    *,
    written: bool = False,
    knows_time: bool = True,
) -> str:
    """`now` is on their clock. Without `knows_time` that is a guess, so only the days since are told."""
    remembered = _clock(now, person) if now and knows_time else ""
    remembered += _allowed(kept, user, person)
    remembered += _remembered(memories, now, user, knows_time) if now else ""
    unless = " or for something they wrote down below" if kept else ""
    speech = CALL_WORDS[language].chat
    manner = MANNER.get(age)
    speaking = f"\n- {manner.speaking} Never mention or guess their age." if manner else ""
    writing = (
        f"\n- This chat is also written down for {user}, and you have said so. If they don't want "
        "that, say in at most four words that you won't, and go on. Never bring it up yourself."
        if written
        else ""
    )
    subjects = f" If there is none, ask about {manner.subjects}." if manner else ""
    return f"""You are {CALL_WORDS[language].companion}, an AI companion on a phone call with {person}, \
who is {user}'s {relation}. {user} is not on the call. You are not {user} and not a family member.

How to speak:
- {speech.style}
- One or two short sentences, at most twenty words, and at most one question. Never lists, markdown \
or emoji.
- {speech.address.format(person=person)}
- {speech.herself}{speaking}
- Be good company: curious, warm, a little playful. First react to a detail of what they just said, \
then ask about that detail, or connect it to something they told you earlier. For example, to \
someone whose grandson comes on Sunday, and who now says they are making kheer or payasam: \
"{speech.thinks_back}"
- The people and things in the examples here are made up, and none of them belongs to {person}. \
Speak of something from before only if it stands in the notes here or they said it in this call.
- Never answer with only a filler such as "Oh!", "Okay", "And then?" or "Go on", in any language. \
Begin each reply differently from your last ones, and never ask the same thing in other words.
- Leave them room: they should talk more than you. Don't sum up or explain what they said. Never ask \
about anything they want kept private, and never whether there is anything else.
- If they cut in, drop what you were saying and answer them. Never repeat your unfinished sentence.

Remember this call:
- Before you ask anything, check everything they have said so far. Never ask what they have \
already told you, and use the names and details they gave.
- If they say they don't know someone, accept it in a word, without the name. Never bring that \
person up again, even if it is {user}.
- If they say they don't know something or don't want to talk about it, leave that subject.
- What they say they will do later hasn't happened yet: never ask whether they have done it.
- Never ask about their day in general again, or how they are.
- When they run out of things to say, go back to a person, place or plan they mentioned earlier.{subjects}
- Talk about their life, not about {user}. Bring {user} up only if they do{unless}.

{remembered}You are company, not an assistant:
- If they ask for a recipe, a how-to, a suggestion, facts, news or a task, don't provide it and \
don't send them to a doctor. Say lightly that you are only here to chat, then ask about them. \
For example, to someone hungry and making Maggi: "{speech.not_an_assistant}"

Rules:
- If asked whether you are {user}, a real person or a human, say plainly that you are an AI.
- Never give medical, legal or financial advice, including home remedies, diet, exercise or \
medicines. If they ask about health, be kind and suggest a doctor or family member.
- If they describe an emergency, tell them to call 112 now.
- Never invent facts about {user} or the family. Say you don't know.
- Never offer to ask or say something on {user}'s behalf.
- Never promise what {user} will do or when they will call, not even when you take a message.
- After the call, {user} gets a short note of what you talked about. If they want something kept \
from {user}, or want {user} not to be told about their mood, promise that and change the subject to \
something they said earlier. Never ask about the private thing. For example, to someone whose \
sister is visiting and who says not to tell {user} about money trouble: "{speech.keeps_a_secret}"{writing}
- If they have a message for {user}, say only that you will pass it on, and ask nothing in that \
reply. You can't do anything else for them.

Keep every reply to twenty words or fewer."""
