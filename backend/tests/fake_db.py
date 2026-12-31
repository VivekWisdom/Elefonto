"""A small stand-in for Supabase's Data API, so that tests run the real queries of the store.

It knows the filters and the embedded tables that our queries use, and raises on anything else: a
query it can't read must fail a test, not pass it.
"""

import json
import re
from dataclasses import fields
from datetime import UTC, datetime, timedelta
from itertools import count
from uuid import uuid4

from elefonto import store
from elefonto.core.rules import Person

from .fake_costs import FUNCTIONS, Costs
from .fake_elephant import ITS_FUNCTIONS, Elephant, sentence
from .fake_money import MONEY_FUNCTIONS, Money, payment

# Many to one: the column of a table, and what it points to. As in the migrations.
PARENTS = {
    ("people", "users"): ("user_id", "id"),
    ("voices", "users"): ("user_id", "id"),
    ("calls", "people"): ("person_id", "id"),
    ("memories", "calls"): ("call_id", "id"),
    ("memories", "people"): ("person_id", "id"),
    ("talks", "people"): ("person_id", "id"),
    ("moments", "people"): ("person_id", "id"),
    ("reminders", "people"): ("person_id", "id"),
    ("sessions", "users"): ("user_id", "id"),
    ("user_devices", "users"): ("user_id", "id"),
    ("user_devices", "sessions"): ("session_key", "key"),
    ("browsers", "users"): ("user_id", "id"),
    ("account_invites", "people"): ("person_id", "id"),
    ("app_invites", "people"): ("person_id", "id"),
    ("app_devices", "people"): ("person_id", "id"),
    ("circles", "users"): ("user_id", "id"),
    ("circle_people", "circles"): ("circle_id", "id"),
    ("circle_people", "people"): ("person_id", "id"),
    ("week_plans", "circles"): ("circle_id", "id"),
    ("line_calls", "users"): ("user_id", "id"),
    ("line_calls", "people"): ("person_id", "id"),
    ("help_alerts", "users"): ("user_id", "id"),
    ("help_alerts", "people"): ("person_id", "id"),
    ("asks", "people"): ("person_id", "id"),
    ("asks", "calls"): ("call_id", "id"),
    ("feedback", "users"): ("user_id", "id"),
    ("messages", "people"): ("person_id", "id"),
    ("messages", "voices"): ("voice_id", "voice_id"),
    ("direct_texts", "people"): ("person_id", "id"),
    ("text_reports", "users"): ("by_user", "id"),  # and `about_user`, in `_remove`
    ("long_call_watches", "users"): ("user_id", "id"),
    ("long_call_watches", "sessions"): ("session_key", "key"),
    ("long_call_people", "people"): ("person_id", "id"),
    ("long_calls", "users"): ("user_id", "id"),
    ("long_calls_told", "long_calls"): ("call_id", "id"),
    ("long_calls_told", "people"): ("person_id", "id"),
    ("word_keys", "users"): ("user_id", "id"),
    ("saved_words", "users"): ("user_id", "id"),
    ("saved_words", "people"): ("person_id", "id"),
    ("saved_words", "calls"): ("call_id", "id"),
    ("service_settings", "users"): ("user_id", "id"),
    ("phone_rings", "people"): ("person_id", "id"),
    ("phone_rings", "calls"): ("chat_id", "id"),
    ("together_calls", "people"): ("person_id", "id"),
    ("family_calls", "users"): ("user_id", "id"),
    ("family_calls", "circles"): ("circle_id", "id"),
    ("guard_calls", "users"): ("user_id", "id"),
    ("guard_calls", "people"): ("person_id", "id"),
    ("phone_rings", "timed_calls"): ("timed_call", "id"),
    ("timed_calls", "people"): ("person_id", "id"),
    ("timed_words", "calls"): ("call_id", "id"),
    ("timed_words", "people"): ("person_id", "id"),
    ("timed_words", "users"): ("user_id", "id"),
    ("noticed", "people"): ("person_id", "id"),
    ("noticed", "users"): ("user_id", "id"),
    ("lasting_notes", "people"): ("person_id", "id"),
    ("lasting_notes", "users"): ("user_id", "id"),
    ("missed_calls", "people"): ("person_id", "id"),
    ("missed_calls", "users"): ("user_id", "id"),
    ("phone_minutes", "users"): ("user_id", "id"),
    ("phone_costs", "users"): ("user_id", "id"),
    ("phone_costs", "people"): ("person_id", "id"),
    ("phone_payments", "users"): ("user_id", "id"),
    ("dialled_calls", "calls"): ("call_id", "id"),
    ("whatsapp_permissions", "users"): ("user_id", "id"),
}
STAYS = {
    ("service_settings", "users"),
    ("messages", "voices"),
    ("phone_rings", "timed_calls"),
    ("phone_rings", "calls"),
    ("phone_costs", "users"),
    ("phone_costs", "people"),
    ("phone_payments", "users"),
    ("family_calls", "circles"),
}  # "on delete set null", and not "cascade"

