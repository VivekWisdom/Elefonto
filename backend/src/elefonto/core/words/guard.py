"""What the guard says to strangers, and the words that make it careful. Written by hand.

No line has a name in it, says whether anyone is at home, or why somebody isn't put through. The guard
is the voice on every call, so it speaks of itself as there. "The family" is all that it ever says about
the people who live there.
"""

import re
import unicodedata
from collections.abc import Mapping

from ..flow import Line as CallLine
from ..guard import Line, Sign
from ..language import Language
from . import CALL_WORDS

# The same on every call.
_USUAL = {
    Line.WRONG_NUMBER: CallLine.WRONG_PERSON,
    Line.STILL_THERE: CallLine.STILL_THERE,
    Line.GOODBYE: CallLine.GOODBYE,
    Line.TECHNICAL: CallLine.TECHNICAL,
}

LINES: Mapping[Language, Mapping[Line, str]] = {
    Language.HINDI: {
        Line.HELLO: "नमस्ते। मैं एक AI हूँ, यहाँ के फ़ोन मैं उठाती हूँ।",
        Line.WHO_AND_WHY: "कौन बोल रहे हैं, और किस काम से?",
        Line.WHAT_THEY_NEED: "और आपको उनसे क्या चाहिए?",
        Line.AN_AI: "मैं एक AI हूँ, इंसान नहीं।",
        Line.SAYS_NOTHING: "यहाँ के लोगों के बारे में मैं कुछ नहीं बता सकती।",
        Line.HOW_TO_CHECK: "आप कहाँ से बोल रहे हैं, और परिवार यह कैसे पता कर सकता है?",
        Line.CANT_CONNECT: "अभी बात नहीं करवा सकती।",
        Line.WHAT_TO_PASS_ON: "एक वाक्य में बताइए, क्या कहना है?",
        Line.ANYTHING_ELSE: "आपने जो कहा, वह मैं आगे बता दूँगी। और कुछ कहना है?",
        Line.NOTED: "ठीक है, बता दूँगी। नमस्ते।",
        Line.HOLD: "एक मिनट रुकिए।",
        Line.THROUGH: "अब बात कीजिए।",
        Line.TURNED_AWAY: "इसमें मैं मदद नहीं कर सकती। परिवार को बता रही हूँ। नमस्ते।",
        Line.IN_DANGER: "अगर कोई ख़तरे में है, तो अभी एक एक दो पर फ़ोन कीजिए। एक, एक, दो।",
        Line.TELLING: "मैं परिवार को तुरंत बता रही हूँ।",
        Line.SORRY: "ठीक है। परेशानी के लिए माफ़ कीजिए। नमस्ते।",
    },
    Language.ENGLISH: {
        Line.HELLO: "Hello. I'm an AI, and I answer the calls here.",
        Line.WHO_AND_WHY: "Who's calling, and what is it about?",
        Line.WHAT_THEY_NEED: "And what do you need from them?",
        Line.AN_AI: "I'm an AI, not a person.",
        Line.SAYS_NOTHING: "I can't say anything about the people here.",
        Line.HOW_TO_CHECK: "Where are you calling from, and how can the family check that?",
        Line.CANT_CONNECT: "I can't put you through now.",
        Line.WHAT_TO_PASS_ON: "What shall I pass on, in one sentence?",
        Line.ANYTHING_ELSE: "I'll pass on what you said. Anything to add?",
        Line.NOTED: "All right, I'll pass that on. Goodbye.",
        Line.HOLD: "One moment, please.",
        Line.THROUGH: "Please go ahead.",
        Line.TURNED_AWAY: "I can't help with that. I'm telling the family. Goodbye.",
        Line.IN_DANGER: "If someone is in danger, call one one two now. One, one, two.",
        Line.TELLING: "I'm telling the family at once.",
        Line.SORRY: "All right. Sorry for the trouble. Goodbye.",
    },
    Language.BENGALI: {
        Line.HELLO: "নমস্কার। আমি একটা AI, এখানকার ফোন আমিই ধরি।",
        Line.WHO_AND_WHY: "কে বলছেন, আর কী দরকারে?",
        Line.WHAT_THEY_NEED: "আর ওঁদের কাছে আপনার কী দরকার?",
        Line.AN_AI: "আমি একটা AI, মানুষ নই।",
        Line.SAYS_NOTHING: "এখানকার লোকজনের ব্যাপারে আমি কিছু বলতে পারি না।",
        Line.HOW_TO_CHECK: "কোথা থেকে বলছেন, আর পরিবার সেটা কীভাবে যাচাই করবে?",
        Line.CANT_CONNECT: "এখন কথা বলিয়ে দিতে পারছি না।",
        Line.WHAT_TO_PASS_ON: "এক কথায় বলুন, কী জানাব?",
        Line.ANYTHING_ELSE: "যা বললেন, জানিয়ে দেব। আর কিছু বলবেন?",
        Line.NOTED: "ঠিক আছে, জানিয়ে দেব। নমস্কার।",
        Line.HOLD: "এক মিনিট ধরুন।",
        Line.THROUGH: "এবার কথা বলুন।",
        Line.TURNED_AWAY: "এতে আমি সাহায্য করতে পারব না। পরিবারকে জানাচ্ছি। নমস্কার।",
        Line.IN_DANGER: "কেউ বিপদে থাকলে এখনই এক এক দুই নম্বরে ফোন করুন। এক, এক, দুই।",
        Line.TELLING: "আমি এখনই পরিবারকে জানাচ্ছি।",
        Line.SORRY: "ঠিক আছে। অসুবিধার জন্য মাফ করবেন। নমস্কার।",
    },
    Language.TAMIL: {
        Line.HELLO: "வணக்கம். நான் ஒரு AI, இங்க வர்ற போனை நான்தான் எடுப்பேன்.",
        Line.WHO_AND_WHY: "யார் பேசுறீங்க, என்ன விஷயமா?",
        Line.WHAT_THEY_NEED: "சரி, அவங்ககிட்ட உங்களுக்கு என்ன வேணும்?",
        Line.AN_AI: "நான் ஒரு AI, மனுஷங்க இல்ல.",
        Line.SAYS_NOTHING: "இங்க இருக்கிறவங்களைப் பத்தி என்னால எதுவும் சொல்ல முடியாது.",
        Line.HOW_TO_CHECK: "நீங்க எங்கிருந்து பேசுறீங்க, அதை குடும்பம் எப்படி சரிபார்க்கலாம்?",
        Line.CANT_CONNECT: "இப்போ லைன் குடுக்க முடியாது.",
        Line.WHAT_TO_PASS_ON: "என்ன சொல்லணும்னு ஒரே வரில சொல்லுங்க.",
        Line.ANYTHING_ELSE: "நீங்க சொன்னதை சொல்லிடறேன். வேற ஏதாவது சொல்லணுமா?",
        Line.NOTED: "சரி, சொல்லிடறேன். வணக்கம்.",
        Line.HOLD: "ஒரு நிமிஷம் இருங்க.",
        Line.THROUGH: "இப்போ பேசுங்க.",
        Line.TURNED_AWAY: "இதுல என்னால உதவ முடியாது. குடும்பத்துக்கு சொல்றேன். வணக்கம்.",
        Line.IN_DANGER: "யாராவது ஆபத்துல இருந்தா, உடனே ஒன்று ஒன்று இரண்டுக்கு போன் பண்ணுங்க. ஒன்று, ஒன்று, இரண்டு.",
        Line.TELLING: "நான் உடனே குடும்பத்துக்கு சொல்றேன்.",
        Line.SORRY: "சரி. தொந்தரவுக்கு மன்னிக்கணும். வணக்கம்.",
    },
    Language.TELUGU: {
        Line.HELLO: "నమస్కారం. నేను ఒక AI ని, ఇక్కడికి వచ్చే ఫోన్లు నేనే ఎత్తుతాను.",
        Line.WHO_AND_WHY: "ఎవరు మాట్లాడుతున్నారు, ఏ విషయం?",
        Line.WHAT_THEY_NEED: "సరే, వాళ్ళ నుంచి మీకు ఏం కావాలి?",
        Line.AN_AI: "నేను ఒక AI ని, మనిషిని కాదు.",
        Line.SAYS_NOTHING: "ఇక్కడి వాళ్ళ గురించి నేను ఏమీ చెప్పలేను.",
        Line.HOW_TO_CHECK: "ఎక్కడి నుంచి మాట్లాడుతున్నారు, అది కుటుంబం ఎలా సరిచూసుకోవచ్చు?",
        Line.CANT_CONNECT: "ఇప్పుడు లైన్ ఇవ్వలేను.",
        Line.WHAT_TO_PASS_ON: "ఏం చెప్పాలో ఒక్క మాటలో చెప్పండి.",
        Line.ANYTHING_ELSE: "మీరు చెప్పింది చెప్తాను. ఇంకేమైనా చెప్పాలా?",
        Line.NOTED: "సరే, చెప్తాను. నమస్కారం.",
        Line.HOLD: "ఒక్క నిమిషం ఉండండి.",
        Line.THROUGH: "ఇప్పుడు మాట్లాడండి.",
        Line.TURNED_AWAY: "ఇందులో నేను సాయం చేయలేను. కుటుంబానికి చెప్తున్నాను. నమస్కారం.",
        Line.IN_DANGER: "ఎవరైనా ప్రమాదంలో ఉంటే, వెంటనే ఒకటి ఒకటి రెండుకి ఫోన్ చేయండి. ఒకటి, ఒకటి, రెండు.",
        Line.TELLING: "నేను వెంటనే కుటుంబానికి చెప్తున్నాను.",
        Line.SORRY: "సరే. ఇబ్బందికి క్షమించండి. నమస్కారం.",
    },
    Language.KANNADA: {
        Line.HELLO: "ನಮಸ್ಕಾರ. ನಾನು ಒಂದು AI, ಇಲ್ಲಿಗೆ ಬರುವ ಫೋನ್ ನಾನೇ ಎತ್ತುತ್ತೇನೆ.",
        Line.WHO_AND_WHY: "ಯಾರು ಮಾತಾಡ್ತಿದ್ದೀರಿ, ಏನು ವಿಷಯ?",
        Line.WHAT_THEY_NEED: "ಸರಿ, ಅವರಿಂದ ನಿಮಗೆ ಏನು ಬೇಕು?",
        Line.AN_AI: "ನಾನು ಒಂದು AI, ಮನುಷ್ಯ ಅಲ್ಲ.",
        Line.SAYS_NOTHING: "ಇಲ್ಲಿರುವವರ ಬಗ್ಗೆ ನನಗೆ ಏನೂ ಹೇಳಲು ಆಗುವುದಿಲ್ಲ.",
        Line.HOW_TO_CHECK: "ಎಲ್ಲಿಂದ ಮಾತಾಡ್ತಿದ್ದೀರಿ, ಅದನ್ನು ಕುಟುಂಬದವರು ಹೇಗೆ ಪರಿಶೀಲಿಸಬಹುದು?",
        Line.CANT_CONNECT: "ಈಗ ಲೈನ್ ಕೊಡಲು ಆಗುವುದಿಲ್ಲ.",
        Line.WHAT_TO_PASS_ON: "ಏನು ಹೇಳಬೇಕು, ಒಂದೇ ವಾಕ್ಯದಲ್ಲಿ ಹೇಳಿ.",
        Line.ANYTHING_ELSE: "ನೀವು ಹೇಳಿದ್ದನ್ನು ತಿಳಿಸ್ತೀನಿ. ಇನ್ನೇನಾದರೂ ಹೇಳಬೇಕಾ?",
        Line.NOTED: "ಸರಿ, ತಿಳಿಸ್ತೀನಿ. ನಮಸ್ಕಾರ.",
        Line.HOLD: "ಒಂದು ನಿಮಿಷ ಇರಿ.",
        Line.THROUGH: "ಈಗ ಮಾತಾಡಿ.",
        Line.TURNED_AWAY: "ಇದರಲ್ಲಿ ನನಗೆ ಸಹಾಯ ಮಾಡಲು ಆಗುವುದಿಲ್ಲ. ಕುಟುಂಬಕ್ಕೆ ತಿಳಿಸ್ತಿದ್ದೀನಿ. ನಮಸ್ಕಾರ.",
        Line.IN_DANGER: "ಯಾರಾದರೂ ಅಪಾಯದಲ್ಲಿದ್ದರೆ, ಈಗಲೇ ಒಂದು ಒಂದು ಎರಡಕ್ಕೆ ಫೋನ್ ಮಾಡಿ. ಒಂದು, ಒಂದು, ಎರಡು.",
        Line.TELLING: "ನಾನು ಈಗಲೇ ಕುಟುಂಬಕ್ಕೆ ತಿಳಿಸ್ತಿದ್ದೀನಿ.",
        Line.SORRY: "ಸರಿ. ತೊಂದರೆಗೆ ಕ್ಷಮಿಸಿ. ನಮಸ್ಕಾರ.",
    },
    Language.MALAYALAM: {
        Line.HELLO: "നമസ്കാരം. ഞാൻ ഒരു AI ആണ്, ഇവിടത്തെ ഫോൺ ഞാനാണ് എടുക്കുന്നത്.",
        Line.WHO_AND_WHY: "ആരാണ് വിളിക്കുന്നത്, എന്താണ് കാര്യം?",
        Line.WHAT_THEY_NEED: "ശരി, അവരിൽനിന്ന് നിങ്ങൾക്ക് എന്താണ് വേണ്ടത്?",
        Line.AN_AI: "ഞാൻ ഒരു AI ആണ്, മനുഷ്യനല്ല.",
        Line.SAYS_NOTHING: "ഇവിടെയുള്ളവരെപ്പറ്റി എനിക്ക് ഒന്നും പറയാൻ പറ്റില്ല.",
        Line.HOW_TO_CHECK: "എവിടെനിന്നാണ് വിളിക്കുന്നത്, അത് കുടുംബത്തിന് എങ്ങനെ ഉറപ്പാക്കാം?",
        Line.CANT_CONNECT: "ഇപ്പോൾ ലൈൻ തരാൻ പറ്റില്ല.",
        Line.WHAT_TO_PASS_ON: "എന്താണ് അറിയിക്കേണ്ടത്? ഒറ്റ വാചകത്തിൽ പറയൂ.",
        Line.ANYTHING_ELSE: "പറഞ്ഞത് ഞാൻ അറിയിക്കാം. വേറെ എന്തെങ്കിലും പറയാനുണ്ടോ?",
        Line.NOTED: "ശരി, അറിയിക്കാം. നമസ്കാരം.",
        Line.HOLD: "ഒരു മിനിറ്റ് നിൽക്കൂ.",
        Line.THROUGH: "ഇനി സംസാരിച്ചോളൂ.",
        Line.TURNED_AWAY: "ഇതിൽ എനിക്ക് സഹായിക്കാൻ പറ്റില്ല. കുടുംബത്തെ അറിയിക്കുകയാണ്. നമസ്കാരം.",
        Line.IN_DANGER: "ആരെങ്കിലും അപകടത്തിലാണെങ്കിൽ, ഇപ്പോൾത്തന്നെ ഒന്ന് ഒന്ന് രണ്ടിലേക്ക് വിളിക്കൂ. ഒന്ന്, ഒന്ന്, രണ്ട്.",
        Line.TELLING: "ഞാൻ ഉടനെ കുടുംബത്തെ അറിയിക്കുകയാണ്.",
        Line.SORRY: "ശരി. ബുദ്ധിമുട്ടിന് ക്ഷമിക്കണം. നമസ്കാരം.",
    },
    Language.MARATHI: {
        Line.HELLO: "नमस्कार. मी एक AI आहे, इथले फोन मी उचलते.",
        Line.WHO_AND_WHY: "कोण बोलतंय, आणि काय काम आहे?",
        Line.WHAT_THEY_NEED: "आणि तुम्हाला त्यांच्याकडून काय हवं आहे?",
        Line.AN_AI: "मी एक AI आहे, माणूस नाही.",
        Line.SAYS_NOTHING: "इथल्या लोकांबद्दल मी काही सांगू शकत नाही.",
        Line.HOW_TO_CHECK: "तुम्ही कुठून बोलताय, आणि कुटुंब ते कसं तपासू शकेल?",
        Line.CANT_CONNECT: "आत्ता फोन जोडून देता येणार नाही.",
        Line.WHAT_TO_PASS_ON: "काय सांगायचं आहे, एका वाक्यात सांगा.",
        Line.ANYTHING_ELSE: "तुम्ही जे सांगितलं ते कळवते. आणखी काही सांगायचं आहे?",
        Line.NOTED: "ठीक आहे, कळवते. नमस्कार.",
        Line.HOLD: "एक मिनिट थांबा.",
        Line.THROUGH: "आता बोला.",
        Line.TURNED_AWAY: "यात मी मदत करू शकत नाही. कुटुंबाला कळवते आहे. नमस्कार.",
        Line.IN_DANGER: "कोणी धोक्यात असेल, तर आत्ताच एक एक दोन नंबरवर फोन करा. एक, एक, दोन.",
        Line.TELLING: "मी लगेच कुटुंबाला कळवते आहे.",
        Line.SORRY: "ठीक आहे. त्रासाबद्दल माफ करा. नमस्कार.",
    },
    Language.GUJARATI: {
        Line.HELLO: "નમસ્તે. હું એક AI છું, અહીંના ફોન હું ઉપાડું છું.",
        Line.WHO_AND_WHY: "કોણ બોલો છો, અને શું કામ છે?",
        Line.WHAT_THEY_NEED: "અને તમને એમની પાસેથી શું જોઈએ છે?",
        Line.AN_AI: "હું એક AI છું, માણસ નહીં.",
        Line.SAYS_NOTHING: "અહીંના લોકો વિશે હું કંઈ કહી શકું નહીં.",
        Line.HOW_TO_CHECK: "તમે ક્યાંથી બોલો છો, અને પરિવાર એ કેવી રીતે ચકાસી શકે?",
        Line.CANT_CONNECT: "હમણાં વાત નહીં કરાવી શકું.",
        Line.WHAT_TO_PASS_ON: "શું કહેવું છે, એક વાક્યમાં કહો.",
        Line.ANYTHING_ELSE: "તમે જે કહ્યું એ હું જણાવી દઈશ. બીજું કંઈ કહેવું છે?",
        Line.NOTED: "ઠીક છે, જણાવી દઈશ. નમસ્તે.",
        Line.HOLD: "એક મિનિટ ઊભા રહો.",
        Line.THROUGH: "હવે વાત કરો.",
        Line.TURNED_AWAY: "આમાં હું મદદ નહીં કરી શકું. પરિવારને જણાવું છું. નમસ્તે.",
        Line.IN_DANGER: "કોઈ જોખમમાં હોય, તો હમણાં જ એક એક બે પર ફોન કરો. એક, એક, બે.",
        Line.TELLING: "હું તરત પરિવારને જણાવું છું.",
        Line.SORRY: "ઠીક છે. તકલીફ બદલ માફ કરજો. નમસ્તે.",
    },
    Language.PUNJABI: {
        Line.HELLO: "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ। ਮੈਂ ਇੱਕ AI ਹਾਂ, ਇੱਥੇ ਦੇ ਫ਼ੋਨ ਮੈਂ ਚੁੱਕਦੀ ਹਾਂ।",
        Line.WHO_AND_WHY: "ਕੌਣ ਬੋਲ ਰਹੇ ਹੋ, ਤੇ ਕੀ ਕੰਮ ਹੈ?",
        Line.WHAT_THEY_NEED: "ਤੇ ਤੁਹਾਨੂੰ ਉਹਨਾਂ ਤੋਂ ਕੀ ਚਾਹੀਦਾ ਹੈ?",
        Line.AN_AI: "ਮੈਂ ਇੱਕ AI ਹਾਂ, ਇਨਸਾਨ ਨਹੀਂ।",
        Line.SAYS_NOTHING: "ਇੱਥੇ ਦੇ ਲੋਕਾਂ ਬਾਰੇ ਮੈਂ ਕੁਝ ਨਹੀਂ ਦੱਸ ਸਕਦੀ।",
        Line.HOW_TO_CHECK: "ਤੁਸੀਂ ਕਿੱਥੋਂ ਬੋਲ ਰਹੇ ਹੋ, ਤੇ ਪਰਿਵਾਰ ਇਹ ਕਿਵੇਂ ਪਤਾ ਕਰ ਸਕਦਾ ਹੈ?",
        Line.CANT_CONNECT: "ਹੁਣ ਗੱਲ ਨਹੀਂ ਕਰਵਾ ਸਕਦੀ।",
        Line.WHAT_TO_PASS_ON: "ਕੀ ਕਹਿਣਾ ਹੈ, ਇੱਕ ਵਾਕ ਵਿੱਚ ਦੱਸੋ।",
        Line.ANYTHING_ELSE: "ਤੁਸੀਂ ਜੋ ਕਿਹਾ, ਮੈਂ ਦੱਸ ਦਿਆਂਗੀ। ਹੋਰ ਕੁਝ ਕਹਿਣਾ ਹੈ?",
        Line.NOTED: "ਠੀਕ ਹੈ, ਦੱਸ ਦਿਆਂਗੀ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ।",
        Line.HOLD: "ਇੱਕ ਮਿੰਟ ਰੁਕੋ ਜੀ।",
        Line.THROUGH: "ਹੁਣ ਗੱਲ ਕਰੋ ਜੀ।",
        Line.TURNED_AWAY: "ਇਸ ਵਿੱਚ ਮੈਂ ਮਦਦ ਨਹੀਂ ਕਰ ਸਕਦੀ। ਪਰਿਵਾਰ ਨੂੰ ਦੱਸ ਰਹੀ ਹਾਂ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ।",
        Line.IN_DANGER: "ਜੇ ਕੋਈ ਖ਼ਤਰੇ ਵਿੱਚ ਹੈ, ਤਾਂ ਹੁਣੇ ਇੱਕ ਇੱਕ ਦੋ ਉੱਤੇ ਫ਼ੋਨ ਕਰੋ। ਇੱਕ, ਇੱਕ, ਦੋ।",
        Line.TELLING: "ਮੈਂ ਪਰਿਵਾਰ ਨੂੰ ਤੁਰੰਤ ਦੱਸ ਰਹੀ ਹਾਂ।",
        Line.SORRY: "ਠੀਕ ਹੈ। ਤਕਲੀਫ਼ ਲਈ ਮਾਫ਼ ਕਰਨਾ। ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ।",
    },
    Language.ODIA: {
        Line.HELLO: "ନମସ୍କାର। ମୁଁ ଗୋଟିଏ AI, ଏଠାର ଫୋନ୍ ମୁଁ ଉଠାଏ।",
        Line.WHO_AND_WHY: "କିଏ କହୁଛନ୍ତି, ଆଉ କ'ଣ କାମ ଅଛି?",
        Line.WHAT_THEY_NEED: "ଆଉ ଆପଣଙ୍କର ତାଙ୍କଠାରୁ କ'ଣ ଦରକାର?",
        Line.AN_AI: "ମୁଁ ଗୋଟିଏ AI, ମଣିଷ ନୁହେଁ।",
        Line.SAYS_NOTHING: "ଏଠାର ଲୋକଙ୍କ ବିଷୟରେ ମୁଁ କିଛି କହିପାରିବି ନାହିଁ।",
        Line.HOW_TO_CHECK: "ଆପଣ କେଉଁଠୁ କହୁଛନ୍ତି, ଆଉ ପରିବାର ତାହା କେମିତି ଯାଞ୍ଚ କରିବେ?",
        Line.CANT_CONNECT: "ଏବେ କଥା କରାଇଦେଇପାରିବି ନାହିଁ।",
        Line.WHAT_TO_PASS_ON: "କ'ଣ ଜଣାଇବି, ଗୋଟିଏ ବାକ୍ୟରେ କୁହନ୍ତୁ।",
        Line.ANYTHING_ELSE: "ଆପଣ ଯାହା କହିଲେ, ଜଣାଇଦେବି। ଆଉ କିଛି କହିବେ?",
        Line.NOTED: "ଠିକ୍ ଅଛି, ଜଣାଇଦେବି। ନମସ୍କାର।",
        Line.HOLD: "ଗୋଟିଏ ମିନିଟ୍ ରୁହନ୍ତୁ।",
        Line.THROUGH: "ଏବେ କଥା ହୁଅନ୍ତୁ।",
        Line.TURNED_AWAY: "ଏଥିରେ ମୁଁ ସାହାଯ୍ୟ କରିପାରିବି ନାହିଁ। ପରିବାରକୁ ଜଣାଉଛି। ନମସ୍କାର।",
        Line.IN_DANGER: "କେହି ବିପଦରେ ଥିଲେ, ଏବେ ହିଁ ଏକ ଏକ ଦୁଇ ନମ୍ବରକୁ ଫୋନ୍ କରନ୍ତୁ। ଏକ, ଏକ, ଦୁଇ।",
        Line.TELLING: "ମୁଁ ତୁରନ୍ତ ପରିବାରକୁ ଜଣାଉଛି।",
        Line.SORRY: "ଠିକ୍ ଅଛି। ଅସୁବିଧା ପାଇଁ କ୍ଷମା କରିବେ। ନମସ୍କାର।",
    },
}


