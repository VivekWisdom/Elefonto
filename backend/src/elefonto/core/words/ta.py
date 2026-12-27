"""Tamil calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="எலெஃபோன்டோ",
    before_message="நான் {name}, ஒரு AI. {user} உங்களுக்கு ஒரு செய்தி அனுப்பியிருக்காங்க. இப்போ அதை {user} குரலோட AI நகல்ல கேப்பீங்க.",
    opening=Opening(
        disclosure="இது {user} சார்பா பேசுற AI அசிஸ்டன்ட்.",
        question="இப்போ பேச முடியுமா?",
        greeting="வணக்கம் {person}.",
        greetings={
            Style.HAPPY: "வணக்கம் {person}!",
            Style.EXPRESSIVE: "அட {person}, வணக்கம்!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "மன்னிக்கணும்? இப்போ பேச முடியுமா?",
        Line.WHO_I_AM: "நான் {name}, ஒரு AI. {user} இல்லை. இப்போ {user} கூட பேச முடியுமா?",
        Line.HOLD: "ரொம்ப நல்லது! ஒரு நிமிஷம், {user}-ஐ கூப்பிடுறேன்.",
        Line.STILL_HOLDING: "இன்னும் கொஞ்சம் இருங்க.",
        Line.HANDOVER: "இதோ, {user} லைன்ல இருக்காங்க.",
        Line.CHAT_OVER: "சரி, வணக்கம்! உங்ககிட்ட பேசினது சந்தோஷம்!",
        Line.ASK_TIME: "பரவாயில்லை. எப்போ போன் பண்ணலாம்?",
        Line.TIME_NOTED: "{user} கிட்ட சொல்லிடறேன். வணக்கம்!",
        Line.ANOTHER_TIME: "பரவாயில்லை, இன்னொரு நாள் பேசலாம். வணக்கம்!",
        Line.CANT_COME: "மன்னிக்கணும், {user} கூட இப்போ பேச முடியாது. இன்னொரு நாள் பேசலாம். வணக்கம்!",
        Line.WRONG_PERSON: "மன்னிக்கணும், தப்பான நம்பர். வணக்கம்!",
        Line.STOP_CONFIRMED: "சரி, இனிமேல் போன் பண்ண மாட்டோம். மன்னிக்கணும். வணக்கம்.",
        Line.EMERGENCY: "இது எமர்ஜென்சி மாதிரி தெரியுது. உடனே ஒன்று ஒன்று இரண்டுக்கு போன் பண்ணுங்க. ஒன்று, ஒன்று, இரண்டு. நான் இந்த போனை வெச்சுடறேன், {user} கிட்ட உடனே சொல்றேன்.",
        Line.STILL_THERE: "ஹலோ? கேக்குதா?",
        Line.GOODBYE: "நான் போனை வெக்கறேன். வணக்கம்!",
        Line.TECHNICAL: "மன்னிக்கணும், லைன்ல பிரச்சனை. அப்புறம் பேசலாம். வணக்கம்!",
        Line.TRANSLATING: (
            "நான் {name}, ஒரு AI. "
            "நான் இங்கேயே இருந்து மொழிபெயர்க்கிறேன். "
            "நீங்க ரெண்டு பேரும் பேசுறதை கேட்பேன், ஆனா எதையும் சேமிக்க மாட்டேன். "
            "நான் இல்லாம பேசணும்னா, பட்டனை அழுத்துங்க."
        ),
        Line.EMERGENCY_TOGETHER: "இது எமர்ஜென்சி மாதிரி தெரியுது. உடனே ஒன்று ஒன்று இரண்டுக்கு போன் பண்ணுங்க. ஒன்று, ஒன்று, இரண்டு. {user} உங்ககூட லைன்லயே இருக்காங்க.",
        Line.STOPS_TRANSLATING: "நான் இப்போ மொழிபெயர்ப்பை நிறுத்தணும். நீங்க ரெண்டு பேரும் தொடர்ந்து பேசுங்க.",
        Line.SAY_AGAIN: "மன்னிக்கணும், என்னால இதை மொழிபெயர்க்க முடியல. இன்னொரு தடவை சொல்லுங்க.",
        Line.CANT_ANSWER: "நான் {name}, ஒரு AI. {user}-ஆல இப்போ போன் எடுக்க முடியல.",
        Line.LEAVE_MESSAGE: "என்ன சொல்லணும், இல்ல சும்மா கொஞ்சம் பேசலாமா?",
    },
    intro=Intro(
        start="{user} இப்போ வேலையா இருக்காங்க. நான் {name}, ஒரு AI.",
        tells="உங்க தகவலை சொல்லிடறேன்.",
        writes="நம்ம பேச்சை {user}-க்காக எழுதி வைக்கிறேன்.",
        question="இன்னைக்கு நாள் எப்படி போச்சு?",
    ),
    chat=Chat(
        language="Tamil",
        style="Simple, warm, everyday spoken Tamil (பேச்சுத் தமிழ்) in Tamil script, never formal written Tamil. Keep English words they use, in Latin script.",
        address='Address them respectfully as "நீங்க", with verbs to match, never நீ. Call them {person}, never அம்மா, அப்பா or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="ஓ! அப்புறம்?",
        not_an_assistant="நான் சும்மா பேசுறதுக்குத்தான்! மேகி உங்களுக்கு சின்ன வயசுல இருந்தே பிடிக்குமா?",
        keeps_a_secret="சரி, சொல்ல மாட்டேன். உங்க அக்கா எத்தனை நாள் இருப்பாங்க?",
    ),
    notes=Notes(
        translate="translated into plain English, never Tamil in Latin letters",
        days=' "நாளைக்கு" is tomorrow and "நேத்து" is yesterday.',
        hours='காலை is 10, மதியம் is 14, சாயங்காலம் is 18 and ராத்திரி is 19. Hours without "காலையில" are usually PM: "ஏழு மணிக்கு" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="அப்புறம், அதனால, ஏன்னா, அதாவது, ஆனா",
        mood="மனசு, மூட், சோகம், எப்படி இருக்கேன்",
        listening="ஆமா, சரி, ம்ம், ஓகே, அப்படியா",
        stop=' Yes for "இந்த போனெல்லாம் நிறுத்துங்க" or "இனிமே போன் பண்ணாதீங்க". No for "அக்கா இனிமே போன் பண்ண மாட்டா", which is about someone else.',
    ),
)
