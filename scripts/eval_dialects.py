"""Is a stop heard when it is said in dialect or among friends, and is nothing else taken for one?

    uv run --project backend scripts/eval_dialects.py [--language ta] [--show] [--pretend]

The sentences are in backend/evals/dialects.json. Each goes to Prism once, as in the middle of a chat.
`final`: Prism is sure, and we never call again. `pause`: it doubts, but our word lists hear one, so our
calls pause until the user has asked them. `--pretend` asks nobody and shows what the lists hear.
On 30 December 2026: all 275 stops final, and of the 275 nearest things that are no stop 22 final and 2 or
3 a pause. Those 22 were there before the word lists had a say. They would end a family's calls for good.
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

SENTENCES = json.loads((ROOT / "backend/evals/dialects.json").read_text(encoding="utf-8"))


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
        return "final", score
    if decisions.may_want_to_stop(State.OPENING, found, language, said):
        return "pause", score
    return "none", score


async def main(languages: list[Language], show: bool, pretend: bool) -> None:
    client, gate = None if pretend else voice.client(), asyncio.Semaphore(4)
    total: dict[str, Counter] = {"stop": Counter(), "not_stop": Counter()}
    for language in languages:
        line = [f"{language}"]
        for kind, count in total.items():
            texts = SENTENCES[language][kind]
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
    parser.add_argument("--show", action="store_true", help="print what went wrong")
    parser.add_argument("--pretend", action="store_true", help="ask nobody")
    args = parser.parse_args()
    asyncio.run(main([args.language] if args.language else list(Language), args.show, args.pretend))