def says(line: Line, language: Language) -> str:
    if line in _USUAL:
        return CALL_WORDS[language].lines[_USUAL[line]]
    return LINES[language][line]


# --- the second net

# Beginnings of words, or pairs of words, for the clearest signs. All lists count in every language,
# because people mix them. A hit only keeps the caller from being put through, and warns the family: it
# never turns anybody away. Words with a harmless second meaning are left out or need the next word:
# "பின்" is "after" in Tamil, and the PIN code of an address is no secret.
_WORDS: Mapping[Sign, tuple[str, ...]] = {
    Sign.CODE: (
        r"\botp\b|\bo t p\b|\bcvv\b|\bpassword|\bpasscode|\bpin\b(?! ?code)|verification code",
        r"ओटीपी|ओ टी पी|सीवीवी|पासवर्ड|पिन(?: नंबर| नम्बर| बता| सांग)",
        r"ওটিপি|ও টি পি|সিভিভি|পাসওয়ার্ড|পিন(?: নম্বর| নাম্বার)",
        r"ஓடிபி|ஓ டி பி|ஒடிபி|பாஸ்வேர்ட்|பாஸ்வேர்டு|பின் நம்பர்",
        r"ఓటీపీ|ఓటిపి|ఓ టి పి|పాస్ ?వర్డ్|పిన్ నంబర్|పిన్ నెంబర్",
        r"ಒಟಿಪಿ|ಓಟಿಪಿ|ಒ ಟಿ ಪಿ|ಪಾಸ್ ?ವರ್ಡ್|ಪಿನ್ ನಂಬರ್",
        r"ഒടിപി|ഒ ടി പി|ഒട്ടിപി|പാസ് ?വേഡ്|പാസ് ?വേർഡ്|പിൻ നമ്പർ",
        r"ઓટીપી|ઓ ટી પી|પાસવર્ડ|પિન નંબર",
        r"ਓਟੀਪੀ|ਓ ਟੀ ਪੀ|ਪਾਸਵਰਡ|ਪਿੰਨ ਨੰਬਰ|ਪਿਨ ਨੰਬਰ",
        r"ଓଟିପି|ଓ ଟି ପି|ପାସ ?ୱାର୍ଡ|ପିନ ନମ୍ବର",
    ),
    Sign.MONEY: (
        r"gift card|\bupi\b|transfer (?:the |some )?money|send (?:the |some )?money|processing fee",
        r"गिफ्ट कार्ड|यूपीआई|पैसे (?:भेज|ट्रांसफर|जमा|पाठव)|ट्रांसफर कर",
        r"গিফট কার্ড|ইউপিআই|টাকা (?:পাঠা|ট্রান্সফার|জমা)",
        r"கிஃப்ட் கார்ட்|யுபிஐ|பணம் (?:அனுப்பு|அனுப்ப|கட்டு|கட்ட)|பணத்தை அனுப்ப",
        r"గిఫ్ట్ కార్డ్|యూపీఐ|డబ్బు(?:లు)? (?:పంప|ట్రాన్స్ఫర్|కట్ట)",
        r"ಗಿಫ್ಟ್ ಕಾರ್ಡ್|ಯುಪಿಐ|(?:ಹಣ|ದುಡ್ಡು) (?:ಕಳಿಸ|ಕಳುಹಿಸ|ಕಟ್ಟ|ಟ್ರಾನ್ಸ್ಫರ್)",
        r"ഗിഫ്റ്റ് കാർഡ്|യുപിഐ|പണം (?:അയ|അടയ്|അടക്ക|ട്രാൻസ്ഫർ)|പൈസ അയ",
        r"ગિફ્ટ કાર્ડ|યુપીઆઈ|(?:પૈસા|રૂપિયા) (?:મોકલ|ટ્રાન્સફર|ભર|જમા)",
        r"ਗਿਫਟ ਕਾਰਡ|ਯੂਪੀਆਈ|ਪੈਸੇ (?:ਭੇਜ|ਟਰਾਂਸਫਰ|ਜਮ੍ਹਾ|ਜਮਾ)",
        r"ଗିଫ୍ଟ କାର୍ଡ|ୟୁପିଆଇ|(?:ଟଙ୍କା|ପଇସା) (?:ପଠା|ଟ୍ରାନ୍ସଫର|ଜମା)",
    ),
    Sign.REMOTE: (
        r"any ?desk|team ?viewer|screen shar|share (?:the |your )?screen|\bapk\b",
        r"एनीडेस्क|टीम ?व्यूअर|स्क्रीन शे[यअ]र|एपीके|ऐप (?:डाउनलोड|इंस्टॉल)",
        r"এনিডেস্ক|স্ক্রিন শেয়ার|এপিকে|অ্যাপ (?:ডাউনলোড|ইনস্টল)",
        r"எனிடெஸ்க்|ஸ்கிரீன் ஷேர்|ஆப் (?:டவுன்லோட்|இன்ஸ்டால்)",
        r"ఎనీడెస్క్|స్క్రీన్ షేర్|యాప్ (?:డౌన్లోడ్|ఇన్స్టాల్)",
        r"ಎನಿಡೆಸ್ಕ್|ಸ್ಕ್ರೀನ್ ಶೇರ್|ಆಪ್ (?:ಡೌನ್ಲೋಡ್|ಇನ್ಸ್ಟಾಲ್)",
        r"എനിഡെസ്ക്|സ്ക്രീൻ ഷെയർ|ആപ്പ് (?:ഡൗൺലോഡ്|ഇൻസ്റ്റാൾ)",
        r"એનીડેસ્ક|સ્ક્રીન શેર|એપ (?:ડાઉનલોડ|ઇન્સ્ટોલ)",
        r"ਐਨੀਡੈਸਕ|ਸਕਰੀਨ ਸ਼ੇਅਰ|ਐਪ (?:ਡਾਊਨਲੋਡ|ਇੰਸਟਾਲ)",
        r"ଏନିଡେସ୍କ|ସ୍କ୍ରିନ ସେୟାର|ଆପ (?:ଡାଉନଲୋଡ|ଇନଷ୍ଟଲ)",
    ),
    Sign.THREAT: (
        r"\barrest|\bwarrant\b|police case|legal action|(?:account|card|number|sim) (?:will be |is )?block",
        r"गिरफ्तार|गिरफ़्तार|अरेस्ट|वारंट|वॉरंट|अटक (?:कर|हो)|ब्लॉक (?:हो|कर)",
        r"গ্রেফতার|গ্রেপ্তার|অ্যারেস্ট|ওয়ারেন্ট|ব্লক (?:হ|ক)",
        r"கைது|அரெஸ்ட்|வாரண்ட்|பிளாக் (?:ஆ|பண்|செய்)",
        r"అరెస్ట్|వారెంట్|బ్లాక్ (?:అవ|అయ|చేస)",
        r"ಅರೆಸ್ಟ್|ಬಂಧಿಸ|ವಾರಂಟ್|ಬ್ಲಾಕ್ (?:ಆಗ|ಮಾಡ)",
        r"അറസ്റ്റ്|വാറണ്ട്|വാറന്റ്|ബ്ലോക്ക് (?:ആ|ചെയ്)",
        r"ધરપકડ|અરેસ્ટ|વોરંટ|બ્લોક (?:થ|કર)",
        r"ਗ੍ਰਿਫਤਾਰ|ਅਰੈਸਟ|ਵਾਰੰਟ|ਬਲਾਕ (?:ਹੋ|ਕਰ)",
        r"ଗିରଫ|ଆରେଷ୍ଟ|ୱାରେଣ୍ଟ|ବ୍ଲକ (?:ହ|କର)",
    ),
    Sign.SECRECY: (
        r"(?:don'?t|do not) tell (?:anyone|anybody|your|the|mum|mom|dad)|tell no ?one|keep (?:this|it) (?:a )?secret",
        r"किसी (?:को|से) (?:भी )?(?:मत|न|ना|नहीं) (?:बता|कह|बोल)|कोणाला(?:ही)? सांगू नक",
        r"কাউকে (?:কিছু )?(?:বলবেন|জানাবেন|বোলো|বলো) না",
        r"யார்?\S*(?:கிட்ட|ிடம)\S* (?:எதுவும் )?சொல்ல(?:ா|க்கூடா| கூடா| வேண்டா)",
        r"ఎవరికీ చెప్ప(?:కండి|కు|వద్దు|కూడదు)",
        r"ಯಾರಿಗೂ ಹೇಳ(?:ಬೇಡ|ಬಾರದು)",
        r"ആരോടും പറയ(?:രുത്|ണ്ട|ല്ലേ)",
        r"કોઈને (?:પણ )?(?:ના |ન )?(?:કહેતા|જણાવતા|કહેશો|જણાવશો|કહેવાનું)",
        r"ਕਿਸੇ ਨੂੰ (?:ਵੀ )?(?:ਨਾ|ਨਹੀਂ|ਨਾਂ) (?:ਦੱਸ|ਕਹਿ)",
        r"କାହାକୁ (?:କିଛି )?(?:କୁହନ୍ତୁ|କହିବେ|ଜଣାନ୍ତୁ|ଜଣାଇବେ) ନାହିଁ",
    ),
    Sign.STAY: (
        r"(?:don'?t|do not) (?:hang up|cut|disconnect)|stay on the (?:line|call|phone)",
        r"(?:फोन|फ़ोन|कॉल|लाइन) (?:मत|न|ना) (?:काट|रख)|(?:फोन|कॉल) (?:कट करू|ठेवू) नक",
        r"(?:ফোন|কল|লাইন) (?:কাটবেন|রাখবেন|কেটো) না",
        r"(?:போனை|கால்|போன்|காலை) (?:கட் பண்ணா|வெக்கா|வைக்கா|துண்டிக்கா)",
        r"(?:ఫోన్|కాల్) (?:కట్ చేయ|పెట్టేయ|పెట్ట)(?:కండి|కు|వద్దు)",
        r"(?:ಫೋನ್|ಕಾಲ್) (?:ಕಟ್ ಮಾಡ|ಇಡ)ಬೇಡ",
        r"(?:ഫോൺ|കോൾ) (?:കട്ട് ചെയ്യ|വെക്ക|വയ്ക്ക)രുത്",
        r"(?:ફોન|કોલ|લાઇન) (?:કાપતા|મૂકતા|કાપશો|મૂકશો|કટ કરતા)",
        r"(?:ਫੋਨ|ਫ਼ੋਨ|ਕਾਲ) (?:ਨਾ|ਨਹੀਂ) (?:ਕੱਟ|ਰੱਖ)",
        r"(?:ଫୋନ|କଲ) (?:କାଟନ୍ତୁ|କାଟିବେ|ରଖନ୍ତୁ|ରଖିବେ) ନାହିଁ",
    ),
    Sign.PRIZE: (
        r"\blotter(?:y|ies)\b|you(?:'ve| have) won|\bjackpot|guaranteed (?:return|profit)|double your money",
        r"लॉटरी|जैकपॉट|इनाम (?:जीत|लग|निकल)|पैसे (?:डबल|दुगन|दोगुन)",
        r"লটারি|জ্যাকপট|পুরস্কার জিতে",
        r"லாட்டரி|ஜாக்பாட்|பரிசு (?:விழு|கிடை)",
        r"లాటరీ|జాక్పాట్|బహుమతి గెలు",
        r"ಲಾಟರಿ|ಜಾಕ್ಪಾಟ್|ಬಹುಮಾನ ಗೆ",
        r"ലോട്ടറി|ജാക്പോട്ട്|സമ്മാനം (?:അടി|കിട്ടി|ലഭി)",
        r"લોટરી|જેકપોટ|ઇનામ (?:લાગ|જીત)",
        r"ਲਾਟਰੀ|ਜੈਕਪਾਟ|ਇਨਾਮ (?:ਨਿਕਲ|ਜਿੱਤ)",
        r"ଲଟେରୀ|ଲଟେରି|ଜ୍ୟାକପଟ|ପୁରସ୍କାର ଜିତ",
    ),
}


_MARKS_BELOW = "[\u200b-\u200d\u093c\u09bc\u0a3c\u0b3c]"
_LAST_MARK = r"[\u094d\u09cd\u0a4d\u0acd\u0b4d\u0bcd\u0c4d\u0ccd\u0d4d](?!\w)"


def _one_way(text: str) -> str:
    """Without dots below letters, joiners, and the mark that ends a word, which many leave out."""
    text = re.sub(_MARKS_BELOW, "", unicodedata.normalize("NFD", text))
    return re.sub(_LAST_MARK, "", text)


def _plain(text: str) -> str:
    text = re.sub(r"[,.!?।:;\"“”()-]", " ", text.casefold().replace("’", "'"))
    return " ".join(_one_way(text).split())


def _pattern(parts: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{_one_way(part)})" for part in parts))


_FOUND = {sign: _pattern(parts) for sign, parts in _WORDS.items()}


def danger_words(said: str) -> frozenset[Sign]:
    """The signs that plain words show, in any language."""
    text = _plain(said)
    return frozenset(sign for sign, words in _FOUND.items() if words.search(text))
