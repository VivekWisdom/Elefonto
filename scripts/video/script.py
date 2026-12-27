"""What the video says. Every claim must match the app, like the landing page."""

from elefonto.config import app_name
from elefonto.core.words import CALL_WORDS

NAME = app_name()
HINDI_NAME = CALL_WORDS["hi"].companion

NARRATION = {
    "week": "You always mean to call. Then a busy week gets in the way.",
    "hello": f"{NAME} helps you call the ones you miss!",
    "direct": "If they join too, just ring them. No AI in the call. Only the two of you.",
    "link": "No app? Send a link. They tap it, and an AI says hello for you.",
    "alone": "Now the AI is gone. It's just the two of them.",
    "cannot": "And when Rohan can't talk? The AI keeps her company.",
    "recap": "Then Rohan gets a recap. How she seems, what she shared, and what to ask next time.",
    "secret": "And the sweater? An elephant can keep a secret.",
    "tell": "Too busy to type? Just tell the elephant.",
    "told": "Done. It's in the calendar.",
    "family": "Bring the whole family. It plans who calls whom this week.",
    "languages": "It speaks eleven languages.",
    "translate": "And if you two don't share one, it can translate the call.",
    "trust": "It always says it's an AI. Say stop, and the calls stop. "
    "And you can delete everything, any time.",
    "setup": "Setting up is quick. Your name. Your voice, or an AI voice. Then the people you miss.",
    "end": f"{NAME}. Call the ones you miss.",
}

# How the narrator says each of them. The rest are said happily.
FEELINGS = {"week": "sad", "hello": "excited", "alone": "", "secret": "", "trust": ""}

# Rohan's thoughts on four days of the landing page's week, from 0 for Monday.
WEEK = {
    0: "I’ll call Mammi tonight.",
    1: "The meeting ran late.",
    3: "Tomorrow. Definitely.",
    5: "Where did this week go?",
}

# The parts of the filmed calls that are shown, in seconds of their sound. The first part of each
# has no voices: the narrator speaks over it.
DIRECT = [(-9.0, -3.6), (-2.6, -0.2), (0.6, 8.0)]
JOIN = [(-7.3, -3.9), (0.7, 5.6), (6.6, 8.7), (10.6, 15.6), (16.7, 18.3), (20.5, 30.4)]
BUSY = [(12.0, 14.9), (15.0, 20.3), (20.65, 24.1), (25.0, 28.5), (29.75, 33.2)]
BUSY += [(34.2, 39.7), (40.9, 43.05), (46.5, 49.5), (51.6, 54.5)]
LEFT_AT = 20.4  # when the AI has left the first call

# What they say: when, for how long, who, their words, and the same in English.
DIRECT_WORDS = [
    (0.6, 3.75, "her", "हैलो बेटा! आज तो तूने दिन बना दिया!", "Hello, beta! You’ve made my day!"),
    (3.75, 8.0, "you", "मम्मी! बस, आपकी आवाज़ सुननी थी।", "Mammi! I just wanted to hear your voice."),
]
HELLO = [
    (
        0.7,
        3.5,
        "ai",
        "नमस्ते मम्मी, ये रोहन का AI असिस्टेंट है।",
        "Hello Mammi, this is Rohan’s AI assistant.",
    ),
    (3.5, 5.6, "ai", "क्या अभी बात हो सकती है?", "Can you talk now?"),
    (6.6, 8.7, "her", "हाँ हाँ, बोलो।", "Yes, yes, go on."),
]
JOIN_WORDS = [
    *HELLO,
    (
        10.6,
        14.6,
        "ai",
        "बहुत अच्छा, एक मिनट, रोहन को बुलाती हूँ।",
        "Lovely! One minute, I’ll call Rohan.",
    ),
    (16.7, 18.3, "ai", "लीजिए, रोहन।", "Here’s Rohan."),
    (20.5, 23.1, "you", "हैलो मम्मी! कैसी हो आप?", "Hello Mammi! How are you?"),
    (
        23.1,
        26.4,
        "her",
        "अरे बेटा! कितने दिन बाद फ़ोन किया!",
        "Oh, beta! You’ve called after so many days!",
    ),
    (26.4, 28.2, "her", "मैं एकदम ठीक हूँ।", "I’m perfectly fine."),
    (28.2, 30.4, "you", "आपकी बहुत याद आ रही थी।", "I was missing you so much."),
]
BUSY_WORDS = [
    (15.0, 16.75, "ai", "रोहन अभी व्यस्त हैं।", "Rohan is busy right now."),
    (
        16.75,
        20.3,
        "ai",
        f"मैं {HINDI_NAME} हूँ, एक AI।",
        f"I’m {NAME}, an AI. I’ll pass on your message.",
    ),
    (
        20.65,
        24.1,
        "ai",
        "वो बालकनी वाले गेंदे के फूल खिल गए क्या?",
        "Have the marigolds on your balcony bloomed?",
    ),
    (
        25.0,
        28.5,
        "her",
        "बहुत अच्छा! आज मैंने गाजर का हलवा बनाया।",
        "Very good! Today I made carrot halwa.",
    ),
    (29.75, 33.2, "ai", "गाजर का हलवा तो बहुत स्वादिष्ट बनता है।", "Carrot halwa is so delicious!"),
    (34.2, 36.6, "her", "और सुनो, रोहन को मत बताना,", "And listen, don’t tell Rohan,"),
    (
        36.6,
        39.7,
        "her",
        "मैं उसके लिए स्वेटर बुन रही हूँ। सरप्राइज़ है!",
        "I’m knitting him a sweater. It’s a surprise!",
    ),
    (40.9, 43.05, "ai", "ठीक है, रोहन को नहीं बताऊँगी।", "Okay, I won’t tell Rohan."),
    (46.5, 49.5, "her", "अच्छा, अब मैं रखती हूँ। नमस्ते।", "Okay, I’ll hang up now. Namaste."),
    (51.6, 54.5, "ai", "नमस्ते, बात करके अच्छा लगा।", "Namaste, it was lovely talking to you."),
]
REMIND = "Remind me to call Mammi on Sunday at six in the evening."
# Hello in each language of the calls, as in core/language.py.
GREETINGS = ["नमस्ते", "Hello", "নমস্কার", "வணக்கம்", "నమస్కారం", "ನಮಸ್ಕಾರ", "നമസ്കാരം", "नमस्कार"]
GREETINGS += ["નમસ્તે", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ", "ନମସ୍କାର"]
SMALL = "Real calls between made-up people, cut short. Every voice is a stock AI voice."
