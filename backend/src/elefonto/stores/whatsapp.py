"""What somebody answered in WhatsApp when it asked them whether we may ring them there. Under the keyed
hash of their number, never the number."""

from datetime import datetime

from .. import store
from ..core.whatsapp import Permission, State


def _time(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _read(row: dict) -> Permission:
    return Permission(
        State(row["state"]),
        datetime.fromisoformat(row["asked_at"]),
        _time(row["asked_before_at"]),
        _time(row["until"]),
    )


async def phone_key_of(user_id: int, person_id: int) -> str | None:
    params = {"id": f"eq.{person_id}", "user_id": f"eq.{user_id}"}
    rows = await store._send("GET", "people", params=params)
    return rows[0]["phone_key"] if rows else None


async def of_number(phone_key: str) -> dict[int, Permission]:
    """By user. `store.Missing` before the migration."""
    params = {"phone_key": f"eq.{phone_key}"}
    rows = await store._send("GET", "whatsapp_permissions", params=params)
    return {row["user_id"]: _read(row) for row in rows}


async def claim(user_id: int, phone_key: str, before: Permission | None, now: datetime) -> bool:
    """Before anything is sent. False if somebody pressed at the same moment."""
    new = {"state": State.ASKED, "asked_at": now.isoformat(), "until": None, "ask_key": None}
    if before is None:
        row = {"user_id": user_id, "phone_key": phone_key} | new
        return await store._add_once("whatsapp_permissions", key="user_id,phone_key", **row)
    was = before.asked_at.isoformat()
    params = _mine(user_id, phone_key) | {"asked_at": f"eq.{was}", "state": "neq.refused"}
    new["asked_before_at"] = was
    return bool(await store._send("PATCH", "whatsapp_permissions", params=params, json=new))


def _mine(user_id: int, phone_key: str) -> dict[str, str]:
    return {"user_id": f"eq.{user_id}", "phone_key": f"eq.{phone_key}"}


async def give_back(user_id: int, phone_key: str, before: Permission | None) -> None:
    """Only when it is certain that nobody was asked."""
    params = _mine(user_id, phone_key)
    if before is None:
        await store._send("DELETE", "whatsapp_permissions", params=params)
        return
    row = {
        "state": before.state,
        "asked_at": before.asked_at.isoformat(),
        "asked_before_at": before.asked_before_at and before.asked_before_at.isoformat(),
        "until": before.until and before.until.isoformat(),
    }
    await store._send("PATCH", "whatsapp_permissions", params=params, json=row)


async def sent(user_id: int, phone_key: str, ask_key: str) -> None:
    params = _mine(user_id, phone_key)
    await store._send("PATCH", "whatsapp_permissions", params=params, json={"ask_key": ask_key})


async def number_asked(ask_key: str) -> str | None:
    """The keyed hash of whoever got this message. WhatsApp may leave their number out of the answer."""
    params = {"ask_key": f"eq.{ask_key}"}
    rows = await store._send("GET", "whatsapp_permissions", params=params)
    return rows[0]["phone_key"] if rows else None


async def allowed(phone_key: str, until: datetime | None, *, by_hand: bool) -> None:
    """For everyone here who asked them. What wasn't pressed never undoes a no."""
    params = {"phone_key": f"eq.{phone_key}"} | ({} if by_hand else {"state": "neq.refused"})
    row = {"state": State.ALLOWED, "until": until and until.isoformat()}
    await store._send("PATCH", "whatsapp_permissions", params=params, json=row)


async def refused(phone_key: str) -> None:
    row = {"state": State.REFUSED, "until": None}
    params = {"phone_key": f"eq.{phone_key}"}
    await store._send("PATCH", "whatsapp_permissions", params=params, json=row)


async def ended(phone_key: str, now: datetime) -> None:
    """WhatsApp took it back by itself, such as after calls that nobody picked up. That is no refusal,
    so they may be asked again."""
    params = {"phone_key": f"eq.{phone_key}", "state": "eq.allowed"}
    row = {"until": now.isoformat()}
    await store._send("PATCH", "whatsapp_permissions", params=params, json=row)
