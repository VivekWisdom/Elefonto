"""Every feature, what it is and how to try it by hand, for the owner on the admin page.

The entries are in `features.json`. Whoever adds or changes something that people can use adds or
changes its entry there, in the same commit: `web/lib/test-page.test.ts` fails for a page, a switch, a
section of a main screen or a label that doesn't fit. One thing that people can do is one entry. The repo is public, so never a password, a number, a real name or a private
link in it. [Square brackets] are words on the screen, exactly as they stand there, and {app} is the
app's name.

Not on the live site: the steps make calls, and those belong on the test site.
"""

import json
import os
from datetime import date
from functools import cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import switches
from ..config import app_name
from ..switches import Feature
from .access import TheOwner
from .health import is_there

router = APIRouter(prefix="/api/admin")

FILE = Path(__file__).parent.parent / "features.json"
OF_SWITCHES = frozenset(Feature)


# The parts of the app, in the order of the page.
Part = Literal[
    "people", "calls", "ai", "phones", "messages", "week", "kept", "safety", "space", "new", "owner"
]


class Check(BaseModel, extra="forbid"):
    """One thing to try, and what has to happen then."""

    do: str
    then: str


class Left(Check):
    """What only a person can try, and nobody has yet. It goes once the owner says how it went."""

    turn: int  # its place among all of them, over every feature


class Entry(BaseModel, extra="forbid"):
    id: str  # also the end of its address
    part: Part
    title: str
    what: str  # it does, in one sentence
    since: date  # it went in, or was last changed in a way that needs a new try
    pr: int | None = None  # the pull request that brought it
    needs: list[str] = []  # settings of the server without which it is off
    # While it is off. setting: only a setting of ours. app: also a new Android app. outside: an
    # account, a number or an agent somewhere else.
    waits_for: Literal["setting", "app", "outside"] | None = None
    missing: str | None = None  # what that is, in short
    bring: str | None = None  # beside a browser with a space in it
    careful: str | None = None
    start: str | None = None  # where to begin
    steps: list[str]
    good: list[str]  # what has to happen
    # What goes wrong most easily: nobody picks up, two at once, in the middle of a call. Whatever stops
    # calls for good comes last.
    thorough: list[Check] = []
    left: list[Left] = []
    # Folders in `web/app` (those in `(app)` too), switches, and the sections of the main screens by the
    # name of their component.
    covers: list[str] = []


class Shown(BaseModel):
    """`on` goes by the settings of the website. The AI in calls has its own."""

    id: str
    part: Part
    title: str
    what: str
    since: date
    pr: int | None
    on: bool
    waits_for: Literal["setting", "app", "outside"] | None
    missing: str | None
    switched_off: list[Feature]  # on the admin page
    bring: str | None
    careful: str | None
    start: str | None
    steps: list[str]
    good: list[str]
    thorough: list[Check]
    left: list[Left]


class Page(BaseModel):
    features: list[Shown]  # in the order of the file


def is_shown() -> bool:
    return os.environ.get("VERCEL_ENV") != "production"


@cache
def entries() -> tuple[Entry, ...]:
    found = json.loads(FILE.read_text(encoding="utf-8").replace("{app}", app_name()))
    return tuple(Entry.model_validate(one) for one in found)


def _shown(one: Entry) -> Shown:
    off = [Feature(name) for name in one.covers if name in OF_SWITCHES]
    return Shown(
        on=all(is_there(name) for name in one.needs),
        switched_off=[each for each in off if not switches.allows(each)],
        **one.model_dump(exclude={"needs", "covers"}),
    )


@router.get("/testing")
async def read_steps(_owner: TheOwner) -> Page:
    if not is_shown():
        raise HTTPException(404, "Not Found")
    return Page(features=[_shown(one) for one in entries()])
