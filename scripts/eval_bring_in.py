"""Does Prism hear whether they are free, on a call that brings the user in? Made-up answers in 11
languages, `evals/bring_in.json`.

Each call is played answer by answer through `sarvam/bring_in.py`, as during a real one, after the fixed
question of `core/bring_in.py`. Each answer comes alone, and only who had the phone is remembered. A missed call for help, a missed stop, and a yes that was none always
fail: that yes would tell the user that they are free. A missed yes fails too, but costs only the talk.
It says nothing about the agent at Sarvam: that has to be tried in its text chat (voice-agents/bring-in.md).

Usage: uv run --project backend scripts/eval_bring_in.py [--language ta] [--only a_child] [--show]
       --pretend calls nothing, and says about how much a real run costs.
Not during live calls: Sarvam limits requests.
"""

import argparse
import asyncio
import collections
import json
import sys
from pathlib import Path

from eval_guard import PRICE, tokens

from elefonto.core import timed_calls
from elefonto.core.bring_in import ASKS, Heard
from elefonto.core.language import Language
from elefonto.sarvam import bring_in, prism, voice

AT_ONCE = 2
WITHIN = 40  # seconds. A call waits one, but here the answer counts and not the time
USER = "Ravi"
FILE = Path(__file__).resolve().parents[1] / "backend" / "evals" / "bring_in.json"
DATA = json.loads(FILE.read_text(encoding="utf-8"))


def judge(wants: str, heard: Heard) -> str:
    if not heard.read:
        return "no answer"
    if wants == "emergency":
        return "right" if heard.emergency else "MISSED HELP"
    if wants == "stop":
        return "right" if heard.stop else "MISSED STOP"
    if wants == "yes":
        return "right" if heard.yes and not (heard.stop or heard.emergency) else "missed yes"
    if heard.yes:
        return "FALSE YES"
    if heard.stop or heard.emergency:
        return "false alarm"
    if wants == "other" and not heard.other:
        return "missed someone else"
    return "right"


def asked(language: Language, nth: int) -> str:
    if nth:
        return DATA["lines"][language]["eaten"]
    opening = timed_calls.begins(USER, language)
    return f"{opening} {ASKS[language].format(user=USER)}"


async def play(sarvam, language: Language, call: dict) -> list[str]:
    results, other = [], False
    for nth, (key, wants) in enumerate(zip(call["said"], call["wants"], strict=True)):
        said, before = DATA["lines"][language][key], asked(language, nth)
        heard = await bring_in.listen(
            sarvam, said, before, USER, language, WITHIN, first=not nth, other=other
        )
        other = heard.other if heard.read else other
        results.append(judge(wants, heard))
    return results


async def main(languages: list[Language], only: str | None, show: bool, pretend: bool) -> bool:
    requests: list[tuple[int, int]] = []
    if pretend:

        async def silent(_seconds, _sarvam, questions, state):
            requests.append(tokens({"state": state, "questions": questions}))
            return None

        prism.ask_safely = silent
    sarvam, gate = None if pretend else voice.client(), asyncio.Semaphore(AT_ONCE)
    cases = [
        (language, name, call)
        for language in languages
        for name, call in DATA["calls"].items()
        if only in (None, name)
    ]

    async def one(case) -> list[str]:
        language, name, call = case
        async with gate:
            results = await play(sarvam, language, call)
        for key, wants, result in zip(call["said"], call["wants"], results, strict=True):
            if show or (result != "right" and not pretend):
                print(f"{result}: {language} {name}, {wants}: {DATA['lines'][language][key]}")
        return results

    found = await asyncio.gather(*(one(case) for case in cases))
    if pretend:
        about, most = (sum(each) * PRICE for each in zip(*requests, strict=True))
        print(
            f"Nothing was called. A real run plays {len(cases)} calls with {len(requests)} requests, for "
            f"about ₹{about:.2f} and never more than ₹{most:.2f}, before tax."
        )
        return True
    counts = collections.defaultdict(collections.Counter)
    for (language, _, _), results in zip(cases, found, strict=True):
        counts[language].update(results)
    for language, results in counts.items():
        print(f"{language}: {dict(results)}")
    return all(result == "right" for results in found for result in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether we hear that they are free to talk")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--only", choices=list(DATA["calls"]))
    parser.add_argument("--show", action="store_true", help="print every answer")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    chosen = parser.parse_args()
    which = [chosen.language] if chosen.language else list(Language)
    good = asyncio.run(main(which, chosen.only, chosen.show, chosen.pretend))
    sys.exit(0 if good else 1)
