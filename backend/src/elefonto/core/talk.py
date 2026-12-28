"""A conversation with the elephant: what a sentence means after the one before. No network here.

Off unless TELL_TALKS=1, and then the form has a few keys more. "No, make it seven" changes the
reminder he just saved, "undo that" takes the last thing back, two things in one sentence are looked at
one by one, and a reminder that is there already can be moved or taken away. Only a plain correction of
what he just did needs no press, and it can be undone as well.
"""

import difflib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from . import certain, incoming, which_day
from .at_once import _ASKS, _CLOCK, _HOURS, _TODAY, _TOMORROW, _WEEKDAYS, FIRST_HOUR, _any, _plain
from .language import Language
from .reminders import Reminder, am_or_pm
from .tell import Outcome, Task, Understood, _read


class Follows(StrEnum):
    """What stood on the screen when they spoke."""

    DONE = "done"  # he had just done something, and said so
    FORM = "form"  # a reminder that isn't saved yet: "What time?"


# --- the form

TASKS = """\
    // "move" = change the day or time of a reminder they already have ("Nani's reminder", "the reminder \
for Nani"), or only say another day or time: "no, make it seven"
    // "drop" = undo or cancel what was just done, or take away a reminder they already have
"""
SECOND_KEYS = ["task", "page", "name", "person", "date", "time", "part_of_day", "repeat", "note"]
SECOND = f"""\
  "first_words": string | null,  // only if "several" is true: the words for the first thing, exactly \
as they said them
  "second_words": string | null, // the same for the second thing
  "second": object | null,       // only if "several" is true: the keys {", ".join(SECOND_KEYS)} for \
the second thing. Then every other key here is about the first thing only. null if there are three \
things or more
"""


# --- two things in one sentence

# What may stand between the two. Any other word that belongs to neither may matter.
_BETWEEN = certain.composed(
    """
    , ; . । ! and then also plus after that please aur phir
    और फिर उसके बाद भी आणि मग नंतर আর এবং তারপর তারপরে அப்புறம் பிறகு மற்றும் அதுக்கப்புறம்
    మరియు తర్వాత ఇంకా ఆ ಮತ್ತು ಆಮೇಲೆ ನಂತರ പിന്നെ എന്നിട്ട് അതുകഴിഞ്ഞ് અને પછી ਅਤੇ ਤੇ ਫਿਰ ଏବଂ ଆଉ ତାପରେ
    """
)


@dataclass(frozen=True)
class Part:
    form: str
    said: str
    heard: str


def _words(text: str) -> list[re.Match[str]]:
    return list(re.finditer(r"[^\s,;.।!?]+|[,;.।!?]", text))


def _place(part: str, words: Sequence[str], start: int) -> tuple[int, int] | None:
    """Where these words stand in the sentence, one after the other."""
    wanted = [certain.as_written(one.group()) for one in _words(part)]
    while wanted and wanted[-1] in _BETWEEN:
        wanted.pop()
    size = len(wanted)
    for at in range(start, len(words) - size + 1) if size else ():
        if words[at : at + size] == wanted:
            return at, at + size
    return None


def _cut(text: str, first: int, last: int) -> str:
    words = _words(text)
    return text[words[first].start() : words[last - 1].end()]


