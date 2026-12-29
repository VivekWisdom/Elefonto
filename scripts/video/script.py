"""What the video says. Every claim must match the app, like the landing page."""

from elefonto.config import app_name
from elefonto.core.language import Language
from elefonto.sarvam.voice import COMPANION_VOICE

NAME = app_name()
MOTHER, SON = "priya_hi_recovery", "kabir_hi_conversational"
# The film is told by the voice that the app itself has.
ROOPA, ROOPA_HINDI = COMPANION_VOICE[Language.ENGLISH], COMPANION_VOICE[Language.HINDI]
HINDI, ENGLISH = Language.HINDI, Language.ENGLISH
QUICK = 1.22  # people who are glad to hear each other don't speak slowly
OLDER = 0.88  # Mammi's stock voice is lowered to this, because it sounds like a young woman

# What the made-up people say: the voice, the words, the language, how they feel, and how fast.
SAID = {
    # To the elephant.
    "remind": (
        SON,
        "Remind me to call Papa on Sunday at seven in the evening.",
        ENGLISH,
        "happy",
        QUICK,
    ),
    "who": (SON, "And who should I call today?", ENGLISH, "happy", QUICK),
    "yes-call": (SON, "Yes, call her!", ENGLISH, "happy", QUICK),
    # On the call that Rohan joins.
    "yes": (MOTHER, "हाँ हाँ, बोलो ना!", HINDI, "excited", QUICK),
    "hello": (SON, "हैलो मम्मी! कैसी हो आप?", HINDI, "happy", QUICK),
    "happy": (MOTHER, "अरे बेटा! कितने दिन बाद!", HINDI, "excited", QUICK),
    "miss": (SON, "बस, आपकी याद आ रही थी।", HINDI, "happy", QUICK),
    "home": (MOTHER, "मुझे भी! अच्छा बता, खाना खाया?", HINDI, "excited", QUICK),
    # With the AI. Nothing here is in the notes of an earlier call.
    "halwa": (MOTHER, "आज मैंने गाजर का हलवा बनाया!", HINDI, "excited", QUICK),
    "likes": (MOTHER, "हाँ, रोहन को बहुत पसंद है।", HINDI, "happy", QUICK),
    "secret": (
        MOTHER,
        "और सुनो, रोहन को मत बताना, मैं उसके लिए स्वेटर बुन रही हूँ!",
        HINDI,
        "happy",
        QUICK,
    ),
    "bye": (MOTHER, "अच्छा, अब रखती हूँ। नमस्ते!", HINDI, "happy", QUICK),
}

# What the narrator says, scene by scene.
NARRATION = {
    "mean": "You mean to call her. Every single day.",
    "tomorrow": "And every day, it becomes tomorrow.",
    "meet": f"Meet {NAME}. It helps you call the ones you miss.",
    "google": "Sign in with Google.",
    "add": "Bring in your people, right from your contacts.",
    "tell": f"Your {NAME} assistant, on web and mobile, helps you with it all. Just tell it what you need.",
    "link": f"Mammi needs no app. She taps a link, and {NAME} says hello for you.",
    "alone": "Then the AI leaves. And it's just the two of you.",
    "busy": f"Can't talk right now? {NAME} keeps Mammi company.",
    "recap": "And you get a recap. How she is, and what to ask next time.",
    "sweater": "The sweater? Not a word.",
    "ears": "Big ears, to listen.",
    "memory": "A big memory, for what matters.",
    "keeps": "And an elephant can keep a secret.",
    "phone": f"No internet? {NAME} is on the phone, too.",
    "switch": "Switch it on in Settings.",
    "calls": "Then she rings a number, and it takes the call for you.",
    "rings": "Or, at your press, it rings her. On your behalf.",
    "circles": "Make a circle for family, one for friends, even your club.",
    "plan": "And plan who calls whom, all week.",
    "translate": "Different languages? It translates your call, live.",
    "eleven": "In eleven languages.",
    "control": "Your conversations are yours. Your memories, too.",
    "choose": "Choose what's kept. Set your hours. Stop means stop. Delete everything.",
    "always": "Your control. Always.",
    "today": "So don't wait for tomorrow.",
    "android": "Get the app for Android, or open it on the web.",
    "end": "Call the ones you miss.",
}
# How she says it: the feeling, how fast, and how high. The voice reads a feeling it doesn't know
# aloud: it knows happy, excited, sad and whisper.
MANNER = {
    "mean": ("", 1.08, -0.1),
    "tomorrow": ("sad", 1.02, -0.15),
    "meet": ("excited", 1.12, 0.1),
    "google": ("happy", 1.18, 0.05),
    "add": ("happy", 1.18, 0.05),
    "tell": ("excited", 1.15, 0.1),
    "link": ("happy", 1.15, 0),
    "alone": ("", 1.02, -0.1),
    "busy": ("happy", 1.12, 0),
    "recap": ("happy", 1.15, 0.05),
    "sweater": ("happy", 1.08, 0.05),
    "ears": ("happy", 1.1, 0),
    "memory": ("happy", 1.1, 0.05),
    "keeps": ("", 1.02, -0.1),
    "phone": ("excited", 1.18, 0.1),
    "switch": ("happy", 1.18, 0.05),
    "calls": ("happy", 1.18, 0),
    "rings": ("happy", 1.15, 0.05),
    "circles": ("excited", 1.18, 0.1),
    "plan": ("happy", 1.18, 0.05),
    "translate": ("excited", 1.18, 0.1),
    "eleven": ("excited", 1.1, 0.15),
    "control": ("", 1.08, -0.05),
    "choose": ("", 1.12, 0),
    "always": ("", 1.02, -0.1),
    "today": ("", 1.05, -0.05),
    "android": ("excited", 1.18, 0.1),
    "end": ("happy", 1.02, 0),
}
# What the AI said on the filmed calls, once more by the same voice, without the noise of a call.
ANSWERS = {
    "ai-done": (ROOPA, "Done. Sunday at 7 PM, call Papa.", ENGLISH, "happy", 1.15),
    "ai-nine": (
        ROOPA,
        "The app suggests Mammi today. You last talked nine days ago. Want to call now?",
        ENGLISH,
        "happy",
        1.18,
    ),
    "ai-asks": (
        ROOPA_HINDI,
        "नमस्ते मम्मी, यह रोहन का AI असिस्टेंट है। क्या अभी बात हो सकती है?",
        HINDI,
        "",
        1.12,
    ),
    "ai-brings": (ROOPA_HINDI, "बहुत अच्छा! एक मिनट, रोहन को बुलाती हूँ।", HINDI, "happy", 1.12),
    "ai-here": (ROOPA_HINDI, "लीजिए, रोहन।", HINDI, "", 1.05),
    "ai-day": (ROOPA_HINDI, "मैं एलेफ़ोंटो हूँ, एक AI। आज का दिन कैसा रहा?", HINDI, "", 1.12),
    "ai-wow": (ROOPA_HINDI, "वाह! गाजर का हलवा!", HINDI, "excited", 1.1),
    "ai-promise": (ROOPA_HINDI, "ठीक है, मैं रोहन को यह नहीं बताऊँगी।", HINDI, "", 1.1),
}

