"""Reaches the user's own phones: a ring for a call from another account or when someone may need
help, and plain lines: someone they invited is ready to talk, wrote to them, is on the phone
line now, rang our number for missed calls, or is on a long call."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from . import push, store
from .config import app_name
from .core import deactivated, hours
from .core.language import Language
from .core.rules import Person
from .stores import my_hours, own_phones

logger = logging.getLogger("elefonto.rings")

HELP_RINGS_FOR = timedelta(seconds=30)
UNUSED_TAG = "unused"  # the second reminder takes the place of the first
UNUSED_WAITS = 7 * 24 * 60 * 60  # seconds, for a phone that is off: it is days late already
LONG_CALL_WAITS = 60 * 60  # seconds. After that it is no news any more
HOME = "Asia/Kolkata"  # for someone who never said when their phone may ring

# What the phone shows under the person's name. The same as `notify.ready` in `web/lib/words`.
READY = {
    Language.HINDI: "बात के लिए तैयार। अब आप एक-दूसरे को कॉल कर सकते हैं।",
    Language.ENGLISH: "Ready to talk. You can call each other now.",
    Language.BENGALI: "কথা বলার জন্য তৈরি। এখন আপনারা একে অপরকে কল করতে পারেন।",
    Language.TAMIL: "பேசத் தயார். இப்போ நீங்க ஒருத்தரை ஒருத்தர் அழைக்கலாம்.",
    Language.TELUGU: "మాట్లాడటానికి సిద్ధం. ఇప్పుడు మీరు ఒకరికొకరు కాల్ చేసుకోవచ్చు.",
    Language.KANNADA: "ಮಾತಾಡಲು ಸಿದ್ಧ. ಈಗ ನೀವು ಒಬ್ಬರಿಗೊಬ್ಬರು ಕರೆ ಮಾಡಬಹುದು.",
    Language.MALAYALAM: "സംസാരിക്കാൻ തയ്യാർ. ഇപ്പോൾ നിങ്ങൾക്ക് പരസ്പരം വിളിക്കാം.",
    Language.MARATHI: "बोलायला तयार. आता तुम्ही एकमेकांना कॉल करू शकता.",
    Language.GUJARATI: "વાત કરવા તૈયાર. હવે તમે એકબીજાને કૉલ કરી શકો છો.",
    Language.PUNJABI: "ਗੱਲ ਕਰਨ ਲਈ ਤਿਆਰ। ਹੁਣ ਤੁਸੀਂ ਇੱਕ-ਦੂਜੇ ਨੂੰ ਕਾਲ ਕਰ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "କଥା ହେବାକୁ ପ୍ରସ୍ତୁତ। ଏବେ ଆପଣମାନେ ପରସ୍ପରକୁ କଲ୍ କରିପାରିବେ।",
}

# With texts, as `texts.ready` there.
READY_TO_WRITE = {
    Language.HINDI: "बात के लिए तैयार। अब आप एक-दूसरे को कॉल कर सकते हैं और लिख सकते हैं।",
    Language.ENGLISH: "Ready to talk. You can call and write to each other now.",
    Language.BENGALI: "কথা বলার জন্য তৈরি। এখন আপনারা একে অপরকে কল করতে আর লিখতে পারেন।",
    Language.TAMIL: "பேசத் தயார். இப்போ நீங்க ஒருத்தரை ஒருத்தர் அழைக்கலாம், எழுதலாம்.",
    Language.TELUGU: "మాట్లాడటానికి సిద్ధం. ఇప్పుడు మీరు ఒకరికొకరు కాల్ చేసుకోవచ్చు, రాసుకోవచ్చు.",
    Language.KANNADA: "ಮಾತಾಡಲು ಸಿದ್ಧ. ಈಗ ನೀವು ಒಬ್ಬರಿಗೊಬ್ಬರು ಕರೆ ಮಾಡಬಹುದು, ಬರೆಯಬಹುದು.",
    Language.MALAYALAM: "സംസാരിക്കാൻ തയ്യാർ. ഇപ്പോൾ നിങ്ങൾക്ക് പരസ്പരം വിളിക്കാം, എഴുതാം.",
    Language.MARATHI: "बोलायला तयार. आता तुम्ही एकमेकांना कॉल करू शकता आणि लिहू शकता.",
    Language.GUJARATI: "વાત કરવા તૈયાર. હવે તમે એકબીજાને કૉલ કરી શકો છો અને લખી શકો છો.",
    Language.PUNJABI: "ਗੱਲ ਕਰਨ ਲਈ ਤਿਆਰ। ਹੁਣ ਤੁਸੀਂ ਇੱਕ-ਦੂਜੇ ਨੂੰ ਕਾਲ ਕਰ ਸਕਦੇ ਹੋ ਅਤੇ ਲਿਖ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "କଥା ହେବାକୁ ପ୍ରସ୍ତୁତ। ଏବେ ଆପଣମାନେ ପରସ୍ପରକୁ କଲ୍ କରିପାରିବେ ଓ ଲେଖିପାରିବେ।",
}

# The same as `notify.onLine` and `notify.rang` there.
ON_LINE = {
    Language.HINDI: "वे अभी फ़ोन पर एलेफ़ोंटो AI से बात कर रहे हैं।",
    Language.ENGLISH: f"They’re on the phone with {app_name()} AI now.",
    Language.BENGALI: "উনি এখন ফোনে এলেফোন্টো AI-এর সঙ্গে কথা বলছেন।",
    Language.TAMIL: "அவங்க இப்போ ஃபோன்ல எலெஃபோன்டோ AI-கிட்ட பேசிட்டிருக்காங்க.",
    Language.TELUGU: "వాళ్ళు ఇప్పుడు ఫోన్‌లో ఎలెఫోంటో AIతో మాట్లాడుతున్నారు.",
    Language.KANNADA: "ಅವರು ಈಗ ಫೋನ್‌ನಲ್ಲಿ ಎಲೆಫೋಂಟೋ AI ಜೊತೆ ಮಾತನಾಡುತ್ತಿದ್ದಾರೆ.",
    Language.MALAYALAM: "അവർ ഇപ്പോൾ ഫോണിൽ എലെഫോന്റോ AI-യോട് സംസാരിക്കുന്നു.",
    Language.MARATHI: "ते आत्ता फोनवर एलिफोंटो AI शी बोलत आहेत.",
    Language.GUJARATI: "તેઓ અત્યારે ફોન પર એલેફોન્ટો AI સાથે વાત કરે છે.",
    Language.PUNJABI: "ਉਹ ਹੁਣ ਫ਼ੋਨ ਉੱਤੇ ਏਲੇਫ਼ੋਂਟੋ AI ਨਾਲ ਗੱਲ ਕਰ ਰਹੇ ਹਨ।",
    Language.ODIA: "ସେ ଏବେ ଫୋନରେ ଏଲେଫୋଣ୍ଟୋ AI ସହ କଥା ହେଉଛନ୍ତି।",
}
RANG = {
    Language.HINDI: "उन्होंने आपको फ़ोन किया था। एलेफ़ोंटो AI ने बात की।",
    Language.ENGLISH: f"They rang you, and {app_name()} AI answered.",
    Language.BENGALI: "উনি আপনাকে ফোন করেছিলেন। এলেফোন্টো AI কথা বলেছে।",
    Language.TAMIL: "அவங்க உங்களுக்கு போன் பண்ணாங்க. எலெஃபோன்டோ AI பேசுச்சு.",
    Language.TELUGU: "వాళ్ళు మీకు ఫోన్ చేశారు. ఎలెఫోంటో AI మాట్లాడింది.",
    Language.KANNADA: "ಅವರು ನಿಮಗೆ ಫೋನ್ ಮಾಡಿದ್ದರು. ಎಲೆಫೋಂಟೋ AI ಮಾತಾಡಿತು.",
    Language.MALAYALAM: "അവർ നിങ്ങളെ വിളിച്ചിരുന്നു. എലെഫോന്റോ AI സംസാരിച്ചു.",
    Language.MARATHI: "त्यांनी तुम्हाला फोन केला होता. एलिफोंटो AI ने उत्तर दिलं.",
    Language.GUJARATI: "એમણે તમને ફોન કર્યો હતો. એલેફોન્ટો AI એ વાત કરી.",
    Language.PUNJABI: "ਉਹਨਾਂ ਨੇ ਤੁਹਾਨੂੰ ਫ਼ੋਨ ਕੀਤਾ ਸੀ। ਏਲੇਫ਼ੋਂਟੋ AI ਨੇ ਗੱਲ ਕੀਤੀ।",
    Language.ODIA: "ସେ ଆପଣଙ୍କୁ ଫୋନ୍ କରିଥିଲେ। ଏଲେଫୋଣ୍ଟୋ AI କଥା ହେଲା।",
}
# The same as `notify.wrote` there.
WROTE = {
    Language.HINDI: "आपके लिए नया संदेश।",
    Language.ENGLISH: "A new message for you.",
    Language.BENGALI: "আপনার জন্য নতুন মেসেজ।",
    Language.TAMIL: "உங்களுக்கு ஒரு புதிய செய்தி.",
    Language.TELUGU: "మీకు కొత్త సందేశం.",
    Language.KANNADA: "ನಿಮಗೆ ಹೊಸ ಸಂದೇಶ.",
    Language.MALAYALAM: "നിങ്ങൾക്ക് ഒരു പുതിയ സന്ദേശം.",
    Language.MARATHI: "तुमच्यासाठी नवीन निरोप.",
    Language.GUJARATI: "તમારા માટે નવો સંદેશો.",
    Language.PUNJABI: "ਤੁਹਾਡੇ ਲਈ ਨਵਾਂ ਸੁਨੇਹਾ।",
    Language.ODIA: "ଆପଣଙ୍କ ପାଇଁ ନୂଆ ବାର୍ତ୍ତା।",
}

# Who rings when the guard lets a stranger through. The same as `guard.stranger` there.
STRANGER = {
    Language.HINDI: "एक अनजान कॉलर",
    Language.ENGLISH: "An unknown caller",
    Language.BENGALI: "একজন অচেনা কলার",
    Language.TAMIL: "தெரியாத ஒருத்தர்",
    Language.TELUGU: "తెలియని కాలర్",
    Language.KANNADA: "ಗೊತ್ತಿಲ್ಲದ ಕಾಲರ್",
    Language.MALAYALAM: "പരിചയമില്ലാത്ത ഒരാൾ",
    Language.MARATHI: "एक अनोळखी कॉलर",
    Language.GUJARATI: "એક અજાણ્યો કૉલર",
    Language.PUNJABI: "ਇੱਕ ਅਣਜਾਣ ਕਾਲਰ",
    Language.ODIA: "ଜଣେ ଅଜଣା କଲର",
}
# What the guard did, by the kind in `notify.py`. The same as `guard.says` there.
GUARD = {
    "guard_away": {
        Language.HINDI: "AI ने एक कॉल लौटा दी, जो धोखाधड़ी लग रही थी।",
        Language.ENGLISH: "The AI turned away a call that looked like fraud.",
        Language.BENGALI: "একটা কল প্রতারণা বলে মনে হওয়ায় AI ফিরিয়ে দিয়েছে।",
        Language.TAMIL: "மோசடி மாதிரி இருந்த ஒரு அழைப்பை AI திருப்பி அனுப்பிடுச்சு.",
        Language.TELUGU: "మోసంలా అనిపించిన ఒక కాల్‌ని AI తిప్పి పంపింది.",
        Language.KANNADA: "ಮೋಸದಂತೆ ಕಂಡ ಒಂದು ಕರೆಯನ್ನು AI ವಾಪಸ್ ಕಳಿಸಿತು.",
        Language.MALAYALAM: "തട്ടിപ്പാണെന്ന് തോന്നിയ ഒരു കോൾ AI മടക്കി അയച്ചു.",
        Language.MARATHI: "फसवणूक वाटणारा एक कॉल AI ने परत पाठवला.",
        Language.GUJARATI: "છેતરપિંડી જેવો લાગતો એક કૉલ AI એ પાછો મોકલ્યો.",
        Language.PUNJABI: "ਧੋਖਾਧੜੀ ਲੱਗਦੀ ਇੱਕ ਕਾਲ AI ਨੇ ਮੋੜ ਦਿੱਤੀ।",
        Language.ODIA: "ଠକେଇ ଭଳି ଲାଗୁଥିବା ଗୋଟିଏ କଲ୍ AI ଫେରାଇଦେଲା।",
    },
    "guard_worry": {
        Language.HINDI: "एक अनजान कॉल, जो धोखाधड़ी हो सकती है। देख लीजिए।",
        Language.ENGLISH: "A stranger’s call that may be fraud. Please look at it.",
        Language.BENGALI: "অচেনা কারও কল, প্রতারণা হতে পারে। একবার দেখে নিন।",
        Language.TAMIL: "தெரியாதவங்க அழைப்பு, மோசடியா இருக்கலாம். பாருங்க.",
        Language.TELUGU: "తెలియని వాళ్ళ కాల్, మోసం కావచ్చు. ఒకసారి చూడండి.",
        Language.KANNADA: "ಗೊತ್ತಿಲ್ಲದವರ ಕರೆ, ಮೋಸ ಇರಬಹುದು. ಒಮ್ಮೆ ನೋಡಿ.",
        Language.MALAYALAM: "പരിചയമില്ലാത്ത ഒരാളുടെ കോൾ, തട്ടിപ്പാകാം. ഒന്ന് നോക്കൂ.",
        Language.MARATHI: "अनोळखी कॉल, फसवणूक असू शकते. एकदा बघा.",
        Language.GUJARATI: "અજાણ્યો કૉલ, છેતરપિંડી હોઈ શકે. એક વાર જોઈ લો.",
        Language.PUNJABI: "ਇੱਕ ਅਣਜਾਣ ਕਾਲ, ਧੋਖਾਧੜੀ ਹੋ ਸਕਦੀ ਹੈ। ਇੱਕ ਵਾਰ ਵੇਖ ਲਓ।",
        Language.ODIA: "ଅଜଣା ଲୋକଙ୍କ କଲ୍, ଠକେଇ ହୋଇପାରେ। ଥରେ ଦେଖନ୍ତୁ।",
    },
    "guard_message": {
        Language.HINDI: "एक अनजान कॉलर ने AI को संदेश दिया है।",
        Language.ENGLISH: "A stranger left a message with the AI.",
        Language.BENGALI: "অচেনা কেউ AI-কে একটা বার্তা দিয়েছেন।",
        Language.TAMIL: "தெரியாத ஒருத்தர் AI-கிட்ட ஒரு தகவல் சொல்லியிருக்காங்க.",
        Language.TELUGU: "తెలియని వాళ్ళు AIకి ఒక సందేశం ఇచ్చారు.",
        Language.KANNADA: "ಗೊತ್ತಿಲ್ಲದವರೊಬ್ಬರು AI ಗೆ ಸಂದೇಶ ಕೊಟ್ಟಿದ್ದಾರೆ.",
        Language.MALAYALAM: "പരിചയമില്ലാത്ത ഒരാൾ AI-യോട് ഒരു സന്ദേശം പറഞ്ഞിട്ടുണ്ട്.",
        Language.MARATHI: "एका अनोळखी कॉलरने AI कडे निरोप ठेवला आहे.",
        Language.GUJARATI: "એક અજાણ્યા કૉલરે AI ને સંદેશો આપ્યો છે.",
        Language.PUNJABI: "ਇੱਕ ਅਣਜਾਣ ਕਾਲਰ ਨੇ AI ਨੂੰ ਸੁਨੇਹਾ ਦਿੱਤਾ ਹੈ।",
        Language.ODIA: "ଜଣେ ଅଜଣା ଲୋକ AI କୁ ଗୋଟିଏ ବାର୍ତ୍ତା ଦେଇଛନ୍ତି।",
    },
    "guard_danger": {
        Language.HINDI: "एक अनजान कॉल पर कहा गया कि कोई ख़तरे में हो सकता है। अभी पता कीजिए।",
        Language.ENGLISH: "A stranger says that someone may be in danger. Please check now.",
        Language.BENGALI: "অচেনা কেউ বলছেন, কেউ বিপদে থাকতে পারেন। এখনই খোঁজ নিন।",
        Language.TAMIL: "யாரோ ஆபத்துல இருக்கலாம்னு தெரியாத ஒருத்தர் சொல்றாங்க. உடனே விசாரிங்க.",
        Language.TELUGU: "ఎవరో ప్రమాదంలో ఉండవచ్చని తెలియని వాళ్ళు చెప్తున్నారు. వెంటనే కనుక్కోండి.",
        Language.KANNADA: "ಯಾರೋ ಅಪಾಯದಲ್ಲಿರಬಹುದು ಅಂತ ಗೊತ್ತಿಲ್ಲದವರು ಹೇಳ್ತಿದ್ದಾರೆ. ಈಗಲೇ ವಿಚಾರಿಸಿ.",
        Language.MALAYALAM: "ആരോ അപകടത്തിലായിരിക്കാമെന്ന് പരിചയമില്ലാത്ത ഒരാൾ പറയുന്നു. ഉടനെ അന്വേഷിക്കൂ.",
        Language.MARATHI: "एका अनोळखी कॉलवर सांगितलं गेलं, की कोणीतरी धोक्यात असू शकतं. आत्ताच चौकशी करा.",
        Language.GUJARATI: "એક અજાણ્યા કૉલ પર કહેવાયું કે કોઈ જોખમમાં હોઈ શકે. હમણાં જ તપાસ કરો.",
        Language.PUNJABI: "ਇੱਕ ਅਣਜਾਣ ਕਾਲ ਉੱਤੇ ਕਿਹਾ ਗਿਆ ਕਿ ਕੋਈ ਖ਼ਤਰੇ ਵਿੱਚ ਹੋ ਸਕਦਾ ਹੈ। ਹੁਣੇ ਪਤਾ ਕਰੋ।",
        Language.ODIA: "କେହି ବିପଦରେ ଥାଇପାରନ୍ତି ବୋଲି ଜଣେ ଅଜଣା ଲୋକ କହୁଛନ୍ତି। ଏବେ ହିଁ ଖବର ନିଅନ୍ତୁ।",
    },
}
# The same as `longCalls.says`, `saysFine` and `saysOver` there. Only what is known: how long, and that
# it is someone who isn't saved.
LONG_CALL = {
    Language.HINDI: "काफ़ी देर से ऐसे किसी के साथ कॉल पर हैं, जो उनके फ़ोन में सेव नहीं है। एक बार फ़ोन कर लें।",
    Language.ENGLISH: "On a long call with someone who isn’t saved on their phone. Give them a ring.",
    Language.BENGALI: "অনেকক্ষণ ধরে এমন কারও সঙ্গে কলে আছেন, যাঁর নম্বর ওঁর ফোনে সেভ করা নেই। একবার ফোন করুন।",
    Language.TAMIL: "அவங்க ஃபோன்ல சேமிக்காத ஒருத்தரோட ரொம்ப நேரமா கால்ல இருக்காங்க. ஒரு தடவை ஃபோன் பண்ணுங்க.",
    Language.TELUGU: "వాళ్ళ ఫోన్‌లో సేవ్ చేయని ఎవరితోనో చాలా సేపటి నుంచి కాల్‌లో ఉన్నారు. ఒకసారి ఫోన్ చేయండి.",
    Language.KANNADA: "ಅವರ ಫೋನ್‌ನಲ್ಲಿ ಸೇವ್ ಆಗಿಲ್ಲದ ಒಬ್ಬರ ಜೊತೆ ಬಹಳ ಹೊತ್ತಿನಿಂದ ಕರೆಯಲ್ಲಿದ್ದಾರೆ. ಒಮ್ಮೆ ಫೋನ್ ಮಾಡಿ.",
    Language.MALAYALAM: "അവരുടെ ഫോണിൽ സേവ് ചെയ്തിട്ടില്ലാത്ത ഒരാളുമായി ഏറെ നേരമായി കോളിലാണ്. ഒന്ന് വിളിക്കൂ.",
    Language.MARATHI: "त्यांच्या फोनमध्ये सेव्ह नसलेल्या कोणाशी तरी बराच वेळ कॉलवर आहेत. एकदा फोन करा.",
    Language.GUJARATI: "એમના ફોનમાં સેવ ન હોય એવા કોઈ સાથે ઘણી વારથી કૉલ પર છે. એક વાર ફોન કરો.",
    Language.PUNJABI: "ਕਾਫ਼ੀ ਦੇਰ ਤੋਂ ਕਿਸੇ ਅਜਿਹੇ ਨਾਲ ਕਾਲ ਉੱਤੇ ਹਨ, ਜੋ ਉਹਨਾਂ ਦੇ ਫ਼ੋਨ ਵਿੱਚ ਸੇਵ ਨਹੀਂ ਹੈ। ਇੱਕ ਵਾਰ ਫ਼ੋਨ ਕਰੋ।",
    Language.ODIA: "ତାଙ୍କ ଫୋନରେ ସେଭ୍ ନଥିବା କାହା ସହ ବହୁତ ସମୟ ହେଲା କଲରେ ଅଛନ୍ତି। ଥରେ ଫୋନ୍ କରନ୍ତୁ।",
}
LONG_CALL_FINE = {
    Language.HINDI: "उन्होंने बताया कि वे ठीक हैं।",
    Language.ENGLISH: "They say they’re fine.",
    Language.BENGALI: "উনি জানিয়েছেন, উনি ঠিক আছেন।",
    Language.TAMIL: "நல்லா இருக்கேன்னு சொன்னாங்க.",
    Language.TELUGU: "వాళ్ళు బాగానే ఉన్నారని చెప్పారు.",
    Language.KANNADA: "ತಾವು ಚೆನ್ನಾಗಿರುವುದಾಗಿ ಅವರು ತಿಳಿಸಿದ್ದಾರೆ.",
    Language.MALAYALAM: "കുഴപ്പമൊന്നുമില്ലെന്ന് അവർ പറഞ്ഞു.",
    Language.MARATHI: "त्यांनी सांगितलं की ते ठीक आहेत.",
    Language.GUJARATI: "એમણે કહ્યું કે બધું બરાબર છે.",
    Language.PUNJABI: "ਉਹਨਾਂ ਨੇ ਦੱਸਿਆ ਕਿ ਉਹ ਠੀਕ ਹਨ।",
    Language.ODIA: "ସେ ଠିକ୍ ଅଛନ୍ତି ବୋଲି ଜଣାଇଛନ୍ତି।",
}
LONG_CALL_OVER = {
    Language.HINDI: "जो उनके फ़ोन में सेव नहीं है, उसके साथ लंबी कॉल अब ख़त्म हो गई।",
    Language.ENGLISH: "Their long call with someone who isn’t saved on their phone is over.",
    Language.BENGALI: "সেভ করা নেই এমন কারও সঙ্গে ওঁর লম্বা কলটা শেষ হয়েছে।",
    Language.TAMIL: "சேமிக்காத ஒருத்தரோட இருந்த அவங்க நீண்ட கால் முடிஞ்சது.",
    Language.TELUGU: "సేవ్ చేయని ఎవరితోనో సాగిన వాళ్ళ పొడవైన కాల్ ముగిసింది.",
    Language.KANNADA: "ಸೇವ್ ಆಗಿಲ್ಲದ ಒಬ್ಬರ ಜೊತೆಗಿನ ಅವರ ದೀರ್ಘ ಕರೆ ಮುಗಿದಿದೆ.",
    Language.MALAYALAM: "സേവ് ചെയ്തിട്ടില്ലാത്ത ഒരാളുമായുള്ള അവരുടെ നീണ്ട കോൾ കഴിഞ്ഞു.",
    Language.MARATHI: "सेव्ह नसलेल्या व्यक्तीसोबतचा त्यांचा लांबलेला कॉल संपला.",
    Language.GUJARATI: "સેવ ન હોય એવી વ્યક્તિ સાથેનો એમનો લાંબો કૉલ પૂરો થયો.",
    Language.PUNJABI: "ਸੇਵ ਨਾ ਕੀਤੇ ਕਿਸੇ ਨਾਲ ਉਹਨਾਂ ਦੀ ਲੰਬੀ ਕਾਲ ਖ਼ਤਮ ਹੋ ਗਈ।",
    Language.ODIA: "ସେଭ୍ ନଥିବା କାହା ସହ ତାଙ୍କର ଲମ୍ବା କଲ୍ ସରିଗଲା।",
}
# The same as `notify.timed`, `notify.notReached` and `notify.dayFull` there. The second never says why.
TIMED = {
    Language.HINDI: "थोड़ी देर में इन्हें एलेफ़ोंटो AI का फ़ोन जाएगा। रोकना हो, तो खोलिए।",
    Language.ENGLISH: f"{app_name()} AI rings them soon. Open this to skip it.",
    Language.BENGALI: "একটু পরে এলেফোন্টো AI ওঁকে ফোন করবে। থামাতে চাইলে খুলুন।",
    Language.TAMIL: "கொஞ்ச நேரத்துல எலெஃபோன்டோ AI அவங்களுக்கு போன் பண்ணும். வேண்டாம்னா திறங்க.",
    Language.TELUGU: "కాసేపట్లో ఎలెఫోంటో AI వాళ్ళకు ఫోన్ చేస్తుంది. వద్దనుకుంటే తెరవండి.",
    Language.KANNADA: "ಸ್ವಲ್ಪ ಹೊತ್ತಲ್ಲಿ ಎಲೆಫೋಂಟೋ AI ಅವರಿಗೆ ಫೋನ್ ಮಾಡುತ್ತೆ. ಬೇಡವಾದರೆ ತೆರೆಯಿರಿ.",
    Language.MALAYALAM: "കുറച്ചു കഴിഞ്ഞ് എലെഫോന്റോ AI അവരെ വിളിക്കും. വേണ്ടെങ്കിൽ തുറക്കൂ.",
    Language.MARATHI: "थोड्या वेळात एलिफोंटो AI त्यांना फोन करेल. नको असेल, तर उघडा.",
    Language.GUJARATI: "થોડી વારમાં એલેફોન્ટો AI એમને ફોન કરશે. ન જોઈએ, તો ખોલો.",
    Language.PUNJABI: "ਥੋੜ੍ਹੀ ਦੇਰ ਵਿੱਚ ਉਹਨਾਂ ਨੂੰ ਏਲੇਫ਼ੋਂਟੋ AI ਦਾ ਫ਼ੋਨ ਜਾਵੇਗਾ। ਰੋਕਣਾ ਹੋਵੇ, ਤਾਂ ਖੋਲ੍ਹੋ।",
    Language.ODIA: "ଅଳ୍ପ ସମୟ ପରେ ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କୁ ଫୋନ୍ କରିବ। ନ ଚାହିଁଲେ ଖୋଲନ୍ତୁ।",
}
NOT_REACHED = {
    Language.HINDI: "एलेफ़ोंटो AI की इनसे बात नहीं हुई। आप ख़ुद फ़ोन कर सकते हैं।",
    Language.ENGLISH: f"{app_name()} AI didn’t get to talk to them. You can call them yourself.",
    Language.BENGALI: "এলেফোন্টো AI-এর সঙ্গে ওঁর কথা হয়নি। আপনি নিজে ফোন করতে পারেন।",
    Language.TAMIL: "எலெஃபோன்டோ AI-ஆல அவங்ககிட்ட பேச முடியல. நீங்களே போன் பண்ணலாம்.",
    Language.TELUGU: "ఎలెఫోంటో AI వాళ్ళతో మాట్లాడలేకపోయింది. మీరే ఫోన్ చేయవచ్చు.",
    Language.KANNADA: "ಎಲೆಫೋಂಟೋ AI ಗೆ ಅವರ ಜೊತೆ ಮಾತಾಡಲು ಆಗಲಿಲ್ಲ. ನೀವೇ ಫೋನ್ ಮಾಡಬಹುದು.",
    Language.MALAYALAM: "എലെഫോന്റോ AI-ക്ക് അവരോട് സംസാരിക്കാൻ പറ്റിയില്ല. നിങ്ങൾക്ക് നേരിട്ട് വിളിക്കാം.",
    Language.MARATHI: "एलिफोंटो AI चं त्यांच्याशी बोलणं झालं नाही. तुम्ही स्वतः फोन करू शकता.",
    Language.GUJARATI: "એલેફોન્ટો AI ની એમની સાથે વાત ન થઈ. તમે પોતે ફોન કરી શકો છો.",
    Language.PUNJABI: "ਏਲੇਫ਼ੋਂਟੋ AI ਦੀ ਉਹਨਾਂ ਨਾਲ ਗੱਲ ਨਹੀਂ ਹੋਈ। ਤੁਸੀਂ ਆਪ ਫ਼ੋਨ ਕਰ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କ ସହ କଥା ହୋଇପାରିଲା ନାହିଁ। ଆପଣ ନିଜେ ଫୋନ୍ କରିପାରିବେ।",
}
DAY_FULL = {
    Language.HINDI: "आज और फ़ोन नहीं जा सकते थे, इसलिए एलेफ़ोंटो AI ने इन्हें फ़ोन नहीं किया। आप ख़ुद फ़ोन कर सकते हैं।",
    Language.ENGLISH: f"No more calls could go out today, so {app_name()} AI didn’t ring them. You can call them yourself.",
    Language.BENGALI: "আজ আর কোনো ফোন করা যেত না, তাই এলেফোন্টো AI ওঁকে ফোন করেনি। আপনি নিজে ফোন করতে পারেন।",
    Language.TAMIL: "இன்னைக்கு இதுக்கு மேல போன் பண்ண முடியாது, அதனால எலெஃபோன்டோ AI அவங்களுக்கு போன் பண்ணல. நீங்களே போன் பண்ணலாம்.",
    Language.TELUGU: "ఈరోజుకు ఇంక ఫోన్లు చేయడానికి వీల్లేదు, అందుకే ఎలెఫోంటో AI వాళ్ళకు ఫోన్ చేయలేదు. మీరే ఫోన్ చేయవచ్చు.",
    Language.KANNADA: "ಇಂದು ಇನ್ನು ಫೋನ್ ಮಾಡಲು ಆಗುತ್ತಿರಲಿಲ್ಲ, ಹಾಗಾಗಿ ಎಲೆಫೋಂಟೋ AI ಅವರಿಗೆ ಫೋನ್ ಮಾಡಲಿಲ್ಲ. ನೀವೇ ಫೋನ್ ಮಾಡಬಹುದು.",
    Language.MALAYALAM: "ഇന്ന് ഇനി വിളിക്കാൻ പറ്റില്ലായിരുന്നു, അതുകൊണ്ട് എലെഫോന്റോ AI അവരെ വിളിച്ചില്ല. നിങ്ങൾക്ക് നേരിട്ട് വിളിക്കാം.",
    Language.MARATHI: "आज आणखी फोन करता येत नव्हते, म्हणून एलिफोंटो AI ने त्यांना फोन केला नाही. तुम्ही स्वतः फोन करू शकता.",
    Language.GUJARATI: "આજે વધુ ફોન થઈ શકે એમ નહોતું, એટલે એલેફોન્ટો AI એ એમને ફોન ન કર્યો. તમે પોતે ફોન કરી શકો છો.",
    Language.PUNJABI: "ਅੱਜ ਹੋਰ ਫ਼ੋਨ ਨਹੀਂ ਜਾ ਸਕਦੇ ਸਨ, ਇਸ ਲਈ ਏਲੇਫ਼ੋਂਟੋ AI ਨੇ ਉਹਨਾਂ ਨੂੰ ਫ਼ੋਨ ਨਹੀਂ ਕੀਤਾ। ਤੁਸੀਂ ਆਪ ਫ਼ੋਨ ਕਰ ਸਕਦੇ ਹੋ।",
    Language.ODIA: "ଆଜି ଆଉ ଫୋନ୍ କରାଯାଇପାରିନଥାନ୍ତା, ତେଣୁ ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କୁ ଫୋନ୍ କଲା ନାହିଁ। ଆପଣ ନିଜେ ଫୋନ୍ କରିପାରିବେ।",
}
# Of a call at a set time that brings the user in, by the kinds of `notify.py`. The same as in `notify`
# there.
BROUGHT = {
    "timed_brings": {
        Language.HINDI: "थोड़ी देर में एलेफ़ोंटो AI इन्हें फ़ोन करके पूछेगी कि क्या आपसे बात हो सकती है। अपना फ़ोन पास रखें।",
        Language.ENGLISH: f"{app_name()} AI rings them soon and asks if they’re free to talk with you. Keep your phone near.",
        Language.BENGALI: "একটু পরে এলেফোন্টো AI ওঁকে ফোন করে জিজ্ঞেস করবে, আপনার সঙ্গে কথা বলা যাবে কি না। নিজের ফোন কাছে রাখুন।",
        Language.TAMIL: "கொஞ்ச நேரத்துல எலெஃபோன்டோ AI அவங்களுக்கு போன் பண்ணி, உங்ககிட்ட பேச முடியுமான்னு கேட்கும். உங்க போனை பக்கத்துல வச்சுக்கோங்க.",
        Language.TELUGU: "కాసేపట్లో ఎలెఫోంటో AI వాళ్ళకు ఫోన్ చేసి, మీతో మాట్లాడటానికి వీలవుతుందా అని అడుగుతుంది. మీ ఫోన్ దగ్గర పెట్టుకోండి.",
        Language.KANNADA: "ಸ್ವಲ್ಪ ಹೊತ್ತಲ್ಲಿ ಎಲೆಫೋಂಟೋ AI ಅವರಿಗೆ ಫೋನ್ ಮಾಡಿ, ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡಲು ಆಗುತ್ತಾ ಎಂದು ಕೇಳುತ್ತೆ. ನಿಮ್ಮ ಫೋನ್ ಹತ್ತಿರ ಇಟ್ಟುಕೊಳ್ಳಿ.",
        Language.MALAYALAM: "കുറച്ചു കഴിഞ്ഞ് എലെഫോന്റോ AI അവരെ വിളിച്ച്, നിങ്ങളോട് സംസാരിക്കാൻ പറ്റുമോ എന്ന് ചോദിക്കും. നിങ്ങളുടെ ഫോൺ അടുത്ത് വെക്കൂ.",
        Language.MARATHI: "थोड्या वेळात एलिफोंटो AI त्यांना फोन करून विचारेल, की तुमच्याशी बोलता येईल का. तुमचा फोन जवळ ठेवा.",
        Language.GUJARATI: "થોડી વારમાં એલેફોન્ટો AI એમને ફોન કરીને પૂછશે કે તમારી સાથે વાત થઈ શકે કે નહીં. તમારો ફોન પાસે રાખો.",
        Language.PUNJABI: "ਥੋੜ੍ਹੀ ਦੇਰ ਵਿੱਚ ਏਲੇਫ਼ੋਂਟੋ AI ਉਹਨਾਂ ਨੂੰ ਫ਼ੋਨ ਕਰਕੇ ਪੁੱਛੇਗੀ ਕਿ ਕੀ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਹੋ ਸਕਦੀ ਹੈ। ਆਪਣਾ ਫ਼ੋਨ ਕੋਲ ਰੱਖੋ।",
        Language.ODIA: "ଅଳ୍ପ ସମୟ ପରେ ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କୁ ଫୋନ୍ କରି ପଚାରିବ, ଆପଣଙ୍କ ସହ କଥା ହୋଇପାରିବେ କି ନାହିଁ। ନିଜ ଫୋନ୍ ପାଖରେ ରଖନ୍ତୁ।",
    },
    "no_own_number": {
        Language.HINDI: "आपका अपना नंबर सेव नहीं है, इसलिए एलेफ़ोंटो AI आपको इनसे जोड़ नहीं सकती। सेटिंग में नंबर जोड़ें।",
        Language.ENGLISH: f"Your own number isn’t saved, so {app_name()} AI can’t connect you with them. Add it in Settings.",
        Language.BENGALI: "আপনার নিজের নম্বর সেভ করা নেই, তাই এলেফোন্টো AI আপনাদের জুড়ে দিতে পারবে না। সেটিংসে নম্বরটা যোগ করুন।",
        Language.TAMIL: "உங்க சொந்த நம்பரை இன்னும் சேமிக்கல, அதனால எலெஃபோன்டோ AI-ஆல உங்களை அவங்களோட இணைக்க முடியாது. செட்டிங்ல நம்பரைச் சேருங்க.",
        Language.TELUGU: "మీ సొంత నంబర్ సేవ్ చేసి లేదు, అందుకే ఎలెఫోంటో AI మిమ్మల్ని వాళ్ళతో కలపలేదు. సెట్టింగ్స్‌లో నంబర్ చేర్చండి.",
        Language.KANNADA: "ನಿಮ್ಮ ಸ್ವಂತ ನಂಬರ್ ಸೇವ್ ಆಗಿಲ್ಲ, ಹಾಗಾಗಿ ಎಲೆಫೋಂಟೋ AI ಗೆ ನಿಮ್ಮನ್ನು ಅವರ ಜೊತೆ ಸೇರಿಸಲು ಆಗುವುದಿಲ್ಲ. ಸೆಟ್ಟಿಂಗ್ಸ್‌ನಲ್ಲಿ ನಂಬರ್ ಸೇರಿಸಿ.",
        Language.MALAYALAM: "നിങ്ങളുടെ സ്വന്തം നമ്പർ സേവ് ചെയ്തിട്ടില്ല, അതുകൊണ്ട് എലെഫോന്റോ AI-ക്ക് നിങ്ങളെ അവരുമായി ചേർക്കാൻ പറ്റില്ല. സെറ്റിംഗ്സിൽ നമ്പർ ചേർക്കൂ.",
        Language.MARATHI: "तुमचा स्वतःचा नंबर सेव्ह केलेला नाही, म्हणून एलिफोंटो AI तुम्हाला त्यांच्याशी जोडू शकत नाही. सेटिंगमध्ये नंबर जोडा.",
        Language.GUJARATI: "તમારો પોતાનો નંબર સેવ નથી, એટલે એલેફોન્ટો AI તમને એમની સાથે જોડી નહીં શકે. સેટિંગમાં નંબર ઉમેરો.",
        Language.PUNJABI: "ਤੁਹਾਡਾ ਆਪਣਾ ਨੰਬਰ ਸੇਵ ਨਹੀਂ ਹੈ, ਇਸ ਲਈ ਏਲੇਫ਼ੋਂਟੋ AI ਤੁਹਾਨੂੰ ਉਹਨਾਂ ਨਾਲ ਜੋੜ ਨਹੀਂ ਸਕਦੀ। ਸੈਟਿੰਗ ਵਿੱਚ ਨੰਬਰ ਜੋੜੋ।",
        Language.ODIA: "ଆପଣଙ୍କ ନିଜ ନମ୍ବର ସେଭ୍ ହୋଇନାହିଁ, ତେଣୁ ଏଲେଫୋଣ୍ଟୋ AI ଆପଣଙ୍କୁ ତାଙ୍କ ସହ ଯୋଡ଼ିପାରିବ ନାହିଁ। ସେଟିଂରେ ନମ୍ବର ଯୋଡ଼ନ୍ତୁ।",
    },
    "no_minutes": {
        Language.HINDI: "इस कॉल के लिए आपके मिनट कम हैं, इसलिए एलेफ़ोंटो AI इन्हें फ़ोन नहीं करेगी। आप ख़ुद फ़ोन कर सकते हैं।",
        Language.ENGLISH: f"You don’t have enough minutes for this call, so {app_name()} AI won’t ring them. You can call them yourself.",
        Language.BENGALI: "এই কলের জন্য আপনার যথেষ্ট মিনিট নেই, তাই এলেফোন্টো AI ওঁকে ফোন করবে না। আপনি নিজে ফোন করতে পারেন।",
        Language.TAMIL: "இந்த அழைப்புக்கு உங்ககிட்ட போதுமான நிமிஷங்கள் இல்ல, அதனால எலெஃபோன்டோ AI அவங்களுக்கு போன் பண்ணாது. நீங்களே போன் பண்ணலாம்.",
        Language.TELUGU: "ఈ కాల్‌కి మీ దగ్గర సరిపడా నిమిషాలు లేవు, అందుకే ఎలెఫోంటో AI వాళ్ళకు ఫోన్ చేయదు. మీరే ఫోన్ చేయవచ్చు.",
        Language.KANNADA: "ಈ ಕರೆಗೆ ನಿಮ್ಮ ಬಳಿ ಸಾಕಷ್ಟು ನಿಮಿಷಗಳಿಲ್ಲ, ಹಾಗಾಗಿ ಎಲೆಫೋಂಟೋ AI ಅವರಿಗೆ ಫೋನ್ ಮಾಡುವುದಿಲ್ಲ. ನೀವೇ ಫೋನ್ ಮಾಡಬಹುದು.",
        Language.MALAYALAM: "ഈ കോളിന് നിങ്ങൾക്ക് മതിയായ മിനിറ്റില്ല, അതുകൊണ്ട് എലെഫോന്റോ AI അവരെ വിളിക്കില്ല. നിങ്ങൾക്ക് നേരിട്ട് വിളിക്കാം.",
        Language.MARATHI: "या कॉलसाठी तुमच्याकडे पुरेशी मिनिटं नाहीत, म्हणून एलिफोंटो AI त्यांना फोन करणार नाही. तुम्ही स्वतः फोन करू शकता.",
        Language.GUJARATI: "આ કૉલ માટે તમારી પાસે પૂરતી મિનિટ નથી, એટલે એલેફોન્ટો AI એમને ફોન નહીં કરે. તમે પોતે ફોન કરી શકો છો.",
        Language.PUNJABI: "ਇਸ ਕਾਲ ਲਈ ਤੁਹਾਡੇ ਮਿੰਟ ਘੱਟ ਹਨ, ਇਸ ਲਈ ਏਲੇਫ਼ੋਂਟੋ AI ਉਹਨਾਂ ਨੂੰ ਫ਼ੋਨ ਨਹੀਂ ਕਰੇਗੀ। ਤੁਸੀਂ ਆਪ ਫ਼ੋਨ ਕਰ ਸਕਦੇ ਹੋ।",
        Language.ODIA: "ଏହି କଲ୍ ପାଇଁ ଆପଣଙ୍କ ପାଖରେ ଯଥେଷ୍ଟ ମିନିଟ୍ ନାହିଁ, ତେଣୁ ଏଲେଫୋଣ୍ଟୋ AI ତାଙ୍କୁ ଫୋନ୍ କରିବ ନାହିଁ। ଆପଣ ନିଜେ ଫୋନ୍ କରିପାରିବେ।",
    },
    "free_now": {
        Language.HINDI: "अभी आपसे बात कर सकते हैं। जुड़ने के लिए खोलें।",
        Language.ENGLISH: "Free to talk with you now. Open this to join.",
        Language.BENGALI: "এখন আপনার সঙ্গে কথা বলতে পারবেন। যোগ দিতে খুলুন।",
        Language.TAMIL: "இப்போ உங்ககிட்ட பேச நேரம் இருக்கு. இணைய இதைத் திறங்க.",
        Language.TELUGU: "ఇప్పుడు మీతో మాట్లాడగలరు. కలవడానికి తెరవండి.",
        Language.KANNADA: "ಈಗ ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡಬಹುದು. ಸೇರಲು ತೆರೆಯಿರಿ.",
        Language.MALAYALAM: "ഇപ്പോൾ നിങ്ങളോട് സംസാരിക്കാൻ പറ്റും. ചേരാൻ തുറക്കൂ.",
        Language.MARATHI: "आत्ता तुमच्याशी बोलू शकतात. जोडले जाण्यासाठी उघडा.",
        Language.GUJARATI: "અત્યારે તમારી સાથે વાત કરી શકે છે. જોડાવા માટે ખોલો.",
        Language.PUNJABI: "ਹੁਣ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰ ਸਕਦੇ ਹਨ। ਜੁੜਨ ਲਈ ਖੋਲ੍ਹੋ।",
        Language.ODIA: "ଏବେ ଆପଣଙ୍କ ସହ କଥା ହୋଇପାରିବେ। ଯୋଗ ଦେବାକୁ ଖୋଲନ୍ତୁ।",
    },
    "was_free": {
        Language.HINDI: "ये बात करने के लिए ख़ाली थे। समय मिले, तो फ़ोन करें।",
        Language.ENGLISH: "They were free to talk. Call them when you can.",
        Language.BENGALI: "ওঁর কথা বলার সময় ছিল। সুযোগ পেলে ফোন করুন।",
        Language.TAMIL: "அவங்களுக்குப் பேச நேரம் இருந்துச்சு. முடியும்போது கூப்பிடுங்க.",
        Language.TELUGU: "వాళ్ళకు మాట్లాడటానికి వీలుగా ఉండింది. మీకు వీలైనప్పుడు ఫోన్ చేయండి.",
        Language.KANNADA: "ಅವರಿಗೆ ಮಾತಾಡಲು ಸಮಯ ಇತ್ತು. ಆದಾಗ ಫೋನ್ ಮಾಡಿ.",
        Language.MALAYALAM: "അവർക്ക് സംസാരിക്കാൻ സമയമുണ്ടായിരുന്നു. പറ്റുമ്പോൾ വിളിക്കൂ.",
        Language.MARATHI: "त्यांना बोलायला वेळ होता. जमेल तेव्हा फोन करा.",
        Language.GUJARATI: "એમની પાસે વાત કરવાનો સમય હતો. અનુકૂળ હોય ત્યારે ફોન કરો.",
        Language.PUNJABI: "ਉਹਨਾਂ ਕੋਲ ਗੱਲ ਕਰਨ ਦਾ ਸਮਾਂ ਸੀ। ਜਦੋਂ ਹੋ ਸਕੇ, ਫ਼ੋਨ ਕਰੋ।",
        Language.ODIA: "ତାଙ୍କ ପାଖରେ କଥା ହେବାକୁ ସମୟ ଥିଲା। ସୁବିଧା ହେଲେ ଫୋନ୍ କରନ୍ତୁ।",
    },
    "call_over": {
        Language.HINDI: "वह कॉल ख़त्म हो गई।",
        Language.ENGLISH: "That call is over.",
        Language.BENGALI: "ওই কলটা শেষ হয়ে গেছে।",
        Language.TAMIL: "அந்த கால் முடிஞ்சது.",
        Language.TELUGU: "ఆ కాల్ ముగిసింది.",
        Language.KANNADA: "ಆ ಕರೆ ಮುಗಿದಿದೆ.",
        Language.MALAYALAM: "ആ കോൾ കഴിഞ്ഞു.",
        Language.MARATHI: "तो कॉल संपला.",
        Language.GUJARATI: "એ કૉલ પૂરો થયો.",
        Language.PUNJABI: "ਉਹ ਕਾਲ ਖ਼ਤਮ ਹੋ ਗਈ।",
        Language.ODIA: "ସେହି କଲ୍ ସରିଗଲା।",
    },
}
# The same as `notify.unused15` and `notify.unused7` there. About no person, so nobody is named.
UNUSED = {
    "unused_15": {
        Language.HINDI: "बहुत दिनों से आपकी जगह किसी ने नहीं खोली। 15 दिन बाद उसमें रखा सब कुछ मिट जाएगा। रखना हो, तो एक बार ऐप खोलें।",
        Language.ENGLISH: "Nobody has opened your space for a long time. In 15 days, everything in it will be deleted. Open the app once to keep it.",
        Language.BENGALI: "অনেক দিন আপনার জায়গাটা কেউ খোলেনি। ১৫ দিন পরে এর সবকিছু মুছে যাবে। রাখতে চাইলে একবার অ্যাপটা খুলুন।",
        Language.TAMIL: "ரொம்ப நாளா உங்க இடத்தை யாரும் திறக்கல. 15 நாள் கழிச்சு அதுல இருக்கிற எல்லாம் அழிஞ்சிடும். வெச்சுக்கணும்னா, ஒரு தடவை ஆப்பைத் திறங்க.",
        Language.TELUGU: "చాలా రోజులుగా మీ చోటుని ఎవరూ తెరవలేదు. 15 రోజుల తర్వాత అందులో ఉన్నవన్నీ చెరిగిపోతాయి. ఉంచుకోవాలంటే, ఒక్కసారి యాప్ తెరవండి.",
        Language.KANNADA: "ತುಂಬಾ ದಿನಗಳಿಂದ ನಿಮ್ಮ ಜಾಗವನ್ನು ಯಾರೂ ತೆರೆದಿಲ್ಲ. 15 ದಿನಗಳ ನಂತರ ಅದರಲ್ಲಿರುವ ಎಲ್ಲವೂ ಅಳಿಸಿಹೋಗುತ್ತದೆ. ಉಳಿಸಿಕೊಳ್ಳಲು ಒಮ್ಮೆ ಆ್ಯಪ್ ತೆರೆಯಿರಿ.",
        Language.MALAYALAM: "കുറേ നാളായി നിങ്ങളുടെ ഇടം ആരും തുറന്നിട്ടില്ല. 15 ദിവസം കഴിഞ്ഞാൽ അതിലുള്ളതെല്ലാം മാഞ്ഞുപോകും. സൂക്ഷിക്കണമെങ്കിൽ ഒരു തവണ ആപ്പ് തുറക്കൂ.",
        Language.MARATHI: "बऱ्याच दिवसांपासून तुमची जागा कोणी उघडलेली नाही. 15 दिवसांनी तिच्यातलं सगळं पुसलं जाईल. ठेवायचं असेल, तर एकदा ॲप उघडा.",
        Language.GUJARATI: "ઘણા દિવસોથી તમારી જગ્યા કોઈએ ખોલી નથી. 15 દિવસ પછી એમાંનું બધું ભૂંસાઈ જશે. રાખવું હોય, તો એક વાર ઍપ ખોલો.",
        Language.PUNJABI: "ਬਹੁਤ ਦਿਨਾਂ ਤੋਂ ਤੁਹਾਡੀ ਥਾਂ ਕਿਸੇ ਨੇ ਨਹੀਂ ਖੋਲ੍ਹੀ। 15 ਦਿਨਾਂ ਬਾਅਦ ਉਸ ਵਿੱਚ ਰੱਖਿਆ ਸਭ ਕੁਝ ਮਿਟ ਜਾਵੇਗਾ। ਰੱਖਣਾ ਹੋਵੇ, ਤਾਂ ਇੱਕ ਵਾਰ ਐਪ ਖੋਲ੍ਹੋ।",
        Language.ODIA: "ବହୁତ ଦିନ ହେଲା ଆପଣଙ୍କ ଜାଗା କେହି ଖୋଲିନାହାନ୍ତି। 15 ଦିନ ପରେ ସେଥିରେ ଥିବା ସବୁକିଛି ଲିଭିଯିବ। ରଖିବାକୁ ହେଲେ ଥରେ ଆପ୍ ଖୋଲନ୍ତୁ।",
    },
    "unused_7": {
        Language.HINDI: "बहुत दिनों से आपकी जगह किसी ने नहीं खोली। 7 दिन बाद उसमें रखा सब कुछ मिट जाएगा। रखना हो, तो एक बार ऐप खोलें।",
        Language.ENGLISH: "Nobody has opened your space for a long time. In 7 days, everything in it will be deleted. Open the app once to keep it.",
        Language.BENGALI: "অনেক দিন আপনার জায়গাটা কেউ খোলেনি। ৭ দিন পরে এর সবকিছু মুছে যাবে। রাখতে চাইলে একবার অ্যাপটা খুলুন।",
        Language.TAMIL: "ரொம்ப நாளா உங்க இடத்தை யாரும் திறக்கல. 7 நாள் கழிச்சு அதுல இருக்கிற எல்லாம் அழிஞ்சிடும். வெச்சுக்கணும்னா, ஒரு தடவை ஆப்பைத் திறங்க.",
        Language.TELUGU: "చాలా రోజులుగా మీ చోటుని ఎవరూ తెరవలేదు. 7 రోజుల తర్వాత అందులో ఉన్నవన్నీ చెరిగిపోతాయి. ఉంచుకోవాలంటే, ఒక్కసారి యాప్ తెరవండి.",
        Language.KANNADA: "ತುಂಬಾ ದಿನಗಳಿಂದ ನಿಮ್ಮ ಜಾಗವನ್ನು ಯಾರೂ ತೆರೆದಿಲ್ಲ. 7 ದಿನಗಳ ನಂತರ ಅದರಲ್ಲಿರುವ ಎಲ್ಲವೂ ಅಳಿಸಿಹೋಗುತ್ತದೆ. ಉಳಿಸಿಕೊಳ್ಳಲು ಒಮ್ಮೆ ಆ್ಯಪ್ ತೆರೆಯಿರಿ.",
        Language.MALAYALAM: "കുറേ നാളായി നിങ്ങളുടെ ഇടം ആരും തുറന്നിട്ടില്ല. 7 ദിവസം കഴിഞ്ഞാൽ അതിലുള്ളതെല്ലാം മാഞ്ഞുപോകും. സൂക്ഷിക്കണമെങ്കിൽ ഒരു തവണ ആപ്പ് തുറക്കൂ.",
        Language.MARATHI: "बऱ्याच दिवसांपासून तुमची जागा कोणी उघडलेली नाही. 7 दिवसांनी तिच्यातलं सगळं पुसलं जाईल. ठेवायचं असेल, तर एकदा ॲप उघडा.",
        Language.GUJARATI: "ઘણા દિવસોથી તમારી જગ્યા કોઈએ ખોલી નથી. 7 દિવસ પછી એમાંનું બધું ભૂંસાઈ જશે. રાખવું હોય, તો એક વાર ઍપ ખોલો.",
        Language.PUNJABI: "ਬਹੁਤ ਦਿਨਾਂ ਤੋਂ ਤੁਹਾਡੀ ਥਾਂ ਕਿਸੇ ਨੇ ਨਹੀਂ ਖੋਲ੍ਹੀ। 7 ਦਿਨਾਂ ਬਾਅਦ ਉਸ ਵਿੱਚ ਰੱਖਿਆ ਸਭ ਕੁਝ ਮਿਟ ਜਾਵੇਗਾ। ਰੱਖਣਾ ਹੋਵੇ, ਤਾਂ ਇੱਕ ਵਾਰ ਐਪ ਖੋਲ੍ਹੋ।",
        Language.ODIA: "ବହୁତ ଦିନ ହେଲା ଆପଣଙ୍କ ଜାଗା କେହି ଖୋଲିନାହାନ୍ତି। 7 ଦିନ ପରେ ସେଥିରେ ଥିବା ସବୁକିଛି ଲିଭିଯିବ। ରଖିବାକୁ ହେଲେ ଥରେ ଆପ୍ ଖୋଲନ୍ତୁ।",
    },
}
# The same as `notify.missed` there. A number can be faked, so it speaks of the number, not of them.
MISSED = {
    Language.HINDI: "इनके नंबर से एक मिस्ड कॉल आई।",
    Language.ENGLISH: "A missed call from their number.",
    Language.BENGALI: "ওঁর নম্বর থেকে একটা মিসড কল এসেছে।",
    Language.TAMIL: "அவங்க நம்பர்ல இருந்து ஒரு மிஸ்டு கால் வந்துச்சு.",
    Language.TELUGU: "వాళ్ళ నంబర్ నుంచి ఒక మిస్డ్ కాల్ వచ్చింది.",
    Language.KANNADA: "ಅವರ ನಂಬರ್‌ನಿಂದ ಒಂದು ಮಿಸ್ಡ್ ಕಾಲ್ ಬಂದಿದೆ.",
    Language.MALAYALAM: "അവരുടെ നമ്പറിൽ നിന്ന് ഒരു മിസ്ഡ് കോൾ വന്നു.",
    Language.MARATHI: "त्यांच्या नंबरवरून एक मिस्ड कॉल आला.",
    Language.GUJARATI: "એમના નંબર પરથી એક મિસ્ડ કૉલ આવ્યો.",
    Language.PUNJABI: "ਉਹਨਾਂ ਦੇ ਨੰਬਰ ਤੋਂ ਇੱਕ ਮਿਸਡ ਕਾਲ ਆਈ।",
    Language.ODIA: "ତାଙ୍କ ନମ୍ବରରୁ ଗୋଟିଏ ମିସ୍ଡ କଲ୍ ଆସିଥିଲା।",
}
# The same as `notify.unanswered` there: a call in the app that nobody answered. Also on the phone of a
# relative without an account, about the user.
UNANSWERED = {
    Language.HINDI: "इनका फ़ोन आया था, पर बात नहीं हो पाई।",
    Language.ENGLISH: "You missed their call.",
    Language.BENGALI: "ওঁর ফোন এসেছিল, ধরা হয়নি।",
    Language.TAMIL: "அவங்க அழைச்சாங்க, பேச முடியல.",
    Language.TELUGU: "వాళ్ళు కాల్ చేశారు, మాట్లాడటం కుదరలేదు.",
    Language.KANNADA: "ಅವರು ಕರೆ ಮಾಡಿದ್ದರು, ಮಾತಾಡಲು ಆಗಲಿಲ್ಲ.",
    Language.MALAYALAM: "അവർ വിളിച്ചിരുന്നു, സംസാരിക്കാൻ പറ്റിയില്ല.",
    Language.MARATHI: "त्यांचा फोन आला होता, पण बोलणं झालं नाही.",
    Language.GUJARATI: "એમનો ફોન આવ્યો હતો, પણ વાત ન થઈ.",
    Language.PUNJABI: "ਉਹਨਾਂ ਦਾ ਫ਼ੋਨ ਆਇਆ ਸੀ, ਪਰ ਗੱਲ ਨਹੀਂ ਹੋ ਸਕੀ।",
    Language.ODIA: "ତାଙ୍କ ଫୋନ୍ ଆସିଥିଲା, କିନ୍ତୁ କଥା ହୋଇପାରିଲା ନାହିଁ।",
}


async def ring(user_id: int, call: push.Ring) -> bool:
    """Whether at least one phone was sent it. Never raises: what it is about goes on without."""
    if not push.services():
        return False
    try:
        phones = await own_phones.phones_of(user_id)
        if not phones:
            return False
        answers = await push.send([(one.platform, one.push_token) for one in phones], call)
        await _forget_gone(phones, answers)
    except store.StoreError as error:
        logger.warning("a ring failed (%s)", type(error).__name__)
        return False
    return push.Sent.YES in answers


async def _forget_gone(phones: list[store.Phone], answers: list[push.Sent]) -> None:
    for phone, answer in zip(phones, answers, strict=True):
        if answer is push.Sent.GONE:
            await own_phones.forget_phone(phone.id)


async def say_ready(user: store.User, person: Person, *, texts: bool = False) -> bool:
    """Someone accepted the user's invitation. `texts`: the two can write to each other too."""
    text = (READY_TO_WRITE if texts else READY)[Language(user.language)]
    return await _show(user, push.Notice(person.name, text, opens=f"/people/{person.id}"))