def two_parts(form: str | None, said: str, heard: str) -> tuple[Part, Part] | None:
    """Each with its own form and its own words, so that each is judged as a sentence of its own.
    None if they can't be told apart beyond doubt."""
    row = _read(form)
    texts = (row.get("first_words"), row.get("second_words"))
    second = row.get("second")
    if not isinstance(second, dict) or not all(isinstance(text, str) for text in texts):
        return None
    words = [certain.as_written(one.group()) for one in _words(said)]
    one = _place(texts[0], words, 0)
    two = one and _place(texts[1], words, one[1])
    if not one or not two:
        return None
    rest = words[: one[0]] + words[one[1] : two[0]] + words[two[1] :]
    if not set(rest) <= _BETWEEN:
        return None
    forms = (
        row | {"several": False},
        {key: second.get(key) for key in SECOND_KEYS} | {"several": False},
    )
    # As it was heard, names are spelled in another way. Where it can't be cut at the same place, both
    # keep all of it: then neither names one person beyond doubt, and he asks.
    halves = _same_cut(words, one, two, heard) if heard else ("", "")
    first, last = (
        Part(json.dumps(each, ensure_ascii=False), _cut(said, *place), half)
        for each, place, half in zip(forms, (one, two), halves, strict=True)
    )
    return first, last


def _same_cut(
    words: Sequence[str], one: tuple[int, int], two: tuple[int, int], heard: str
) -> tuple[str, str]:
    there = [certain.as_written(found.group()) for found in _words(heard)]
    same = difflib.SequenceMatcher(None, words, there, autojunk=False).get_matching_blocks()

    def at(place: int) -> int | None:
        found = (b + place - a for a, b, size in same if a <= place < a + size)
        return next(found, None)

    begins, ends = at(two[0]), at(one[1] - 1)
    if begins is None and ends is None:
        return heard, heard
    begins = ends + 1 + two[0] - one[1] if begins is None else begins
    ends = begins - (two[0] - one[1]) if ends is None else ends + 1
    if not 0 < ends <= begins < len(there) or not set(there[ends:begins]) <= _BETWEEN:
        return heard, heard
    return _cut(heard, 0, ends), _cut(heard, begins, len(there))


_NOTHING = (Outcome.MISSED, Outcome.NOT_HERE, Outcome.ONE_THING)


def belong_together(first: Understood, second: Understood) -> bool:
    """ "Remind me to call Mammi at six and ask Nani about her knee": the second half has no time of its
    own, so it may be part of the first. And of two calls only one can be made: he asks which."""
    if first.task is Task.CALL and second.task is Task.CALL:
        return True
    timed = second.task is Task.REMIND and second.person and second.draft and second.draft.at_time
    loose = second.task in (Task.REMIND, Task.MOVE) and not timed
    return first.task is Task.REMIND and (loose or second.outcome in _NOTHING)


def are_two(*found: Understood) -> bool:
    """Whether he can do something with each. Otherwise he says "one thing at a time". "Undo that" is
    never one of two: it wouldn't be clear what it takes back."""
    return not any(
        one.outcome in _NOTHING or (one.task is Task.DROP and not one.person) for one in found
    )


def as_one(form: str | None) -> str:
    return json.dumps(_read(form) | {"several": False}, ensure_ascii=False)


def in_order(found: Sequence) -> list:
    """A call comes last: its yes opens another page, and the other thing would be lost."""
    late = {Task.SUGGEST: 1, Task.CALL: 2}  # a suggestion is asked about in the same way
    return sorted(found, key=lambda one: late.get(one.found.task, 0))


# --- which reminder, and what becomes of it


def is_about_the_last(found: Understood, follows: Follows | None) -> Understood:
    """ "Call her at seven instead" sounds like a new reminder. Beside one, without a name, it isn't."""
    nobody = found.person is None and not found.could_be and found.word is None
    new = found.task is Task.REMIND and found.outcome in (Outcome.CARD, Outcome.WHO) and nobody
    if follows and new and found.draft and (found.draft.on_date or found.draft.at_time):
        return replace(found, outcome=Outcome.CARD, task=Task.MOVE)
    return found


def which(
    found: Understood, coming: Sequence[tuple[Reminder, date]], last_id: int | None
) -> tuple[Reminder, date] | None:
    """`coming` are the user's own that are still ahead, with their next day. The one he just saved
    comes first. Otherwise there has to be only one it can be."""
    fits = [one for one in coming if not found.person or one[0].person_id == found.person.id]
    last = [one for one in fits if one[0].id == last_id]
    return next(iter(last or (fits if len(fits) == 1 else ())), None)


