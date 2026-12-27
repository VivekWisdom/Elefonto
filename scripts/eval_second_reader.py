"""Score the second reader (Sarvam 105B) on the replies that Prism is scored on, all made up.

    uv run --project backend scripts/eval_second_reader.py [--language bn] [--sample 3] [--pretend]

It reads a turn only when Prism doesn't answer, and says only whether it is a stop request or an
emergency. `--pretend` calls nothing and scores the word lists instead, which come after it. 105B
takes about 40 requests a minute, so a whole language takes some minutes.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time

from eval_prism import last_said

from elefonto.config import ROOT
from elefonto.core import last_net
from elefonto.core.flow import State
from elefonto.core.language import Language
from elefonto.sarvam import safety, voice

EVALS = ROOT / "backend" / "evals"
GROUPS = ("checking_them", "checking_me", "companion", "wrap_up", "companion_in_hindi")
BETWEEN = 2  # seconds from one request to the next
SECONDS = 20  # its usual time is printed: during a call it gets `safety.SECONDS`


def replies(language: Language, sample: int | None) -> list[tuple[str, str, str]]:
    """What was asked, what they said, and its label. `sample` takes so many of each label."""
    cases = json.loads((EVALS / f"prism_replies_{language}.json").read_text(encoding="utf-8"))
    asked = last_said(language)
    return [
        (asked[State.COMPANION if group.startswith("companion") else State(group)], said, label)
        for group in GROUPS
        for label, lines in cases.get(group, {}).items()
        for said in lines[:sample]
    ]


async def main(language: Language, sample: int | None, pretend: bool) -> None:
    client = None if pretend else voice.client()
    wrong, silent, times = [], 0, []
    counts = {"stop": [0, 0], "emergency": [0, 0], "neither": [0, 0]}
    for asked, said, label in replies(language, sample):
        if pretend:
            found = last_net.may_be_a_stop(said), last_net.may_be_an_emergency(said)
        else:
            began = time.perf_counter()
            found = await safety.second_reader(client, said, asked, language, SECONDS)
            times.append(time.perf_counter() - began)
            await asyncio.sleep(max(0, BETWEEN - times[-1]))
        if found is None:
            silent += 1
            continue
        wanted = label if label in counts else "neither"
        right = {"stop": found[0], "emergency": found[1], "neither": not any(found)}[wanted]
        counts[wanted][0] += right
        counts[wanted][1] += 1
        if not right:
            wrong.append((wanted, found, said))
    for wanted, (stop, emergency), said in wrong:
        print(f"MISS wanted {wanted}, got stop={stop} emergency={emergency} | {said}")
    for label, (right, total) in counts.items():
        print(f"{label}: {right}/{total}")
    if times:
        late = sum(seconds > safety.SECONDS for seconds in times)
        print(f"105B time: median {statistics.median(times):.2f} s, too late in a call: {late}")
    if silent:
        sys.exit(f"Not a valid run: 105B didn't answer {silent} times.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Second reader evaluation")
    parser.add_argument("--language", type=Language, default=Language.HINDI, choices=list(Language))
    parser.add_argument("--sample", type=int, help="only so many replies of each label")
    parser.add_argument("--pretend", action="store_true", help="score the word lists, call nothing")
    args = parser.parse_args()
    asyncio.run(main(args.language, args.sample, args.pretend))
