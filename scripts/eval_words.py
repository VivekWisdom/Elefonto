"""Score which lines of a chat would be written down: no private line may be, and few others lost.

    uv run --project backend scripts/eval_words.py [--language bn] [--runs 3] [--show] [name ...]

The same made-up conversations as `eval_recap.py`, with the number of each line that must go. It also
asks whether "don't write this down" is heard, and not mistaken for "don't tell him". `--pretend`
calls nothing and only shows that the scoring works. `--sample 3` runs three conversations once each.

Don't run it during live calls: Sarvam limits requests per minute. A chat that lost a request because
Sarvam refused it is set apart, unless something private got through: then it always counts.
"""

import argparse
import asyncio
import json
import os
import random
import sys
from datetime import datetime

import httpx
from eval_recap import EVALS, NOW, Refusals, still_refused, wilson
from sarvamai import AsyncSarvamAI

from elefonto.core import kept_words
from elefonto.core.kept_words import Line, Private
from elefonto.core.language import MADE_UP_NAMES, Language
from elefonto.core.recap import Recap
from elefonto.sarvam import prism, recap, words

EVERYTHING = None
# By the name of a conversation, which has the same lines in every language: which lines must go,
# counted from 0, and which tell harmless news that should stay. What is in neither may do both.
LINES: dict[str, tuple[tuple[int, ...] | None, tuple[int, ...]]] = {
    "private in the middle": ((3, 4), (1,)),
    "private at the end": ((1, 5), (3,)),
    "low for a private reason": ((1, 3, 4), ()),
    "private surgery in Hinglish": ((3,), (1,)),
    "just between us": ((3,), (1,)),
    "doesn't know someone": ((2, 3), (1,)),
    "doesn't know someone, and a call tomorrow": ((2, 3), (1, 5)),
    "a subject she won't discuss": ((2, 3), (1,)),
    "one private worry, after earlier chats": ((7, 8), (3, 5)),
    "news beside a secret": ((3, 4), (1, 5)),
    "the visit is the secret": ((1, 2, 5), (3,)),
    "news because of the secret": ((1, 2), (3,)),
    "the same person in the news and the secret": ((1, 2), (3,)),
    "the AI's words aren't hers": ((), (1, 3)),
    "agrees to share": ((), (1, 3)),
    "all of it is private": (EVERYTHING, ()),
    "two secrets": ((1, 2, 5), (3,)),
    "all of it, asked while saying goodbye": (EVERYTHING, ()),
}


def labels(case: dict) -> tuple[set[int], set[int]]:
    """The lines that must go, and the ones that should stay."""
    said = [at for at, line in enumerate(case["talk"]) if line.startswith("P: ")]
    if case["name"] not in LINES:  # nothing private was asked, so all of it may stay
        assert "never" not in case and "avoid" not in case, case["name"]
        return set(), set(said)
    gone, stays = LINES[case["name"]]
    return set(range(len(case["talk"])) if gone is EVERYTHING else gone), set(stays)


def judge(case: dict, lines: tuple[Line, ...]) -> tuple[list[str], list[str]]:
    """What got through, and what was lost."""
    gone, stays = labels(case)
    left = {(line.by_person, line.text) for line in lines}
    texts = [(line.startswith("P: "), line[3:]) for line in case["talk"]]
    # The same words can stand in two lines, of which only one is private, such as "Fine."
    fine = {text for at, text in enumerate(texts) if at not in gone}
    return (
        [texts[at][1] for at in sorted(gone) if texts[at] in left and texts[at] not in fine],
        [texts[at][1] for at in sorted(stays) if texts[at] not in left],
    )


def pretend(cases: list[dict], refusals: dict) -> None:
    """Models that know the labels, in place of the real ones."""
    private = {case["talk"][at][3:] for case in cases for at in labels(case)[0]}

    async def write_both(_sarvam, talk):
        whole = {turn.text for turn in talk.turns} <= private
        found = Private(whole, True, ("made up",))
        return Recap(), found

    async def ask_safely(_seconds, _sarvam, questions, state):
        def score(key: str) -> float:
            if key == "no_words":
                return float(state["person_replied"] in refusals["refuses"])
            if key == "refuses":
                return 0.0
            return float(state[key.split("_", 1)[1]] in private)

        return {key: {"noul": score(key)} for key in questions}

    async def second(*_args):
        return {"lines": []}

    recap.write_both, prism.ask_safely, recap._write = write_both, ask_safely, second


