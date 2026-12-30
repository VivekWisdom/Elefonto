"""The functions of the migration for costs, for `FakeDb`. They run on a real Postgres by hand."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
SORTS = {"newest": "created_at", "active": "last_used_on", "cost": "rupees"}


def today() -> date:
    return datetime.now(INDIA).date()


def day_of(at: str) -> date:
    return datetime.fromisoformat(at).astimezone(INDIA).date()


class Costs:
    """Mixed into `FakeDb`, which has the tables."""

    def add_costs(self, used: list[dict]) -> None:
        there = {row["id"] for row in self.rows("users")}
        for one in used:
            # As the checks of the table: a sentence, a name or a number doesn't fit.
            assert set(one) == {"user_id", "service", "feature", "unit", "amount", "requests"}
            for name in ("service", "feature", "unit"):
                assert one[name].replace("_", "").isalpha() and one[name].islower(), one
            assert one["amount"] >= 0 and one["requests"] >= 0
            who = one["user_id"] if one["user_id"] in there else None
            self._add_up(one | {"day": today().isoformat(), "user_id": who})

    def _add_up(self, new: dict) -> None:
        keys = ("day", "user_id", "service", "feature", "unit")
        for row in self.rows("costs"):
            if all(row[key] == new[key] for key in keys):
                row["amount"] += new["amount"]
                row["requests"] += new["requests"]
                return
        self.rows("costs").append(dict(new))

    def costs_outlive(self, user_ids: set[int]) -> None:
        gone = [row for row in self.rows("costs") if row["user_id"] in user_ids]
        self.tables["costs"] = [row for row in self.rows("costs") if row not in gone]
        for row in gone:
            self._add_up(row | {"user_id": None})

    def forget_old_costs(self) -> int:
        before = (today() - timedelta(days=396)).isoformat()
        old = [row for row in self.rows("costs") if row["day"] < before]
        self.tables["costs"] = [row for row in self.rows("costs") if row not in old]
        return len(old)

    def _priced(self, prices: list[dict]) -> list[dict]:
        known = {(one["service"], one["unit"]): one["price"] for one in prices}
        found = []
        for row in self.rows("costs"):
            price = known.get((row["service"], row["unit"]))
            rupees = None if price is None else float(row["amount"]) * price
            found.append(row | {"rupees": rupees, "day": date.fromisoformat(row["day"])})
        return found

    def read_costs(self, prices: list[dict], who: int | None = None) -> dict:
        every = [row for row in self._priced(prices) if who is None or row["user_id"] == who]
        lately = [row for row in every if row["day"] >= today() - timedelta(days=27)]

        def rupees(rows) -> float:
            return sum(row["rupees"] or 0 for row in rows)

        parts: dict[tuple, dict] = {}
        for row in lately:
            key = {name: row[name] for name in ("service", "feature", "unit")}
            part = parts.setdefault(
                tuple(key.values()), key | {"amount": 0, "requests": 0, "rupees": None}
            )
            part["amount"] += row["amount"]
            part["requests"] += row["requests"]
            if row["rupees"] is not None:
                part["rupees"] = (part["rupees"] or 0) + row["rupees"]
        days = sorted({row["day"] for row in lately})
        return {
            "since": min((row["day"] for row in self.rows("costs")), default=None),
            "today": today().isoformat(),
            "rupees_today": rupees(row for row in every if row["day"] == today()),
            "rupees_month": rupees(row for row in every if row["day"] >= today().replace(day=1)),
            "rupees_lately": rupees(lately),
            "rupees_nobody": rupees(row for row in lately if row["user_id"] is None),
            "days": [
                {"day": day.isoformat(), "rupees": rupees(r for r in lately if r["day"] == day)}
                for day in days
            ],
            "parts": [parts[key] for key in sorted(parts)],
        }

    # --- the day's money

    def _limit(self, whose: str) -> dict | None:
        return next((row for row in self.rows("daily_limits") if row["whose"] == whose), None)

    def read_daily_limits(self, prices: list[dict]) -> dict:
        everyone, each = self._limit("everyone"), self._limit("each")
        limited = bool(everyone or each)
        over = [
            row["id"]
            for row in self.rows("users")
            if each
            and not row["is_owner"]
            and (used := self.read_costs(prices, row["id"])["rupees_today"])
            and used >= each["rupees"]
        ]
        return {
            "day": today().isoformat(),
            "everyone": everyone and everyone["rupees"],
            "each": each and each["rupees"],
            "spent": self.read_costs(prices)["rupees_today"] if limited else 0,
            "over": sorted(over),
        }

    def news_of_daily_limit(self, prices: list[dict]) -> int:
        row = self._limit("everyone")
        if row is None:
            return 0
        spent = self.read_costs(prices)["rupees_today"]
        reached = 100 if spent >= row["rupees"] else 80 if spent >= row["rupees"] * 0.8 else None
        now = today().isoformat()
        if reached is None or (row["told_on"] == now and row["told_percent"] >= reached):
            return 0
        if row["tell_after"] and datetime.fromisoformat(row["tell_after"]) > datetime.now(UTC):
            return 0
        row |= {"told_on": now, "told_percent": reached}
        return reached

    def used_today(self, who: int) -> None:
        for row in self.rows("users"):
            if row["id"] == who:
                row["last_used_on"] = today().isoformat()
                row["unused_reminded"], row["unused_reminded_on"] = 0, None

    def _accounts(self) -> list[dict]:
        return [row for row in self.rows("users") if row["auth_user_id"]]

    def list_accounts(self, prices: list[dict], sorted: str, page: int, wanted: str | None) -> dict:
        part = (wanted or "").lower()
        found = [row for row in self._accounts() if part in (row["email"] or "").lower()]
        shown = ("id", "name", "email", "created_at", "phone_access", "is_owner", "last_used_on")
        rows = [
            {name: row[name] for name in shown}
            | {"rupees": self.read_costs(prices, row["id"])["rupees_lately"]}
            for row in found
        ]
        rows.sort(key=lambda row: row["created_at"], reverse=True)
        rows.sort(
            key=lambda row: row[SORTS[sorted]] or "" if sorted != "cost" else row["rupees"],
            reverse=True,
        )
        if wanted:
            rows.sort(key=lambda row: (row["email"] or "").lower() != part)
        return {"total": len(rows), "accounts": rows[50 * page :][:50]}

    def _calls_since(self, day: date) -> list[dict]:
        people = {row["id"]: row for row in self.rows("people")}
        return [
            people[row["person_id"]]
            for row in self.rows("calls")
            if not row["is_sample"]
            and not row["incoming"]
            and not people[row["person_id"]]["is_practice"]
            and day_of(row["created_at"]) >= day
        ]

    def read_account(self, who: int) -> dict | None:
        for row in self._accounts():
            if row["id"] == who:
                shown = ("id", "name", "email", "created_at", "phone_access", "is_owner")
                calls = self._calls_since(today().replace(day=1))
                return {name: row[name] for name in shown} | {
                    "last_used_on": row["last_used_on"],
                    "calls_month": sum(person["user_id"] == who for person in calls),
                }
        return None

    def read_overview(self, prices: list[dict]) -> dict:
        accounts = self._accounts()
        used = [date.fromisoformat(r["last_used_on"]) for r in accounts if r["last_used_on"]]
        week_ago = datetime.now(UTC) - timedelta(days=7)
        costs = self.read_costs(prices)
        return {
            "accounts": len(accounts),
            "new_week": sum(datetime.fromisoformat(r["created_at"]) > week_ago for r in accounts),
            "active_today": sum(day >= today() for day in used),
            "active_7": sum(day > today() - timedelta(days=7) for day in used),
            "active_28": sum(day > today() - timedelta(days=28) for day in used),
            "calls_today": len(self._calls_since(today())),
            "rupees_today": costs["rupees_today"],
            "rupees_month": costs["rupees_month"],
            "open_feedback": sum(row["done_at"] is None for row in self.rows("feedback")),
            "faults_today": sum(day_of(r["created_at"]) == today() for r in self.rows("faults")),
        }

    def count_faults(self, last_days: int) -> list[dict]:
        since = datetime.now(UTC) - timedelta(days=last_days)
        rows = self.rows("faults")
        kinds = [r["kind"] for r in rows if datetime.fromisoformat(r["created_at"]) > since]
        return [{"kind": kind, "times": kinds.count(kind)} for kind in sorted(set(kinds))]

    # --- feedback

    def write_feedback(self, who: int, wrote: str, version: str, language: str) -> None:
        row = {"user_id": who, "wrote": wrote, "version": version, "language": language}
        self._add("feedback", row | {"named": True}, "", {})

    def read_feedback(self) -> list[dict]:
        users = {row["id"]: row for row in self.rows("users")}
        rows = sorted(self.rows("feedback"), key=lambda row: row["id"], reverse=True)
        rows.sort(key=lambda row: row["done_at"] is not None)
        return [
            {name: row[name] for name in ("id", "wrote", "version", "language", "created_at")}
            | {
                "name": users[row["user_id"]]["name"] if row["named"] else None,
                "email": users[row["user_id"]]["email"] if row["named"] else None,
                "done": row["done_at"] is not None,
                "reply": row["reply"],
                "replied_at": row["replied_at"],
                "was_read": row["reply_read_at"] is not None,
            }
            for row in rows[:100]
        ]

    def answer_feedback(self, which: int, is_done: bool, answer: str | None) -> bool:
        now = datetime.now(UTC).isoformat()
        for row in self.rows("feedback"):
            if row["id"] == which:
                row["done_at"] = (row["done_at"] or now) if is_done else None
                if answer is not None:
                    row |= {"reply": answer, "replied_at": now, "reply_read_at": None}
                return True
        return False

    def my_replies(self, who: int) -> list[dict]:
        mine = [row for row in self.rows("feedback") if row["user_id"] == who and row["reply"]]
        mine.sort(key=lambda row: (row["replied_at"], row["id"]), reverse=True)
        shown = ("id", "wrote", "language", "reply", "replied_at")
        return [
            {name: row[name] for name in shown} | {"was_read": row["reply_read_at"] is not None}
            for row in mine[:10]
        ]

    def read_replies(self, who: int, up_to: str) -> None:
        for row in self.rows("feedback"):
            unread = row["user_id"] == who and row["reply"] and not row["reply_read_at"]
            if unread and row["replied_at"] <= up_to:
                row["reply_read_at"] = datetime.now(UTC).isoformat()


# By the name of the function, so that `FakeDb` can find them.
FUNCTIONS = {
    f"rpc/{name}": name
    for name in vars(Costs)
    if not name.startswith("_") and name != "costs_outlive"
}
