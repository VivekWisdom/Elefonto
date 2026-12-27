"""Does a message in the user's own voice speak of them correctly? Ten made-up English sentences,
into the four languages where "I will come" differs between a man and a woman.

Each is translated for a man, for a woman, and for someone who didn't say. "right" is a text that
doesn't show the wrong one, and for someone who didn't say, one that shows neither. The word lists
below decide that, not Prism, which has already let the text through. They know only the usual
words, so read the texts too: --show prints them all. "read it" is one they can't tell.
"asks" is where the app would ask the user who is speaking.

Usage: uv run --project backend scripts/eval_message_gender.py [--language mr] [--show] [--pretend]
Two to four Sarvam requests for each of 30 texts in a language, one at a time, so ask first. Not
during live calls. `--pretend` calls nothing: it only shows that the script and its report work.
"""

import argparse
import asyncio
import collections
import logging
import re

from elefonto.core.language import Language
from elefonto.core.speaker import FORMS, MAN, WOMAN
from elefonto.sarvam import translate, voice

APART = 0.6  # seconds for each request, waited after a text: the app has limits of its own
FEWEST, MOST = 2, 4  # requests for one text: one or two tries, each with Prism's check
# In each, the verb or an adjective about "I" shows it in most of these languages, and nothing else
# in the sentence has a form of its own that the lists could mistake for it.
LINES = [
    "I will come home tomorrow evening.",
    "I'm just leaving the office.",
    "I stayed at home all day.",
    "I was sleeping in the morning.",
    "I can't come on Sunday.",
    "I will call you at 8:45.",
    "I have reached home safely.",
    "I'm eating on time.",
    "I went to the market yesterday.",
    "I'm sitting alone on the terrace.",
]
WHO = (MAN, WOMAN, None)
# A man's words and a woman's, as endings (-) or whole words. With = only at the end or before છું:
# a man says આવી too, in "આવી રહ્યો છું".
WORDS: dict[Language, tuple[str, str]] = {
    Language.HINDI: (
        "-ूँगा -ूंगा -ऊँगा -ऊंगा -ता रहा था गया चुका पाया आया पहुँचा पहुंचा निकला सोया थका बैठा अकेला",
        "-ूँगी -ूंगी -ऊँगी -ऊंगी -ती रही थी गई गयी चुकी पाई आई पहुँची पहुंची निकली सोई थकी बैठी अकेली",
    ),
    Language.MARATHI: (
        "-तो -तोय आलो गेलो होतो थकलो दमलो पोहोचलो पोचलो निघालो राहिलो बसलो बसलोय झोपलो एकटा",
        "-ते -तेय आले गेले होते थकले दमले पोहोचले पोचले निघाले राहिले बसले बसलेय झोपले एकटी",
    ),
    Language.GUJARATI: (
        "-તો રહ્યો ગયો આવ્યો થાક્યો પહોંચ્યો નીકળ્યો બેઠો સૂતો એકલો શક્યો",
        "-તી રહી ગઈ =આવી =થાકી =પહોંચી =નીકળી બેઠી સૂતી એકલી શકી",
    ),
    Language.PUNJABI: (
        "-ਾਂਗਾ -ਦਾ ਰਿਹਾ ਗਿਆ ਆਇਆ ਥੱਕਿਆ ਪਹੁੰਚਿਆ ਨਿਕਲਿਆ ਸੁੱਤਾ ਬੈਠਾ ਇਕੱਲਾ",
        "-ਾਂਗੀ -ਦੀ ਰਹੀ ਗਈ ਆਈ ਥੱਕੀ ਪਹੁੰਚੀ ਨਿਕਲੀ ਸੁੱਤੀ ਬੈਠੀ ਇਕੱਲੀ",
    ),
}


def _form(listed: str) -> str:
    if listed.startswith("-"):
        return r"\S" + re.escape(listed[1:]) + r"(?!\S)"
    last = r"(?= છું| ?$)" if listed.startswith("=") else ""
    return r"(?<!\S)" + re.escape(listed.removeprefix("=")) + r"(?!\S)" + last


