"""Fills a judge's space with the people in `core/judges.py`. All of them are samples."""

from datetime import UTC, datetime, time, timedelta

from .. import store
from ..core import judges, week
from ..core.age import STARTS_SLOW
from ..core.judges import INDIA, SamplePerson
from ..core.language import MADE_UP_NAMES, Language
from . import circles

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# On Didi's own clock, which is the evening in India.
AFTERNOONS = week.Free.model_validate(
    {"days": [0, 1, 2, 3, 4, 5, 6], "from": "12:00", "to": "15:00"}
)


async def fill(user: store.User, now: datetime, you: str, test_user_id: int | None = None) -> int:
    """Returns the number of the family's circle. `you`: what they are called until they say another."""
    _, practice = MADE_UP_NAMES[Language.ENGLISH]
    await store.change_user(
        user.id,
        is_judge=True,
        **({"test_user_id": test_user_id} if test_user_id else {}),
        name=you,
        ring_hours={day: {"from": "08:00", "to": "22:00"} for day in DAYS},  # so the week has times
        timezone=str(INDIA),
    )
    played = await store.practice_person(user)
    await store.change_person(played.id, name=practice, language=Language.ENGLISH)
    family = await _add_all(user, judges.FAMILY, now)
    friends = await _add_all(user, judges.FRIENDS, now)
    everyone = family | friends
    today = now.astimezone(INDIA).date()
    for one in judges.REMINDERS:
        day = today + timedelta(days=one.in_days)
        await store.add_reminder(
            person_id=everyone[one.name],
            on_date=day.isoformat(),
            at_time=one.at.isoformat("minutes"),
            timezone=str(INDIA),
            note=one.note,
            repeat="weekly" if one.weekly else None,
        )
    you = week.Caller(week.YOU, you, str(INDIA))
    didi = week.Caller("c1", "Didi", "Europe/London", (AFTERNOONS,), family["Didi"])
    first = await circles.add_circle(
        user.id,
        circles.Circle(0, week.Kind.FAMILY, "Family", (you, didi), tuple(family.values())),
    )
    await circles.add_circle(
        user.id,
        circles.Circle(0, week.Kind.FRIENDS, "College friends", (you,), tuple(friends.values())),
    )
    return first


async def _add_all(
    user: store.User, people: tuple[SamplePerson, ...], now: datetime
) -> dict[str, int]:
    return {one.name: await _add(user, one, now) for one in people}


async def _add(user: store.User, one: SamplePerson, now: datetime) -> int:
    def ago(days: int) -> str:
        """In the evening there, so that it is that day for the user too."""
        day = now.astimezone(INDIA).date() - timedelta(days=days)
        return datetime.combine(day, time(19), INDIA).astimezone(UTC).isoformat()

    slow, (starts, ends) = one.age_group in STARTS_SLOW, one.suits
    person = await store.add_person(
        user.id,
        name=one.name,
        relation=one.relation,
        timezone=one.timezone,
        language=one.language,
        age_group=one.age_group,
        is_adult=True,
        speak_slower=slow,
        wait_longer=slow,
        every_days=one.every_days,
        availability={"usual": [{"days": list(range(7)), "from": starts, "to": ends}]},
        translate_calls=False,
        last_talked_at=ago(one.talked[0]),
        is_sample=True,
    )
    talks = [{"person_id": person.id, "talked_at": ago(days)} for days in one.talked]
    await store._send("POST", "talks", json=talks)
    kept = [
        {"person_id": person.id, "text": text, "is_letter": is_letter, "created_at": ago(days)}
        for is_letter, lines in ((False, one.kept), (True, one.letter and (one.letter,) or ()))
        for days, text in lines
    ]
    if kept:
        await store._send("POST", "moments", json=kept)
    if one.chats:
        await store.add_sample_chats(person.id, one.chats, now)
    return person.id
