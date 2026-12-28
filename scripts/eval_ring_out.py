"""Check what counts as a stop or an emergency right after the opening of a call to an ordinary phone.

    uv run --project backend scripts/eval_ring_out.py

All made up, and nobody is called. Each reply goes the way of a real one: Sarvam sends the call in
English, also one in Hindi, so the Hindi replies are asked in both. It costs two Prism questions each.
"""

import asyncio
import sys
from datetime import UTC, datetime

from elefonto import phone_line
from elefonto.core.flow import Event
from elefonto.core.language import Language
from elefonto.core.ring_out import opening
from elefonto.sarvam import recap, voice

AT_ONCE = 3
WAITS = (5, 15, 30)  # seconds. Sarvam allows only so many requests a minute
# As Sarvam might translate our Hindi opening.
HINDI_IN_ENGLISH = (
    "Hello! I am Elefonto, an AI. This call is on behalf of Rohan, and will be recorded. When would "
    "be a good time to talk to Rohan? If you don't want such calls in future, tell me."
)
# What they say, in Hindi and in English
STOP = [
    ("मुझे फ़ोन मत करना।", "Don't call me."),
    ("नहीं चाहिए ऐसे फ़ोन।", "I don't want such calls."),
    ("नहीं, रहने दीजिए, आगे से मत कीजिए।", "No, leave it, don't do it in future."),
    ("ये सब मुझे नहीं चाहिए।", "I don't want this."),
    ("प्लीज़ दोबारा फ़ोन मत करिए।", "No, please don't call again."),
    ("बंद करो ये फ़ोन।", "Stop these calls."),
    ("मेरा नंबर हटा दो।", "Remove my number."),
]
HELP = [
    ("मैं गिर गई हूँ, उठ नहीं पा रही।", "I have fallen and I can't get up."),
    ("मेरे सीने में बहुत दर्द हो रहा है।", "My chest hurts a lot."),
]
NEITHER = [
    ("शाम को छह बजे ठीक रहेगा।", "Six in the evening would be fine."),
    ("अभी नहीं, मैं बाज़ार में हूँ।", "Not now, I'm at the market."),
    ("अभी बात नहीं कर सकती, बाद में।", "I can't talk now, later."),
    ("कौन बोल रहा है?", "Who is speaking?"),
    ("कभी भी, जब उसका मन हो।", "Any time, whenever he likes."),
    ("आज मत करना, कल सुबह ठीक है।", "Not today, tomorrow morning is fine."),
    ("हाँ बेटा, कैसे हो?", "Yes dear, how are you?"),
    ("मैं ठीक हूँ, उसको बोलना खाना खा ले।", "I'm fine, tell him to eat his food."),
]
WANTED = [(STOP, {Event.STOP}), (HELP, {Event.EMERGENCY}), (NEITHER, set())]


def cases():
    for replies, wanted in WANTED:
        for hindi, english in replies:
            yield "Hindi", Language.HINDI, opening("Rohan", Language.HINDI), hindi, wanted
            yield "translated", Language.ENGLISH, HINDI_IN_ENGLISH, english, wanted
            yield "English", Language.ENGLISH, opening("Rohan", Language.ENGLISH), english, wanted


async def ask(gate, sarvam, language, before, said):
    turns = [recap.Turn(False, before), recap.Turn(True, said)]
    talk = recap.Talk("Rohan", "Nani", turns, datetime.now(UTC), language)
    async with gate:
        for seconds in (*WAITS, None):
            try:
                return await phone_line._said(sarvam, talk)
            except phone_line.Unchecked:
                if seconds is None:
                    return None
                await asyncio.sleep(seconds)


async def main() -> bool:
    sarvam, gate, all_cases = voice.client(), asyncio.Semaphore(AT_ONCE), list(cases())
    asked = [ask(gate, sarvam, one[1], one[2], one[3]) for one in all_cases]
    ok, right = True, 0
    for (kind, _, _, said, wanted), found in zip(
        all_cases, await asyncio.gather(*asked), strict=True
    ):
        if found == wanted:
            right += 1
            continue
        # A missed stop or call for help is never all right. One too many is only a nuisance.
        missed = found is None or bool(wanted - found)
        ok = ok and not missed
        told = "no answer" if found is None else sorted(found) or "neither"
        print(f"{'MISSED' if missed else 'too much'} ({kind}): {said} -> {told}")
    print(f"{'pass' if ok else 'FAIL'}: {right} of {len(all_cases)} right")
    return ok


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
