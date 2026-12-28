"""The functions of the migration for the elephant's counts, for `FakeDb`."""

import re
from collections import defaultdict
from datetime import date, timedelta

from .fake_costs import today

SENTENCES = {"understood", "who", "again", "cannot", "silent"}
WHAT = SENTENCES | {"pressed", "closed", "wrong"}
ENOUGH = 5


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def sentence() -> dict:
    return {"day": today().isoformat(), "task": None}


class Elephant:
    """Mixed into `FakeDb`, which has the tables."""

    def count_elephant(self, spoken: str, asked: str, happened: str) -> None:
        # As the checks of the table: a sentence, a name or a number doesn't fit.
        assert happened in WHAT
        assert all(re.fullmatch("[a-z_]{1,20}", one) for one in (spoken, asked)), (spoken, asked)
        for day, part, name in (
            (today(), "all", "all"),
            (monday(today()), "language", spoken),
            (monday(today()), "task", asked),
        ):
            key = {"day": day.isoformat(), "part": part, "name": name, "what": happened}
            for row in self.rows("elephant_counts"):
                if all(row[column] == value for column, value in key.items()):
                    row["times"] += 1
                    break
            else:
                self.rows("elephant_counts").append(key | {"times": 1})

    def read_elephant(self) -> dict:
        since = (monday(today()) - timedelta(days=21)).isoformat()
        lately = [row for row in self.rows("elephant_counts") if row["day"] >= since]
        sentences = defaultdict(int)
        for row in lately:
            if row["what"] in SENTENCES:
                sentences[row["part"], row["name"]] += row["times"]
        parts = {"all": {}, "language": {}, "task": {}}
        days: dict[str, dict] = {}
        for row in lately:
            enough = sentences[row["part"], row["name"]] >= ENOUGH
            shown = row["name"] if enough or row["part"] == "all" else "other"
            counts = parts[row["part"]].setdefault(shown, {})
            counts[row["what"]] = counts.get(row["what"], 0) + row["times"]
            if row["part"] == "all" and row["what"] in SENTENCES:
                day = days.setdefault(row["day"], {"day": row["day"], "told": 0, "understood": 0})
                day["told"] += row["times"]
                day["understood"] += row["times"] * (row["what"] == "understood")
        return {
            "since": since,
            "all": parts["all"].get("all", {}),
            "days": [days[day] for day in sorted(days)],
            "languages": parts["language"],
            "tasks": parts["task"],
        }


ITS_FUNCTIONS = {f"rpc/{name}": name for name in vars(Elephant) if not name.startswith("_")}
