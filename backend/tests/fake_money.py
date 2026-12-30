"""The functions of the migration `phone_money`, for `FakeDb`. `test_phone_money_sql.py` plays the same
made-up days against these and against a real Postgres.

How rows are found is in a few small methods, so that `scripts/busy_phones.py` can find them faster."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
MINUTES, CALLS, PAYMENTS, REFUNDS = (
    "phone_minutes",
    "phone_costs",
    "phone_payments",
    "phone_refunds",
)


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def payment() -> dict:
    return {
        **dict.fromkeys(("link_id", "payment_id", "paid_at", "problem")),
        "made_at": datetime.now(UTC).isoformat(),
    }


class Money:
    """Mixed into `FakeDb`, which has the tables."""

    # --- finding rows

    def money_now(self) -> datetime:
        return datetime.now(UTC)

    def _user_of(self, who: int | None) -> dict | None:
        return next((row for row in self.rows("users") if row["id"] == who), None)

    def _person_of(self, who: int, person: int | None) -> dict | None:
        rows = self.rows("people")
        return next((r for r in rows if r["id"] == person and r["user_id"] == who), None)

    def _minutes_of(self, who: int | None) -> Iterable[dict]:
        return [r for r in self.rows(MINUTES) if r["user_id"] == who and who is not None]

    def _calls_of(self, who: int) -> Iterable[dict]:
        return [row for row in self.rows(CALLS) if row["user_id"] == who]

    def _phone_call(self, call: str) -> dict | None:
        return next((row for row in self.rows(CALLS) if row["id"] == call), None)

    def _payment(self, **wanted) -> dict | None:
        [(column, value)] = wanted.items()
        return next((row for row in self.rows(PAYMENTS) if row[column] == value), None)

    def _refunds_of(self, pay: str) -> list[dict]:
        found = [row for row in self.rows(REFUNDS) if row["payment_id"] == pay]
        return sorted(found, key=lambda row: (row["at"], row["id"]))

    def _add_money(self, table: str, row: dict) -> dict:
        self.rows(table).append(row)
        return row

    def _changed(self, call: dict, new: dict) -> None:
        call |= new

    def _everyone_today(self, open_paise: int) -> int:
        midnight = self.money_now().astimezone(INDIA).replace(hour=0, minute=0, second=0)
        midnight = midnight.replace(microsecond=0)
        return sum(
            row["agent_paise"] + row["talk_paise"] + (open_paise if row["is_open"] else 0)
            for row in self.rows(CALLS)
            if _at(row["started_at"]) >= midnight
        )

    # --- as in the migration, by the same names

    def give_free_minutes(self, who: int, free: int) -> bool:
        now = self.money_now()
        first = now.astimezone(INDIA).date().replace(day=1)
        known = any(row["month"] == first.isoformat() for row in self._minutes_of(who))
        if known or free <= 0 or self._user_of(who) is None:
            return False
        after = (first + timedelta(days=32)).replace(day=1)
        ends = datetime(after.year, after.month, 1, tzinfo=INDIA)
        self._new_minutes(who, None, first.isoformat(), free, ends)
        return True

    def _new_minutes(self, who, payment, month, seconds, ends: datetime) -> None:
        self._add_money(
            MINUTES,
            {
                "id": str(uuid4()),
                "user_id": who,
                "payment": payment,
                "month": month,
                "seconds": seconds,
                "used": 0,
                "taken": 0,
                "starts_at": self.money_now().isoformat(),
                "ends_at": ends.isoformat(),
            },
        )

    def _is_held(self, call: dict) -> bool:
        return call["is_open"] and _at(call["held_until"]) > self.money_now()

    def phone_seconds_left(self, who: int) -> int:
        now = self.money_now()
        has = sum(
            row["seconds"] - row["used"] - row["taken"]
            for row in self._minutes_of(who)
            if _at(row["starts_at"]) <= now < _at(row["ends_at"])
        )
        return max(0, has - sum(r["held"] for r in self._calls_of(who) if self._is_held(r)))

    def phone_money_facts(self, who, person, call, free, short, open_paise) -> dict:
        self.give_free_minutes(who, free)
        now = self.money_now()
        paid = [_at(row["starts_at"]) for row in self._minutes_of(who) if row["payment"]]
        first = min(paid, default=None)
        new = first is not None and first > now - timedelta(days=1)
        calls = list(self._calls_of(who))
        lately = [r for r in calls if _at(r["started_at"]) > now - timedelta(hours=1)]
        others = [r["person_id"] for r in lately if r["person_id"] != person]
        return {
            "left": self.phone_seconds_left(who),
            "open": sum(self._is_held(r) and r["id"] != call for r in calls),
            "people": len({one for one in others if one is not None}) + others.count(None),
            "short": sum(1 <= r["agent_seconds"] + r["talk_seconds"] <= short for r in lately),
            "first_day": sum(
                r["used"] + r["over"] for r in calls if new and _at(r["started_at"]) >= first
            ),
            "everyone": self._everyone_today(open_paise),
        }

    def hold_phone_money(self, who, person, call, way, most, enough, spare, free) -> str:
        user = self._user_of(who)
        if user is None:
            return "no_minutes"
        if known := self._phone_call(call):
            return "held" if known["user_id"] == who and self._is_held(known) else "over"
        self.give_free_minutes(who, free)
        has = most
        if not user["is_owner"]:
            if any(self._is_held(row) for row in self._calls_of(who)):
                return "busy"
            has = min(most, self.phone_seconds_left(who))
            if has < enough:
                return "no_minutes"
        now = self.money_now()
        parts = ("seconds", "counts", "paise")
        self._add_money(
            CALLS,
            {
                "id": call,
                "user_id": who,
                "person_id": person if self._person_of(who, person) else None,
                "way": str(way),
                "started_at": now.isoformat(),
                "held": has,
                "held_until": (now + timedelta(seconds=has + spare)).isoformat(),
                "is_open": True,
                **{f"{side}_{part}": 0 for side in ("agent", "talk") for part in parts},
                "used": 0,
                "over": 0,
                "settled_at": None,
            },
        )
        return "held"

    def settle_phone_money(self, call, agent_s, talk_s, agent_c, talk_c, agent_p, talk_p) -> str:
        c = self._phone_call(call)
        if c is None:
            return "unknown"
        rest = max(c["agent_counts"], agent_c) + max(c["talk_counts"], talk_c)
        rest -= c["agent_counts"] + c["talk_counts"]
        if rest == 0 and c["settled_at"]:
            return "again"
        began, took = _at(c["started_at"]), 0
        mine = [
            row
            for row in self._minutes_of(c["user_id"])
            if _at(row["starts_at"]) <= began < _at(row["ends_at"])
        ]
        for row in sorted(mine, key=lambda r: (_at(r["ends_at"]), _at(r["starts_at"]), r["id"])):
            part = min(rest - took, row["seconds"] - row["used"] - row["taken"])
            row["used"] += part
            took += part
            assert 0 <= row["used"] + row["taken"] <= row["seconds"]  # a check of the table
        self._changed(
            c,
            {
                "is_open": False,
                "settled_at": c["settled_at"] or self.money_now().isoformat(),
                "agent_seconds": max(c["agent_seconds"], agent_s),
                "talk_seconds": max(c["talk_seconds"], talk_s),
                "agent_counts": max(c["agent_counts"], agent_c),
                "talk_counts": max(c["talk_counts"], talk_c),
                "agent_paise": max(c["agent_paise"], agent_p),
                "talk_paise": max(c["talk_paise"], talk_p),
                "used": c["used"] + took,
                "over": c["over"] + rest - took,
            },
        )
        return "new"

    def _take_back(self, pay: str) -> None:
        p, back = self._payment(payment_id=pay), 0
        if p is None:
            return
        for refund in self._refunds_of(pay):
            back += refund["paise"]
            wanted = min(p["seconds"], -(-p["seconds"] * back // (p["paise"] * 30)) * 30)
            for row in self._minutes_of(p["user_id"]):
                if row["payment"] == p["id"]:
                    taken = max(row["taken"], min(wanted, row["seconds"] - row["used"]))
                    refund["seconds"] += taken - row["taken"]
                    row["taken"] = taken

    def pay_phone_money(self, ours, link, pay, amount, currency) -> str:
        p = self._payment(id=ours)
        if p is None:
            return "unknown"
        if p["paid_at"]:
            if p["payment_id"] == pay or p["problem"] == "twice":
                return "again"
            p["problem"] = "twice"
            return "twice"
        if amount != p["paise"] or currency != "INR" or p["link_id"] not in (None, link):
            if p["problem"] == "wrong":
                return "again"
            p["problem"] = "wrong"
            return "wrong"
        now, gone = self.money_now(), p["user_id"] is None
        p |= {"paid_at": now.isoformat(), "payment_id": pay, "link_id": p["link_id"] or link}
        p["problem"] = "nobody" if gone else None
        if gone:
            return "nobody"
        self._new_minutes(
            p["user_id"], p["id"], None, p["seconds"], now + timedelta(days=p["days"])
        )
        self._take_back(pay)
        return "added"

    def refund_phone_money(self, refund, pay, amount) -> bool:
        if any(row["id"] == refund for row in self.rows(REFUNDS)):
            return False
        at = self.money_now().isoformat()
        new = {"id": refund, "payment_id": pay, "paise": amount, "seconds": 0, "at": at}
        self._add_money(REFUNDS, new)
        self._take_back(pay)
        return True

    def read_phone_money(self, who: int, free: int) -> dict:
        self.give_free_minutes(who, free)
        payments = {row["id"]: row for row in self.rows(PAYMENTS) if row["user_id"] == who}
        user, plans, lines = self._user_of(who), [], []
        for row in self._minutes_of(who):
            bought = payments.get(row["payment"])
            kind = "bought" if bought else "free"
            line = {"at": row["starts_at"], "kind": kind, "seconds": row["seconds"], "name": None}
            lines.append(line | {"paise": bought and bought["paise"]})
            if bought and _at(row["ends_at"]) > self.money_now() and row["taken"] < row["seconds"]:
                plans.append({"key": bought["plan"], "until": row["ends_at"]})
        for row in self._calls_of(who):
            seconds = row["used"] + (row["over"] if user["is_owner"] else 0)
            person = self._person_of(who, row["person_id"])
            line = {"at": row["started_at"], "kind": "used", "seconds": seconds, "paise": None}
            if seconds:
                lines.append(line | {"name": person and person["name"]})
        for bought in payments.values():
            for row in self._refunds_of(bought["payment_id"]) if bought["payment_id"] else ():
                line = {"at": row["at"], "kind": "given_back", "seconds": row["seconds"]}
                lines.append(line | {"paise": row["paise"], "name": None})
        lines.sort(key=lambda line: line["kind"])
        lines.sort(key=lambda line: _at(line["at"]), reverse=True)
        return {
            "left": self.phone_seconds_left(who),
            "plan": max(plans, key=lambda one: _at(one["until"]), default=None),
            "lines": lines[:50],
        }

    def forget_old_phone_money(self) -> int:
        now = self.money_now()
        year, month = now - timedelta(days=396), now - timedelta(days=40)
        old = [
            row
            for row in self.rows(CALLS)
            if _at(row["started_at"]) < (month if row["user_id"] is None else year)
        ]
        self._remove(CALLS, old)
        self._remove(MINUTES, [r for r in self.rows(MINUTES) if _at(r["ends_at"]) < year])
        unpaid = [r for r in self.rows(PAYMENTS) if not r["paid_at"] and not r["problem"]]
        before = now - timedelta(days=90)
        self._remove(PAYMENTS, [r for r in unpaid if _at(r["made_at"]) < before])
        days = self.rows("phone_full_days")
        self._remove("phone_full_days", [r for r in days if r["day"] < before.date().isoformat()])
        return len(old)


# By the name of the function, so that `FakeDb` can find them.
MONEY_FUNCTIONS = {
    f"rpc/{name}": name
    for name in vars(Money)
    if not name.startswith("_") and name not in ("money_now", "give_free_minutes")
}