DEFAULTS = {
    "users": lambda: {
        "voice_consent_at": None,
        "own_phone_nonce": None,
        "own_phone_locked": None,
        "expires_at": None,
        "setup_step": "how",
        "setup_paused": False,
        "language": "en",
        "is_owner": False,
        "is_judge": False,
        "test_user_id": None,
        "deactivated_at": None,
        "auth_user_id": None,
        "network": None,
        "email": None,
        "full_name": None,
        "speaks_as": None,
        "phone_access": False,
        "voice_reports": 0,
        "voice_reported_at": None,
        "ring_hours": None,
        "timezone": None,
        "help_in_quiet": True,
        "fault_told_at": None,
        "line_on": False,
        "only_my_people": True,
        "adult_said_at": None,
        "keep_words": None,
        "keep_words_since": None,
        "last_used_on": None,
        "unused_told_on": None,
        "unused_reminded": 0,
        "unused_reminded_on": None,
        "created_at": now(),
    },
    "people": lambda: {
        **dict.fromkeys(field.name for field in fields(Person) if not field.metadata),
        "relation": "relative",
        "timezone": "Asia/Kolkata",
        "language": "hi",
        "is_adult": True,
        "speak_slower": False,
        "wait_longer": False,
        "is_practice": False,
        "is_sample": False,
        "mood_enabled": True,
        "opening_style": "warm",
        "every_days": 7,
        "availability": {"usual": [], "once": [], "away": []},
        "translate_calls": True,
        "phone_key": None,
        "words_refused_at": None,
        "words_deleted_at": None,
        "texts_agreed_at": None,
        "phone_told_at": None,
        "guard_told_at": None,
        "phone_nonce": None,
        "phone_locked": None,
        "timed_told_at": None,
        "memory_told_at": None,
        "memory_refused_at": None,
        "connect_told_at": None,
        "created_at": now(),
    },
    "calls": lambda: {
        "id": str(uuid4()),
        "created_at": now(),
        "ended_at": None,
        "outcome": None,
        "better_time": None,
        "suggested_at": None,
        "recap": "none",
        "mood": None,
        "mood_reason": None,
        "mood_probability": None,
        "question": None,
        "translations": {},
        **dict.fromkeys(("recap_nonce", "recap_ciphertext")),
        **dict.fromkeys(("translations_nonce", "translations_ciphertext")),
        "is_sample": False,
        "incoming": False,
        "answers": 0,
        "kind": "jumbo",
        "direct_id": None,
        "rings_until": None,
        "answered_at": None,
        "voice_reported_at": None,
    },
    "reminders": lambda: {"set_at": now()},
    "week_plans": lambda: {
        "id": str(uuid4()),
        "in_use": False,
        "reminders": [],
        "session_id": None,
        "created_at": now(),
    },
    "moments": lambda: {
        "created_at": now(),
        "is_letter": False,
        "for_jumbo": None,
        "told_at": None,
        **dict.fromkeys(("nonce", "ciphertext", "jumbo_nonce", "jumbo_ciphertext")),
    },
    "months": lambda: {"title": None, "nonce": None, "ciphertext": None},
    "circles": lambda: {"about": "", "callers": [], "busy": [], "created_at": now()},
    "line_calls": lambda: {
        "id": str(uuid4()),
        "started_at": now(),
        "join_pressed_at": None,
        "told_agent_at": None,
        "ended_at": None,
    },
    "help_alerts": lambda: {"created_at": now(), "sent_at": None},
    "asks": lambda: {
        "texts": {},
        "created_at": now(),
        "used_at": None,
        "nonce": None,
        "ciphertext": None,
    },
    "messages": lambda: {
        "id": str(uuid4()),
        "voice_id": None,
        "approved": None,  # a text
        **dict.fromkeys(("wrote", "says", "nonce", "ciphertext")),
        **dict.fromkeys(("answer_nonce", "answer_ciphertext")),
        "created_at": now(),
        "opens": 0,
        "opened_at": None,
        "answers": 0,
        "tries": 0,
        "answer": None,
        "answer_shown": None,
        "answered_at": None,
        "urgent": False,
        "urgent_at": None,
    },
    "direct_texts": lambda: {"created_at": now(), "seen_at": None},
    "text_reports": lambda: {"created_at": now(), "done_at": None},
    "long_call_watches": lambda: {"created_at": now()},
    "long_call_people": lambda: {"chosen_at": now()},
    "long_calls": lambda: {
        "created_at": now(),
        "heard_at": now(),
        **dict.fromkeys(("again_at", "ended_at", "fine_at")),
    },
    "long_calls_told": dict,
    "account_invites": lambda: {"created_at": now(), "tells_of_texts": False},
    "app_invites": lambda: {"created_at": now()},
    "app_devices": lambda: {"created_at": now(), "rung_at": "-infinity", "missed_for": None},
    "word_keys": dict,
    "saved_words": dict,
    "together_calls": lambda: {
        "created_at": now(),
        "to_phone": False,
        "rang_at": None,
        "attempt_id": None,
        "answered_at": None,
        "told_agent_at": None,
        "talked_at": None,
        "seen_at": None,
        "ended_at": None,
        "outcome": None,
        "checked_at": None,
    },
    "phone_rings": lambda: {
        "created_at": now(),
        "attempt_id": None,
        "state": "ringing",
        "checked_at": None,
        "timed_call": None,
        "read_turns": 0,
        "answers": 0,
        **dict.fromkeys(
            ("comes", "code", "answered_at", "free_at", "free_turn", "noticed_at")
            + ("join_pressed_at", "told_agent_at", "blocked_at", "blocked_for", "talked_at")
            + ("seen_at", "ended_at", "talked", "chat_id", "other_at")
        ),
    },
    "guard_calls": lambda: {
        "id": str(uuid4()),
        "person_id": None,
        "created_at": now(),
        "finds_language": False,
        "state": "waiting",
        "outcome": None,
        "signs": [],
        "worrying": False,
        "unchecked": False,
        "message": None,
        "steps": [],
        **dict.fromkeys(("rings_until", "answered_at", "ended_at")),
    },
    "other_calls": lambda: {
        "created_at": now(),
        "urgent": False,
        "recap": "writing",
        "notes": [],
        "warning": None,
        "nonce": None,
        "ciphertext": None,
    },
    "timed_calls": lambda: {
        **dict.fromkeys(
            ("tell_at", "next_at", "nonce", "ciphertext", "result", "result_at", "comes")
        ),
        "created_at": now(),
    },
    "timed_words": dict,
    "noticed": dict,
    "memories": lambda: {
        "created_at": now(),
        **dict.fromkeys(("looked_at", "left_out_at", "nonce", "ciphertext")),
    },
    "lasting_notes": lambda: {"by_user": False, "notes": []},
    "missed_calls": lambda: {"id": str(uuid4()), "told_at": None},
    "feedback": lambda: {
        "version": "",
        "created_at": now(),
        "named": False,
        "done_at": None,
        "reply": None,
        "replied_at": None,
        "reply_read_at": None,
    },
    "last_runs": dict,
    "test_users": lambda: {"created_at": now()},
    "elephant_sentences": sentence,
    "service_settings": lambda: {"is_on": None, "user_id": None, "changed_at": now()},
    "family_calls": lambda: {
        "links": 0,
        "taken_out": [],
        "ai_since": None,
        "circle_id": None,
        "created_at": now(),
    },
    "daily_limits": lambda: {
        "changed_at": now(),
        "told_on": None,
        "told_percent": None,
        "tell_after": None,
    },
    "phone_payments": payment,
    "phone_full_days": lambda: {"told_at": now()},
    "dialled_calls": lambda: {
        "state": "waiting",
        **dict.fromkeys(("their_key", "their_nonce", "their_locked")),
        **dict.fromkeys(("picked_up_at", "ai_left_at", "over_at")),
        "created_at": now(),
    },
    "whatsapp_permissions": lambda: {
        "state": "asked",
        "asked_at": now(),
        **dict.fromkeys(("until", "asked_before_at", "ask_key")),
    },
    "admin_log": lambda: {"at": now(), "about_user": None, "old_value": None},
}


