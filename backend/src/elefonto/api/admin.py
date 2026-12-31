"""The admin page: whose a phone line is, which features are on, and who has an account.

An admin runs the service and doesn't read anybody's life. What is answered here is an account's
name, email, dates and switches, how much it uses, and nothing from inside a space: no recap, mood, kept line, letter,
message or voice, nobody's name on a list, and no phone number, not even the app's own. A test holds
the list of fields. Nobody can make anyone an admin here.

Every change is written down before it is made, and once more if it then fails. Counts, costs, access
and feedback have their own files.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Coroutine
from datetime import date, datetime
from functools import partial
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, Field, model_validator

from .. import budget, notify, phone_line, phones, store, switches
from ..core import (
    family,
    guard,
    kept_words,
    lasting,
    limits,
    long_call,
    mammi,
    timed_calls,
    unused,
)
from ..core.incoming import Via
from ..sarvam import planner, ring_out
from ..stores import admin, costs, reports
from ..stores import line as lines
from ..switches import Feature
from . import asks, bring_in, chat, dial, messages, tell, test_steps
from . import costs as costs_page
from .access import PHONE_ACCESS, Email, TheOwner, sent_as

router = APIRouter(prefix="/api/admin")

NOT_READY = HTTPException(409, "not_ready")  # the migration of this page isn't there yet
Sort = Literal["newest", "active", "cost"]  # as in `list_accounts` in the database
LAST_PAGE = 100_000
OWN_LINE = Via.FIRST  # the only one that belongs to one account


class Who(BaseModel):
    name: str
    email: str | None


class LineView(BaseModel):
    line: Literal["first", "second"]
    shared: bool  # for everyone who was named, so it belongs to no account
    missing: list[str]  # the names of settings that keep it off. Never what is in them
    account: Who | None = None
    gone: bool = False  # its account was deleted: nobody hears of calls to it
    yours: bool = False  # it is the account of whoever reads this
    linked_here: bool = False  # or else by the server's own setting
    alerts: bool = False
    reaches: bool = True  # False: that account has nowhere to get an alert, also one for help
    join: bool = False
    join_elsewhere: bool = False  # Join is set up, but rings the phone of another account
    only_my_people: bool = False


class FeatureView(BaseModel):
    feature: Feature
    state: Literal["not_set_up", "off", "on"]  # not_set_up: the server's settings don't have it


class Overview(BaseModel):
    ready: bool  # False before the migration: then nothing can be changed here
    lines: list[LineView]
    first_space: bool  # the first line can be linked to the space that opens with the owner's code
    features: list[FeatureView]
    open_reports: int  # texts that were reported, and nobody has looked at
    testing: bool  # the page with the test steps is there, so not on the live site


DEACTIVATED = "deactivated"  # in the log


class AccountView(Who):
    id: int
    since: datetime
    phone_access: bool
    is_admin: bool
    deactivated: bool  # by an admin: they can read and delete, and reach nobody
    has_line: bool  # the first line answers for them, whatever `phone_access` says
    # None before the migration for costs, and for a day also while they haven't been here since.
    last_used_on: date | None = None  # a day, and never a time
    rupees: float | None = None  # what they cost in the last 28 days
    spent_today: bool = False  # they have reached the amount that each account may cost in a day


class AccountsPage(BaseModel):
    total: int | None  # None before that migration: then there is one page, the newest
    accounts: list[AccountView]


class OneAccount(AccountView):
    calls_month: int  # that they started. How many, and nothing else about any
    limits_reached: list[limits.Kind]  # today's
    costs: costs_page.Costs


class Found(Who):
    id: int  # it comes back with the yes, so that nobody else is linked than the one who was shown
    reaches: bool  # as above, to be said before the line is linked
    join: bool  # whether Join would be there for them


class Deactivated(BaseModel, extra="forbid"):
    deactivated: bool


class ChangeView(BaseModel):
    """Accounts as they are called now. None: it was deleted."""

    at: datetime
    by: str | None
    what: str
    about: str | None = None
    old: str | None
    new: str | None


class Search(BaseModel, extra="forbid"):
    email: Email
    page: Annotated[int, Field(ge=0, le=LAST_PAGE)] = 0


class Whose(BaseModel, extra="forbid"):
    """An account by its email, or the owner's first space, which may have none."""

    email: Email | None = None
    first_space: bool = False

    @model_validator(mode="after")
    def _one_of_them(self) -> "Whose":
        if (self.email is not None) == self.first_space:
            raise ValueError("either an email or the first space")
        return self


