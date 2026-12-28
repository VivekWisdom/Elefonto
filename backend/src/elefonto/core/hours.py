"""When someone's own phone may ring: the hours they chose, on their own clock. No network here.

Only people with an account can choose. Until they have, their phone may ring at any time, and so may
that of someone without an account: what suits them is noted by the user (`availability`). A phone
that may not ring stays silent, and the caller is offered the AI instead.
"""

from datetime import datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, ValidationError

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class Span(BaseModel, extra="forbid", frozen=True):
    """If it ends at or before it starts, it goes on into the next day. 00:00 to 00:00 is a whole
    day."""

    start: Clock = Field(alias="from")
    end: Clock = Field(alias="to")

    @property
    def into_next_day(self) -> bool:
        return self.end <= self.start


class RingHours(BaseModel, extra="forbid", frozen=True):
    """One span for each day, or None for a day without calls. All seven have to be said."""

    mon: Span | None
    tue: Span | None
    wed: Span | None
    thu: Span | None
    fri: Span | None
    sat: Span | None
    sun: Span | None

    def on(self, day: datetime) -> Span | None:
        return getattr(self, DAYS[day.weekday()])


def allow(chosen: dict | None, timezone: str, when: datetime) -> bool:
    """Whether the phone of someone with an account may ring at that moment. None: they chose no
    hours, so at any. Hours we can't read allow nothing."""
    if chosen is None:
        return True
    local = when.astimezone(ZoneInfo(timezone))
    try:
        hours = RingHours.model_validate(chosen)
    except ValidationError:
        return False
    clock = f"{local:%H:%M}"
    today, yesterday = hours.on(local), hours.on(local - timedelta(days=1))
    if today and clock >= today.start and (today.into_next_day or clock < today.end):
        return True
    return bool(yesterday and yesterday.into_next_day and clock < yesterday.end)
