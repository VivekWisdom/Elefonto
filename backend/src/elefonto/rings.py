"""Reaches the user's own phones: a ring for a call from another account or when someone may need
help, and plain lines: someone they invited is ready to talk, wrote to them, or is on the phone
line now."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from . import push, store
from .config import app_name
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

# With texts, as `texts.ready` there.
READY_TO_WRITE = {
    Language.HINDI: "बात के लिए तैयार। अब आप एक-दूसरे को कॉल कर सकते हैं और लिख सकते हैं।",
    Language.ENGLISH: "Ready to talk. You can call and write to each other now.",
    Language.BENGALI: "কথা বলার জন্য তৈরি। এখন আপনারা একে অপরকে কল করতে আর লিখতে পারেন।",
    Language.TAMIL: "பேசத் தயார். இப்போ நீங்க ஒருத்தரை ஒருத்தர் அழைக்கலாம், எழுதலாம்.",
    Language.TELUGU: "మాట్లాడటానికి సిద్ధం. ఇప్పుడు మీరు ఒకరికొకరు కాల్ చేసుకోవచ్చు, రాసుకోవచ్చు.",
    Language.KANNADA: "ಮಾತಾಡಲು ಸಿದ್ಧ. ಈಗ ನೀವು ಒಬ್ಬರಿಗೊಬ್ಬರು ಕರೆ ಮಾಡಬಹುದು, ಬರೆಯಬಹುದು.",
    Language.MALAYALAM: "സംസാരിക്കാൻ തയ്യാർ. ഇപ്പോൾ നിങ്ങൾക്ക് പരസ്പരം വിളിക്കാം, എഴുതാം.",
    Language.MARATHI: "बोलायला तयार. आता तुम्ही एकमेकांना कॉल करू शकता आणि लिहू शकता.",
    Language.GUJARATI: "વાત કરવા તૈયાર. હવે તમે એકબીજાને કૉલ કરી શકો છો અને લખી શકો છો.",
    Language.PUNJABI: "ਗੱਲ ਕਰਨ ਲਈ ਤਿਆਰ। ਹੁਣ ਤੁਸੀਂ ਇੱਕ-ਦੂਜੇ ਨੂੰ ਕਾਲ ਕਰ ਸਕਦੇ ਹੋ ਅਤੇ ਲਿਖ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "କଥା ହେବାକୁ ପ୍ରସ୍ତୁତ। ଏବେ ଆପଣମାନେ ପରସ୍ପରକୁ କଲ୍ କରିପାରିବେ ଓ ଲେଖିପାରିବେ।",
}

# The same as `notify.onLine` and `notify.rang` there.
ON_LINE = {
    Language.HINDI: "वे अभी फ़ोन पर एलेफ़ोंटो AI से बात कर रहे हैं।",
    Language.ENGLISH: f"They’re on the phone with {app_name()} AI now.",
    Language.BENGALI: "উনি এখন ফোনে এলেফোন্টো AI-এর সঙ্গে কথা বলছেন।",
    Language.TAMIL: "அவங்க இப்போ ஃபோன்ல எலெஃபோன்டோ AI-கிட்ட பேசிட்டிருக்காங்க.",
    Language.TELUGU: "వాళ్ళు ఇప్పుడు ఫోన్‌లో ఎలెఫోంటో AIతో మాట్లాడుతున్నారు.",
    Language.KANNADA: "ಅವರು ಈಗ ಫೋನ್‌ನಲ್ಲಿ ಎಲೆಫೋಂಟೋ AI ಜೊತೆ ಮಾತನಾಡುತ್ತಿದ್ದಾರೆ.",
    Language.MALAYALAM: "അവർ ഇപ്പോൾ ഫോണിൽ എലെഫോന്റോ AI-യോട് സംസാരിക്കുന്നു.",
    Language.MARATHI: "ते आत्ता फोनवर एलिफोंटो AI शी बोलत आहेत.",
    Language.GUJARATI: "તેઓ અત્યારે ફોન પર એલેફોન્ટો AI સાથે વાત કરે છે.",
    Language.PUNJABI: "ਉਹ ਹੁਣ ਫ਼ੋਨ ਉੱਤੇ ਏਲੇਫ਼ੋਂਟੋ AI ਨਾਲ ਗੱਲ ਕਰ ਰਹੇ ਹਨ।",
    Language.ODIA: "ସେ ଏବେ ଫୋନରେ ଏଲେଫୋଣ୍ଟୋ AI ସହ କଥା ହେଉଛନ୍ତି।",
}
RANG = {
    Language.HINDI: "उन्होंने आपको फ़ोन किया था। एलेफ़ोंटो AI ने बात की।",
    Language.ENGLISH: f"They rang you, and {app_name()} AI answered.",
    Language.BENGALI: "উনি আপনাকে ফোন করেছিলেন। এলেফোন্টো AI কথা বলেছে।",
    Language.TAMIL: "அவங்க உங்களுக்கு போன் பண்ணாங்க. எலெஃபோன்டோ AI பேசுச்சு.",
    Language.TELUGU: "వాళ్ళు మీకు ఫోన్ చేశారు. ఎలెఫోంటో AI మాట్లాడింది.",
    Language.KANNADA: "ಅವರು ನಿಮಗೆ ಫೋನ್ ಮಾಡಿದ್ದರು. ಎಲೆಫೋಂಟೋ AI ಮಾತಾಡಿತು.",
    Language.MALAYALAM: "അവർ നിങ്ങളെ വിളിച്ചിരുന്നു. എലെഫോന്റോ AI സംസാരിച്ചു.",
    Language.MARATHI: "त्यांनी तुम्हाला फोन केला होता. एलिफोंटो AI ने उत्तर दिलं.",
    Language.GUJARATI: "એમણે તમને ફોન કર્યો હતો. એલેફોન્ટો AI એ વાત કરી.",
    Language.PUNJABI: "ਉਹਨਾਂ ਨੇ ਤੁਹਾਨੂੰ ਫ਼ੋਨ ਕੀਤਾ ਸੀ। ਏਲੇਫ਼ੋਂਟੋ AI ਨੇ ਗੱਲ ਕੀਤੀ।",
    Language.ODIA: "ସେ ଆପଣଙ୍କୁ ଫୋନ୍ କରିଥିଲେ। ଏଲେଫୋଣ୍ଟୋ AI କଥା ହେଲା।",
}
# The same as `notify.wrote` there.
WROTE = {
    Language.HINDI: "आपके लिए नया संदेश।",
    Language.ENGLISH: "A new message for you.",
    Language.BENGALI: "আপনার জন্য নতুন মেসেজ।",
    Language.TAMIL: "உங்களுக்கு ஒரு புதிய செய்தி.",
    Language.TELUGU: "మీకు కొత్త సందేశం.",
    Language.KANNADA: "ನಿಮಗೆ ಹೊಸ ಸಂದೇಶ.",
    Language.MALAYALAM: "നിങ്ങൾക്ക് ഒരു പുതിയ സന്ദേശം.",
    Language.MARATHI: "तुमच्यासाठी नवीन निरोप.",
    Language.GUJARATI: "તમારા માટે નવો સંદેશો.",
    Language.PUNJABI: "ਤੁਹਾਡੇ ਲਈ ਨਵਾਂ ਸੁਨੇਹਾ।",
    Language.ODIA: "ଆପଣଙ୍କ ପାଇଁ ନୂଆ ବାର୍ତ୍ତା।",
}

# The same as `notify.timed` and `notify.notReached` there. The second never says why.
TIMED = {
    Language.HINDI: "थोड़ी देर में इन्हें एलेफ़ोंटो AI का फ़ोन जाएगा। रोकना हो, तो खोलिए।",
    Language.ENGLISH: f"{app_name()} AI rings them soon. Open this to skip it.",
    Language.BENGALI: "একটু পরে এলেফোন্টো AI ওঁকে ফোন করবে। থামাতে চাইলে খুলুন।",
    Language.TAMIL: "கொஞ்ச நேரத்துல எலெஃபோன்டோ AI அவங்களுக்கு போன் பண்ணும். வேண்டாம்னா திறங்க.",
    Language.TELUGU: "కాసేపట్లో ఎలెఫోంటో AI వాళ్ళకు ఫోన్ చేస్తుంది. వద్దనుకుంటే తెరవండి.",
    Language.KANNADA: "ಸ್ವಲ್ಪ ಹೊತ್ತಲ್ಲಿ ಎಲೆಫೋಂಟೋ AI ಅವರಿಗೆ ಫೋನ್ ಮಾಡುತ್ತೆ. ಬೇಡವಾದರೆ ತೆರೆಯಿರಿ.",
    Language.MALAYALAM: "കുറച്ചു കഴിഞ്ഞ് എലെഫോന്റോ AI അവരെ വിളിക്കും. വേണ്ടെങ്കിൽ തുറക്കൂ.",
    Language.MARATHI: "थोड्या वेळात एलिफोंटो AI त्यांना फोन करेल. नको असेल, तर उघडा.",
    Language.GUJARATI: "થોડી વારમાં એલેફોન્ટો AI એમને ફોન કરશે. ન જોઈએ, તો ખોલો.",
    Language.PUNJABI: "ਥੋੜ੍ਹੀ ਦੇਰ ਵਿੱਚ ਉਹਨਾਂ ਨੂੰ ਏਲੇਫ਼ੋਂਟੋ AI ਦਾ ਫ਼ੋਨ ਜਾਵੇਗਾ। ਰੋਕਣਾ ਹੋਵੇ, ਤਾਂ ਖੋਲ੍ਹੋ।",
    Language.ODIA: "ଅଳ୍ପ ସମୟ ପରେ ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କୁ ଫୋନ୍ କରିବ। ନ ଚାହିଁଲେ ଖୋଲନ୍ତୁ।",
}
NOT_REACHED = {
    Language.HINDI: "एलेफ़ोंटो AI की इनसे बात नहीं हुई। आप ख़ुद फ़ोन कर सकते हैं।",
    Language.ENGLISH: f"{app_name()} AI didn’t get to talk to them. You can call them yourself.",
    Language.BENGALI: "এলেফোন্টো AI-এর সঙ্গে ওঁর কথা হয়নি। আপনি নিজে ফোন করতে পারেন।",
    Language.TAMIL: "எலெஃபோன்டோ AI-ஆல அவங்ககிட்ட பேச முடியல. நீங்களே போன் பண்ணலாம்.",
    Language.TELUGU: "ఎలెఫోంటో AI వాళ్ళతో మాట్లాడలేకపోయింది. మీరే ఫోన్ చేయవచ్చు.",
    Language.KANNADA: "ಎಲೆಫೋಂಟೋ AI ಗೆ ಅವರ ಜೊತೆ ಮಾತಾಡಲು ಆಗಲಿಲ್ಲ. ನೀವೇ ಫೋನ್ ಮಾಡಬಹುದು.",
    Language.MALAYALAM: "എലെഫോന്റോ AI-ക്ക് അവരോട് സംസാരിക്കാൻ പറ്റിയില്ല. നിങ്ങൾക്ക് നേരിട്ട് വിളിക്കാം.",
    Language.MARATHI: "एलिफोंटो AI चं त्यांच्याशी बोलणं झालं नाही. तुम्ही स्वतः फोन करू शकता.",
    Language.GUJARATI: "એલેફોન્ટો AI ની એમની સાથે વાત ન થઈ. તમે પોતે ફોન કરી શકો છો.",
    Language.PUNJABI: "ਏਲੇਫ਼ੋਂਟੋ AI ਦੀ ਉਹਨਾਂ ਨਾਲ ਗੱਲ ਨਹੀਂ ਹੋਈ। ਤੁਸੀਂ ਆਪ ਫ਼ੋਨ ਕਰ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କ ସହ କଥା ହୋଇପାରିଲା ନାହିଁ। ଆପଣ ନିଜେ ଫୋନ୍ କରିପାରିବେ।",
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


async def say_ready(user: store.User, person: Person, *, texts: bool = False) -> bool:
    """Someone accepted the user's invitation. `texts`: the two can write to each other too."""
    text = (READY_TO_WRITE if texts else READY)[Language(user.language)]
    return await _show(user, push.Notice(person.name, text, opens=f"/people/{person.id}"))