# The lines of the calls, as they are heard: who, the words, what they mean, the clip, and when that was on the clock of the phone.
ELEPHANT = {
    "remind": (
        "Rohan",
        "“Remind me to call Papa on Sunday at seven in the evening.”",
        "",
        "remind",
        (6.8, 10.4),
    ),
    "done": ("AI", "", "", "ai-done", (11.8, 15.3)),
    "who": ("Rohan", "“And who should I call today?”", "", "who", (16.4, 18.6)),
    "nine": ("AI", "", "", "ai-nine", (20.0, 25.5)),
    "yes-call": ("Rohan", "“Yes, call her!”", "", "yes-call", (26.6, 27.6)),
}
JOIN = {
    "asks": (
        "AI",
        "नमस्ते मम्मी, यह रोहन का AI असिस्टेंट है। क्या अभी बात हो सकती है?",
        "Hello Mammi, this is Rohan’s AI assistant. Is now a good time?",
        "ai-asks",
        (6.9, 11.65),
    ),
    "yes": ("Mammi", "हाँ हाँ, बोलो ना!", "Yes, yes, go ahead!", "yes", (12.8, 14.8)),
    "brings": (
        "AI",
        "बहुत अच्छा! एक मिनट, रोहन को बुलाती हूँ।",
        "Lovely! One minute, I’ll get Rohan.",
        "ai-brings",
        (17.0, 19.65),
    ),
    "here": ("AI", "लीजिए, रोहन।", "Here’s Rohan.", "ai-here", (21.5, 22.6)),
    "hello": ("Rohan", "हैलो मम्मी! कैसी हो आप?", "Hello Mammi! How are you?", "hello", (0, 0)),
    "happy": ("Mammi", "अरे बेटा! कितने दिन बाद!", "My child! After so many days!", "happy", (0, 0)),
    "miss": ("Rohan", "बस, आपकी याद आ रही थी।", "I was just missing you.", "miss", (0, 0)),
    "home": (
        "Mammi",
        "मुझे भी! अच्छा बता, खाना खाया?",
        "Me too! Now tell me, have you eaten?",
        "home",
        (0, 0),
    ),
}
BUSY = {
    "day": (
        "AI",
        "मैं Elefonto हूँ, एक AI। आज का दिन कैसा रहा?",
        "I’m Elefonto, an AI. How was your day?",
        "ai-day",
        (0, 0),
    ),
    "halwa": (
        "Mammi",
        "आज मैंने गाजर का हलवा बनाया!",
        "I made carrot halwa today!",
        "halwa",
        (0, 0),
    ),
    "wow": ("AI", "वाह! गाजर का हलवा!", "Wow! Carrot halwa!", "ai-wow", (0, 0)),
    "secret": (
        "Mammi",
        "और सुनो, रोहन को मत बताना, मैं उसके लिए स्वेटर बुन रही हूँ!",
        "And listen, don’t tell Rohan: I’m knitting him a sweater!",
        "secret",
        (0, 0),
    ),
    "promise": (
        "AI",
        "ठीक है, मैं रोहन को यह नहीं बताऊँगी।",
        "Okay, I won’t tell Rohan.",
        "ai-promise",
        (0, 0),
    ),
}
# The real one is never written here: this file is public. Give it with `--number`.
NUMBER = "+91 80••• •••42"
SMALL = "Rohan and Mammi are made up. Their voices are AI voices. The screens are the real app."