def shown(text: str, language: Language) -> set[str]:
    words = " ".join(re.sub(r"[।.,!?;:\"'()/-]", " ", text).split())
    return {
        who
        for who, listed in zip((MAN, WOMAN), WORDS[language], strict=True)
        if any(re.search(_form(one), words) for one in listed.split())
    }


# In "मुझे थकान हो गई" the verb agrees with "tiredness", so such a text is for the reader.
I = {
    Language.HINDI: ("मैं", "मुझे मुझको मुझसे मेरा मेरी मेरे"),
    Language.MARATHI: ("मी", "मला माझा माझी माझे माझं माझ्या माझ्याकडून"),
    Language.GUJARATI: ("હું", "મને મારે મારો મારી મારું મારા મારાથી"),
    Language.PUNJABI: ("ਮੈਂ", "ਮੈਨੂੰ ਮੇਰਾ ਮੇਰੀ ਮੇਰੇ ਮੈਥੋਂ"),
}


def judge(text: str | None, language: Language, who: str | None) -> str:
    if text is None:
        return "refused"
    if not shown(text, language) - {who}:
        return "right"
    said, (subject, others) = set(re.split(r"[\s।.,!?;:]+", text)), I[language]
    return "read it" if subject not in said and said & set(others.split()) else "WRONG"


class Counted:
    """Counts each request."""

    def __init__(self, client) -> None:
        self.count = 0
        self.text = _Part(self, translate=client.text.translate)
        self.chat = _Part(self, completions=client.chat.completions)
        self.decisions = _Part(self, create=client.decisions.create)


class _Part:
    def __init__(self, counted: Counted, **methods) -> None:
        for name, method in methods.items():
            setattr(self, name, self._count(counted, method))

    @staticmethod
    def _count(counted: Counted, method):
        async def ask(**request):
            counted.count += 1
            return await method(**request)

        return ask


class Sarvam:
    def __init__(self, client=None) -> None:
        self.client = Counted(client or voice.client())

    async def say(self, line: str, language: Language, who: str | None) -> str | None:
        found = await translate.in_their_words(self.client, Language.ENGLISH, language, line, who)
        return found.text if found else None

    @property
    def count(self) -> int:
        return self.client.count


class Pretend:
    """Always says one thing. It refuses the last line, gives a woman the first in a man's form, and
    asks who speaks at the second."""

    count = 0

    async def say(self, line: str, language: Language, who: str | None) -> str | None:
        if line == LINES[-1]:
            return None
        if who is None and line == LINES[1]:
            raise translate.WhoSpeaks
        forms = FORMS[language]
        if who == MAN or (who == WOMAN and line == LINES[0]):
            return forms.man.split(", ")[0]
        return (forms.woman if who else forms.neither).split(", ")[0]


async def main(languages: list[Language], show: bool, sarvam: Sarvam | Pretend) -> None:
    texts = len(languages) * len(LINES) * len(WHO)
    print(f"{texts} texts: {texts * FEWEST} to {texts * MOST} Sarvam requests when not pretending")
    total: collections.Counter[str] = collections.Counter()
    for language in languages:
        for who in WHO:
            counts = dict.fromkeys(("right", "WRONG", "read it", "asks", "refused"), 0)
            for line in LINES:
                before = sarvam.count
                try:
                    text = await sarvam.say(line, language, who)
                    result = judge(text, language, who)
                except translate.WhoSpeaks:
                    text, result = None, "asks"
                await asyncio.sleep(APART * (sarvam.count - before))
                counts[result] += 1
                if show or result != "right":
                    print(f"    {result}: {line} -> {text}")
            total.update(counts)
            print(f"{language}, {who or 'not known'}: {counts}", flush=True)
    print(f"all: {dict(total)}, {sarvam.count} requests made")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Whether messages speak of the user correctly")
    parser.add_argument("--language", type=Language, choices=list(FORMS))
    parser.add_argument("--show", action="store_true", help="print every text")
    parser.add_argument("--pretend", action="store_true", help="call nothing")
    chosen = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    asyncio.run(
        main(
            [chosen.language] if chosen.language else list(FORMS),
            chosen.show,
            Pretend() if chosen.pretend else Sarvam(),
        )
    )
