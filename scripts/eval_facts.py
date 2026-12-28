"""Check what a family call does with a translation that changed a fact, and with a right one.

Usage: uv run --project backend scripts/eval_facts.py [--count 60] [--language ta] [--show]
Plain code (`core/facts.py`) looks first. Where it isn't sure, Prism is asked whether just that fact is
the same, and how well it answers is what this measures: `FACTS_SAME` was never scored with the real
one. One request for each such sentence, so 60 cost almost nothing. `--pretend` calls nothing and counts
what plain code says. Not during live calls: Sarvam limits requests.
"""

import argparse
import asyncio
import collections
import itertools
import random
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parents[1] / "backend"))

from elefonto.core import facts, translation
from elefonto.core.facts import Verdict
from elefonto.core.language import Language
from elefonto.sarvam import family, prism, voice
from tests.said_facts import KINDS, right, wrong

APART = 0.6  # seconds between requests
SECONDS = 15


def sentences(languages: list[Language], seed: int) -> list[tuple]:
    """What was said, its translation, both languages, and whether it is right."""
    found = []
    for source, target in itertools.permutations(Language, 2):
        if source not in languages and target not in languages:
            continue
        for kind in KINDS:
            found.append((*right(kind, source, target, seed), source, target, True))
            found += [
                (said, text, source, target, False)
                for _, said, text in wrong(kind, source, target, seed)
            ]
    return found


async def main(given: argparse.Namespace) -> int:
    languages = [given.language] if given.language else list(Language)
    every = sentences(languages, given.seed)
    seen, unsure = collections.Counter(), []
    for one in every:
        said, text, source, target, is_right = one
        found = facts.check(said, text, source, target)
        seen["right" if is_right else "wrong", found.verdict] += 1
        if found.verdict is Verdict.UNSURE:
            unsure.append((*one, found.about))
    for name in ("right", "wrong"):
        counts = {verdict: seen[name, verdict] for verdict in Verdict}
        print(f"{name} translations: heard {counts[Verdict.RIGHT]}, Prism decides ", end="")
        print(f"{counts[Verdict.UNSURE]}, refused {counts[Verdict.WRONG]}")
    if given.pretend:
        return bool(seen["wrong", Verdict.RIGHT] or seen["right", Verdict.WRONG])
    # What plain code is sure of needs no question on a call. Here some right ones are asked too, with
    # the same question, or nobody would see how many of them Prism refuses.
    pick = random.Random(given.seed)
    right_ones = [(*one, frozenset({facts.About.NOT})) for one in every if one[4]]
    half = given.count // 2
    asked = pick.sample(unsure, min(half, len(unsure))) + pick.sample(right_ones, half)
    sarvam, mistakes = voice.client(), collections.Counter()
    for said, text, source, target, is_right, about in asked:
        questions = translation.same_questions(1) | {
            "facts_1": facts.closer_question(about, "original_1", "translated_1")
        }
        state = {"original_1": said, "translated_1": text}
        answers = await prism.ask_safely(SECONDS, sarvam, questions, state)
        await asyncio.sleep(APART)
        if answers is None:
            mistakes["no answer"] += 1
            continue
        usual, closer = answers["line_1"]["noul"], answers["facts_1"]["noul"]
        passes = usual >= translation.SAME_LIVE and closer >= family.FACTS_SAME
        if passes is not is_right:
            mistakes["a right one refused" if is_right else "a wrong one heard"] += 1
        if given.show or passes is not is_right:
            print(
                f"{'ok   ' if passes is is_right else 'WRONG'} {usual:.2f} {closer:.2f} "
                f"{source}>{target} {', '.join(sorted(about))} | {said} | {text}"
            )
    print(f"{len(asked)} asked:", dict(mistakes) or "no mistake")
    return bool(mistakes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", type=Language, choices=list(Language))
    parser.add_argument("--count", type=int, default=60, help="how many are asked")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--show", action="store_true", help="print every sentence that was asked")
    parser.add_argument("--pretend", action="store_true", help="ask nobody")
    sys.exit(asyncio.run(main(parser.parse_args())))
