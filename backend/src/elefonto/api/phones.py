"""Which way there is to somebody's phone, for this user."""

from .. import phone_line, phones, store, switches
from ..switches import Feature


def _is_named(user: store.User) -> bool:
    """The owner, and accounts that the owner named. Never a space that ends by itself."""
    return phone_line.is_named(user) and user.expires_at is None


def may_call(user: store.User) -> bool:
    from . import dial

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
