"""What stands in a judge's space: made-up people with made-up chats, always labelled as samples.

Only the practice person can be called, and the judge plays them. The others never said yes, because
they don't exist, so `core/rules.py` refuses every way to reach them. No network here.
"""

import hmac
import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .age import AgeGroup
from .language import Language
from .recap import Kind, Mood
from .samples import SampleChat

INDIA = ZoneInfo("Asia/Kolkata")
SHORTEST_PASSWORD = 16
UNTIL = date(2027, 1, 31)  # the last day, unless JUDGES_UNTIL says another


@dataclass(frozen=True)
class Door:
    """The name and password that all judges share, and when their spaces end. For a test user made on
    the admin page, `test_user_id` says which, and the password was checked with its hash."""

    name: str
    password: str
    ends: datetime
    test_user_id: int | None = None

    @property
    def called(self) -> str:
        """They are greeted by the name they signed in with, and can change it in the setup."""
        name = self.name.strip()
        return (name[:1].upper() + name[1:])[:40]

    @property
    def last_day(self) -> date:
        return (self.ends - timedelta(days=1)).date()

    def opens_with(self, name: str, password: str) -> bool:
        same_name = hmac.compare_digest(name.strip().lower().encode(), self.name.lower().encode())
        same_password = hmac.compare_digest(password.strip().encode(), self.password.encode())
        return same_name and same_password


def end_of(last_day: date) -> datetime:
    return datetime.combine(last_day + timedelta(days=1), time(), INDIA)


def door(now: datetime) -> Door | None:
    """None: not set up, a password that could be guessed, or over."""
    name = os.environ.get("JUDGE_NAME") or ""
    password = os.environ.get("JUDGE_PASSWORD") or ""
    if not name or len(password) < SHORTEST_PASSWORD:
        return None
    last = date.fromisoformat(os.environ.get("JUDGES_UNTIL") or UNTIL.isoformat())
    ends = end_of(last)
    return Door(name, password, ends) if now < ends else None


@dataclass(frozen=True)
class SamplePerson:
    name: str
    relation: str
    age_group: AgeGroup
    every_days: int
    talked: tuple[int, ...]  # days ago, the latest first
    timezone: str = "Asia/Kolkata"
    suits: tuple[str, str] = ("18:00", "20:30")  # on their own clock, each day
    language: Language = Language.ENGLISH
    chats: tuple[SampleChat, ...] = ()
    kept: tuple[tuple[int, str], ...] = ()  # days ago, and the line
    letter: tuple[int, str] | None = None


@dataclass(frozen=True)
class SampleReminder:
    name: str
    in_days: int
    at: time
    note: str | None = None
    weekly: bool = False


FAMILY = (
    SamplePerson(
        "Papa",
        "father",
        AgeGroup.OLDER,
        7,
        (4, 11, 18, 25),
        chats=(
            SampleChat(
                6,
                Mood.BRIGHT,
                "Won at chess in the park for the first time in weeks.",
                "Ask who he plays chess with.",
                (
                    (Kind.FACT, "Won at chess in the park for the first time in weeks."),
                    (Kind.PLAN, "Is repairing the old radio this weekend."),
                ),
            ),
            SampleChat(
                2,
                Mood.OKAY,
                "Has been busy with the old radio.",
                "Ask if the old radio plays again.",
                (
                    (Kind.FACT, "The old radio works again, except for one knob."),
                    (Kind.MESSAGE, "Bring the small screwdriver when you come home."),
                ),
            ),
        ),
        kept=((18, "Papa learned to whistle from the milkman."),),
    ),
    SamplePerson(
        "Nani",
        "grandmother",
        AgeGroup.OLDEST,
        5,
        (3, 9, 16, 22),
        language=Language.HINDI,
        chats=(
            SampleChat(
                7,
                Mood.BRIGHT,
                "The parrots came back to the guava tree.",
                "Ask how many parrots there are.",
                (
                    (Kind.FACT, "The parrots came back to the guava tree."),
                    (
                        Kind.STORY,
                        "As a girl, climbed the guava tree to read, so that nobody could find her.",
                    ),
                ),
            ),
            SampleChat(
                1,
                Mood.BRIGHT,
                "Is knitting a red scarf and enjoys it.",
                "Ask who the red scarf is for.",
                (
                    (Kind.FACT, "Is knitting a red scarf."),
                    (Kind.PLAN, "Is making guava jam with the neighbour on Friday."),
                ),
            ),
        ),
        kept=((9, "Nani hid in the guava tree with a book, every afternoon."),),
        letter=(
            16,
            (
                "My dear, the guava tree is full this year, and the parrots take their share before I do. "
                "I have put six guavas aside for you, wrapped in newspaper. Your grandfather used to say "
                "that a tree remembers who climbed it. Come and see if it remembers you. With "
                "love, Nani"
            ),
        ),
    ),
    SamplePerson(
        "Didi",
        "sister",
        AgeGroup.YOUNG,
        7,
        (5, 13, 20),
        timezone="Europe/London",
        suits=("13:00", "16:00"),
        chats=(
            SampleChat(
                3,
                Mood.OKAY,
                "Is settling into a new flat in London.",
                "Ask what the view from the new flat is like.",
                (
                    (Kind.FACT, "Moved into a new flat in London."),
                    (Kind.PLAN, "Is learning to cook Mammi’s dal on Sunday."),
                ),
            ),
        ),
        kept=((13, "Didi still has the kite we made together."),),
    ),
)

FRIENDS = (
    SamplePerson(
        "Ravi",
        "friend",
        AgeGroup.YOUNG,
        14,
        (24,),
        chats=(
            SampleChat(
                8,
                Mood.BRIGHT,
                "Starts a new job at a bookshop.",
                "Ask how the first week at the bookshop went.",
                (
                    (Kind.FACT, "Starts a new job at a bookshop."),
                    (Kind.MESSAGE, "The cricket bat is still at my place."),
                ),
            ),
        ),
        kept=((24, "Ravi laughed about the night we missed the last train."),),
    ),
    SamplePerson("Meera", "friend", AgeGroup.YOUNG, 14, (6, 21)),
    SamplePerson(
        "Arjun",
        "friend",
        AgeGroup.YOUNG,
        21,
        (10,),
        timezone="America/New_York",
        suits=("08:00", "11:00"),
    ),
)

REMINDERS = (
    SampleReminder("Papa", 2, time(19), weekly=True),
    SampleReminder("Ravi", 1, time(18, 30), "Ask about the first week at the bookshop"),
    SampleReminder("Meera", 4, time(20)),
)