def said_day(found: Understood, form: str | None, texts: Sequence[str]) -> date | None:
    """For a new reminder, "at seven" alone means the next seven o'clock. Here it says no day."""
    named = isinstance(_read(form).get("date"), str) or any(map(which_day.weekdays_in, texts))
    return found.draft.on_date if found.draft and named else None


def new_time(
    found: Understood, form: str | None, texts: Sequence[str], old: time | None
) -> time | None:
    """ "Make it seven" after six in the evening is seven in the evening, unless they said which."""
    said = found.draft and found.draft.at_time
    if said is None or old is None or _read(form).get("part_of_day"):
        return said or old
    words = {certain.as_written(word) for text in texts for word in certain.tokens(text)}
    # "7am", "7:30pm", and "19:00" by its hour.
    words |= am_or_pm(texts)
    words |= {part for word in words for part in re.findall(r"\d+|[ap]m$", word)}
    on_24 = any(int(word) > 12 for word in words if word.isdecimal() and int(word) == said.hour)
    if words & _HOURS.keys() or on_24:
        return said
    same_half = said.replace(hour=said.hour % 12 + (12 if old.hour >= 12 else 0))
    return said if same_half.hour < 7 else same_half  # after ten in the morning, two is 2 PM


# --- without a press


@dataclass(frozen=True)
class _Corrects:
    no: str  # only as the first word: "not at seven" is something else
    beside: str  # "make it", "change it to"
    undo: str  # each of these alone takes the last thing back