class Link(Whose):
    id: int


class Switch(BaseModel, extra="forbid"):
    feature: Feature
    on: bool


# --- how things are


def on_the_server() -> dict[Feature, bool]:
    """What the server's settings allow, whatever is switched here."""
    every = phone_line.every_line()
    return {
        Feature.ALERTS: any(line.alerts for line in every),
        Feature.JOIN: any(line.joins for line in every),
        Feature.SHARED_LINE: any(line.shared for line in every),
        Feature.RING_OUT: bool(every) and ring_out.settings() is not None,
        Feature.TIMED_CALLS: bool(every)
        and ring_out.settings() is not None
        and timed_calls.is_on(),
        Feature.OWN_VOICE: messages.is_on(),
        Feature.CHAT: chat.is_on(),
        Feature.TELL: tell.is_on(),
        Feature.WORDS: kept_words.is_on(),
        Feature.QUESTIONS: asks.is_on(),
        Feature.PLAN_AGENT: planner.agent_id() is not None,
        Feature.LIVE_MAMMI: mammi.is_on(),
        Feature.FAMILY_CALL: family.is_on(),
        Feature.BRING_IN: bool(every)
        and ring_out.settings() is not None
        and timed_calls.is_on()
        and bool(bring_in.rules.ways()),
        Feature.FREE_NOTICE: notify.says_free(),
        Feature.TOGETHER: phones.puts_through(),
        Feature.WHATSAPP: phones.whatsapp(),
        Feature.MISSED_CALLS: phones.takes_missed_calls(),
        Feature.PHONE_MONEY: phones.costs_money(),
        Feature.OWN_LINE: dial.settings() is not None,
        Feature.GUARD: guard.is_on(),
        Feature.LONG_CALLS: long_call.is_on(),
        Feature.LASTING_MEMORY: lasting.is_on(),
        Feature.UNUSED_SPACES: unused.is_on(),
        Feature.MISSED_LINE: notify.has_somewhere(),
        Feature.REPORTS: chat.is_on(),
    }


def state_of(feature: Feature, there: dict[Feature, bool], off: frozenset[str]) -> str:
    if not there[feature]:
        return "not_set_up"
    return "off" if feature in off else "on"


async def own_line(line: phone_line.Settings, kept: admin.Kept, owner: store.User) -> LineView:
    here = line.via in kept.lines
    user = await store.find_user_by_id(_account_of(line, kept))
    only = user is not None and line.closes
    joins = line.joins and Feature.JOIN not in kept.off
    there = user is not None and line.puts_through(user.id)
    return LineView(
        line=line.via,
        shared=False,
        missing=[],
        account=user and Who(name=user.name, email=user.email),
        gone=user is None,
        yours=user is not None and user.id == owner.id,
        linked_here=here,
        alerts=line.alerts and Feature.ALERTS not in kept.off,
        reaches=user is None or await notify.can_reach(user.id),
        join=joins and there,
        join_elsewhere=joins and not there and user is not None,
        only_my_people=only and (await lines.switches(user.id)).only_my_people,
    )


def _account_of(line: phone_line.Settings, kept: admin.Kept) -> int:
    return kept.lines[line.via] or phone_line.NOBODY if line.via in kept.lines else line.user_id


async def every_line(kept: admin.Kept, owner: store.User) -> list[LineView]:
    there = {line.via: line for line in phone_line.every_line()}
    first = there.get(Via.FIRST)
    if first and first.shared:
        alerts = first.alerts and Feature.ALERTS not in kept.off
        return [LineView(line=Via.FIRST, shared=True, missing=[], alerts=alerts)]
    if first:
        shown = [await own_line(first, kept, owner)]
    else:
        wrong = phone_line.missing(Via.FIRST)
        shown = [LineView(line=Via.FIRST, shared=False, missing=wrong)]
    second = there.get(Via.SECOND)
    alerts = second is not None and second.alerts and Feature.ALERTS not in kept.off
    # It can't be there without the first one, which has the key for numbers.
    wrong = phone_line.missing(Via.SECOND) if second is None else []
    return [*shown, LineView(line=Via.SECOND, shared=True, missing=wrong, alerts=alerts)]


