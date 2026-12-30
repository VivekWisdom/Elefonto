"""Razorpay, who takes the payments. All that depends on them is in this file (plain HTTP, no package).

We make a payment link and send the browser there. Cards, accounts and names are typed on Razorpay's own
page and never reach us: of what they send back we read only our own reference, their numbers for the
link, the payment and the refund, and how much it was. Nothing of it is logged.

Read in search results of their docs on 30 December 2026. What we couldn't confirm: docs/phone-money.md.
"""

import hashlib
import hmac
import logging
import os
import time
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError

from . import phones
from .config import app_name, app_site
from .core.phone_money import CURRENCY, Plan
from .logs import quiet_http

logger = logging.getLogger("elefonto.razorpay")
quiet_http()

LINKS = "https://api.razorpay.com/v1/payment_links"
WITHIN = 10  # seconds
LINK_LASTS = timedelta(days=1)
BACK = "/settings?bought=1"


class NotMade(Exception):
    """There is no link. Its text is only the kind of failure."""


@dataclass(frozen=True)
class Link:
    id: str
    url: str


@dataclass(frozen=True)
class Paid:
    ours: UUID  # the payment as we know it
    link_id: str
    payment_id: str
    paise: int
    currency: str


@dataclass(frozen=True)
class Refunded:
    refund_id: str
    payment_id: str
    paise: int


def _setting(name: str) -> str:
    return (os.environ.get(f"RAZORPAY_{name}") or "").strip()


async def make_link(ours: UUID, plan: Plan) -> Link:
    """Says nothing about who pays: no name, email or number."""
    wanted = {
        "amount": plan.paise,
        "currency": CURRENCY,
        "accept_partial": False,
        "reference_id": str(ours),  # 36 letters. They allow 40
        "description": f"{app_name()}: {plan.minutes} minutes of phone calls",
        "expire_by": int(time.time() + LINK_LASTS.total_seconds()),
        "notify": {"sms": False, "email": False},
        "reminder_enable": False,
        "callback_url": f"{app_site()}{BACK}",
        "callback_method": "get",
    }
    try:
        async with httpx.AsyncClient(timeout=WITHIN) as http:
            keys = (_setting("KEY_ID"), _setting("KEY_SECRET"))
            response = await http.post(LINKS, json=wanted, auth=keys)
            response.raise_for_status()
            made = response.json()
            link = Link(made["id"], made["short_url"])
            if not isinstance(link.id, str) or urlsplit(link.url).scheme != "https":
                raise ValueError
            return link
    except httpx.HTTPStatusError as error:
        raise NotMade(f"HTTP {error.response.status_code}") from None  # the body can repeat ours
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise NotMade(type(error).__name__) from None


# --- what they send us


def is_signed(body: bytes, signature: str) -> bool:
    """HMAC-SHA256 of exactly the bytes that came, before anything reads them."""
    secret = _setting("WEBHOOK_SECRET")
    if not phones.costs_money() or not secret:
        return False
    ours = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(ours.encode(), signature.encode())


class _Link(BaseModel):
    id: str
    reference_id: str | None = None


class _Payment(BaseModel):
    id: str
    amount: int
    currency: str
    status: str


class _Refund(BaseModel):
    id: str
    payment_id: str
    amount: int


class _Of[Entity: BaseModel](BaseModel):
    entity: Entity


class _PaidLink(BaseModel):
    payment_link: _Of[_Link]
    payment: _Of[_Payment]


class _GaveBack(BaseModel):
    refund: _Of[_Refund]


class _Event[Payload: BaseModel](BaseModel):
    payload: Payload


class _Kind(BaseModel):
    event: str


class Unreadable(ValueError):
    """An event that we wait for doesn't look as it should. Never with its text."""


def read(body: bytes) -> Paid | Refunded | None:
    """None for every event that isn't about our account: they may send more than we asked for."""
    try:
        kind = _Kind.model_validate_json(body).event
        if kind == "payment_link.paid":
            payload = _Event[_PaidLink].model_validate_json(body).payload
            return _paid(payload.payment_link.entity, payload.payment.entity)
        if kind == "refund.processed":  # one that was only asked for can still fail
            refund = _Event[_GaveBack].model_validate_json(body).payload.refund.entity
            return Refunded(refund.id, refund.payment_id, refund.amount)
    except ValidationError:
        raise Unreadable from None
    return None


def _paid(link: _Link, payment: _Payment) -> Paid | None:
    try:
        ours = UUID(link.reference_id or "")
    except ValueError:
        return None  # a link that the owner made by hand
    if payment.status != "captured":
        raise Unreadable  # the money isn't ours yet, although the link says so
    return Paid(ours, link.id, payment.id, payment.amount, payment.currency)