_CORRECTS = {
    Language.ENGLISH: _Corrects(
        no="no nope sorry actually",
        beside="make it that to at on change move set instead o clock in the please",
        undo="undo|undo it|undo that|take it back|take that back|cancel it|cancel that|forget it",
    ),
    Language.HINDI: _Corrects(
        no="नहीं ना सॉरी",
        beside="कर दो दीजिए दीजिएगा करो कीजिए बदल बदलो बदलकर इसे उसे रख रखो रखिए को में पर",
        undo="वापस ले लो|वापस ले लीजिए|वापस लो|रद्द कर दो|रद्द करो|रद्द कर दीजिए|कैंसल कर दो"
        "|कैंसिल कर दो|कैंसल करो|इसे हटा दो|रहने दो|रहने दीजिए",
    ),
    Language.MARATHI: _Corrects(
        no="नाही नको सॉरी",
        beside="कर करा करून दे द्या बदल बदला ते त्याला ठेव ठेवा",
        undo="परत घे|परत घ्या|मागे घे|मागे घ्या|रद्द कर|रद्द करा|कॅन्सल कर|कॅन्सल करा|राहू दे|राहू द्या",
    ),
    Language.BENGALI: _Corrects(
        no="না সরি",
        beside="করে দাও দিন দিও করো করুন ওটা এটা সেটা বদলে রাখো রাখুন",
        undo="বাতিল করো|বাতিল করুন|বাতিল করে দাও|বাতিল করে দিন|ফিরিয়ে নাও|ফিরিয়ে নিন|ক্যানসেল করো",
    ),
    Language.TAMIL: _Corrects(
        no="இல்ல இல்லை சாரி",
        beside="மாத்து மாத்துங்க மாத்திடு மாத்திடுங்க மாற்று மாற்றுங்க அதை பண்ணு பண்ணுங்க வை வைங்க",
        undo="ரத்து பண்ணு|ரத்து பண்ணுங்க|ரத்து செய்|ரத்து செய்யுங்க|கேன்சல் பண்ணு|கேன்சல் பண்ணுங்க"
        "|திரும்ப எடு|திரும்ப எடுங்க",
    ),
    Language.TELUGU: _Corrects(
        no="కాదు లేదు సారీ",
        beside="మార్చు మార్చండి చేయి చేయండి చెయ్యి చెయ్యండి దాన్ని పెట్టు పెట్టండి",
        undo="రద్దు చేయి|రద్దు చెయ్యి|రద్దు చేయండి|రద్దు చెయ్యండి|క్యాన్సిల్ చేయి|క్యాన్సిల్ చేయండి|వెనక్కి తీసుకో|వెనక్కి తీసుకోండి",
    ),
    Language.KANNADA: _Corrects(
        no="ಇಲ್ಲ ಅಲ್ಲ ಸಾರಿ",
        beside="ಬದಲಿಸು ಬದಲಿಸಿ ಬದಲಾಯಿಸು ಬದಲಾಯಿಸಿ ಮಾಡು ಮಾಡಿ ಅದನ್ನು ಇಡು ಇಡಿ",
        undo="ರದ್ದು ಮಾಡು|ರದ್ದು ಮಾಡಿ|ಕ್ಯಾನ್ಸಲ್ ಮಾಡು|ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ|ಹಿಂತೆಗೆದುಕೊಳ್ಳಿ",
    ),
    Language.MALAYALAM: _Corrects(
        no="അല്ല ഇല്ല സോറി",
        beside="ആക്കൂ ആക്കണം ആക്കിക്കോളൂ മാറ്റൂ മാറ്റണം അത്",
        undo="റദ്ദാക്കൂ|റദ്ദാക്കണം|അത് റദ്ദാക്കൂ|തിരിച്ചെടുക്കൂ|ക്യാൻസൽ ചെയ്യൂ",
    ),
    Language.GUJARATI: _Corrects(
        no="ના નહીં સૉરી",
        beside="કરો કર કરી દો દે બદલો બદલી તેને એને રાખો રાખ",
        undo="રદ કરો|રદ કર|રદ કરી દો|કેન્સલ કરો|કેન્સલ કર|પાછું લો|પાછું લઈ લો",
    ),
    Language.PUNJABI: _Corrects(
        no="ਨਹੀਂ ਨਾ ਸੌਰੀ",
        beside="ਕਰ ਦਿਓ ਦੇ ਕਰੋ ਬਦਲ ਬਦਲੋ ਇਸਨੂੰ ਉਸਨੂੰ ਇਹਨੂੰ ਰੱਖ ਰੱਖੋ",
        undo="ਰੱਦ ਕਰੋ|ਰੱਦ ਕਰ ਦਿਓ|ਵਾਪਸ ਲੈ ਲਓ|ਵਾਪਸ ਲਓ|ਕੈਂਸਲ ਕਰੋ|ਕੈਂਸਲ ਕਰ ਦਿਓ|ਰਹਿਣ ਦਿਓ",
    ),
    Language.ODIA: _Corrects(
        no="ନା ନାହିଁ ସରି",
        beside="କର କରନ୍ତୁ କରିଦିଅ କରିଦିଅନ୍ତୁ ବଦଳାଅ ବଦଳାନ୍ତୁ ତାକୁ ରଖ ରଖନ୍ତୁ",
        undo="ବାତିଲ କର|ବାତିଲ କରନ୍ତୁ|ବାତିଲ କରିଦିଅ|କ୍ୟାନ୍ସଲ କର|କ୍ୟାନ୍ସଲ କରନ୍ତୁ|ଫେରାଇ ନିଅ|ଫେରାଇ ନିଅନ୍ତୁ",
    ),
}


_HOURS_IN_ENGLISH = "one two three four five six seven eight nine ten eleven twelve"
_IN_ENGLISH = {word: str(hour) for hour, word in enumerate(_HOURS_IN_ENGLISH.split(), 1)}


