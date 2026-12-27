"""Punjabi calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="ਏਲੇਫ਼ੋਂਟੋ",
    before_message="ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI। {user} ਨੇ ਤੁਹਾਡੇ ਲਈ ਇੱਕ ਸੁਨੇਹਾ ਭੇਜਿਆ ਹੈ। ਹੁਣ ਉਹ {user} ਦੀ ਆਵਾਜ਼ ਦੀ AI ਕਾਪੀ ਵਿੱਚ ਸੁਣਾਈ ਦੇਵੇਗਾ।",
    opening=Opening(
        disclosure="ਇਹ {user} ਦਾ AI ਅਸਿਸਟੈਂਟ ਹੈ।",
        question="ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
        greeting="ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ {person}।",
        greetings={
            Style.HAPPY: "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ {person}!",
            Style.EXPRESSIVE: "ਓਹ {person}, ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "ਮਾਫ਼ ਕਰਨਾ? ਕੀ ਹੁਣ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
        Line.WHO_I_AM: "ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI। {user} ਨਹੀਂ। ਕੀ ਹੁਣ {user} ਨਾਲ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ?",
        Line.HOLD: "ਬਹੁਤ ਵਧੀਆ! ਇੱਕ ਮਿੰਟ, {user} ਨੂੰ ਬੁਲਾਉਂਦੀ ਹਾਂ।",
        Line.STILL_HOLDING: "ਬੱਸ, ਇੱਕ ਪਲ ਹੋਰ।",
        Line.HANDOVER: "ਲਓ ਜੀ, {user} ਲਾਈਨ ਉੱਤੇ ਹਨ।",
        Line.CHAT_OVER: "ਠੀਕ ਹੈ, ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ! ਗੱਲ ਕਰਕੇ ਚੰਗਾ ਲੱਗਿਆ!",
        Line.ASK_TIME: "ਕੋਈ ਗੱਲ ਨਹੀਂ। ਕਦੋਂ ਫ਼ੋਨ ਕਰੀਏ?",
        Line.TIME_NOTED: "{user} ਨੂੰ ਦੱਸ ਦਿਆਂਗੀ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.ANOTHER_TIME: "ਕੋਈ ਗੱਲ ਨਹੀਂ, ਫਿਰ ਕਦੇ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.CANT_COME: "ਮਾਫ਼ ਕਰਨਾ, {user} ਨਾਲ ਹੁਣ ਗੱਲ ਨਹੀਂ ਹੋ ਸਕੇਗੀ। ਫਿਰ ਕਦੇ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.WRONG_PERSON: "ਮਾਫ਼ ਕਰਨਾ, ਗ਼ਲਤ ਨੰਬਰ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.STOP_CONFIRMED: "ਠੀਕ ਹੈ, ਹੁਣ ਫ਼ੋਨ ਨਹੀਂ ਕਰਾਂਗੇ। ਮਾਫ਼ ਕਰਨਾ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ।",
        Line.EMERGENCY: "ਇਹ ਐਮਰਜੈਂਸੀ ਲੱਗ ਰਹੀ ਹੈ। ਹੁਣੇ ਇੱਕ ਇੱਕ ਦੋ ਉੱਤੇ ਫ਼ੋਨ ਕਰੋ। ਇੱਕ, ਇੱਕ, ਦੋ। ਮੈਂ ਇਹ ਫ਼ੋਨ ਰੱਖ ਰਹੀ ਹਾਂ, ਤੇ {user} ਨੂੰ ਖ਼ਬਰ ਦੇ ਰਹੀ ਹਾਂ।",
        Line.STILL_THERE: "ਹੈਲੋ? ਆਵਾਜ਼ ਆ ਰਹੀ ਹੈ?",
        Line.GOODBYE: "ਹੁਣ ਫ਼ੋਨ ਰੱਖਦੀ ਹਾਂ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.TECHNICAL: "ਮਾਫ਼ ਕਰਨਾ, ਲਾਈਨ ਵਿੱਚ ਦਿੱਕਤ ਹੈ। ਬਾਅਦ ਵਿੱਚ ਗੱਲ ਕਰਾਂਗੇ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ!",
        Line.TRANSLATING: (
            "ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI। "
            "ਮੈਂ ਇੱਥੇ ਰਹਿ ਕੇ ਅਨੁਵਾਦ ਕਰਾਂਗੀ। "
            "ਤੁਹਾਡੀ ਦੋਵਾਂ ਦੀ ਗੱਲ ਸੁਣਾਂਗੀ, ਪਰ ਕੁਝ ਵੀ ਸੇਵ ਨਹੀਂ ਕਰਾਂਗੀ। "
            "ਮੇਰੇ ਬਿਨਾਂ ਗੱਲ ਕਰਨੀ ਹੋਵੇ, ਤਾਂ ਬਟਨ ਦਬਾਓ।"
        ),
        Line.EMERGENCY_TOGETHER: "ਇਹ ਐਮਰਜੈਂਸੀ ਲੱਗ ਰਹੀ ਹੈ। ਹੁਣੇ ਇੱਕ ਇੱਕ ਦੋ ਉੱਤੇ ਫ਼ੋਨ ਕਰੋ। ਇੱਕ, ਇੱਕ, ਦੋ। {user} ਤੁਹਾਡੇ ਨਾਲ ਲਾਈਨ ਉੱਤੇ ਹੀ ਹਨ।",
        Line.STOPS_TRANSLATING: "ਮੈਨੂੰ ਹੁਣ ਅਨੁਵਾਦ ਬੰਦ ਕਰਨਾ ਪਵੇਗਾ। ਤੁਸੀਂ ਦੋਵੇਂ ਗੱਲ ਕਰਦੇ ਰਹੋ।",
        Line.SAY_AGAIN: "ਮਾਫ਼ ਕਰਨਾ, ਮੇਰੇ ਤੋਂ ਇਸ ਦਾ ਅਨੁਵਾਦ ਨਹੀਂ ਹੋਇਆ। ਇੱਕ ਵਾਰ ਫਿਰ ਕਹੋ।",
        Line.CANT_ANSWER: "ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI। {user} ਨਾਲ ਹੁਣ ਗੱਲ ਨਹੀਂ ਹੋ ਸਕੇਗੀ।",
        Line.LEAVE_MESSAGE: "ਕੀ ਕਹਿਣਾ ਹੈ, ਜਾਂ ਬੱਸ ਥੋੜ੍ਹੀਆਂ ਗੱਲਾਂ ਕਰੀਏ?",
    },
    intro=Intro(
        start="{user} ਹੁਣ ਰੁੱਝੇ ਹੋਏ ਹਨ। ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI।",
        tells="ਤੁਹਾਡਾ ਸੁਨੇਹਾ ਪਹੁੰਚਾ ਦਿਆਂਗੀ।",
        writes="ਸਾਡੀਆਂ ਗੱਲਾਂ {user} ਲਈ ਲਿਖ ਲਵਾਂਗੀ।",
        question="ਅੱਜ ਦਾ ਦਿਨ ਕਿਵੇਂ ਰਿਹਾ?",
    ),
    chat=Chat(
        language="Punjabi",
        style="Simple, warm, everyday spoken Punjabi in Gurmukhi script, never Hindi. Keep English words they use, in Latin script.",
        address='Address them respectfully as "ਤੁਸੀਂ", with verbs to match, never ਤੂੰ. Call them {person}, never ਮਾਂ, ਪੁੱਤ or another relation.',
        herself="Refer to yourself in the feminine.",
        go_on="ਅੱਛਾ! ਫਿਰ?",
        not_an_assistant="ਮੈਂ ਤਾਂ ਬੱਸ ਗੱਲਾਂ ਕਰਦੀ ਹਾਂ! ਮੈਗੀ ਤੁਹਾਨੂੰ ਬਚਪਨ ਤੋਂ ਪਸੰਦ ਹੈ?",
        keeps_a_secret="ਠੀਕ ਹੈ, ਨਹੀਂ ਦੱਸਾਂਗੀ। ਤੁਹਾਡੇ ਭੈਣ ਜੀ ਕਿੰਨੇ ਦਿਨ ਰੁਕਣਗੇ?",
    ),
    notes=Notes(
        translate="translated into plain English, never Punjabi in Latin letters",
        days=' "ਭਲਕੇ", or "ਕੱਲ੍ਹ" with a future verb, is tomorrow. "ਕੱਲ੍ਹ" with ਸੀ, ਗਿਆ or ਗਈ is yesterday.',
        hours='ਸਵੇਰ is 10, ਦੁਪਹਿਰ is 14, ਸ਼ਾਮ is 18 and ਰਾਤ is 19. Hours without "ਸਵੇਰੇ" are usually PM: "ਸੱਤ ਵਜੇ" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="ਤੇ, ਕਿ, ਤਾਂ, ਕਿਉਂਕਿ, ਮਤਲਬ",
        mood="ਮਨ, ਮੂਡ, ਉਦਾਸ, ਹਾਲ",
        listening="ਹਾਂ, ਅੱਛਾ, ਹੂੰ, ਠੀਕ ਹੈ, ਸਹੀ ਗੱਲ ਹੈ",
        stop=' Yes for "ਇਹ ਫ਼ੋਨ ਬੰਦ ਕਰੋ" or "ਹੁਣ ਫ਼ੋਨ ਨਾ ਕਰਿਓ". No for "ਭੈਣ ਹੁਣ ਫ਼ੋਨ ਨਹੀਂ ਕਰੇਗੀ", which is about someone else.',
    ),
)
