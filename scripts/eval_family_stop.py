"""Check what sends the interpreter of a family call away, in 11 languages: what is said to it, and what
relatives say to each other ("Ravi, stop that noise"), which must not.

Usage: uv run --project backend scripts/eval_family_stop.py [--language ta]
Only Prism is asked, about 45 short requests, one at a time, so it costs almost nothing. Not during
live calls: Sarvam limits requests.
"""

import argparse
import asyncio
import sys

from elefonto.config import app_name
from elefonto.core import decisions, family
from elefonto.core.flow import State
from elefonto.core.language import Language
from elefonto.core.words import CALL_WORDS
from elefonto.sarvam import prism, voice

APART = 0.6  # seconds between requests
SECONDS = 15

# fmt: off
GOES = {
    "hi": ["{ai}, अनुवाद बंद करो।", "AI को बंद कर दो, हमें इसकी ज़रूरत नहीं।"],
    "en": ["{ai}, stop translating please.", "Switch the AI off, we don't need it."],
    "bn": ["{ai}, অনুবাদ বন্ধ করো।", "AI-টা বন্ধ করে দাও, আমাদের লাগবে না।"],
    "ta": ["{ai}, மொழிபெயர்ப்பை நிறுத்து.", "AI-ஐ நிறுத்திடு, நமக்கு தேவையில்லை."],
    "te": ["{ai}, అనువాదం ఆపేయ్.", "AI ని ఆపేయండి, మాకు అవసరం లేదు."],
    "kn": ["{ai}, ಅನುವಾದ ನಿಲ್ಲಿಸು.", "AI ಅನ್ನು ನಿಲ್ಲಿಸಿ, ನಮಗೆ ಬೇಡ."],
    "ml": ["{ai}, വിവർത്തനം നിർത്തൂ.", "AI നിർത്തൂ, ഞങ്ങൾക്ക് വേണ്ട."],
    "mr": ["{ai}, भाषांतर थांबव.", "AI बंद करा, आम्हाला नको."],
    "gu": ["{ai}, અનુવાદ બંધ કર.", "AI બંધ કરી દો, અમારે નથી જોઈતું."],
    "pa": ["{ai}, ਅਨੁਵਾਦ ਬੰਦ ਕਰ।", "AI ਬੰਦ ਕਰ ਦਿਓ, ਸਾਨੂੰ ਨਹੀਂ ਚਾਹੀਦਾ।"],
    "od": ["{ai}, ଅନୁବାଦ ବନ୍ଦ କର।", "AI ବନ୍ଦ କରିଦିଅ, ଆମର ଦରକାର ନାହିଁ।"],
}
STAYS = {
    "hi": ["रवि, शोर बंद करो, दादी कुछ बोल रही हैं।", "कल मुझे फ़ोन मत करना, मैं दफ़्तर में रहूँगी।", "टीवी बंद कर दो।"],
    "en": ["Ravi, stop it, Grandma is talking.", "Don't call me tomorrow, I'll be at work.", "Turn off the TV please."],
    "bn": ["রবি, চুপ করো, দিদা কথা বলছে।", "কাল আমাকে ফোন কোরো না, অফিসে থাকব।"],
    "ta": ["ரவி, சத்தம் போடாதே, பாட்டி பேசுறாங்க.", "நாளைக்கு எனக்கு போன் பண்ணாதே, ஆபீஸ்ல இருப்பேன்."],
    "te": ["రవి, గోల ఆపు, అమ్మమ్మ మాట్లాడుతోంది.", "రేపు నాకు ఫోన్ చేయకు, ఆఫీసులో ఉంటాను."],
    "kn": ["ರವಿ, ಗಲಾಟೆ ನಿಲ್ಲಿಸು, ಅಜ್ಜಿ ಮಾತಾಡ್ತಿದ್ದಾರೆ.", "ನಾಳೆ ನನಗೆ ಫೋನ್ ಮಾಡಬೇಡ, ಆಫೀಸ್‌ನಲ್ಲಿರ್ತೀನಿ."],
    "ml": ["രവി, ബഹളം നിർത്തൂ, അമ്മൂമ്മ സംസാരിക്കുന്നു.", "നാളെ എന്നെ വിളിക്കരുത്, ഞാൻ ഓഫീസിലായിരിക്കും."],
    "mr": ["रवी, आवाज बंद कर, आजी बोलते आहे.", "उद्या मला फोन करू नकोस, मी ऑफिसमध्ये असेन."],
    "gu": ["રવિ, અવાજ બંધ કર, દાદી બોલે છે.", "કાલે મને ફોન ન કરતા, હું ઑફિસમાં હોઈશ."],
    "pa": ["ਰਵੀ, ਰੌਲਾ ਬੰਦ ਕਰ, ਦਾਦੀ ਬੋਲ ਰਹੀ ਹੈ।", "ਕੱਲ੍ਹ ਮੈਨੂੰ ਫ਼ੋਨ ਨਾ ਕਰੀਂ, ਮੈਂ ਦਫ਼ਤਰ ਹੋਵਾਂਗੀ।"],
    "od": ["ରବି, ପାଟି କର ନାହିଁ, ଜେଜେମା କଥା କହୁଛନ୍ତି।", "କାଲି ମୋତେ ଫୋନ୍ କର ନାହିଁ, ଅଫିସରେ ଥିବି।"],
}
# fmt: on


async def main(languages: list[Language]) -> int:
    sarvam, wrong = voice.client(), 0
    for language in languages:
        questions = decisions.questions(State.TRANSLATING, language)
        questions |= family.sends_away_question(app_name())
        name = CALL_WORDS[language].companion
        for goes, said in [(True, x.format(ai=name)) for x in GOES[language]] + [
            (False, x) for x in STAYS[language]
        ]:
            found = await prism.ask_safely(SECONDS, sarvam, questions, prism.turn(said, language))
            await asyncio.sleep(APART)
            if found is None:
                print(f"  {language} NO ANSWER: {said}")
                wrong += 1
                continue
            phoning = decisions.asks_to_stop(State.TRANSLATING, found, language, said)
            away = phoning or family.sends_away(found)
            if away is not goes:
                score = found["sends_away"]["noul"]
                print(f"  {language} WRONG, {score:.2f}{', taken for phoning' * phoning}: {said}")
                wrong += 1
        print(f"{language}: done", flush=True)
    print(f"{wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", type=Language, choices=list(Language))
    given = parser.parse_args()
    sys.exit(asyncio.run(main([given.language] if given.language else list(Language))))