async def say_wrote(user: store.User, person: Person) -> bool:
    """Another account wrote to the user. A later one takes the place of the line before."""
    text, page = WROTE[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, f"wrote:{person.id}", opens=page))


async def say_on_line(
    user: store.User, person: Person, live_id: UUID, about: str, waits: int
) -> bool:
    """Someone on their list is on the phone line. After `waits` seconds it is no news any more."""
    text, page = ON_LINE[Language(user.language)], f"/live#{live_id}"
    return await _show(user, push.Notice(person.name, text, about, waits, urgent=True, opens=page))


async def say_rang(user: store.User, person: Person, about: str) -> bool:
    """That call is over: takes the place of `say_on_line` on the screen."""
    text, page = RANG[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, opens=page))


async def say_guard(user: store.User, person: Person | None, kind: str, about: str) -> bool:
    """What the guard did with a stranger's call. `person` is whose phone it was, and None for the
    user's own. Never a ring: a stranger mustn't be able to wake anyone."""
    language = Language(user.language)
    title = person.name if person else STRANGER[language]
    notice = push.Notice(title, GUARD[kind][language], f"guard:{about}", urgent=True, kind=kind)
    return await _show(user, notice)


async def say_long_call(user: store.User, person: Person, call_id: UUID, kind: str) -> bool:
    """Someone who chose the user is on a long call with somebody they haven't saved, says that they
    are fine, or has hung up. A plain line at any hour, never a ring. Each takes the place of the one
    before."""
    says = {
        "long_call": LONG_CALL,
        "long_call_fine": LONG_CALL_FINE,
        "long_call_over": LONG_CALL_OVER,
    }
    text, page = says[kind][Language(user.language)], f"/long-call#{call_id}"
    notice = push.Notice(
        person.name,
        text,
        f"long:{call_id}",
        LONG_CALL_WAITS,
        urgent=kind == "long_call",
        opens=page,
        kind=kind,
    )
    return await _show(user, notice)