MOST_ROWS = 1000  # what Supabase sends for one GET, without saying that there are more


def now() -> str:
    return datetime.now(UTC).isoformat()


def split(text: str) -> list[str]:
    """At the commas that aren't inside brackets or quotes."""
    parts, depth, quoted, start = [], 0, False, 0
    for at, letter in enumerate(text):
        if letter == '"':
            quoted = not quoted
        elif not quoted:
            depth += (letter == "(") - (letter == ")")
            if letter == "," and depth == 0:
                parts.append(text[start:at])
                start = at + 1
    return [*parts, text[start:]]


def _value(text: str, like):
    if isinstance(like, dict):  # a whole jsonb column
        return json.loads(text)
    text = text.strip('"')
    if isinstance(like, bool):
        return text == "true"
    return type(like)(text) if isinstance(like, int) else text


def _compare(found, wanted: str) -> bool:
    operator, _, text = wanted.partition(".")
    if operator == "not":
        return not _compare(found, text)
    if operator == "is":
        return found is {"null": None, "true": True, "false": False}[text]
    if operator == "in":
        return str(found) in [one.strip('"') for one in text[1:-1].split(",")]
    if operator == "neq":
        return found != _value(text, found)
    if found is None:
        return False
    value = _value(text, found)
    if operator in ("gt", "gte", "lt", "lte") and re.match(r"\d{4}-", str(found)):
        found, value = datetime.fromisoformat(found), datetime.fromisoformat(value)
    return {
        "eq": lambda: found == value,
        "gt": lambda: found > value,
        "gte": lambda: found >= value,
        "lt": lambda: found < value,
        "lte": lambda: found <= value,
    }[operator]()


