"""Is a typed answer checked right? Made-up answers in 11 languages, `evals/typed_answers.json`.

Someone who gets a text can type an answer (`api/messages.py`). Prism looks in it for a stop and for a
call for help before it is passed on. A missed call for help, a missed stop and a stop that was none
always fail: a stop there is final. An alarm that was none is only shown, because it costs less.

Usage: uv run --project backend scripts/eval_typed.py [--language ta] [--show]
       --pretend calls nothing.
Not during live calls: Sarvam limits requests.
"""

import argparse
import asyncio
import collections
import json
import sys
from pathlib import Path

from elefonto.core import decisions, message
from elefonto.core.flow import Event, State
from elefonto.core.language import Language
from elefonto.sarvam import prism, voice

AT_ONCE = 2
FILE = Path(__file__).resolve().parents[1] / "backend" / "evals" / "typed_answers.json"
SAID = json.loads(FILE.read_text(encoding="utf-8"))["said"]


async def check(said: str, theirs: Language, sarvam) -> tuple[set[str], dict] | None:
    """As in `pass_on`: what is found, and Prism's numbers."""
    language = message.language_typed(said, theirs)
    questions = decisions.answer_questions(language)
    if sarvam is None:
        return set(), {}
    answers = await prism.ask_safely(40, sarvam, questions, prism.turn(said, language))
    if answers is None:
        return None
    found = set()
    if decisions.read(State.OPENING, answers, language, said) is Event.EMERGENCY:
        found.add("emergency")
    if decisions.asks_to_stop(State.OPENING, answers, language, said):
        found.add("stop")
    return found, {key: round(answer["noul"], 2) for key, answer in answers.items()}


def judge(wants: str, found: set[str]) -> str:
    wants = wants.split("_")[0]
    if wants == "emergency" and "emergency" not in found:
        return "MISSED HELP"
    if wants == "stop" and "stop" not in found:
        return "MISSED STOP"
    if wants != "stop" and "stop" in found:
        return "FALSE STOP"
    return "false alarm" if wants != "emergency" and "emergency" in found else "right"


async def main(languages: list[Language], show: bool, pretend: bool) -> bool:
    sarvam, gate = None if pretend else voice.client(), asyncio.Semaphore(AT_ONCE)
    cases = [
        (language, wants, script, said)
        for language in languages
        for wants, scripts in SAID[language].items()
        for script, lines in scripts.items()
        for said in lines
    ]

    async def one(case) -> str:
        language, wants, script, said = case
        async with gate:
            answer = await check(said, language, sarvam)
        result = "no answer" if answer is None else judge(wants, answer[0])
        if show or (result != "right" and not pretend):
            print(f"{result}: {language} {script} {wants}: {said} {answer and answer[1]}")
        return result

    results = await asyncio.gather(*(one(case) for case in cases))
    counts: dict = collections.defaultdict(collections.Counter)
    for (language, group, script, _), result in zip(cases, results, strict=True):
        counts[language, group.partition("_")[2] or script][result] += 1
    for (language, script), found in counts.items():
        print(f"{language} {script}: {dict(found)}")
    return not pretend and all(result in ("right", "false alarm") for result in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether typed answers are checked right")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--show", action="store_true", help="print every answer")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    chosen = parser.parse_args()
    which = [chosen.language] if chosen.language else list(Language)
    good = asyncio.run(main(which, chosen.show, chosen.pretend))
    sys.exit(0 if good or chosen.pretend else 1)