async def say_timed(user: store.User, person: Person, about: str, waits: int) -> bool:
    """The AI rings them soon, as the user set it. After `waits` seconds it is no news any more."""
    text, page = TIMED[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, waits, urgent=True, opens=page))


async def say_brought(
    user: store.User,
    person: Person,
    kind: str,
    about: str,
    *,
    call_id: object = None,
    waits: int | None = None,
) -> bool:
    """Everything about a call that brings the user in. `call_id`: they are free now, and the page of
    that call has the button."""
    page = f"/live#{call_id}" if call_id else f"/people/{person.id}"
    text, urgent = BROUGHT[kind][Language(user.language)], waits is not None
    more = {"waits": waits} if urgent else {}
    return await _show(
        user, push.Notice(person.name, text, about, urgent=urgent, opens=page, kind=kind, **more)
    )


async def say_not_reached(
    user: store.User, person: Person, about: str, *, day_full: bool = False
) -> bool:
    text = (DAY_FULL if day_full else NOT_REACHED)[Language(user.language)]
    page = f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, opens=page))


async def say_missed(user: store.User, person: Person, about: str) -> bool:
    """A missed call to our own number came from theirs. A later one takes the place of the line before."""
    text, page = MISSED[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, about, opens=page))


async def say_unanswered(user: store.User, person: Person) -> bool:
    """Another account rang, and nobody answered. A later one takes the place of the line before."""
    text, page = UNANSWERED[Language(user.language)], f"/people/{person.id}"
    return await _show(user, push.Notice(person.name, text, f"rang:{person.id}", opens=page))


