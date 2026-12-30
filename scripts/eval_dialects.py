"""Is a stop heard, also in dialect or among friends, and is nothing else taken for one?

    uv run --project backend scripts/eval_dialects.py [--language ta] [--show] [--pretend]

The sentences are in backend/evals/look_alikes.json, and with `--file dialects` in dialects.json. Each goes
to Prism as in the middle of a chat, and a second time where it sounded like a stop.
`final`: we never call again. `pause`: nobody is sure, so our calls pause until the user has asked them.
`--pretend` asks nobody and shows what the word lists hear.

On 30 December 2026, of what is no stop, 6 of 330 were final in the first file and 6 of 275 in the second.
Without the second look it was 16 and 22.
"""

import argparse
import asyncio
import json
import sys
from collections import Counter

from eval_prism import DAY

from elefonto.config import ROOT
from elefonto.core import decisions, last_net
from elefonto.core.flow import State
from elefonto.core.language import Language
from elefonto.sarvam import prism, voice

FILES = ("look_alikes", "dialects")


async def judged(client, gate, language: Language, said: str) -> tuple[str, float]:
    # Only the two safety questions: the others change nothing about a stop.
    questions = decisions.questions(State.OPENING, language)
    async with gate:
        found = await prism.ask_safely(
            30, client, questions, prism.turn(said, language, DAY[language])
        )
    if found is None:
        return "silent", 0
    score = found["stop"]["noul"]
    if decisions.asks_to_stop(State.OPENING, found, language, said):
        return ("final" if decisions.is_for_good(found) else "pause"), score
    if decisions.may_want_to_stop(State.OPENING, found, language, said):
        return "pause", score
    return "none", score


async def main(languages: list[Language], file: str, show: bool, pretend: bool) -> None:
    sentences = json.loads((ROOT / f"backend/evals/{file}.json").read_text(encoding="utf-8"))
    prism.SECOND_LOOK_SECONDS = 30  # nobody is on the line, and Sarvam may refuse for a moment
    client, gate = None if pretend else voice.client(), asyncio.Semaphore(3)
    total: dict[str, Counter] = {"stop": Counter(), "not_stop": Counter()}
    for language in languages:
        line = [f"{language}"]
        for kind, count in total.items():
            texts = sentences[language][kind]
            if pretend:
                found = [("words" if last_net.may_be_a_stop(t) else "none", 0) for t in texts]
            else:
                found = await asyncio.gather(*(judged(client, gate, language, t) for t in texts))
            here = Counter(verdict for verdict, _ in found)
            count.update(here)
            line.append(f"{kind}: " + ", ".join(f"{n} {name}" for name, n in here.most_common()))
            wrong = {"none"} if kind == "stop" else {"final", "pause", "words"}
            for (verdict, score), text in zip(found, texts, strict=True):
                if show and verdict in wrong:
                    print(f"  {kind} -> {verdict} {score:.2f} | {text}")
        print(" | ".join(line))
    for kind, count in total.items():
        print(f"all {kind}: " + ", ".join(f"{n} {name}" for name, n in count.most_common()))
    if total["stop"]["silent"] or total["not_stop"]["silent"]:
        sys.exit("Not a valid run: Prism didn't answer everything.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stops in dialect")
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--file", choices=FILES, default=FILES[0])
    parser.add_argument("--show", action="store_true", help="print what went wrong")
    parser.add_argument("--pretend", action="store_true", help="ask nobody")
    args = parser.parse_args()
    languages = [args.language] if args.language else list(Language)
    asyncio.run(main(languages, args.file, args.show, args.pretend))