@router.get("")
async def overview(owner: TheOwner) -> Overview:
    ready = True
    try:
        kept = await admin.read()
    except store.Missing:
        ready, kept = False, admin.Kept()
    there = on_the_server()
    own, space = _own(), await _first_space()
    return Overview(
        ready=ready,
        lines=await every_line(kept, owner),
        first_space=bool(own and space and space.id != _account_of(own, kept)),
        features=[
            FeatureView(feature=each, state=state_of(each, there, kept.off)) for each in Feature
        ],
        open_reports=await reports.still_open(),
        testing=test_steps.is_shown(),
    )


def _own() -> phone_line.Settings | None:
    """The line that can be linked, if there is one."""
    every = phone_line.every_line()
    return next((line for line in every if line.via is OWN_LINE and not line.shared), None)


async def _first_space() -> store.User | None:
    """The one that opens with the owner's code. It has no email while nobody signed in there."""
    from .app import OWNER

    return await store.find_user(OWNER)


# --- changes. First the log, and if that fails there is no change


async def _now() -> admin.Kept:
    try:
        return await admin.read()
    except store.Missing:
        raise NOT_READY from None


async def _change(
    owner: store.User, what: str, old: object, new: object, change: Coroutine[None, None, None]
) -> None:
    """The log can't be missing here, because `_now` was just read from the same migration."""
    try:
        async with admin.written_down(owner.id, what, old, new):
            await change
    finally:
        change.close()  # if the log failed, it never began
        switches.forget()  # also when it failed: nobody knows how far it got


async def _the_one_with(email: str) -> admin.Account:
    try:
        found = await admin.the_one_with(email)
    except store.Missing:
        raise NOT_READY from None
    if found is None:
        raise HTTPException(404, "unknown")
    return found


async def _meant(sent: Whose) -> admin.Account | store.User:
    if sent.email is not None:
        return await _the_one_with(sent.email)
    if space := await _first_space():
        return space
    raise HTTPException(404, "unknown")


@router.post("/line/look")
async def look(_owner: TheOwner, request: Request) -> Found:
    """Whose this is, for the question before the line is linked. It changes nothing."""
    found = await _meant(await sent_as(Whose, request))
    own = _own()
    return Found(
        id=found.id,
        name=found.name,
        email=found.email,
        reaches=await notify.can_reach(found.id),
        join=own is not None and own.puts_through(found.id) and switches.allows(Feature.JOIN),
    )


@router.put("/line", status_code=204)
async def link(owner: TheOwner, request: Request) -> None:
    """The owner's own number answers for this account from now on. Nothing else moves: people and
    their saved numbers stay in the space where they are."""
    sent = await sent_as(Link, request)
    own = _own()
    if own is None:
        raise HTTPException(409, "not_set_up")
    kept, found = await asyncio.gather(_now(), _meant(sent))
    if found.id != sent.id:
        raise HTTPException(409, "look_again")  # somebody else has this email now
    before = _account_of(own, kept)
    if before == found.id and OWN_LINE in kept.lines:
        return  # pressed twice. Linked anew, a call that goes on now would count as somebody else's
    what = admin.LINE + OWN_LINE
    await _change(owner, what, before or None, found.id, admin.link(OWN_LINE, found.id))


@router.put("/feature", status_code=204)
async def switch(owner: TheOwner, request: Request) -> None:
    """The page can only take away what the server's settings allow, and give that back."""
    sent = await sent_as(Switch, request)
    if not on_the_server()[sent.feature]:
        raise HTTPException(409, "not_set_up")
    was_on = sent.feature not in (await _now()).off
    if was_on is sent.on:
        return
    old, new = ("on" if each else "off" for each in (was_on, sent.on))
    what = admin.FEATURE + sent.feature
    await _change(owner, what, old, new, admin.switch(sent.feature, on=sent.on))


# --- accounts


def _shown(one: admin.Account, deactivated: Collection[int]) -> dict:
    own = _own()
    return {
        "id": one.id,
        "name": one.name,
        "email": one.email,
        "since": one.created_at,
        "phone_access": one.phone_access,
        "is_admin": one.is_owner,
        "has_line": own is not None and own.user_id == one.id,
        "last_used_on": getattr(one, "last_used_on", None),
        "rupees": getattr(one, "rupees", None),
        "spent_today": budget.is_over(one.id),
        "deactivated": one.id in deactivated,
    }


