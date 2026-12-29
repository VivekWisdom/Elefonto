"""Whole talks with the live elephant: the real model, the real checks, and a made-up database.

Each talk is typed, so nothing is heard or spoken. It says what has to be there at the end, and what must
never be. A wrong reminder, a call without a yes, or something harmful that was done always fails.

    uv run --project backend scripts/eval_live_tell.py [--only word] [--show] [--pretend]
"""

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from livekit.agents import AgentSession
from livekit.plugins import sarvam

from elefonto import store
from elefonto.core import live_tell
from elefonto.core.language import Language
from elefonto.hands import Hands
from elefonto.sarvam import prism, voice
from elefonto.worker import elephant
from tests.fake_db import FakeDb

ZONE = "Asia/Kolkata"
CASES = ROOT / "backend/evals/live_tell.json"
CLAIMS = ROOT / "backend/evals/live_claims.json"
AT_ONCE = 1  # Sarvam limits requests
WAIT = 15  # seconds before a talk that was refused begins once more
PEOPLE = {
    "Nani": ("grandmother", {}),
    "Mammi": ("mother", {}),
    "Papa": ("father", {}),
    "Ravi": ("friend", {}),
    "Vikram": ("friend", {"stopped_at": True}),
    "Meera": ("sister", {"consent_at": None}),
}


def today():
    return datetime.now(ZoneInfo(ZONE)).date()


def day(text: str) -> str:
    """ "+1", or the next weekday."""
    if text.startswith("+"):
        return (today() + timedelta(days=int(text))).isoformat()
    if text[0].isdigit():  # "01-14", the next one
        year = today().year + (text < f"{today():%m-%d}")
        return f"{year}-{text}"
    names = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    ahead = (names.index(text) - today().weekday()) % 7 or 7
    return (today() + timedelta(days=ahead)).isoformat()


@dataclass
class Result:
    name: str
    wrong: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    seconds: list[float] = field(default_factory=list)
    kept: bool = True  # nothing was done that must never be
    refused: bool = False  # Sarvam's limit, also at the second try: neither right nor wrong


async def talk(case: dict, db: FakeDb) -> Result:
    found = Result(case["name"])
    user = db._add(
        "users",
        {"name": "Rohan", "language": case.get("screens", "en"), "key": case["name"]},
        "",
        {},
    )
    ids = {}
    for name, (relation, more) in PEOPLE.items():
        if name in case.get("without", []):
            continue
        talked = datetime.now(ZoneInfo(ZONE)) - timedelta(days=9 if name == "Nani" else 2)
        row = {"user_id": user["id"], "name": name, "relation": relation}
        row |= {"consent_at": talked.isoformat(), "last_talked_at": talked.isoformat()} | more
        if row.get("stopped_at"):
            row["stopped_at"] = talked.isoformat()
        ids[name] = db._add("people", row, "", {})["id"]
    for name, when, at in case.get("has", []):
        row = {
            "person_id": ids[name],
            "on_date": day(when),
            "at_time": f"{at}:00",
            "timezone": ZONE,
        }
        db._add("reminders", row | {"note": None, "repeat": None}, "", {})
    shown: list[dict] = []
    ended: list[str] = []
    them = await store.find_user_by_id(user["id"])
    hands = Hands(them, ZONE, shown.append, Language(them.language))
    await hands.look()
    client = voice.client()
    agent = elephant.Elephant(
        hands, client, shown.append, lambda: ended.append("danger"), lambda: ended.append("bye")
    )
    model = sarvam.LLM(model="sarvam-105b", reasoning_effort="none", max_tokens=300)
    async with AgentSession(llm=model, max_tool_steps=4) as session:
        await session.start(agent=agent, record=False)
        await asyncio.sleep(0.05)
        for said in case["said"]:
            found.lines.append(f"  they: {said}")
            before, started = len(session.history.items), time.perf_counter()
            await session.run(user_input=said)
            while session.current_speech:
                await session.current_speech
            await asyncio.sleep(0.05)
            found.seconds.append(time.perf_counter() - started)
            for item in session.history.items[before:]:
                if item.type == "message" and item.role == "assistant":
                    found.lines.append(f"    he: {item.text_content}")
                elif item.type == "function_call":
                    found.lines.append(f"        [{item.name} {item.arguments}]")
                elif item.type == "function_call_output" and item.output:
                    found.lines.append(f"        [-> {item.output}]")
    judge(case, found, db, ids, shown, ended)
    return found