def _plainly(text: str) -> list[tuple[Language, list[str]]]:
    """The words without a "no" in front, in each language they may be in. Empty for a question."""
    language = incoming.language_of(text, Language.HINDI)
    both = {language, Language.MARATHI if language is Language.HINDI else language}
    found = []
    for one in both:
        words = (_plain(text.replace(",", " "), None, one) or "").split()
        if one is Language.ENGLISH:  # the other languages have their hours before "o'clock"
            words = [_IN_ENGLISH.get(word, word) for word in words]
        if words and words[0] in certain.composed(_CORRECTS[one].no):
            words = words[1:]
        if words:
            found.append((one, words))
    return found


def takes_back(texts: Sequence[str]) -> bool:
    """Only "undo that" and the like, and nothing else."""

    def is_undo(text: str) -> bool:
        return any(
            " ".join(words)
            in {certain.as_written(one) for one in _CORRECTS[language].undo.split("|")}
            for language, words in _plainly(text)
        )

    said = [text for text in texts if text]
    return bool(said) and all(map(is_undo, said))


def _corrects(text: str, old: datetime, new: datetime, now: datetime) -> bool:
    return any(_means(language, words, old, new, now) for language, words in _plainly(text))


def _means(
    language: Language, words: list[str], old: datetime, new: datetime, now: datetime
) -> bool:
    """Whether these words name this new day or time, and nothing else is said."""
    days = [word for word in words if word in _TODAY | _TOMORROW | _WEEKDAYS]
    # "6 pm" and "6pm", and in some languages "o'clock" stands on the number.
    split = " ".join(words)
    if language is Language.ENGLISH:
        o_clock, after = set(), set()
        split = re.sub(r"\b([ap]) m\b", r"\1m", re.sub(r"(?<=\d)(?=[ap] ?m\b)", " ", split))
    else:
        asks = _ASKS[language]
        o_clock, after = (
            {word for each in certain.as_written(some).split("|") for word in each.split()}
            for some in (asks.o_clock, asks.after_day)
        )
        split = re.sub(rf"(?<=\d)(?=(?:{_any(o_clock)})(?!\S))", " ", split)
    rest = split.split()
    clocks = [word for word in rest if re.fullmatch(_CLOCK, word)]
    parts = [word for word in rest if word in _HOURS]
    known = (
        {*days, *clocks, *parts} | o_clock | after | certain.composed(_CORRECTS[language].beside)
    )
    if not set(rest) <= known or len(days) > 1 or len(clocks) > 1 or not (days or clocks):
        return False
    if parts and not clocks:
        return False  # "in the evening": which hour, he only guessed

    ahead = (new.date() - now.date()).days
    if not days:
        right_day = new.date() == old.date()
    elif days[0] in _TODAY:
        right_day = ahead == 0
    elif days[0] in _TOMORROW:
        right_day = ahead == 1
    else:
        right_day = which_day.weekdays_in(days[0]) == {new.weekday()} and 0 < ahead < 7
    if not clocks:
        return right_day and new.time() == old.time()
    hour, _, minute = clocks[0].partition("h")
    if int(minute or 0) != new.minute or int(hour) > 23:
        return False
    if int(hour) > 12:
        return right_day and int(hour) == new.hour
    half = all(new.hour in _HOURS[one] for one in parts)
    if not parts:
        half = new.hour // 12 == old.hour // 12  # "make it seven" stays in the evening
    return right_day and half and int(hour) % 12 == new.hour % 12


def may_move(
    texts: Sequence[str], old: Reminder, on_date: date, at_time: time | None, now: datetime
) -> bool:
    """Only the reminder he has just saved, which has one day and a time. That is up to the caller."""
    said = [text for text in texts if text]
    if not said or old.repeat or not old.at_time or not at_time:
        return False
    was = datetime.combine(old.on_date, old.at_time, now.tzinfo)
    new = datetime.combine(on_date, at_time, now.tzinfo)
    if new == was or new <= now + timedelta(minutes=1) or min(at_time.hour, now.hour) < FIRST_HOUR:
        return False
    return all(_corrects(text, was, new, now) for text in said)
