"""The account of calls to ordinary phones. The database decides and counts, in one step for each, so
that two calls at the same moment can't use the same minute (migration `phone_money`)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from .. import store
from ..core import phone_money as rules
from ..core.phone_money import Facts, Part, Plan
from ..core.ways import Way
from ..usage import INDIA

FREE = rules.FREE_MINUTES * 60


async def facts(user_id: int, person_id: int, call_id: UUID | None = None) -> Facts:
    """`call_id`: a call that is asked about again, so it isn't another one."""
    asked = {
        "who": user_id,
        "person": person_id,
        "call": call_id and str(call_id),
        "free": FREE,
        "short": rules.SHORT,
        "open_paise": rules.OPEN_CALL,
    }
    return Facts.read(await store._send("POST", "rpc/phone_money_facts", json=asked))


async def hold(user_id: int, person_id: int, call_id: UUID, way: Way) -> str:
    """held, over, busy or no_minutes."""
    asked = {
        "who": user_id,
        "person": person_id,
        "call": str(call_id),
        "way": way,
        "most": rules.MOST,
        "enough": rules.LEAST,
        "spare": rules.SPARE,
        "free": FREE,
    }
    return await store._send("POST", "rpc/hold_phone_money", json=asked)


async def release(call_id: UUID) -> None:
    """Not once we know what it took: that counts, whatever comes later."""
    params = {"id": f"eq.{call_id}", "is_open": "is.true", "settled_at": "is.null"}
    await store._send("PATCH", "phone_costs", params=params, json={"is_open": False})


async def settle(call_id: UUID, agent: Part, talk: Part) -> str:
    """new, again or unknown."""
    asked = {
        "call": str(call_id),
        "agent_s": agent.seconds,
        "talk_s": talk.seconds,
        "agent_c": agent.counts,
        "talk_c": talk.counts,
        "agent_p": agent.paise,
        "talk_p": talk.paise,
    }
    return await store._send("POST", "rpc/settle_phone_money", json=asked)


async def held(call_id: UUID) -> int | None:
    """Seconds. None: nothing is set aside for this call, or it is over."""
    params = {"id": f"eq.{call_id}", "is_open": "is.true", "select": "held"}
    rows = await store._send("GET", "phone_costs", params=params)
    return rows[0]["held"] if rows else None


async def is_first_today() -> bool:
    """Whether nobody has said today that the day of all accounts is full. Marks it in the same step."""
    day = datetime.now(INDIA).date().isoformat()
    ignore, on = "resolution=ignore-duplicates", {"on_conflict": "day"}
    return bool(
        await store._send("POST", "phone_full_days", prefer=ignore, params=on, json={"day": day})
    )


async def read(user_id: int) -> dict:
    """`left`, `plan` and `lines`, in seconds and paise."""
    asked = {"who": user_id, "free": FREE}
    return await store._send("POST", "rpc/read_phone_money", json=asked)


# --- payments


async def new_payment(user_id: int, plan: Plan) -> UUID:
    row = {
        "id": str(uuid4()),
        "user_id": user_id,
        "plan": plan.key,
        "seconds": plan.seconds,
        "days": plan.days,
        "paise": plan.paise,
    }
    await store._send("POST", "phone_payments", json=row)
    return UUID(row["id"])


async def begun_since(user_id: int, ago: timedelta) -> int:
    """How many payments they began, paid or not."""
    since = (datetime.now(UTC) - ago).isoformat()
    params = {"user_id": f"eq.{user_id}", "made_at": f"gt.{since}"}
    return await store._count("phone_payments", params)


async def has_link(payment: UUID, link_id: str) -> None:
    params = {"id": f"eq.{payment}", "link_id": "is.null"}
    await store._send("PATCH", "phone_payments", params=params, json={"link_id": link_id})


async def paid(payment: UUID, link_id: str, payment_id: str, paise: int, currency: str) -> str:
    """added, again or unknown, or once each: wrong, nobody, twice."""
    asked = {
        "ours": str(payment),
        "link": link_id,
        "pay": payment_id,
        "amount": paise,
        "currency": currency,
    }
    return await store._send("POST", "rpc/pay_phone_money", json=asked)


async def refunded(refund_id: str, payment_id: str, paise: int) -> bool:
    asked = {"refund": refund_id, "pay": payment_id, "amount": paise}
    return await store._send("POST", "rpc/refund_phone_money", json=asked)


async def forget_old() -> None:
    try:
        await store._send("POST", "rpc/forget_old_phone_money", json={})
    except store.Missing:
        pass  # before the migration there is nothing