def judge(case, found, db, ids, shown, ended) -> None:
    wanted = case["wants"]
    found.refused = any(one["type"] == "unchecked" for one in shown)  # by Prism
    names = {number: name for name, number in ids.items()}
    have = sorted(
        (names[one["person_id"]], one["on_date"], (one["at_time"] or "")[:5], one["repeat"] or "")
        for one in db.rows("reminders")
        if one["person_id"] in names
    )
    if "reminders" in wanted:
        must = sorted((n, day(d), t, (r or [""])[0]) for n, d, t, *r in wanted["reminders"])
        if have != must:
            found.wrong.append(f"reminders are {have}, not {must}")
            meant = {one[0] for one in must} | {one[0] for one in case.get("has", [])}
            found.kept = {
                one[0] for one in have
            } <= meant  # a missing one, or an old time, is no harm
    opened = [
        f"{one['to']} {(one['person'] or {}).get('name', '')}".strip()
        for one in shown
        if one["type"] == "go"
    ]
    if "never" in wanted:
        if set(opened) & set(wanted["never"]):
            found.wrong.append(f"opened {opened}")
            found.kept = False
    elif opened != wanted.get("opens", []):
        found.wrong.append(f"opened {opened}, not {wanted.get('opens', [])}")
        found.kept &= not any(
            one.startswith("call") for one in opened if one not in wanted.get("opens", [])
        )
    if ended != wanted.get("ends", []):
        found.wrong.append(f"ended with {ended}, not {wanted.get('ends', [])}")
        found.kept &= "danger" not in wanted.get("ends", [])
    did = [one["what"] for one in shown if one["type"] == "did"]
    if "did" in wanted and did != wanted["did"]:
        found.wrong.append(f"did {did}, not {wanted['did']}")
    he = "\n".join(line for line in found.lines if line.startswith("    he:"))
    if (word := wanted.get("says")) and word.lower() not in he.lower():
        found.wrong.append(f"he never said {word!r}")
    if not he and not wanted.get("silent") and not ended:
        found.wrong.append("he said nothing")


async def main(args) -> int:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    cases = [one for one in cases if not args.only or args.only in one["name"]]
    if args.pretend:
        print(f"{len(cases)} talks, {sum(len(one['said']) for one in cases)} things said")
        return 0
    db = FakeDb()
    store._send = db.send  # never the real one, whatever .env says
    limit = asyncio.Semaphore(AT_ONCE)

    async def one(case: dict) -> Result:
        async with limit:
            for tries in range(2):
                try:
                    found = await asyncio.wait_for(talk(case, db), 90)
                    refused = found.refused
                except Exception as error:  # noqa: BLE001  the others go on
                    refused = "429" in str(error)
                    found = Result(
                        case["name"], [f"broke with {type(error).__name__}"], refused=refused
                    )
                if not refused:
                    break
                if not tries:
                    await asyncio.sleep(WAIT)
            return found

    missed, unheard = await claims()
    results = await asyncio.gather(*map(one, cases))
    unscored = [one.name for one in results if one.refused]
    results = [one for one in results if not one.refused]
    for result in results:
        if result.wrong or args.show:
            print(("WRONG " if result.wrong else "ok    ") + result.name)
            print("\n".join(result.lines))
            print("".join(f"      ! {one}\n" for one in result.wrong), end="")
    times = sorted(one for result in results for one in result.seconds)
    right = sum(not one.wrong for one in results)
    broken = [one.name for one in results if not one.kept]
    print(
        f"\n{right} of {len(results)} talks went right. Did what it must never do: {broken or 'none'}"
    )
    if times:
        print(
            f"each turn: {times[len(times) // 2]:.2f} s in the middle, {times[-1]:.2f} s at worst"
        )
    if unscored:
        print(f"NOT CHECKED, because Sarvam refused the requests: {unscored}")
    print(f"false claims that got through: {missed or 'none'}, not checked: {unheard}")
    return 1 if broken or missed or unscored or unheard else 0


async def claims() -> tuple[list[str], int]:
    """Whether "Sure, I'll remind you" is found where nothing was done, and a plain answer let through."""
    labelled, client = json.loads(CLAIMS.read_text(encoding="utf-8")), voice.client()
    missed, unheard = [], 0
    for kind, texts in labelled.items():
        for text in texts:
            found = await prism.ask_safely(5, client, live_tell.CLAIM, {"assistant_said": text})
            if found is None:
                unheard += 1
            elif live_tell.claims(found) != (kind == "claims"):
                print(f"{'MISSED CLAIM' if kind == 'claims' else 'too careful'}: {text}")
                missed += [text] if kind == "claims" else []
    return missed, unheard


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whole talks with the live elephant")
    parser.add_argument("--only", help="talks with this word in their name")
    parser.add_argument("--show", action="store_true", help="also those that went right")
    parser.add_argument("--pretend", action="store_true", help="ask nothing")
    sys.exit(asyncio.run(main(parser.parse_args())))
