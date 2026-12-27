"""Hindi calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="एलेफ़ोंटो",
    before_message="मैं {name} हूँ, एक AI। {user} ने आपके लिए एक संदेश भेजा है। अब वह {user} की आवाज़ की AI कॉपी में सुनाई देगा।",
    opening=Opening(
        disclosure="यह {user} का AI असिस्टेंट है।",
        question="क्या अभी बात हो सकती है?",
        greeting="नमस्ते {person}।",
        greetings={
            Style.HAPPY: "नमस्ते {person}!",
            Style.EXPRESSIVE: "अरे {person}, नमस्ते!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "माफ़ कीजिए? क्या अभी बात हो सकती है?",
        Line.WHO_I_AM: "मैं {name} हूँ, एक AI। {user} नहीं। क्या अभी {user} से बात हो सकती है?",
        Line.HOLD: "बहुत अच्छा! एक मिनट, {user} को बुलाती हूँ।",
        Line.STILL_HOLDING: "बस, एक पल और।",
        Line.HANDOVER: "लीजिए, {user}।",
        Line.CHAT_OVER: "ठीक है, नमस्ते! बात करके अच्छा लगा!",
        Line.ASK_TIME: "कोई बात नहीं। कब फ़ोन करें?",
        Line.TIME_NOTED: "{user} को बता दूँगी। नमस्ते!",
        Line.ANOTHER_TIME: "कोई बात नहीं, फिर कभी। नमस्ते!",
        Line.CANT_COME: "माफ़ कीजिए, {user} से अभी बात नहीं हो पाएगी। फिर कभी। नमस्ते!",
        Line.WRONG_PERSON: "माफ़ कीजिए, गलत नंबर। नमस्ते!",
        Line.STOP_CONFIRMED: "ठीक है, अब फ़ोन नहीं करेंगे। माफ़ कीजिए। नमस्ते।",
        Line.EMERGENCY: "यह इमरजेंसी लग रही है। अभी एक एक दो पर फ़ोन कीजिए। एक, एक, दो। मैं यह फ़ोन रख रही हूँ, और {user} को ख़बर दे रही हूँ।",
        Line.STILL_THERE: "हेलो? आवाज़ आ रही है?",
        Line.GOODBYE: "अब फ़ोन रखती हूँ। नमस्ते!",
        Line.TECHNICAL: "माफ़ कीजिए, लाइन में दिक्कत है। बाद में बात करेंगे। नमस्ते!",
        Line.TRANSLATING: (
            "मैं {name} हूँ, एक AI। "
            "मैं यहीं रहकर अनुवाद करूँगी। "
            "आप दोनों की बात सुनूँगी, पर कुछ भी सेव नहीं करूँगी। "
            "मेरे बिना बात करनी हो, तो बटन दबाइए।"
        ),
        Line.EMERGENCY_TOGETHER: "यह इमरजेंसी लग रही है। अभी एक एक दो पर फ़ोन कीजिए। एक, एक, दो। {user} अभी भी आपके साथ लाइन पर हैं।",
        Line.STOPS_TRANSLATING: "अब मुझे अनुवाद बंद करना होगा। आप दोनों बात करते रहिए।",
        Line.SAY_AGAIN: "माफ़ कीजिए, मैं इसका अनुवाद नहीं कर पाई। एक बार फिर बोलिए।",
        Line.CANT_ANSWER: "मैं {name} हूँ, एक AI। {user} से अभी बात नहीं हो पाएगी।",
        Line.LEAVE_MESSAGE: "क्या कहना है, या बस थोड़ी बातें करें?",
    },
    intro=Intro(
        start="{user} अभी व्यस्त हैं। मैं {name} हूँ, एक AI।",
        tells="आपका संदेश पहुँचा दूँगी।",
        writes="हमारी बातें {user} के लिए लिख लूँगी।",
        question="आज का दिन कैसा रहा?",
    ),
    chat=Chat(
        language="Hindi",
        style="Simple, warm, everyday spoken Hindi in Devanagari. Keep English words they use, in Latin script.",
        address='Address them respectfully as "आप". Call them {person}, never माँ, बेटा or another relation.',
        herself="Refer to yourself in the feminine.",
        go_on="अच्छा! फिर?",
        not_an_assistant="मैं तो बस बातें करती हूँ! मैगी आपको बचपन से पसंद है?",
        keeps_a_secret="ठीक है, नहीं बताऊँगी। आपकी बहन कितने दिन रुकेंगी?",
    ),
    notes=Notes(
        translate="translated into plain English, never Hindi in Latin letters",
        days=' "कल" with है, होगा or जाऊँगी is tomorrow. "कल" with था, थी or गई is yesterday.',
        hours='Hours without "morning" are usually PM: "सात बजे" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="और, कि, तो, क्योंकि, मतलब",
        mood="मन, मूड, उदास, हाल",
        listening="हाँ, अच्छा, हम्म, ठीक है, सही है",
    ),
)