async def say_unused(user: store.User, kind: str) -> bool:
    """Their space goes in some days. A press opens the app, and that keeps it."""
    text = UNUSED[kind][Language(user.language)]
    return await _show(
        user, push.Notice(app_name(), text, UNUSED_TAG, waits=UNUSED_WAITS, kind=kind)
    )


async def _show(user: store.User, notice: push.Notice) -> bool:
    """A line on the user's Android phones, never a ring. Says only who and what happened. Whether at
    least one phone was sent it. A deactivated account is told only a few kinds. Never raises."""
    if not push.services() or (user.is_deactivated and notice.kind not in deactivated.STILL_TOLD):
        return False
    try:
        every = await own_phones.phones_of(user.id)
        phones = [one for one in every if one.platform == push.Platform.ANDROID]
        if not phones:
            return False
        answers = await push.show([one.push_token for one in phones], notice)
        await _forget_gone(phones, answers)
    except store.StoreError as error:
        logger.warning("a notice failed (%s)", type(error).__name__)
        return False
    return push.Sent.YES in answers


async def for_help(user: store.User, person: Person | None, call_id: str) -> bool:
    """Someone may need help: louder than a notification, and at any hour, unless the user switched
    that off. Says only who. Not for a number that isn't on their list, because numbers can be faked
    and a stranger must not be able to wake anyone."""
    if person is None or not push.services():
        return False
    now = datetime.now(UTC)
    try:
        mine = await my_hours.read(user.id)
    except store.StoreError as error:
        logger.warning("no ring for help (%s)", type(error).__name__)
        return False
    if not mine.help_in_quiet and not hours.allow(mine.ring_hours, mine.timezone or HOME, now):
        return False
    call = push.Ring(
        call_id=UUID(call_id),
        user_name=person.name,
        language=user.language,
        expires_at=now + HELP_RINGS_FOR,
        kind="help",
    )
    return await ring(user.id, call)
