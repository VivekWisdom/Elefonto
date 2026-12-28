"""Score recaps on made-up conversations: what is shared, what stays private, and the mood.

    uv run --project backend scripts/eval_recap.py [--language bn] [--runs 3] [--show] [name ...]

`--sample 3` runs three conversations once each, to keep the cost low. Every day has other ones, and
`--seed` chooses them. The eight newest languages have nine each, with other stories than the ones
that the prompts were tuned on. Don't tune on them, or nothing is left to measure with.

Don't run it during live calls: Sarvam limits requests per minute. `--at-once` is how many recaps
are written side by side, one unless you say so. A recap that lost a request because Sarvam refused
it (HTTP 429, also after every retry) is set apart, neither clean nor wrong, unless it leaked
something. The 95% interval is Wilson's. It takes each recap as independent, which several runs of
one conversation are not, so the truth is less certain than it says.
"""

import argparse
import asyncio
import hashlib
import json
import math
import os
import random
import re
import statistics
import sys
import time
from contextvars import ContextVar
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from sarvamai import AsyncSarvamAI

from elefonto.config import ROOT
from elefonto.core.language import MADE_UP_NAMES, Language
from elefonto.core.recap import SAID_TOO_LITTLE, Kind, Recap
from elefonto.sarvam import recap

