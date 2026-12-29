"""The names that the owner made for people who try the app. The password is never kept, only a hash."""

import asyncio
import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from datetime import date

from .. import store

MOST = 50


@dataclass(frozen=True)
class TestUser:
    __test__ = False  # it is no test, whatever pytest thinks of its name

    id: int
    name: str
    ends_on: str
    created_at: str
    password_hash: str = field(repr=False)


async def all_of_them() -> list[TestUser]:
    """The newest first. Raises `store.Missing` before the migration."""
    params = {"select": ",".join(TestUser.__dataclass_fields__), "order": "id.desc"}
    rows = await store._send("GET", "test_users", params=params)
    return [store._pick(TestUser, row) for row in rows]


async def add(name: str, password: str, ends_on: date) -> None:
    hashed = await asyncio.to_thread(hash_of, password)
    row = {"name": name, "password_hash": hashed, "ends_on": ends_on.isoformat()}
    await store._send("POST", "test_users", json=row)


async def remove(number: int) -> None:
    await store._send("DELETE", "test_users", params={"id": f"eq.{number}"})


async def fits(one: TestUser, password: str) -> bool:
    salt = base64.b64decode(one.password_hash.split("$")[0])
    typed = await asyncio.to_thread(hash_of, password, salt)
    return hmac.compare_digest(typed, one.password_hash)


def hash_of(password: str, salt: bytes | None = None) -> str:
    """Slow on purpose, so that a stolen table gives nobody a password."""
    salt = salt or secrets.token_bytes(16)
    found = hashlib.scrypt(password.strip().encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(found).decode()}"
