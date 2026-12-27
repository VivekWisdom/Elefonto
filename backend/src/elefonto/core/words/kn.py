"""Kannada calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="ಎಲೆಫೋಂಟೋ",
    before_message="ನಾನು {name}, ಒಂದು AI. {user} ಅವರು ನಿಮಗೆ ಒಂದು ಸಂದೇಶ ಕಳಿಸಿದ್ದಾರೆ. ಈಗ ಅದನ್ನು {user} ಅವರ ಧ್ವನಿಯ AI ನಕಲಿನಲ್ಲಿ ಕೇಳುತ್ತೀರಿ.",
    opening=Opening(
        disclosure="ಇದು {user} ಅವರ AI ಅಸಿಸ್ಟೆಂಟ್.",
        question="ಈಗ ಮಾತಾಡಬಹುದಾ?",
        greeting="ನಮಸ್ಕಾರ {person}.",
        greetings={
            Style.HAPPY: "ನಮಸ್ಕಾರ {person}!",
            Style.EXPRESSIVE: "ಅರೆ {person}, ನಮಸ್ಕಾರ!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "ಕ್ಷಮಿಸಿ? ಈಗ ಮಾತಾಡಬಹುದಾ?",
        Line.WHO_I_AM: "ನಾನು {name}, ಒಂದು AI. {user} ಅಲ್ಲ. ಈಗ {user} ಜೊತೆ ಮಾತಾಡಬಹುದಾ?",
        Line.HOLD: "ತುಂಬಾ ಸಂತೋಷ! ಒಂದು ನಿಮಿಷ, {user} ಅವರನ್ನು ಕರೀತೀನಿ.",
        Line.STILL_HOLDING: "ಇನ್ನೊಂದು ಕ್ಷಣ.",
        Line.HANDOVER: "ತಗೊಳ್ಳಿ, {user} ಲೈನ್‌ನಲ್ಲಿದ್ದಾರೆ.",
        Line.CHAT_OVER: "ಸರಿ, ನಮಸ್ಕಾರ! ಮಾತಾಡಿ ಖುಷಿಯಾಯಿತು!",
        Line.ASK_TIME: "ಪರವಾಗಿಲ್ಲ. ಯಾವಾಗ ಫೋನ್ ಮಾಡಬಹುದು?",
        Line.TIME_NOTED: "{user} ಅವರಿಗೆ ಹೇಳ್ತೀನಿ. ನಮಸ್ಕಾರ!",
        Line.ANOTHER_TIME: "ಪರವಾಗಿಲ್ಲ, ಇನ್ನೊಮ್ಮೆ ಮಾತಾಡೋಣ. ನಮಸ್ಕಾರ!",
        Line.CANT_COME: "ಕ್ಷಮಿಸಿ, {user} ಜೊತೆ ಈಗ ಮಾತಾಡಲು ಆಗುವುದಿಲ್ಲ. ಇನ್ನೊಮ್ಮೆ ಮಾತಾಡೋಣ. ನಮಸ್ಕಾರ!",
        Line.WRONG_PERSON: "ಕ್ಷಮಿಸಿ, ರಾಂಗ್ ನಂಬರ್. ನಮಸ್ಕಾರ!",
        Line.STOP_CONFIRMED: "ಸರಿ, ಇನ್ನು ಫೋನ್ ಮಾಡುವುದಿಲ್ಲ. ಕ್ಷಮಿಸಿ. ನಮಸ್ಕಾರ.",
        Line.EMERGENCY: "ಇದು ಎಮರ್ಜೆನ್ಸಿ ಅನ್ನಿಸುತ್ತಿದೆ. ಈಗಲೇ ಒಂದು ಒಂದು ಎರಡಕ್ಕೆ ಫೋನ್ ಮಾಡಿ. ಒಂದು, ಒಂದು, ಎರಡು. ನಾನು ಈ ಫೋನ್ ಇಡುತ್ತಿದ್ದೇನೆ, {user} ಅವರಿಗೆ ತಿಳಿಸುತ್ತಿದ್ದೇನೆ.",
        Line.STILL_THERE: "ಹಲೋ? ಕೇಳಿಸ್ತಿದೆಯಾ?",
        Line.GOODBYE: "ಈಗ ಫೋನ್ ಇಡ್ತೀನಿ. ನಮಸ್ಕಾರ!",
        Line.TECHNICAL: "ಕ್ಷಮಿಸಿ, ಲೈನ್‌ನಲ್ಲಿ ತೊಂದರೆ ಇದೆ. ಆಮೇಲೆ ಮಾತಾಡೋಣ. ನಮಸ್ಕಾರ!",
        Line.TRANSLATING: (
            "ನಾನು {name}, ಒಂದು AI. "
            "ನಾನು ಇಲ್ಲೇ ಇದ್ದು ಅನುವಾದ ಮಾಡ್ತೀನಿ. "
            "ನಿಮ್ಮಿಬ್ಬರ ಮಾತನ್ನೂ ಕೇಳ್ತೀನಿ, ಆದರೆ ಏನನ್ನೂ ಸೇವ್ ಮಾಡಲ್ಲ. "
            "ನಾನಿಲ್ಲದೆ ಮಾತಾಡಬೇಕಂದ್ರೆ, ಬಟನ್ ಒತ್ತಿ."
        ),
        Line.EMERGENCY_TOGETHER: "ಇದು ಎಮರ್ಜೆನ್ಸಿ ಅನ್ನಿಸುತ್ತಿದೆ. ಈಗಲೇ ಒಂದು ಒಂದು ಎರಡಕ್ಕೆ ಫೋನ್ ಮಾಡಿ. ಒಂದು, ಒಂದು, ಎರಡು. {user} ನಿಮ್ಮ ಜೊತೆ ಲೈನ್‌ನಲ್ಲೇ ಇದ್ದಾರೆ.",
        Line.STOPS_TRANSLATING: "ನಾನು ಈಗ ಅನುವಾದ ನಿಲ್ಲಿಸಬೇಕು. ನೀವಿಬ್ಬರೂ ಮಾತು ಮುಂದುವರಿಸಿ.",
        Line.SAY_AGAIN: "ಕ್ಷಮಿಸಿ, ನನಗೆ ಇದನ್ನು ಅನುವಾದಿಸಲು ಆಗಲಿಲ್ಲ. ಇನ್ನೊಂದು ಸಲ ಹೇಳಿ.",
        Line.CANT_ANSWER: "ನಾನು {name}, ಒಂದು AI. {user} ಅವರಿಗೆ ಈಗ ಫೋನ್ ಎತ್ತಲು ಆಗುತ್ತಿಲ್ಲ.",
        Line.LEAVE_MESSAGE: "ಏನು ಹೇಳಲಿ, ಅಥವಾ ಸುಮ್ಮನೆ ಮಾತಾಡೋಣವಾ?",
    },
    intro=Intro(
        start="{user} ಈಗ ಬ್ಯುಸಿ ಇದ್ದಾರೆ. ನಾನು {name}, ಒಂದು AI.",
        tells="ನಿಮ್ಮ ಸಂದೇಶ ತಿಳಿಸ್ತೀನಿ.",
        writes="ನಮ್ಮ ಮಾತು {user} ಅವರಿಗಾಗಿ ಬರೆದಿಡ್ತೀನಿ.",
        question="ಇವತ್ತಿನ ದಿನ ಹೇಗಿತ್ತು?",
    ),
    chat=Chat(
        language="Kannada",
        style="Simple, warm, everyday spoken Kannada in Kannada script, never formal written Kannada. Keep English words they use, in Latin script.",
        address='Address them respectfully as "ನೀವು", with verbs to match, never ನೀನು. Call them {person}, never ಅಮ್ಮ, ಅಪ್ಪ or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="ಹೌದಾ! ಆಮೇಲೆ?",
        not_an_assistant="ನಾನು ಸುಮ್ಮನೆ ಹರಟೆ ಹೊಡೆಯೋಕೆ ಇರೋದು! ಮ್ಯಾಗಿ ನಿಮಗೆ ಚಿಕ್ಕಂದಿನಿಂದಲೂ ಇಷ್ಟನಾ?",
        keeps_a_secret="ಸರಿ, ಹೇಳಲ್ಲ. ನಿಮ್ಮ ಅಕ್ಕ ಎಷ್ಟು ದಿನ ಇರ್ತಾರೆ?",
    ),
    notes=Notes(
        translate="translated into plain English, never Kannada in Latin letters",
        days=' "ನಾಳೆ" is tomorrow and "ನಿನ್ನೆ" is yesterday.',
        hours='ಬೆಳಿಗ್ಗೆ is 10, ಮಧ್ಯಾಹ್ನ is 14, ಸಂಜೆ is 18 and ರಾತ್ರಿ is 19. Hours without "ಬೆಳಿಗ್ಗೆ" are usually PM: "ಏಳು ಗಂಟೆಗೆ" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="ಮತ್ತೆ, ಅಂತ, ಅದಕ್ಕೆ, ಯಾಕಂದ್ರೆ, ಅಂದ್ರೆ",
        mood="ಮನಸ್ಸು, ಮೂಡ್, ಬೇಜಾರು, ಹೇಗಿದ್ದೀನಿ",
        listening="ಹೌದು, ಸರಿ, ಹೂಂ, ಓಕೆ, ಹೌದಾ",
        stop=' Yes for "ಈ ಫೋನ್ ಎಲ್ಲಾ ನಿಲ್ಲಿಸಿ" or "ಇನ್ನು ಫೋನ್ ಮಾಡಬೇಡಿ". No for "ಅಕ್ಕ ಇನ್ನು ಫೋನ್ ಮಾಡಲ್ಲ", which is about someone else.',
    ),
)
