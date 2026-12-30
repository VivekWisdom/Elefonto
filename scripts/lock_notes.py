"""Lock the notes, moods and kept lines that were saved before LOCK_NOTES was switched on.

Usage: uv run --project backend scripts/lock_notes.py [--go]
Without --go it only counts and changes nothing. With it, it changes rows in the database that `.env`
names, so ask first. Before that the new code has to be online for the API and the worker, with
LOCK_NOTES=1 and the same WORDS_KEY as here: with another key nobody could read these rows again.
It costs nothing, can run while people use the app, and can be started again after it broke off.
It prints only how many rows there were, never whose or what is in them.
"""

import argparse
import asyncio
import sys
from collections import Counter

from elefonto.config import ROOT  # noqa: F401  reads .env
from elefonto.core import locked
from elefonto.stores import lock_old


async def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--go", action="store_true", help="lock them, instead of only counting")
    go = ask.parse_args().go
    if go and not locked.is_on():
        sys.exit("Set LOCK_NOTES=1 and WORDS_KEY first, the same as on the server.")
    total: Counter[str] = Counter()
    for user_id in await lock_old.users():
        total += await lock_old.lock_all_of(user_id, only_count=not go)
    print("Locked:" if go else "Not locked yet:")
    for name, count in sorted(total.items()):
        print(f"  {name:<14}{count}")
    if not total:
        print("  nothing")


if __name__ == "__main__":
    asyncio.run(main())
