"""Which way there is to somebody's phone, for this user."""

from collections.abc import Awaitable

from fastapi import APIRouter
from pydantic import BaseModel

from .. import phone_line, phone_money, phones, store, switches
from ..core.rules import Person
from ..core.ways import Way, choose
from ..stores import own_number
from ..switches import Feature
from . import dial, together
from .help import MyUser

router = APIRouter()


class Ways(BaseModel):
    way: Way
    cannot: str | None = None  # why no phone can ring, and then the way is a link
    others: list[Way] = []
    minutes_left: int | None = None  # None: calls cost the user nothing
    own_phone: bool = (
        False  # the user saved a number of their own, so it can ring in place of the page
    )


def _is_named(user: store.User) -> bool:
    """The owner, and accounts that the owner named. Never a space that ends by itself."""
    return phone_line.is_named(user) and user.expires_at is None


def may_call(user: store.User) -> bool:
    if not _is_named(user) or not switches.allows(Feature.RING_OUT):
        return False
    through = phones.puts_through() and switches.allows(Feature.TOGETHER)
    by_whatsapp = phones.whatsapp() and switches.allows(Feature.WHATSAPP)
    return through or by_whatsapp or dial.may_use(user) is not None


def may_take_missed(user: store.User) -> bool:
    on = phones.takes_missed_calls() and switches.allows(Feature.MISSED_CALLS)
    return on and _is_named(user)


def pays(user: store.User) -> bool:
    return phones.costs_money() and _is_named(user)


def _to_ask(user: store.User, person: Person) -> dict[Way, Awaitable[str | None]]:
    """Each way that this server has for this user. The reason why it can't be used now is asked of it."""
    found: dict[Way, Awaitable[str | None]] = {}
    if together.may_use(user):
        found[Way.AGENT] = together.why_not(user, person)
    if dial.has(user, Way.LINE):
        found[Way.LINE] = dial.why_not_line(user, person)
    if dial.has(user, Way.WHATSAPP):
        found[Way.WHATSAPP] = dial.why_not_whatsapp(user, person)
    return found


@router.get("/api/people/{person_id}/ways")
async def ways(user: MyUser, person_id: int) -> Ways:
    """Asked before the page of a call. Nothing rings."""
    from .app import my_person

    person = await my_person(person_id, user)
    if person.linked_user_id is not None:
        return Ways(way=Way.APP)
    if not may_call(user):
        return Ways(way=Way.LINK)
    reasons = {way: await asked for way, asked in _to_ask(user, person).items()}
    way, others, cannot = choose(reasons)
    mine = way is Way.AGENT and await own_number.of(user.id) is not None
    left = await phone_money.minutes_left(user)
    return Ways(way=way, cannot=cannot, others=list(others), minutes_left=left, own_phone=mine)
