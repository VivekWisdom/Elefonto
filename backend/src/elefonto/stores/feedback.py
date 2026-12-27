"""What users wrote about the app. It goes with the user who wrote it."""

from dataclasses import dataclass

from .. import store

SHOWN = 100


@dataclass(frozen=True)
class Written:
    """Without whose it is: the owner reads what they think, not who they are."""

    id: int
    wrote: str
    version: str
    language: str
    created_at: str


async def add(user_id: int, wrote: str, version: str, language: str) -> None:
    row = {"user_id": user_id, "wrote": wrote, "version": version, "language": language}
    await store._send("POST", "feedback", json=row)


async def newest() -> list[Written]:
    params = {
        "select": "id,wrote,version,language,created_at",
        "order": "created_at.desc",
        "limit": SHOWN,
    }
    return [
        store._pick(Written, row) for row in await store._send("GET", "feedback", params=params)
    ]
