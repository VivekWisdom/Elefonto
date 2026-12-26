"""Does the check before a voice is copied let readers in, and keep spliced recordings out?

Stock voices read the text in each language. Then three tricks: another voice put in front, the
consent read with yesterday's words, and only somebody else talking. Two short requests to speak and
three to listen for each language, so mind the credits.

uv run --project backend scripts/eval_own_voice.py [--language ta] [--show]
"""

import argparse
import asyncio
import sys

from elefonto.core import own_voice
from elefonto.core.language import Language, code
from elefonto.sarvam import voice

READER, OTHER = "shubh_en_narration", "roopa_en_conversational"
OTHERS_TALK = (
    "I went to the market this morning and bought some tomatoes, and then my neighbour came over "
    "and we talked for a long time about her daughter's wedding."
)


async def main(languages: list[Language], show: bool) -> int:
    client, wrong = voice.client(), 0

    async def speak(speaker: str, text: str, language: Language) -> bytes:
        path = voice.bulbul_path(speaker, language, text)
        if not path.exists():
            made = await client.text_to_speech.convert(
                text=text,
                language_code=code(language),
                model=voice.COMPANION_MODEL,
                speaker=speaker,
            )
            voice._save(path, made.audios[0])
        return path.read_bytes()

    others = await speak(OTHER, OTHERS_TALK, Language.ENGLISH)
    for language in languages:
        known = own_voice._WORDS[language].split()
        script = own_voice.Script(language, tuple(known[at] for at in (0, 6, 11)))
        yesterday = own_voice.Script(language, tuple(known[at] for at in (3, 4, 9)))
        clip = await speak(READER, script.text, language)
        heard, both = await asyncio.gather(
            voice.hear_reading(client, clip, language),
            voice.hear_reading(client, voice.joined(others, clip), language),
        )
        for name, said, wanted, right in (
            ("reads it", heard, script, True),
            ("another voice in front", both, script, False),
            ("yesterday's words", heard, yesterday, False),
        ):
            share, extra, words = own_voice.likeness(said, wanted)
            passed = own_voice.read_aloud(said, wanted)
            wrong += passed is not right
            mark = "ok   " if passed is right else "WRONG"
            print(f"{mark} {language} {name:24} {share:.2f} {extra:.2f} {words}")
            if show or passed is not right:
                print("      ", said)
    print(f"{wrong} wrong")
    return wrong


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=list(Language))
    parser.add_argument("--show", action="store_true", help="print what was heard")
    given = parser.parse_args()
    chosen = [Language(given.language)] if given.language else list(Language)
    sys.exit(bool(asyncio.run(main(chosen, given.show))))