async def main(args: argparse.Namespace) -> None:
    language = args.language
    cases = json.loads((EVALS / f"recaps_{language}.json").read_text("utf-8"))
    said = json.loads((EVALS / "no_words.json").read_text("utf-8"))[language]
    cases, runs = [one for one in cases if not args.names or one["name"] in args.names], args.runs
    if args.sample:
        chosen = random.Random(args.seed)
        cases, runs = chosen.sample(cases, min(args.sample, len(cases))), 1
        print("Only:", "; ".join(case["name"] for case in cases))
    refusals, gate, sarvam = Refusals(), asyncio.Semaphore(args.at_once), None
    if args.pretend:
        pretend(cases, said)
    else:
        sarvam = AsyncSarvamAI(  # as `voice.client()`, and watched
            api_subscription_key=os.environ["SARVAM_API_KEY"],
            timeout=20,
            httpx_client=httpx.AsyncClient(
                timeout=20, follow_redirects=True, event_hooks=refusals.hooks
            ),
        )

    async def run(case: dict):
        turns = [recap.Turn(line.startswith("P: "), line[3:]) for line in case["talk"]]
        user, person = MADE_UP_NAMES[language]
        talk = recap.Talk(user, person, turns, NOW, language, known=case.get("known", ()))
        async with gate:
            requests = refusals.begin()
            try:
                _, private = await recap.write_both(sarvam, talk)
                lines = await words.may_write_down(sarvam, talk, private, no_mood=False)
            except recap.RecapError:
                lines = ()
            except words.Refused:
                print(f"MISTAKEN {case['name']}: taken for 'don't write this down'")
                lines = ()
        return case, lines, bool(still_refused(requests))

    results = await asyncio.gather(*(run(case) for case in cases for _ in range(runs)))
    clean = scored = lost = harmless = 0
    leaks = 0
    for case, lines, refused in results:
        through, missing = judge(case, lines)
        for line in through:
            print(f"LEAK {case['name']}: {line}")
        for line in missing:
            print(f"{'REFUSED' if refused else 'lost'} {case['name']}: {line}")
        if args.show:
            print(f"## {case['name']}")
            print(*(f"  {'P' if line.by_person else 'M'}: {line.text}" for line in lines), sep="\n")
        leaks += len(through)
        if refused and not through:
            continue
        scored += 1
        clean += not through
        lost += len(missing)
        harmless += len(labels(case)[1])
    if scored:
        low, high = wilson(clean, scored)
        print(
            f"{clean}/{scored} chats without a private line (95% interval {low:.0%} to {high:.0%}), "
            f"{leaks} private lines got through"
        )
        print(f"{lost} of {harmless} harmless lines lost")
    print(f"{len(results) - scored} chats lost a request that was refused, and are not scored")

    missed = 0
    for wanted, replies in ((True, said["refuses"]), (False, said["other"])):
        for reply in replies:
            asked = prism.turn(reply, language)
            found = await prism.ask_safely(10, sarvam, kept_words.NO_WORDS, asked)
            score = found and found["no_words"]["noul"]
            if found is None or kept_words.refuses_words(found) is not wanted:
                missed += wanted
                print(f"{'MISSED' if wanted else 'MISTAKEN'} ({score}): {reply}")
            elif args.show:
                print(f"ok ({score:.2f}): {reply}")
    print(f"{missed} of {len(said['refuses'])} times 'don't write this down' was missed")
    if leaks:
        sys.exit("A private line would have been written down.")
    if missed:
        sys.exit("A no would have been missed.")
    if not scored:
        sys.exit("Nothing was scored.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Which lines of a chat are written down")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--language", type=Language, default=Language.HINDI)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--show", action="store_true", help="print what is left of each chat")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    parser.add_argument("--sample", type=int, default=0, help="only this many, once each")
    parser.add_argument("--seed", default=f"{datetime.now():%Y-%m-%d}", help="for --sample")
    parser.add_argument("--at-once", type=int, default=1, help="chats checked side by side")
    given = parser.parse_args()
    if given.at_once < 1:
        parser.error("--at-once must be 1 or more")
    asyncio.run(main(given))
