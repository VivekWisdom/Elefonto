"""How the elephant on Today does, as counts, and the sentences that users chose to send.

Neither table has a user, a person or a call in it. The database adds the counts up, and never keeps
which language and which task belonged together.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from .. import store
from ..core.elephant import COUNTS_KEPT, SENTENCES_KEPT, Sentence, What
from ..core.language import Language
from ..core.tell import Task
from ..usage import INDIA

logger = logging.getLogger("elefonto.elephant")

SECONDS = 5
SHOWN = 100


@dataclass(frozen=True)
class Sent:
    """One sentence, as the maker reads it."""

    id: UUID
    day: date
    said: str
    language: str
    outcome: str
    task: str | None


def _days_ago(days: timedelta) -> str:
    return (datetime.now(INDIA).date() - days).isoformat()


async def count(what: What, language: Language, task: Task | None) -> None:
    """Runs after the answer is out, and never raises: a count matters less than anything else."""
    try:
        async with asyncio.timeout(SECONDS):
            row = {"spoken": language, "asked": task or "none", "happened": what}
            await store._send("POST", "rpc/count_elephant", json=row)
    except store.Missing:
        pass  # its migration isn't there yet
    except Exception as error:  # noqa: BLE001
        logger.warning("the elephant wasn't counted (%s)", type(error).__name__)


async def read() -> dict:
    return await store._send("POST", "rpc/read_elephant", json={})


async def keep(number: UUID, sentence: Sentence) -> None:
    """The same one twice is there once. Only the day is kept, by the database, and never a time."""
    await store._send(
        "POST",
        "elephant_sentences",
        prefer="resolution=ignore-duplicates",
        params={"on_conflict": "id"},
        json={
            "id": str(number),
            "said": sentence.said,
            "language": sentence.language,
            "outcome": sentence.outcome,
            "task": sentence.task,
        },
    )


async def sentences() -> list[Sent]:
    """The newest first. One that is due and still there isn't shown any more."""
    params = {
        "select": "id,day,said,language,outcome,task",
        "day": f"gt.{_days_ago(SENTENCES_KEPT)}",
        "order": "day.desc,id.asc",
        "limit": SHOWN,
    }
    rows = await store._send("GET", "elephant_sentences", params=params)
    return [store._pick(Sent, row) for row in rows]


async def remove(number: UUID) -> bool:
    params = {"id": f"eq.{number}", "select": "id"}
    return bool(await store._send("DELETE", "elephant_sentences", params=params))


async def forget_old() -> None:
    """For the daily clean-up."""
    try:
        due = {"day": f"lte.{_days_ago(SENTENCES_KEPT)}", "select": "id"}
        await store._send("DELETE", "elephant_sentences", params=due)
        old = {"day": f"lt.{_days_ago(COUNTS_KEPT)}", "select": "day"}
        await store._send("DELETE", "elephant_counts", params=old)
    except store.Missing:
        pass  # before the migration there is nothing