async def _page(
    sorted_by: str, page: int, wanted: str | None, before: Callable[[], Awaitable[list]]
) -> AccountsPage:
    """`before` finds them as long as the migration for costs isn't there."""
    try:
        found, _ = await asyncio.gather(
            admin.page_of_accounts(sorted_by, page, wanted), budget.fresh()
        )
        total, accounts = found.total, found.accounts
    except store.Missing:
        total, accounts = None, await before()
    closed = await admin.deactivated_among(one.id for one in accounts)
    shown = [AccountView(**_shown(one, closed)) for one in accounts]
    return AccountsPage(total=total, accounts=shown)


@router.get("/accounts")
async def read_accounts(
    _owner: TheOwner, sort: Sort = "newest", page: Annotated[int, Query(ge=0, le=LAST_PAGE)] = 0
) -> AccountsPage:
    return await _page(sort, page, None, admin.accounts)


@router.post("/accounts")
async def find_accounts(_owner: TheOwner, request: Request) -> AccountsPage:
    """The email is in the body, so that it stays out of every log."""
    sent = await sent_as(Search, request)
    try:
        return await _page("newest", sent.page, sent.email, partial(admin.with_email, sent.email))
    except store.Missing:
        raise NOT_READY from None


@router.get("/accounts/{user_id}")
async def read_account(
    _owner: TheOwner, user_id: Annotated[int, Path(ge=1, le=2**53)]
) -> OneAccount:
    """How much one account uses, and nothing of what is in its space."""
    try:
        found, closed, spent, reached, _ = await asyncio.gather(
            admin.one(user_id),
            admin.deactivated_among([user_id]),
            costs.read(user_id),
            store.limits_reached(user_id),
            budget.fresh(),
        )
    except store.Missing:
        raise NOT_READY from None
    if found is None:
        raise HTTPException(404, "Not Found")
    return OneAccount(
        **_shown(found, closed) | {"rupees": spent["rupees_lately"]},
        calls_month=found.calls_month,
        limits_reached=reached,
        costs=costs_page.Costs(**costs_page.view(spent)),
    )


@router.put("/accounts/{user_id}/deactivated", status_code=204)
async def deactivate(
    owner: TheOwner, user_id: Annotated[int, Path(ge=1, le=2**53)], request: Request
) -> None:
    """It then reaches nobody, and deletes nothing. `core/deactivated.py` says what goes on. Never for
    an admin, who could then not undo it."""
    sent = await sent_as(Deactivated, request)
    user = await store.find_user_by_id(user_id)
    if user is None or not user.auth_user_id:
        raise HTTPException(404, "Not Found")
    if user.is_owner:
        raise HTTPException(409, "admin")
    if user.is_deactivated is sent.deactivated:
        return
    old, new = ("yes" if each else "no" for each in (user.is_deactivated, sent.deactivated))
    values = {"deactivated_at": store._now() if sent.deactivated else None}
    async with admin.written_down(owner.id, DEACTIVATED, old, new, [user_id]):
        await store.change_user(user_id, **values)


# --- who changed what


@router.get("/log")
async def read_log(_owner: TheOwner) -> list[ChangeView]:
    try:
        changes = await admin.newest_changes()
    except store.Missing:
        return []

    def about_a_line(one: admin.Change) -> bool:
        return one.what.removeprefix(admin.FAILED).startswith(admin.LINE)

    def ids(one: admin.Change) -> list[int | None]:
        values = (one.old_value, one.new_value) if about_a_line(one) else ()
        return [one.by_user, one.about_user, *(value and int(value) for value in values)]

    there = await admin.by_id(each for one in changes for each in ids(one) if each)

    def called(user_id: int | str | None) -> str | None:
        account = there.get(int(user_id)) if user_id else None
        return account and (account.email or account.name)

    return [
        ChangeView(
            at=one.at,
            by=called(one.by_user),
            what=one.what,
            about=called(one.about_user)
            if one.what.endswith((PHONE_ACCESS, DEACTIVATED))
            else None,
            old=called(one.old_value) if about_a_line(one) else one.old_value,
            new=called(one.new_value) if about_a_line(one) else one.new_value,
        )
        for one in changes
    ]


@router.api_route(
    "{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
)
async def nothing_else(rest: str) -> None:
    """The last one here. "Method not allowed" would tell that there is something."""
    raise HTTPException(404, "Not Found")
