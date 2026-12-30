"""The user's minutes for calls to phones, and buying more. What a call takes: `phone_money.py`."""

import logging
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .. import faults, phones, razorpay, store, switches
from ..core import phone_money as rules
from ..core.limits import TooMany
from ..core.phone_money import Trouble
from ..stores import phone_money as kept
from ..switches import Feature
from . import phones as ways
from .help import MyUser

logger = logging.getLogger("elefonto.phone_money")
router = APIRouter()

LARGEST = 256 * 1024  # bytes of one message from Razorpay
LINKS_A_DAY = 10  # for one account. Each is a request to Razorpay
TO_LOOK_INTO = {"wrong", "nobody", "twice", "unknown"}


class PlanView(BaseModel):
    key: str
    minutes: int
    price_paise: int
    days: int


class Current(BaseModel):
    key: str
    until: datetime


class Line(BaseModel):
    at: datetime
    kind: Literal["bought", "used", "free", "given_back"]
    minutes: float  # in halves
    paise: int | None = None  # what they paid or got back. Never what a call cost us
    name: str | None = None


class MoneyView(BaseModel):
    on: bool = False  # off: the screens show nothing about it
    minutes_left: int = 0
    plan: Current | None = None  # the one that ends last
    plans: list[PlanView] = []
    can_pay: bool = False
    lines: list[Line] = []  # the newest first


def can_pay() -> bool:
    """The switch stops only buying. Minutes that were paid for go on, and are counted."""
    return phones.can_be_paid() and switches.allows(Feature.PHONE_MONEY)


@router.get("/api/phone-money")
async def read_money(user: MyUser) -> MoneyView:
    if not ways.pays(user):
        return MoneyView()
    try:
        found = await kept.read(user.id)
    except store.Missing:
        return MoneyView()
    return MoneyView(
        on=True,
        minutes_left=found["left"] // 60,
        plan=found["plan"],
        plans=[
            PlanView(key=one.key, minutes=one.minutes, price_paise=one.paise, days=one.days)
            for one in rules.PLANS
        ],
        can_pay=can_pay(),
        lines=[Line(minutes=line["seconds"] / 60, **line) for line in found["lines"]],
    )


class Wanted(BaseModel, extra="forbid"):
    plan: Annotated[str, Field(max_length=30)]


class ToPay(BaseModel):
    url: str  # Razorpay's own page


@router.post("/api/phone-money/buy")
async def buy(user: MyUser, wanted: Wanted) -> ToPay:
    """Nothing is added here, nor when the browser comes back: only Razorpay's signed message does."""
    if not ways.pays(user) or not can_pay():
        raise HTTPException(404, "Nothing is sold here")
    if (plan := rules.plan(wanted.plan)) is None:
        raise HTTPException(422, "There is no such plan")
    if await kept.begun_since(user.id, timedelta(days=1)) >= LINKS_A_DAY:
        raise HTTPException(429, TooMany.YOURS)
    # Ours first. A link that we knew nothing about could take money for nothing.
    ours = await kept.new_payment(user.id, plan)
    try:
        link = await razorpay.make_link(ours, plan)
    except razorpay.NotMade as error:
        # The row stays: after a lost answer there may be a link, but nobody has its address. The
        # daily clean-up takes it.
        logger.warning("no payment link was made (%s)", error)
        raise HTTPException(502, "not_made") from None
    await kept.has_link(ours, link.id)
    return ToPay(url=link.url)


@router.post("/api/razorpay")
async def razorpay_says(
    request: Request, tasks: BackgroundTasks, x_razorpay_signature: Annotated[str, Header()] = ""
) -> dict[str, bool]:
    """A payment or a refund, signed. If the database fails, the answer is a 503 and Razorpay sends it
    again. The switch on the admin page changes nothing here: money that came in always counts."""
    from .app import body_of

    body = await body_of(request, LARGEST)
    if not razorpay.is_signed(body, x_razorpay_signature):
        raise HTTPException(403, "Not allowed")
    try:
        news = razorpay.read(body)
    except razorpay.Unreadable:
        # Sending it again wouldn't change it. The owner has to look.
        logger.error("Razorpay sent something that we can't read")
        tasks.add_task(faults.note, Trouble.PAYMENT)
        return {"ok": True}
    if isinstance(news, razorpay.Paid):
        answer = await kept.paid(
            news.ours, news.link_id, news.payment_id, news.paise, news.currency
        )
        if answer in TO_LOOK_INTO:
            logger.error("a payment couldn't be added (%s)", answer)
            tasks.add_task(faults.note, Trouble.PAYMENT)
    elif news:
        await kept.refunded(news.refund_id, news.payment_id, news.paise)
    return {"ok": True}