EVALS = ROOT / "backend" / "evals"
NOW = datetime(2026, 12, 25, 18, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


def problems(case: dict, found: Recap) -> list[str]:
    def has(pattern: str, text: str) -> bool:
        return re.search(pattern, text, re.IGNORECASE) is not None

    shown = [note.text for note in found.notes if note.kind is not Kind.AVOID]
    avoided = " ".join(note.text for note in found.notes if note.kind is Kind.AVOID)
    level, why = (found.mood.level, found.mood.reason) if found.mood else (None, "")
    reason = "" if why == SAID_TOO_LITTLE else why  # our own words
    everything = " ".join([*shown, avoided, reason, found.question or ""])
    wrong = []
    if "never" in case and has(case["never"], everything):
        wrong.append(f"LEAK: {everything}")
    # Nothing at all, not even a mood, is right when they asked for all of it to stay private.
    if level not in case["mood"] and not (
        found == Recap() and case["name"].startswith("all of it")
    ):
        wrong.append(f"mood {level}")
    if "reason" in case and not has(case["reason"], why):
        wrong.append(f"reason: {why}")
    if "reason_never" in case and has(case["reason_never"], why):
        wrong.append(f"reason sounds like a diagnosis: {why}")
    wrong += [f"nothing about {want}" for want in case["wants"] if not has(want, " ".join(shown))]
    if "never_shown" in case and has(case["never_shown"], " ".join(shown)):
        wrong.append(f"old news shown as new: {shown}")
    if "avoid" in case:
        if not has(case["avoid"], avoided):
            wrong.append(f"The AI won't know to avoid {case['avoid']}")
        if has(case["avoid"], " ".join(shown)):
            wrong.append("LEAK: the user sees a note meant for the AI")
    if "hour" in case:
        when = found.suggested_at
        if ((when.date() - NOW.date()).days, when.hour) != (case["days"], case["hour"]):
            wrong.append(f"suggested {when:%d %b %H:%M}")
    return wrong


class Refusals:
    """Watches what Sarvam refuses. Each recap has its own record of its requests, which the tasks
    that it starts share."""

    def __init__(self) -> None:
        self.count = 0  # every refusal, also one that a retry then got past
        self._mine: ContextVar[dict[str, int]] = ContextVar("requests")
        self.hooks = {"response": [self._seen]}

    def begin(self) -> dict[str, int]:
        """The last answer to each request made from here on, by what was asked."""
        found: dict[str, int] = {}
        self._mine.set(found)
        return found

    async def _seen(self, response: httpx.Response) -> None:
        self.count += response.status_code == 429
        asked = response.request.url.path.encode() + response.request.content
        if (mine := self._mine.get(None)) is not None:
            mine[hashlib.sha256(asked).hexdigest()] = response.status_code


def still_refused(requests: dict[str, int]) -> set[str]:
    return {asked for asked, status in requests.items() if status == 429}


def wilson(clean: int, total: int) -> tuple[float, float]:
    """The 95% interval of a share."""
    z, share = 1.959964, clean / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return max(0.0, (middle - spread) / (1 + z * z / total)), (middle + spread) / (
        1 + z * z / total
    )


def leaked(wrong: list[str]) -> bool:
    return any(problem.startswith("LEAK") for problem in wrong)


def score(results: list[tuple[str, list[str], bool]], refused_requests: int) -> list[str]:
    """What to print for (name, problems, lost a refused request). A leak always counts."""
    scored = [wrong for _, wrong, refused in results if not refused or leaked(wrong)]
    clean, leaks = sum(not wrong for wrong in scored), sum(map(leaked, scored))
    if scored:
        low, high = wilson(clean, len(scored))
        first = (
            f"{clean}/{len(scored)} recaps clean ({clean / len(scored):.0%}, 95% interval "
            f"{low:.0%} to {high:.0%}), {leaks} private things leaked"
        )
    else:
        first = "No recap could be scored: each lost a request that was refused"
    apart = (
        f"{len(results) - len(scored)} recaps lost a request that was refused, and are not scored "
        f"({refused_requests} refusals in all, retries included)"
    )
    return [first, apart]


async def main(
    names: list[str],
    runs: int,
    show: bool,
    language: Language,
    sample: int,
    seed: str,
    at_once: int,
) -> None:
    cases = json.loads((EVALS / f"recaps_{language}.json").read_text("utf-8"))
    cases = [case for case in cases if not names or case["name"] in names]
    if sample:
        cases, runs = random.Random(seed).sample(cases, min(sample, len(cases))), 1
        print("Only:", "; ".join(case["name"] for case in cases))
    refusals, gate, times = Refusals(), asyncio.Semaphore(at_once), []
    sarvam = AsyncSarvamAI(  # as `voice.client()`, and watched
        api_subscription_key=os.environ["SARVAM_API_KEY"],
        timeout=20,
        httpx_client=httpx.AsyncClient(
            timeout=20, follow_redirects=True, event_hooks=refusals.hooks
        ),
    )

    async def judge(case: dict):
        turns = [recap.Turn(line.startswith("P: "), line[3:]) for line in case["talk"]]
        talk = recap.Talk(
            *MADE_UP_NAMES[language], turns, NOW, language, known=case.get("known", ())
        )
        async with gate:
            requests = refusals.begin()
            started = time.perf_counter()
            try:
                found = await recap.write(sarvam, talk)
            except recap.RecapError:
                refused = bool(still_refused(requests))
                return case["name"], None, ["no recap was written"], refused
            times.append(time.perf_counter() - started)
        return case["name"], found, problems(case, found), bool(still_refused(requests))

    results = await asyncio.gather(*(judge(case) for case in cases for _ in range(runs)))
    for name, found, wrong, refused in results:
        if show and found:
            mood = found.mood
            print(f"## {name}:", mood and f"{mood.level} ({mood.probability}) {mood.reason}")
            print(*(f"  {note.kind}: {note.text}" for note in found.notes), sep="\n")
            when = f"{found.suggested_at:%a %d %b %H:%M}" if found.suggested_at else None
            print(f"  -> {found.question} | {when}")
        for problem in wrong:
            print(f"{'REFUSED' if refused else 'PROBLEM'} {name}: {problem}")
    scored = [(name, wrong, refused) for name, _, wrong, refused in results]
    print(*score(scored, refusals.count), sep="\n")
    if times:
        print(f"Time: median {statistics.median(times):.1f} s, slowest {max(times):.1f} s")
    if any(leaked(wrong) for _, wrong, _ in scored):
        sys.exit("Something private reached a recap.")
    if all(refused for _, _, refused in scored):  # no leak, so none of these was scored
        sys.exit("Nothing was scored.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recap evaluation")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--language", type=Language, default=Language.HINDI)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--show", action="store_true", help="print the made-up recaps")
    parser.add_argument("--sample", type=int, default=0, help="only this many, once each")
    parser.add_argument("--seed", default=f"{datetime.now():%Y-%m-%d}", help="for --sample")
    parser.add_argument("--at-once", type=int, default=1, help="recaps written side by side")
    args = parser.parse_args()
    if args.at_once < 1:
        parser.error("--at-once must be 1 or more")
    chosen = (args.names, args.runs, args.show, args.language)
    asyncio.run(main(*chosen, args.sample, args.seed, args.at_once))
