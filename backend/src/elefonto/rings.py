"""Reaches the user's own phones: a ring for a call from another account or when someone may need
help, and a plain line once someone they invited is ready to talk."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from . import push, store
from .core import hours
from .core.language import Language
from .core.rules import Person
from .stores import my_hours, own_phones

logger = logging.getLogger("elefonto.rings")

HELP_RINGS_FOR = timedelta(seconds=30)
HOME = "Asia/Kolkata"  # for someone who never said when their phone may ring

# What the phone shows under the person's name. The same as `notify.ready` in `web/lib/words`.
READY = {
    Language.HINDI: "बात के लिए तैयार। अब आप एक-दूसरे को कॉल कर सकते हैं।",
    Language.ENGLISH: "Ready to talk. You can call each other now.",
    Language.BENGALI: "কথা বলার জন্য তৈরি। এখন আপনারা একে অপরকে কল করতে পারেন।",
    Language.TAMIL: "பேசத் தயார். இப்போ நீங்க ஒருத்தரை ஒருத்தர் அழைக்கலாம்.",
    Language.TELUGU: "మాట్లాడటానికి సిద్ధం. ఇప్పుడు మీరు ఒకరికొకరు కాల్ చేసుకోవచ్చు.",
    Language.KANNADA: "ಮಾತಾಡಲು ಸಿದ್ಧ. ಈಗ ನೀವು ಒಬ್ಬರಿಗೊಬ್ಬರು ಕರೆ ಮಾಡಬಹುದು.",
    Language.MALAYALAM: "സംസാരിക്കാൻ തയ്യാർ. ഇപ്പോൾ നിങ്ങൾക്ക് പരസ്പരം വിളിക്കാം.",
    Language.MARATHI: "बोलायला तयार. आता तुम्ही एकमेकांना कॉल करू शकता.",
    Language.GUJARATI: "વાત કરવા તૈયાર. હવે તમે એકબીજાને કૉલ કરી શકો છો.",
    Language.PUNJABI: "ਗੱਲ ਕਰਨ ਲਈ ਤਿਆਰ। ਹੁਣ ਤੁਸੀਂ ਇੱਕ-ਦੂਜੇ ਨੂੰ ਕਾਲ ਕਰ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "କଥା ହେବାକୁ ପ୍ରସ୍ତୁତ। ଏବେ ଆପଣମାନେ ପରସ୍ପରକୁ କଲ୍ କରିପାରିବେ।",
}


async def ring(user_id: int, call: push.Ring) -> bool:
    """Whether at least one phone was sent it. Never raises: what it is about goes on without."""
    if not push.services():
        return False
    try:
        phones = await own_phones.phones_of(user_id)
        if not phones:
            return False
        answers = await push.send([(one.platform, one.push_token) for one in phones], call)
        await _forget_gone(phones, answers)
    except store.StoreError as error:
        logger.warning("a ring failed (%s)", type(error).__name__)
        return False
    return push.Sent.YES in answers


async def _forget_gone(phones: list[store.Phone], answers: list[push.Sent]) -> None:
    for phone, answer in zip(phones, answers, strict=True):
        if answer is push.Sent.GONE:
            await own_phones.forget_phone(phone.id)


async def say_ready(user: store.User, person: Person) -> bool:
    """Someone accepted the user's invitation: a line on their phone, never a ring. Says only who.
    Whether at least one phone was sent it. Never raises."""
    if not push.services():
        return False
    try:
        every = await own_phones.phones_of(user.id)
        phones = [one for one in every if one.platform == push.Platform.ANDROID]
        if not phones:
            return False
        notice = push.Notice(person.name, READY[Language(user.language)])
        answers = await push.show([one.push_token for one in phones], notice)
        await _forget_gone(phones, answers)
    except store.StoreError as error:
        logger.warning("a notice failed (%s)", type(error).__name__)
        return False
    return push.Sent.YES in answers


async def for_help(user: store.User, person: Person | None, call_id: str) -> bool:
    """Someone may need help: louder than a notification, and at any hour, unless the user switched
    that off. Says only who. Not for a number that isn't on their list, because numbers can be faked
    and a stranger must not be able to wake anyone."""
    if person is None or not push.services():
        return False
    now = datetime.now(UTC)
    try:
        mine = await my_hours.read(user.id)
    except store.StoreError as error:
        logger.warning("no ring for help (%s)", type(error).__name__)
        return False
    if not mine.help_in_quiet and not hours.allow(mine.ring_hours, mine.timezone or HOME, now):
        return False
    call = push.Ring(
        call_id=UUID(call_id),
        user_name=person.name,
        language=user.language,
        expires_at=now + HELP_RINGS_FOR,
        kind="help",
    )
    return await ring(user.id, call)
