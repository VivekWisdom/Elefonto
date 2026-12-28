"""What the AI says on a family call, in each language. Written by hand, and to everyone alike: whole
sentences, nothing that shows whether anyone is a man or a woman, and never that help is coming.

"Please say it once more" is the line of a translated call between two (`Line.SAY_AGAIN`).
"""

from collections.abc import Mapping
from enum import StrEnum

from ..flow import Line
from ..language import Language
from . import CALL_WORDS


class Says(StrEnum):
    HELLO = "hello"  # to each who comes in: it is an AI, and it hears everyone
    EMERGENCY = "emergency"
    STOPS = "stops"  # someone sent it away, its time is up, or it broke
    SOON = "soon"  # it has two minutes left
    PAUSE = "pause"  # it can't keep up
    BACK = "back"
    MISSED = "missed"  # to those who can't hear a sentence that the others could
    AGAIN = "again"  # to whoever spoke, when nobody could


# Nobody is translated for until these are ready in their language. The rest may come later.
FIRST = (Says.HELLO, Says.EMERGENCY, Says.STOPS)

_LINES: Mapping[Language, Mapping[Says, str]] = {
    Language.HINDI: {
        Says.HELLO: "मैं {name} हूँ, एक AI। मैं यहाँ सबकी बात सुनकर अनुवाद करती हूँ, पर कुछ भी सेव नहीं करती। मेरे बिना बात करनी हो, तो बटन दबाइए।",
        Says.EMERGENCY: "यह इमरजेंसी लग रही है। अभी एक एक दो पर फ़ोन कीजिए। एक, एक, दो। सब लोग अभी भी लाइन पर हैं।",
        Says.STOPS: "अब मैं अनुवाद बंद कर रही हूँ। आप सब बात करते रहिए।",
        Says.SOON: "दो मिनट बाद मुझे अनुवाद बंद करना होगा।",
        Says.PAUSE: "मैं अभी अनुवाद नहीं कर पा रही हूँ। थोड़ी देर आप सब एक-दूसरे को सीधे सुनेंगे।",
        Says.BACK: "अब मैं फिर से अनुवाद कर रही हूँ।",
        Says.MISSED: "मैं पिछली बात का अनुवाद नहीं कर पाई।",
    },
    Language.ENGLISH: {
        Says.HELLO: "I'm {name}, an AI. I hear everyone here and translate, but I save nothing you say. To talk without me, press the button.",
        Says.EMERGENCY: "This sounds like an emergency. Please call one one two right now. One, one, two. Everyone is still on the line.",
        Says.STOPS: "I'm going to stop translating now. You can all keep talking.",
        Says.SOON: "In two minutes I'll have to stop translating.",
        Says.PAUSE: "I can't translate at the moment. For a while you'll hear each other directly.",
        Says.BACK: "I'm translating again.",
        Says.MISSED: "I couldn't translate what was just said.",
    },
    Language.BENGALI: {
        Says.HELLO: "আমি {name}, একটা AI। আমি এখানে সবার কথা শুনে অনুবাদ করি, কিন্তু কিছুই সেভ করি না। আমাকে ছাড়া কথা বলতে চাইলে বাটনটা টিপুন।",
        Says.EMERGENCY: "এটা ইমার্জেন্সি বলে মনে হচ্ছে। এখনই এক এক দুই নম্বরে ফোন করুন। এক, এক, দুই। সবাই এখনও লাইনে আছেন।",
        Says.STOPS: "আমি এখন অনুবাদ বন্ধ করছি। আপনারা সবাই কথা বলতে থাকুন।",
        Says.SOON: "দু মিনিট পরে আমাকে অনুবাদ বন্ধ করতে হবে।",
        Says.PAUSE: "আমি এই মুহূর্তে অনুবাদ করতে পারছি না। কিছুক্ষণ আপনারা একে অপরের কথা সরাসরি শুনবেন।",
        Says.BACK: "আমি আবার অনুবাদ করছি।",
        Says.MISSED: "এইমাত্র যা বলা হল, আমি তার অনুবাদ করতে পারিনি।",
    },
    Language.TAMIL: {
        Says.HELLO: "நான் {name}, ஒரு AI. இங்க எல்லாரும் பேசுறதை கேட்டு மொழிபெயர்க்கிறேன், ஆனா எதையும் சேமிக்க மாட்டேன். நான் இல்லாம பேசணும்னா, பட்டனை அழுத்துங்க.",
        Says.EMERGENCY: "இது எமர்ஜென்சி மாதிரி தெரியுது. உடனே ஒன்று ஒன்று இரண்டுக்கு போன் பண்ணுங்க. ஒன்று, ஒன்று, இரண்டு. எல்லாரும் இன்னும் லைன்ல இருக்காங்க.",
        Says.STOPS: "நான் இப்போ மொழிபெயர்ப்பை நிறுத்துறேன். நீங்க எல்லாரும் தொடர்ந்து பேசுங்க.",
        Says.SOON: "ரெண்டு நிமிஷத்துல நான் மொழிபெயர்ப்பை நிறுத்தணும்.",
        Says.PAUSE: "என்னால இப்போ மொழிபெயர்க்க முடியல. கொஞ்ச நேரம் நீங்க ஒருத்தரை ஒருத்தர் நேரடியா கேட்பீங்க.",
        Says.BACK: "நான் மறுபடியும் மொழிபெயர்க்கிறேன்.",
        Says.MISSED: "இப்போ சொன்னதை என்னால மொழிபெயர்க்க முடியல.",
    },
    Language.TELUGU: {
        Says.HELLO: "నేను {name}, ఒక AI ని. ఇక్కడ అందరి మాటలూ విని అనువాదం చేస్తాను, కానీ ఏదీ సేవ్ చేయను. నేను లేకుండా మాట్లాడాలంటే, బటన్ నొక్కండి.",
        Says.EMERGENCY: "ఇది ఎమర్జెన్సీ లా అనిపిస్తోంది. వెంటనే ఒకటి ఒకటి రెండుకి ఫోన్ చేయండి. ఒకటి, ఒకటి, రెండు. అందరూ ఇంకా లైన్ లోనే ఉన్నారు.",
        Says.STOPS: "నేను ఇప్పుడు అనువాదం ఆపుతున్నాను. మీరందరూ మాట్లాడుకుంటూ ఉండండి.",
        Says.SOON: "రెండు నిమిషాల తర్వాత నేను అనువాదం ఆపాలి.",
        Says.PAUSE: "నేను ఇప్పుడు అనువాదం చేయలేకపోతున్నాను. కాసేపు మీరు ఒకరి మాట ఒకరు నేరుగా వింటారు.",
        Says.BACK: "నేను మళ్ళీ అనువాదం చేస్తున్నాను.",
        Says.MISSED: "ఇప్పుడు చెప్పినదాన్ని నేను అనువదించలేకపోయాను.",
    },
    Language.KANNADA: {
        Says.HELLO: "ನಾನು {name}, ಒಂದು AI. ಇಲ್ಲಿ ಎಲ್ಲರ ಮಾತನ್ನೂ ಕೇಳಿ ಅನುವಾದ ಮಾಡ್ತೀನಿ, ಆದರೆ ಏನನ್ನೂ ಸೇವ್ ಮಾಡಲ್ಲ. ನಾನಿಲ್ಲದೆ ಮಾತಾಡಬೇಕಂದ್ರೆ, ಬಟನ್ ಒತ್ತಿ.",
        Says.EMERGENCY: "ಇದು ಎಮರ್ಜೆನ್ಸಿ ಅನ್ನಿಸುತ್ತಿದೆ. ಈಗಲೇ ಒಂದು ಒಂದು ಎರಡಕ್ಕೆ ಫೋನ್ ಮಾಡಿ. ಒಂದು, ಒಂದು, ಎರಡು. ಎಲ್ಲರೂ ಇನ್ನೂ ಲೈನ್‌ನಲ್ಲೇ ಇದ್ದಾರೆ.",
        Says.STOPS: "ನಾನು ಈಗ ಅನುವಾದ ನಿಲ್ಲಿಸ್ತೀನಿ. ನೀವೆಲ್ಲರೂ ಮಾತು ಮುಂದುವರಿಸಿ.",
        Says.SOON: "ಎರಡು ನಿಮಿಷದ ನಂತರ ನಾನು ಅನುವಾದ ನಿಲ್ಲಿಸಬೇಕು.",
        Says.PAUSE: "ನನಗೆ ಈಗ ಅನುವಾದ ಮಾಡಲು ಆಗ್ತಿಲ್ಲ. ಸ್ವಲ್ಪ ಹೊತ್ತು ನೀವು ಒಬ್ಬರ ಮಾತನ್ನು ಒಬ್ಬರು ನೇರವಾಗಿ ಕೇಳ್ತೀರಿ.",
        Says.BACK: "ನಾನು ಮತ್ತೆ ಅನುವಾದ ಮಾಡ್ತಿದ್ದೀನಿ.",
        Says.MISSED: "ಈಗ ಹೇಳಿದ್ದನ್ನು ಅನುವಾದಿಸಲು ನನಗೆ ಆಗಲಿಲ್ಲ.",
    },
    Language.MALAYALAM: {
        Says.HELLO: "ഞാൻ {name}, ഒരു AI ആണ്. ഇവിടെ എല്ലാവരും പറയുന്നത് കേട്ട് വിവർത്തനം ചെയ്യാം, പക്ഷേ ഒന്നും സേവ് ചെയ്യില്ല. ഞാനില്ലാതെ സംസാരിക്കണമെങ്കിൽ, ബട്ടൺ അമർത്തൂ.",
        Says.EMERGENCY: "ഇത് എമർജൻസി ആണെന്ന് തോന്നുന്നു. ഇപ്പോൾത്തന്നെ ഒന്ന് ഒന്ന് രണ്ടിലേക്ക് വിളിക്കൂ. ഒന്ന്, ഒന്ന്, രണ്ട്. എല്ലാവരും ഇപ്പോഴും ലൈനിലുണ്ട്.",
        Says.STOPS: "ഞാൻ ഇപ്പോൾ വിവർത്തനം നിർത്തുകയാണ്. നിങ്ങളെല്ലാവരും സംസാരം തുടരൂ.",
        Says.SOON: "രണ്ട് മിനിറ്റ് കഴിഞ്ഞാൽ എനിക്ക് വിവർത്തനം നിർത്തണം.",
        Says.PAUSE: "എനിക്ക് ഇപ്പോൾ വിവർത്തനം ചെയ്യാൻ കഴിയുന്നില്ല. കുറച്ചുനേരം നിങ്ങൾ പരസ്പരം നേരിട്ട് കേൾക്കും.",
        Says.BACK: "ഞാൻ വീണ്ടും വിവർത്തനം ചെയ്യുന്നുണ്ട്.",
        Says.MISSED: "ഇപ്പോൾ പറഞ്ഞത് എനിക്ക് വിവർത്തനം ചെയ്യാൻ കഴിഞ്ഞില്ല.",
    },
    Language.MARATHI: {
        Says.HELLO: "मी {name}, एक AI. मी इथे सगळ्यांचं बोलणं ऐकून भाषांतर करते, पण काहीही सेव्ह करत नाही. माझ्याशिवाय बोलायचं असेल, तर बटण दाबा.",
        Says.EMERGENCY: "ही इमर्जन्सी वाटते आहे. आत्ताच एक एक दोन नंबरवर फोन करा. एक, एक, दोन. सगळे अजून लाईनवरच आहेत.",
        Says.STOPS: "मी आता भाषांतर थांबवते आहे. तुम्ही सगळे बोलत राहा.",
        Says.SOON: "दोन मिनिटांनी मला भाषांतर थांबवावं लागेल.",
        Says.PAUSE: "मला आत्ता भाषांतर करता येत नाही. थोडा वेळ तुम्ही एकमेकांना थेट ऐकाल.",
        Says.BACK: "मी पुन्हा भाषांतर करते आहे.",
        Says.MISSED: "आत्ता जे बोललं गेलं, त्याचं भाषांतर मला करता आलं नाही.",
    },
    Language.GUJARATI: {
        Says.HELLO: "હું {name} છું, એક AI. હું અહીં બધાની વાત સાંભળીને અનુવાદ કરું છું, પણ કંઈ સેવ નથી કરતી. મારા વગર વાત કરવી હોય, તો બટન દબાવો.",
        Says.EMERGENCY: "આ ઇમરજન્સી લાગે છે. હમણાં જ એક એક બે પર ફોન કરો. એક, એક, બે. બધા હજી લાઇન પર જ છે.",
        Says.STOPS: "હું હવે અનુવાદ બંધ કરું છું. તમે બધા વાત ચાલુ રાખો.",
        Says.SOON: "બે મિનિટ પછી મારે અનુવાદ બંધ કરવો પડશે.",
        Says.PAUSE: "મારાથી હમણાં અનુવાદ નથી થતો. થોડી વાર તમે એકબીજાને સીધા સાંભળશો.",
        Says.BACK: "હું ફરીથી અનુવાદ કરું છું.",
        Says.MISSED: "હમણાં જે કહેવાયું, એનો અનુવાદ મારાથી ન થયો.",
    },
    Language.PUNJABI: {
        Says.HELLO: "ਮੈਂ {name} ਹਾਂ, ਇੱਕ AI। ਮੈਂ ਇੱਥੇ ਸਾਰਿਆਂ ਦੀ ਗੱਲ ਸੁਣ ਕੇ ਅਨੁਵਾਦ ਕਰਦੀ ਹਾਂ, ਪਰ ਕੁਝ ਵੀ ਸੇਵ ਨਹੀਂ ਕਰਦੀ। ਮੇਰੇ ਬਿਨਾਂ ਗੱਲ ਕਰਨੀ ਹੋਵੇ, ਤਾਂ ਬਟਨ ਦਬਾਓ।",
        Says.EMERGENCY: "ਇਹ ਐਮਰਜੈਂਸੀ ਲੱਗ ਰਹੀ ਹੈ। ਹੁਣੇ ਇੱਕ ਇੱਕ ਦੋ ਉੱਤੇ ਫ਼ੋਨ ਕਰੋ। ਇੱਕ, ਇੱਕ, ਦੋ। ਸਾਰੇ ਅਜੇ ਵੀ ਲਾਈਨ ਉੱਤੇ ਹੀ ਹਨ।",
        Says.STOPS: "ਮੈਂ ਹੁਣ ਅਨੁਵਾਦ ਬੰਦ ਕਰ ਰਹੀ ਹਾਂ। ਤੁਸੀਂ ਸਾਰੇ ਗੱਲ ਕਰਦੇ ਰਹੋ।",
        Says.SOON: "ਦੋ ਮਿੰਟ ਬਾਅਦ ਮੈਨੂੰ ਅਨੁਵਾਦ ਬੰਦ ਕਰਨਾ ਪਵੇਗਾ।",
        Says.PAUSE: "ਮੇਰੇ ਤੋਂ ਹੁਣ ਅਨੁਵਾਦ ਨਹੀਂ ਹੋ ਰਿਹਾ। ਥੋੜ੍ਹੀ ਦੇਰ ਤੁਸੀਂ ਇੱਕ-ਦੂਜੇ ਨੂੰ ਸਿੱਧਾ ਸੁਣੋਗੇ।",
        Says.BACK: "ਮੈਂ ਫਿਰ ਤੋਂ ਅਨੁਵਾਦ ਕਰ ਰਹੀ ਹਾਂ।",
        Says.MISSED: "ਹੁਣੇ ਜੋ ਕਿਹਾ ਗਿਆ, ਮੇਰੇ ਤੋਂ ਉਸ ਦਾ ਅਨੁਵਾਦ ਨਹੀਂ ਹੋਇਆ।",
    },
    Language.ODIA: {
        Says.HELLO: "ମୁଁ {name}, ଗୋଟିଏ AI। ମୁଁ ଏଠାରେ ସମସ୍ତଙ୍କ କଥା ଶୁଣି ଅନୁବାଦ କରେ, କିନ୍ତୁ କିଛି ସେଭ୍ କରେ ନାହିଁ। ମୋ ବିନା କଥା ହେବାକୁ ଚାହିଁଲେ, ବଟନ୍ ଦବାନ୍ତୁ।",
        Says.EMERGENCY: "ଏହା ଏମର୍ଜେନ୍ସି ଭଳି ଲାଗୁଛି। ଏବେ ହିଁ ଏକ ଏକ ଦୁଇ ନମ୍ବରକୁ ଫୋନ୍ କରନ୍ତୁ। ଏକ, ଏକ, ଦୁଇ। ସମସ୍ତେ ଏବେ ବି ଲାଇନରେ ଅଛନ୍ତି।",
        Says.STOPS: "ମୁଁ ଏବେ ଅନୁବାଦ ବନ୍ଦ କରୁଛି। ଆପଣମାନେ ସମସ୍ତେ କଥା ହେଉଥାନ୍ତୁ।",
        Says.SOON: "ଦୁଇ ମିନିଟ୍ ପରେ ମୋତେ ଅନୁବାଦ ବନ୍ଦ କରିବାକୁ ପଡ଼ିବ।",
        Says.PAUSE: "ମୁଁ ଏବେ ଅନୁବାଦ କରିପାରୁ ନାହିଁ। କିଛି ସମୟ ଆପଣମାନେ ପରସ୍ପରଙ୍କୁ ସିଧାସଳଖ ଶୁଣିବେ।",
        Says.BACK: "ମୁଁ ପୁଣି ଅନୁବାଦ କରୁଛି।",
        Says.MISSED: "ଏବେ ଯାହା କୁହାଗଲା, ମୁଁ ତାହାର ଅନୁବାଦ କରିପାରିଲି ନାହିଁ।",
    },
}


def lines(language: Language) -> dict[Says, str]:
    words = CALL_WORDS[language]
    made = {key: text.format(name=words.companion) for key, text in _LINES[language].items()}
    return made | {Says.AGAIN: words.lines[Line.SAY_AGAIN]}