async def say_wrote(user: store.User, person: Person) -> bool:
    """Another account wrote to the user. A later one takes the place of the line before."""
    text, page = WROTE[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, f"wrote:{person.id}", opens=page))


async def say_on_line(
    user: store.User, person: Person, live_id: UUID, about: str, waits: int
) -> bool:
    """Someone on their list is on the phone line. After `waits` seconds it is no news any more."""
    text, page = ON_LINE[Language(user.language)], f"/live#{live_id}"
    return await _show(user, push.Notice(person.name, text, about, waits, urgent=True, opens=page))


async def say_rang(user: store.User, person: Person, about: str) -> bool:
    """That call is over: takes the place of `say_on_line` on the screen."""
    text, page = RANG[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, opens=page))


async def say_timed(user: store.User, person: Person, about: str, waits: int) -> bool:
    """The AI rings them soon, as the user set it. After `waits` seconds it is no news any more."""
    text, page = TIMED[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, waits, urgent=True, opens=page))


async def say_not_reached(user: store.User, person: Person, about: str) -> bool:
    text, page = NOT_REACHED[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, opens=page))


async def _show(user: store.User, notice: push.Notice) -> bool:
    """A line on the user's Android phones, never a ring. Says only who and what happened. Whether at
    least one phone was sent it. Never raises."""
    if not push.services():
        return False
    try:
        every = await own_phones.phones_of(user.id)
        phones = [one for one in every if one.platform == push.Platform.ANDROID]
        if not phones:
            return False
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
