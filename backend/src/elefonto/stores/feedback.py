"""What users wrote about the app, and what the admin answered. It goes with the user who wrote it."""

from dataclasses import dataclass
from datetime import datetime

from .. import store

SHOWN = 100


@dataclass(frozen=True)
class Written:
    id: int
    wrote: str
    version: str
    language: str
    created_at: str


@dataclass(frozen=True)
class Told(Written):
    """Name and email only if the page said so before it was sent. Older ones have neither."""

    name: str | None
    email: str | None
    done: bool
    reply: str | None
    replied_at: str | None
    was_read: bool


@dataclass(frozen=True)
class Reply:
    """For whoever wrote it."""

    id: int
    wrote: str
    language: str
    reply: str
    replied_at: str
    was_read: bool


async def add(user_id: int, wrote: str, version: str, language: str, *, named: bool) -> None:
    """`named`: they were told that the admin sees who wrote it."""
    row = {"wrote": wrote, "version": version, "language": language}
    if named:
        try:
            await store._send("POST", "rpc/write_feedback", json=row | {"who": user_id})
            return
        except store.Missing:
            pass  # before the migration, without a name
    await store._send("POST", "feedback", json=row | {"user_id": user_id})


async def newest() -> list[Told] | None:
    """The open ones first. None before the migration."""
    try:
        rows = await store._send("POST", "rpc/read_feedback", json={})
    except store.Missing:
        return None
    return [store._pick(Told, row) for row in rows]


async def newest_as_before() -> list[Written]:
    params = {
        "select": "id,wrote,version,language,created_at",
        "order": "created_at.desc",
        "limit": SHOWN,
    }
    return [
        store._pick(Written, row) for row in await store._send("GET", "feedback", params=params)
    ]


async def answer(which: int, done: bool, reply: str | None) -> bool:
    """False if it isn't there any more."""
    sent = {"which": which, "is_done": done, "answer": reply}
    return await store._send("POST", "rpc/answer_feedback", json=sent)


async def replies(user_id: int) -> list[Reply]:
    try:
        rows = await store._send("POST", "rpc/my_replies", json={"who": user_id})
    except store.Missing:
        return []
    return [store._pick(Reply, row) for row in rows]


async def were_read(user_id: int, up_to: datetime) -> None:
    """A reply that came after the one on their screen stays unread."""
    try:
        await store._send(
            "POST", "rpc/read_replies", json={"who": user_id, "up_to": up_to.isoformat()}
        )
    except store.Missing:
        pass