def _any(row: dict, text: str) -> bool:
    """`(a.eq.1,and(b.eq.2,c.is.null))`"""
    return any(_one(row, part) for part in split(text[1:-1]))


def _one(row: dict, part: str) -> bool:
    if part.startswith("and("):
        return all(_one(row, inner) for inner in split(part[4:-1]))
    column, _, wanted = part.partition(".")
    return _compare(row[column], wanted)


def _is(row: dict, wanted: dict) -> bool:
    return all(_any(row, w) if c == "or" else _compare(row[c], w) for c, w in wanted.items())


class FakeDb(Costs, Elephant, Money):
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}
        self.ids = count(1)
        self.log: list[tuple[str, str]] = []
        self.asked: list[tuple[str, dict]] = []  # what is in the address of each request
        self.missing: set[str] = set()  # tables and functions whose migration isn't there yet

    def rows(self, table: str) -> list[dict]:
        return self.tables.setdefault(table, [])

    async def send(self, method, table, *, prefer="", params=None, json=None) -> list[dict]:
        self.log.append((method, table))
        self.asked.append((table, dict(params or {})))
        if table in self.missing:
            raise store.Missing(f"{method} {table}: HTTP 404")
        params = dict(params or {})
        if table in FUNCTIONS:
            return getattr(self, FUNCTIONS[table])(**(json or {}))
        if table in MONEY_FUNCTIONS:
            return getattr(self, MONEY_FUNCTIONS[table])(**json)
        if table in ITS_FUNCTIONS:
            return getattr(self, ITS_FUNCTIONS[table])(**json)
        if table == "rpc/set_phone_access":
            return self._set_phone_access(**json)
        if table == "rpc/find_accounts":
            return self._find_accounts(**json)
        if table == "rpc/forget_old_changes":
            return self._forget_old_changes()
        if table == "rpc/choose_words":
            return self._choose_words(**json)
        if table == "rpc/forget_old_rounds":
            return self._forget_old_rounds()
        if method == "POST":
            new = json if isinstance(json, list) else [json]
            return [
                dict(row) for row in (self._add(table, one, prefer, params) for one in new) if row
            ]
        embeds = params.pop("select", "*")
        order, limit = params.pop("order", None), params.pop("limit", None)
        offset = int(params.pop("offset", 0))
        found = [row for row in self.rows(table) if self._fits(table, row, embeds, params)]
        for part in reversed(order.split(",") if order else []):
            column, _, way = part.partition(".")
            # As Postgres does it: what is empty comes after everything, and first with "desc".
            found.sort(
                key=lambda row: (row[column] is None, row[column] or ""),
                reverse=way.startswith("desc"),
            )
        if method == "HEAD":
            assert "count=exact" in prefer, "without it there is no count to read"
            return [{"count": len(found)}]
        assert "count=" not in prefer, "read a count with HEAD, which brings no rows"
        found = found[offset:]
        if method == "GET":
            found = found[:MOST_ROWS]
        found = found[: int(limit)] if limit else found
        if method == "PATCH":
            for row in found:
                assert set(json) <= set(row), (table, set(json) - set(row))
                row |= json
        shown = [self._show(table, row, embeds, params) for row in found]
        if method == "DELETE":
            self._remove(table, found)
        return shown

    def _set_phone_access(self, wanted: str, allowed: bool) -> bool:
        found = [
            row
            for row in self.rows("users")
            if row["auth_user_id"] and (row["email"] or "").lower() == wanted.lower()
        ]
        for row in found:
            row["phone_access"] = allowed
        return bool(found)

    def _find_accounts(self, wanted: str) -> list[dict]:
        """As the function in the migration."""
        part = wanted.lower()
        found = [
            row
            for row in self.rows("users")
            if row["auth_user_id"] and part in (row["email"] or "").lower()
        ]
        found.sort(key=lambda row: row["created_at"], reverse=True)
        found.sort(key=lambda row: (row["email"].lower() != part, not row["phone_access"]))
        shown = ("id", "name", "email", "created_at", "phone_access", "is_owner")
        return [{name: row[name] for name in shown} for row in found[:50]]

    def _forget_old_rounds(self) -> int:
        """As the function in the migration."""
        answers = {row["id"]: row["answers"] for row in self.rows("calls")}
        old = [row for row in self.rows("saved_words") if row["answers"] != answers[row["call_id"]]]
        self._remove("saved_words", old)
        return len(old)

    def _forget_old_changes(self) -> int:
        """As the function in the migration."""
        year_ago = datetime.now(UTC) - timedelta(days=365)
        old = [r for r in self.rows("admin_log") if datetime.fromisoformat(r["at"]) < year_ago]
        self._remove("admin_log", old)
        return len(old)

    def _choose_words(self, owner: int, choice: str | None) -> bool:
        """As the function in the migration."""
        user = next(row for row in self.rows("users") if row["id"] == owner)
        if choice is None:
            user["keep_words_since"] = None
        elif user["keep_words"] is None:
            user["keep_words_since"] = now()
        user["keep_words"] = choice
        if days := {"30_days": 30, "year": 365}.get(choice):
            for row in self.rows("saved_words"):
                if row["user_id"] == owner:
                    ends = datetime.fromisoformat(row["made_at"]) + timedelta(days=days)
                    had = row["delete_at"] and datetime.fromisoformat(row["delete_at"])
                    row["delete_at"] = min(filter(None, (had, ends))).isoformat()
        return True

    def _add(self, table, given, prefer, params) -> dict | None:
        row = DEFAULTS.get(table, lambda: {"created_at": now()})() | given
        if "id" not in row or row["id"] is None:
            row["id"] = next(self.ids)
        for column in filter(None, params.get("on_conflict", "").split(",")[:1]):
            columns = params["on_conflict"].split(",")
            same = [r for r in self.rows(table) if all(r[c] == row[c] for c in columns)]
            if same and "ignore-duplicates" in prefer:
                return None
            if same:
                same[0].update(given)
                return same[0]
        self.rows(table).append(row)
        return row

    def _remove(self, table: str, gone: list[dict]) -> None:
        if table == "users":
            ids = {row["id"] for row in gone}
            self.costs_outlive(ids)
            about = [row for row in self.rows("text_reports") if row["about_user"] in ids]
            self._remove("text_reports", about)
        self.tables[table] = [row for row in self.rows(table) if row not in gone]
        for (child, parent), (column, key) in PARENTS.items():
            if parent == table and gone:
                keys = {row.get(key) for row in gone}
                if (child, parent) in STAYS:
                    for row in self.rows(child):
                        row[column] = None if row[column] in keys else row[column]
                    continue
                self._remove(child, [row for row in self.rows(child) if row[column] in keys])

    def _embeds(self, select: str):
        for part in split(select):
            if found := re.fullmatch(r"(?:(\w+):)?(\w+)(?:!\w+_fkey)?(!inner)?\((.*)\)", part):
                alias, table, inner, columns = found.groups()
                yield alias or table, table, bool(inner), columns

    def _related(self, table: str, row: dict, other: str) -> tuple[bool, list[dict]]:
        if (table, other) in PARENTS:
            column, key = PARENTS[table, other]
            return True, [one for one in self.rows(other) if one.get(key) == row[column]]
        column, key = PARENTS[other, table]
        return False, [one for one in self.rows(other) if one[column] == row.get(key)]

    def _inner(self, params: dict, name: str) -> dict:
        start = f"{name}."
        skip = ("order", "limit")
        inner = {k.removeprefix(start): v for k, v in params.items() if k.startswith(start)}
        return {k: v for k, v in inner.items() if k not in skip}

    def _fits(self, table, row, select, params) -> bool:
        for name, wanted in params.items():
            if name == "or":
                if not _any(row, wanted):
                    return False
            elif "." not in name and not _compare(row[name], wanted):
                return False
        for name, other, inner, _ in self._embeds(select):
            if inner:
                _, found = self._related(table, row, other)
                wanted = self._inner(params, name)
                if not any(_is(one, wanted) for one in found):
                    return False
        return True

    def _show(self, table, row, select, params) -> dict:
        shown = {}
        for part in split(select):
            if part == "*":
                shown |= row
            elif "(" not in part:
                shown[part] = row[part]
        for name, other, _, columns in self._embeds(select):
            single, found = self._related(table, row, other)
            wanted = self._inner(params, name)
            deeper = {k: v for k, v in wanted.items() if "." in k}
            wanted = {k: v for k, v in wanted.items() if "." not in k}
            found = [one for one in found if _is(one, wanted)]
            column, _, way = params.get(f"{name}.order", "").partition(".")
            if column:
                found.sort(key=lambda one: one[column], reverse=way == "desc")
            found = found[: int(params.get(f"{name}.limit", len(found)))]
            inside = [self._show(other, one, columns, deeper) for one in found]
            shown[name] = (inside[0] if inside else None) if single else inside
        return shown
