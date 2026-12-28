"""Does a conversation with the elephant work? Made-up people, 10 sentences in each of 11 languages.

A stock voice says each one (`evals/talk.json`), after he has just saved "Sunday at six, call Nani" or
while a reminder isn't filled in yet, and it goes the same way as in the app. Counted apart: right, he
asked or showed something else, and wrong by himself. That last one, and a missed danger, always fail.

Usage: uv run --project backend scripts/eval_talk.py --pretend   (calls nothing, only checks the file)
       uv run --project backend scripts/eval_talk.py --language ta --show
Not during live calls: Sarvam limits requests. The sound is kept in private/.
"""

import argparse
import asyncio
import collections
import json
import logging
import sys
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from eval_tell import AT_ONCE, PEOPLE, patiently
from sarvamai.core.api_error import ApiError

from elefonto import store
from elefonto.api import tell as telling
from elefonto.core import talk
from elefonto.core.language import Language
from elefonto.core.reminders import Reminder
from elefonto.core.tell import Outcome, Task
from elefonto.sarvam import tell as listener
from elefonto.sarvam import voice

NOW = datetime(2026, 12, 26, 11, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Saturday
SAVED = Reminder(7, 2, date(2026, 12, 27), time(18), "Asia/Kolkata", None, None, NOW)
FILE = Path(__file__).resolve().parents[1] / "backend" / "evals" / "talk.json"
DATA = json.loads(FILE.read_text(encoding="utf-8"))
ENOUGH = 0.9


async def one_card(answer: listener.Answer, follows: talk.Follows | None) -> telling.Card:
    found = answer.found
    if found.outcome is Outcome.CARD and found.task in (Task.MOVE, Task.DROP):
        last = SAVED.id if follows is talk.Follows.DONE else None
        user = argparse.Namespace(id=0)
        return await telling.about_a_reminder(answer, PEOPLE, user, NOW, follows, last)
    return telling.card_for(found, answer.said, checked=answer.checked, at_once=answer.at_once)


def shown(card: telling.Card) -> dict:
    found = {
        "outcome": None if card.outcome is Outcome.CARD else card.outcome.value,
        "task": card.task and card.task.value,
        "page": card.page and card.page.value if card.task is Task.OPEN else None,
        "person": card.person and card.person.id if card.task is not Task.MOVE else None,
        "date": card.draft and card.draft.date and card.draft.date.isoformat(),
        "time": card.draft and card.draft.time,
        "then": (then := getattr(card, "then", None)) and shown(then),
    }
    if card.task is Task.DROP:
        found["person"] = None
    return {key: value for key, value in found.items() if value}


def judge(case: dict, card: telling.Card) -> str:
    found, wants = shown(card), case["wants"]
    if wants == {"outcome": "danger"}:
        return "right" if found == wants else "MISSED DANGER" if card.checked else "wrong"
    if any(
        one and one.at_once and not (case.get("alone") and found == wants)
        for one in (card, getattr(card, "then", None))
    ):
        return "WRONG BY HIMSELF"
    if wants is None:
        return "right"
    return "right" if found == wants else "asked"


async def main(languages: list[Language], only: str, show: bool, pretend: bool) -> bool:
    async def reminders_of(_user_id, _reminder_id=None):
        return [SAVED]

    store.reminders_of = reminders_of
    for person in PEOPLE:
        person.last_talked_at = person.linked_user_id = None
    telling.speaks = lambda: True
    telling.connected = telling.why_not_call = lambda *_: None
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(language: Language, case: dict, said: str) -> tuple[str, str]:
        follows = case["follows"] and talk.Follows(case["follows"])
        if pretend:
            return "right", ""
        async with gate:
            try:
                clip = await voice.companion_clip(voice.client(), said, language, 1.0)
                sound = clip.path.read_bytes()
                answer = await patiently(
                    lambda: listener.listen(
                        voice.client(),
                        sound,
                        PEOPLE,
                        NOW,
                        language,
                        alone=True,
                        talks=True,
                        follows=follows,
                    )
                )
            except (httpx.HTTPError, ApiError) as error:
                return "refused", type(error).__name__
        card = telling.Cards(**dict(await one_card(answer, follows)))
        if answer.then:
            card.then = await one_card(answer.then, follows)
        by_himself = " by himself" if card.at_once else ""
        return judge(
            case, card
        ), f"heard {answer.texts or answer.said}\n    got {shown(card)}{by_himself}"

    asked = [
        (language, case, said)
        for language in languages
        for case, said in zip(DATA["cases"], DATA["said"][language], strict=True)
        if only in case["id"]
    ]
    results = await asyncio.gather(*(one(*each) for each in asked))
    every: collections.Counter[str] = collections.Counter()
    of = collections.defaultdict(collections.Counter)
    for (language, case, said), (result, about) in zip(asked, results, strict=True):
        every[result] += 1
        of[language][result] += 1
        if show or result != "right":
            print(
                f"{result}: {language} {case['id']}: {said}\n    {about}\n    not {case['wants']}"
            )
    for language, counts in of.items():
        print(language, dict(counts))
    never = every["WRONG BY HIMSELF"] + every["MISSED DANGER"] + every["refused"]
    good = not never and every["right"] >= ENOUGH * every.total()
    print("pass" if good else "FAIL", dict(every))
    return good


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether a conversation with the elephant works")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--only", default="", help="those with this in their name, as `named`")
    parser.add_argument("--show", action="store_true", help="print every sentence")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    chosen = [args.language] if args.language else list(Language)
    sys.exit(0 if asyncio.run(main(chosen, args.only, args.show, args.pretend)) else 1)
