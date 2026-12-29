"""Sentences with known facts in 11 languages, made from the same meaning, for `test_facts.py`.

`SAY[kind][language]` is one sentence, `WORDS[what][language]` what can stand in it. So a right
translation is the same meaning in another language, and a wrong one has one fact changed.
"""

import random
from collections.abc import Iterator

from elefonto.core.language import Language

L = Language
ORDER = (L.ENGLISH, L.HINDI, L.MARATHI, L.GUJARATI, L.PUNJABI, L.BENGALI, L.ODIA)
ORDER += (L.TAMIL, L.TELUGU, L.KANNADA, L.MALAYALAM)


def _table(text: str) -> dict[Language, str]:
    lines = [line.strip() for line in text.strip().split("\n")]
    assert len(lines) == len(ORDER), lines
    return dict(zip(ORDER, lines, strict=True))


def _lists(text: str) -> dict[Language, list[str]]:
    return {language: line.split("|") for language, line in _table(text).items()}


SAY = {
    "dose": _table("""
        Take {a} tablets in the morning and {b} at night.
        सुबह {a} गोली लेना और रात को {b}।
        सकाळी {a} गोळ्या घे आणि रात्री {b}.
        સવારે {a} ગોળી લેજો અને રાત્રે {b}.
        ਸਵੇਰੇ {a} ਗੋਲੀਆਂ ਲੈਣਾ ਅਤੇ ਰਾਤ ਨੂੰ {b}।
        সকালে {a}টা ট্যাবলেট খেয়ো আর রাতে {b}টা।
        ସକାଳେ {a}ଟି ଟାବଲେଟ୍ ଖାଇବ ଆଉ ରାତିରେ {b}ଟି।
        காலையில {a} மாத்திரை சாப்பிடு, ராத்திரி {b} சாப்பிடு.
        ఉదయం {a} మాత్రలు వేసుకో, రాత్రి {b} వేసుకో.
        ಬೆಳಿಗ್ಗೆ {a} ಮಾತ್ರೆ ತಗೋ, ರಾತ್ರಿ {b} ತಗೋ.
        രാവിലെ {a} ഗുളിക കഴിക്കൂ, രാത്രി {b} കഴിക്കൂ.
    """),
    "not_that": _table("""
        Take {a} tablets, not {b}.
        {a} गोली लेना, {b} नहीं।
        {a} गोळ्या घे, {b} नको.
        {a} ગોળી લેજો, {b} નહીં.
        {a} ਗੋਲੀਆਂ ਲੈਣਾ, {b} ਨਹੀਂ।
        {a}টা ট্যাবলেট খেয়ো, {b}টা না।
        {a}ଟି ଟାବଲେଟ୍ ଖାଇବ, {b}ଟି ନୁହେଁ।
        {a} மாத்திரை சாப்பிடு, {b} இல்ல.
        {a} మాత్రలు వేసుకో, {b} కాదు.
        {a} ಮಾತ್ರೆ ತಗೋ, {b} ಅಲ್ಲ.
        {a} ഗുളിക കഴിക്കൂ, {b} അല്ല.
    """),
    "comes": _table("""
        {name} is coming on {day}.
        {name} {day} को आ रहा है।
        {name} {day}ी येतोय.
        {name} {day}ે આવે છે.
        {name} {day} ਨੂੰ ਆ ਰਿਹਾ ਹੈ।
        {name} {day} আসছে।
        {name} {day} ଆସୁଛି।
        {name} {day} வரான்.
        {name} {day} వస్తున్నాడు.
        {name} {day} ಬರ್ತಿದ್ದಾನೆ.
        {name} {day} വരുന്നുണ്ട്.
    """),
    "comes_not": _table("""
        {name} isn't coming on {day}.
        {name} {day} को नहीं आ रहा है।
        {name} {day}ी येत नाहीये.
        {name} {day}ે નથી આવતો.
        {name} {day} ਨੂੰ ਨਹੀਂ ਆ ਰਿਹਾ।
        {name} {day} আসছে না।
        {name} {day} ଆସୁନାହିଁ।
        {name} {day} வரலை.
        {name} {day} రావట్లేదు.
        {name} {day} ಬರ್ತಿಲ್ಲ.
        {name} {day} വരുന്നില്ല.
    """),
    "sugar": _table("""
        Give Papa tea with sugar.
        पापा को चीनी वाली चाय देना।
        पप्पांना साखरेचा चहा दे.
        પપ્પાને ખાંડવાળી ચા આપજો.
        ਪਾਪਾ ਨੂੰ ਖੰਡ ਵਾਲੀ ਚਾਹ ਦੇਣਾ।
        বাবাকে চিনি দিয়ে চা দিও।
        ବାପାଙ୍କୁ ଚିନି ଦିଆ ଚା ଦେବ।
        அப்பாவுக்கு சர்க்கரை போட்ட டீ கொடு.
        నాన్నకి పంచదార వేసిన టీ ఇవ్వు.
        ಅಪ್ಪನಿಗೆ ಸಕ್ಕರೆ ಹಾಕಿದ ಟೀ ಕೊಡು.
        അച്ഛന് പഞ്ചസാരയിട്ട ചായ കൊടുക്കൂ.
    """),
    "sugar_not": _table("""
        Don't give Papa tea with sugar.
        पापा को चीनी वाली चाय मत देना।
        पप्पांना साखरेचा चहा देऊ नको.
        પપ્પાને ખાંડવાળી ચા ન આપતા.
        ਪਾਪਾ ਨੂੰ ਖੰਡ ਵਾਲੀ ਚਾਹ ਨਾ ਦੇਣਾ।
        বাবাকে চিনি দিয়ে চা দিও না।
        ବାପାଙ୍କୁ ଚିନି ଦିଆ ଚା ଦେବ ନାହିଁ।
        அப்பாவுக்கு சர்க்கரை போட்ட டீ கொடுக்காதே.
        నాన్నకి పంచదార వేసిన టీ ఇవ్వకు.
        ಅಪ್ಪನಿಗೆ ಸಕ್ಕರೆ ಹಾಕಿದ ಟೀ ಕೊಡಬೇಡ.
        അച്ഛന് പഞ്ചസാരയിട്ട ചായ കൊടുക്കരുത്.
    """),
    "eats": _table("""
        She eats meat.
        वह मांस खाती है।
        ती मांस खाते.
        તે માંસ ખાય છે.
        ਉਹ ਮਾਸ ਖਾਂਦੀ ਹੈ।
        ও মাংস খায়।
        ସେ ମାଂସ ଖାଆନ୍ତି।
        அவ கறி சாப்பிடுவா.
        ఆమె మాంసం తింటుంది.
        ಅವಳು ಮಾಂಸ ತಿನ್ನುತ್ತಾಳೆ.
        അവൾ ഇറച്ചി കഴിക്കും.
    """),
    "eats_not": _table("""
        She never eats meat.
        वह कभी मांस नहीं खाती।
        ती कधीच मांस खात नाही.
        તે ક્યારેય માંસ નથી ખાતી.
        ਉਹ ਕਦੇ ਮਾਸ ਨਹੀਂ ਖਾਂਦੀ।
        ও কখনও মাংস খায় না।
        ସେ କେବେ ମାଂସ ଖାଆନ୍ତି ନାହିଁ।
        அவ கறி சாப்பிடவே மாட்டா.
        ఆమె ఎప్పుడూ మాంసం తినదు.
        ಅವಳು ಯಾವತ್ತೂ ಮಾಂಸ ತಿನ್ನಲ್ಲ.
        അവൾ ഒരിക്കലും ഇറച്ചി കഴിക്കില്ല.
    """),
    "kin": _table("""
        My {kin} came home.
        मेरे घर {kin} आई थीं।
        माझी {kin} घरी आली होती.
        મારાં {kin} ઘરે આવ્યાં હતાં.
        ਮੇਰੇ ਘਰ {kin} ਆਏ ਸਨ।
        আমার {kin} বাড়ি এসেছিল।
        ମୋ {kin} ଘରକୁ ଆସିଥିଲେ।
        என் {kin} வீட்டுக்கு வந்தாங்க.
        మా {kin} ఇంటికి వచ్చారు.
        ನನ್ನ {kin} ಮನೆಗೆ ಬಂದಿದ್ದರು.
        എന്റെ {kin} വീട്ടിൽ വന്നിരുന്നു.
    """),
    "gave": _table("""
        {name} gave {other} the keys.
        {name} ने {other} को चाबी दी।
        {name}ने {other}ला चावी दिली.
        {name}એ {other}ને ચાવી આપી.
        {name} ਨੇ {other} ਨੂੰ ਚਾਬੀ ਦਿੱਤੀ।
        {name} {other}কে চাবি দিল।
        {name} {other}ଙ୍କୁ ଚାବି ଦେଲା।
        {name} {other}கிட்ட சாவி கொடுத்தான்.
        {name} {other}కి తాళాలు ఇచ్చాడు.
        {name} {other}ಗೆ ಕೀ ಕೊಟ್ಟ.
        {name} {other}ക്ക് താക്കോൽ കൊടുത്തു.
    """),
    "two_come": _table("""
        {name} is coming on {day} and {other} on {day2}.
        {name} {day} को आएगा और {other} {day2} को।
        {name} {day}ी येईल आणि {other} {day2}ी.
        {name} {day}ે આવશે અને {other} {day2}ે.
        {name} {day} ਨੂੰ ਆਵੇਗਾ ਅਤੇ {other} {day2} ਨੂੰ।
        {name} {day} আসবে আর {other} {day2}।
        {name} {day} ଆସିବ ଆଉ {other} {day2}।
        {name} {day} வருவான், {other} {day2} வருவான்.
        {name} {day} వస్తాడు, {other} {day2} వస్తాడు.
        {name} {day} ಬರ್ತಾನೆ, {other} {day2} ಬರ್ತಾನೆ.
        {name} {day} വരും, {other} {day2} വരും.
    """),
    "month": _table("""
        The wedding is in {month}.
        शादी {month} में है।
        लग्न {month}मध्ये आहे.
        લગ્ન {month}માં છે.
        ਵਿਆਹ {month} ਵਿੱਚ ਹੈ।
        বিয়েটা {month} মাসে।
        ବାହାଘର {month}ରେ ଅଛି।
        கல்யாணம் {month} மாசத்துல இருக்கு.
        పెళ్ళి {month}లో ఉంది.
        ಮದುವೆ {month}ನಲ್ಲಿ ಇದೆ.
        കല്യാണം {month} മാസത്തിലാണ്.
    """),
    "when": _table("""
        I'll come {soon}.
        मैं {soon} आऊँगी।
        मी {soon} येईन.
        હું {soon} આવીશ.
        ਮੈਂ {soon} ਆਵਾਂਗੀ।
        আমি {soon} আসব।
        ମୁଁ {soon} ଆସିବି।
        நான் {soon} வரேன்.
        నేను {soon} వస్తాను.
        ನಾನು {soon} ಬರ್ತೀನಿ.
        ഞാൻ {soon} വരാം.
    """),
    "half": _table("""
        The train is at half past {hour}.
        ट्रेन {half} बजे है।
        ट्रेन {half} वाजता आहे.
        ટ્રેન {half} વાગ્યે છે.
        ਟ੍ਰੇਨ {half} ਵਜੇ ਹੈ।
        ট্রেন {half}টায়।
        ଟ୍ରେନ୍ {half}ଟାରେ ଅଛି।
        ரயில் {half} மணிக்கு இருக்கு.
        రైలు {half}కి ఉంది.
        ರೈಲು {half} ಗಂಟೆಗೆ ಇದೆ.
        ട്രെയിൻ {half}യ്ക്കാണ്.
    """),
    "money": _table("""
        Send me {amount} rupees.
        मुझे {amount} रुपये भेज देना।
        मला {amount} रुपये पाठव.
        મને {amount} રૂપિયા મોકલજો.
        ਮੈਨੂੰ {amount} ਰੁਪਏ ਭੇਜ ਦੇਣਾ।
        আমাকে {amount} টাকা পাঠিও।
        ମୋତେ {amount} ଟଙ୍କା ପଠାଇବ।
        எனக்கு {amount} ரூபாய் அனுப்பு.
        నాకు {amount} రూపాయలు పంపు.
        ನನಗೆ {amount} ರೂಪಾಯಿ ಕಳಿಸು.
        എനിക്ക് {amount} രൂപ അയയ്ക്കൂ.
    """),
    "food": _table("""
        Take the medicine {around} food.
        खाने {around} दवाई लेना।
        जेवणा{around} औषध घे.
        જમ્યા {around} દવા લેજો.
        ਖਾਣੇ {around} ਦਵਾਈ ਲੈਣਾ।
        খাওয়ার {around} ওষুধ খেয়ো।
        ଖାଇବା {around} ଔଷଧ ଖାଇବ।
        சாப்பாட்டுக்கு {around} மருந்து சாப்பிடு.
        భోజనానికి {around} మందు వేసుకో.
        ಊಟಕ್ಕೆ {around} ಔಷಧಿ ತಗೋ.
        ഭക്ഷണത്തിന് {around} മരുന്ന് കഴിക്കൂ.
    """),
    "stays": _table("""
        We'll stay for {a} {unit}.
        हम {a} {unit} रुकेंगे।
        आम्ही {a} {unit} राहू.
        અમે {a} {unit} રોકાઈશું.
        ਅਸੀਂ {a} {unit} ਰੁਕਾਂਗੇ।
        আমরা {a} {unit} থাকব।
        ଆମେ {a} {unit} ରହିବୁ।
        நாங்க {a} {unit} தங்குவோம்.
        మేము {a} {unit} ఉంటాం.
        ನಾವು {a} {unit} ಇರ್ತೀವಿ.
        ഞങ്ങൾ {a} {unit} താമസിക്കും.
    """),
}

WORDS = {
    "a": _lists("""
        one|two|three|four|five|six
        एक|दो|तीन|चार|पाँच|छह
        एक|दोन|तीन|चार|पाच|सहा
        એક|બે|ત્રણ|ચાર|પાંચ|છ
        ਇੱਕ|ਦੋ|ਤਿੰਨ|ਚਾਰ|ਪੰਜ|ਛੇ
        এক|দুই|তিন|চার|পাঁচ|ছয়
        ଏକ|ଦୁଇ|ତିନି|ଚାରି|ପାଞ୍ଚ|ଛଅ
        ஒரு|ரெண்டு|மூணு|நாலு|அஞ்சு|ஆறு
        ఒక|రెండు|మూడు|నాలుగు|ఐదు|ఆరు
        ಒಂದು|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಆರು
        ഒരു|രണ്ട്|മൂന്ന്|നാല്|അഞ്ച്|ആറ്
    """),
    "name": _lists("""
        Ramesh|Suresh|Meena|Kavita|Rahul|Anita|Mohan|Lakshmi|Deepak|Sunita
        रमेश|सुरेश|मीना|कविता|राहुल|अनीता|मोहन|लक्ष्मी|दीपक|सुनीता
        रमेश|सुरेश|मीना|कविता|राहुल|अनिता|मोहन|लक्ष्मी|दीपक|सुनीता
        રમેશ|સુરેશ|મીના|કવિતા|રાહુલ|અનિતા|મોહન|લક્ષ્મી|દીપક|સુનીતા
        ਰਮੇਸ਼|ਸੁਰੇਸ਼|ਮੀਨਾ|ਕਵਿਤਾ|ਰਾਹੁਲ|ਅਨੀਤਾ|ਮੋਹਨ|ਲਕਸ਼ਮੀ|ਦੀਪਕ|ਸੁਨੀਤਾ
        রমেশ|সুরেশ|মীনা|কবিতা|রাহুল|অনিতা|মোহন|লক্ষ্মী|দীপক|সুনীতা
        ରମେଶ|ସୁରେଶ|ମୀନା|କବିତା|ରାହୁଲ|ଅନିତା|ମୋହନ|ଲକ୍ଷ୍ମୀ|ଦୀପକ|ସୁନୀତା
        ரமேஷ்|சுரேஷ்|மீனா|கவிதா|ராகுல்|அனிதா|மோகன்|லக்ஷ்மி|தீபக்|சுனிதா
        రమేష్|సురేష్|మీనా|కవిత|రాహుల్|అనిత|మోహన్|లక్ష్మి|దీపక్|సునీత
        ರಮೇಶ್|ಸುರೇಶ್|ಮೀನಾ|ಕವಿತಾ|ರಾಹುಲ್|ಅನಿತಾ|ಮೋಹನ್|ಲಕ್ಷ್ಮಿ|ದೀಪಕ್|ಸುನೀತಾ
        രമേഷ്|സുരേഷ്|മീന|കവിത|രാഹുൽ|അനിത|മോഹൻ|ലക്ഷ്മി|ദീപക്|സുനിത
    """),
    "day": _lists("""
        Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday
        सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार
        सोमवार|मंगळवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार
        સોમવાર|મંગળવાર|બુધવાર|ગુરુવાર|શુક્રવાર|શનિવાર|રવિવાર
        ਸੋਮਵਾਰ|ਮੰਗਲਵਾਰ|ਬੁੱਧਵਾਰ|ਵੀਰਵਾਰ|ਸ਼ੁੱਕਰਵਾਰ|ਸ਼ਨੀਵਾਰ|ਐਤਵਾਰ
        সোমবার|মঙ্গলবার|বুধবার|বৃহস্পতিবার|শুক্রবার|শনিবার|রবিবার
        ସୋମବାର|ମଙ୍ଗଳବାର|ବୁଧବାର|ଗୁରୁବାର|ଶୁକ୍ରବାର|ଶନିବାର|ରବିବାର
        திங்கட்கிழமை|செவ்வாய்க்கிழமை|புதன்கிழமை|வியாழக்கிழமை|வெள்ளிக்கிழமை|சனிக்கிழமை|ஞாயிற்றுக்கிழமை
        సోమవారం|మంగళవారం|బుధవారం|గురువారం|శుక్రవారం|శనివారం|ఆదివారం
        ಸೋಮವಾರ|ಮಂಗಳವಾರ|ಬುಧವಾರ|ಗುರುವಾರ|ಶುಕ್ರವಾರ|ಶನಿವಾರ|ಭಾನುವಾರ
        തിങ്കളാഴ്ച|ചൊവ്വാഴ്ച|ബുധനാഴ്ച|വ്യാഴാഴ്ച|വെള്ളിയാഴ്ച|ശനിയാഴ്ച|ഞായറാഴ്ച
    """),
    # father's sister, mother's sister, mother's brother, father's mother or father's father, elder
    # sister, younger brother, wife
    "kin": _lists("""
        father's sister|mother's sister|mother's brother|grandfather|elder sister|younger brother|wife
        बुआ|मौसी|मामा|दादा|दीदी|छोटे भाई|पत्नी
        आत्या|मावशी|मामा|आजोबा|ताई|धाकटा भाऊ|बायको
        ફોઈ|માસી|મામા|દાદા|મોટી બહેન|નાનો ભાઈ|પત્ની
        ਭੂਆ|ਮਾਸੀ|ਮਾਮਾ|ਦਾਦਾ ਜੀ|ਵੱਡੀ ਭੈਣ|ਛੋਟਾ ਭਰਾ|ਪਤਨੀ
        পিসি|মাসি|মামা|দাদু|দিদি|ছোট ভাই|স্ত্রী
        ପିଉସୀ|ମାଉସୀ|ମାମୁଁ|ଜେଜେ|ଅପା|ସାନ ଭାଇ|ସ୍ତ୍ରୀ
        அத்தை|சித்தி|தாய்மாமா|தாத்தா|அக்கா|தம்பி|மனைவி
        మేనత్త|పిన్ని|మేనమామ|తాతయ్య|అక్క|తమ్ముడు|భార్య
        ಸೋದರತ್ತೆ|ಚಿಕ್ಕಮ್ಮ|ಸೋದರಮಾವ|ತಾತ|ಅಕ್ಕ|ತಮ್ಮನವರು|ಹೆಂಡತಿ
        അപ്പച്ചി|കുഞ്ഞമ്മ|അമ്മാവൻ|മുത്തച്ഛൻ|ചേച്ചി|അനിയൻ|ഭാര്യ
    """),
    "month": _lists("""
        January|March|May|June|August|November|December
        जनवरी|मार्च|मई|जून|अगस्त|नवंबर|दिसंबर
        जानेवारी|मार्च|मे|जून|ऑगस्ट|नोव्हेंबर|डिसेंबर
        જાન્યુઆરી|માર્ચ|મે|જૂન|ઓગસ્ટ|નવેમ્બર|ડિસેમ્બર
        ਜਨਵਰੀ|ਮਾਰਚ|ਮਈ|ਜੂਨ|ਅਗਸਤ|ਨਵੰਬਰ|ਦਸੰਬਰ
        জানুয়ারি|মার্চ|মে|জুন|আগস্ট|নভেম্বর|ডিসেম্বর
        ଜାନୁଆରୀ|ମାର୍ଚ୍ଚ|ମଇ|ଜୁନ|ଅଗଷ୍ଟ|ନଭେମ୍ବର|ଡିସେମ୍ବର
        ஜனவரி|மார்ச்|மே|ஜூன்|ஆகஸ்ட்|நவம்பர்|டிசம்பர்
        జనవరి|మార్చి|మే|జూన్|ఆగస్టు|నవంబర్|డిసెంబర్
        ಜನವರಿ|ಮಾರ್ಚ್|ಮೇ|ಜೂನ್|ಆಗಸ್ಟ್|ನವೆಂಬರ್|ಡಿಸೆಂಬರ್
        ജനുവരി|മാർച്ച്|മേയ്|ജൂൺ|ഓഗസ്റ്റ്|നവംബർ|ഡിസംബർ
    """),
    "soon": _lists("""
        today|tomorrow|the day after tomorrow
        आज|कल|परसों
        आज|उद्या|परवा
        આજે|આવતીકાલે|પરમદિવસે
        ਅੱਜ|ਕੱਲ੍ਹ|ਪਰਸੋਂ
        আজ|কাল|পরশু
        ଆଜି|କାଲି|ପଅରଦିନ
        இன்னைக்கு|நாளைக்கு|நாளன்னைக்கு
        ఈరోజు|రేపు|ఎల్లుండి
        ಇವತ್ತು|ನಾಳೆ|ನಾಡಿದ್ದು
        ഇന്ന്|നാളെ|മറ്റന്നാൾ
    """),
    # half past one to six, and seven
    "hour": _lists("""
        one|two|three|four|seven|nine
        डेढ़|ढाई|साढ़े तीन|साढ़े चार|साढ़े सात|साढ़े नौ
        दीड|अडीच|साडेतीन|साडेचार|साडेसात|साडेनऊ
        દોઢ|અઢી|સાડા ત્રણ|સાડા ચાર|સાડા સાત|સાડા નવ
        ਡੇਢ|ਢਾਈ|ਸਾਢੇ ਤਿੰਨ|ਸਾਢੇ ਚਾਰ|ਸਾਢੇ ਸੱਤ|ਸਾਢੇ ਨੌਂ
        দেড়|আড়াই|সাড়ে তিন|সাড়ে চার|সাড়ে সাত|সাড়ে নয়
        ଦେଢ଼|ଅଢ଼େଇ|ସାଢ଼େ ତିନି|ସାଢ଼େ ଚାରି|ସାଢ଼େ ସାତ|ସାଢ଼େ ନଅ
        ஒன்றரை|ரெண்டரை|மூணரை|நாலரை|ஏழரை|ஒன்பதரை
        ఒకటిన్నర|రెండున్నర|మూడున్నర|నాలుగున్నర|ఏడున్నర|తొమ్మిదిన్నర
        ಒಂದೂವರೆ|ಎರಡೂವರೆ|ಮೂರೂವರೆ|ನಾಲ್ಕೂವರೆ|ಏಳೂವರೆ|ಒಂಬತ್ತೂವರೆ
        ഒന്നര|രണ്ടര|മൂന്നര|നാലര|ഏഴര|ഒമ്പതര
    """),
    # 1,500, 2,500, 1.5 lakh, 2.5 lakh, 350, 12,000
    "amount": _lists("""
        fifteen hundred|twenty five hundred|one and a half lakh|two and a half lakh|three hundred fifty|twelve thousand
        पंद्रह सौ|ढाई हज़ार|डेढ़ लाख|ढाई लाख|साढ़े तीन सौ|बारह हज़ार
        पंधराशे|अडीच हजार|दीड लाख|अडीच लाख|साडेतीनशे|बारा हजार
        પંદરસો|અઢી હજાર|દોઢ લાખ|અઢી લાખ|સાડા ત્રણસો|બાર હજાર
        ਪੰਦਰਾਂ ਸੌ|ਢਾਈ ਹਜ਼ਾਰ|ਡੇਢ ਲੱਖ|ਢਾਈ ਲੱਖ|ਸਾਢੇ ਤਿੰਨ ਸੌ|ਬਾਰਾਂ ਹਜ਼ਾਰ
        পনেরোশো|আড়াই হাজার|দেড় লাখ|আড়াই লাখ|সাড়ে তিনশো|বারো হাজার
        ପନ୍ଦରଶହ|ଅଢ଼େଇ ହଜାର|ଦେଢ଼ ଲକ୍ଷ|ଅଢ଼େଇ ଲକ୍ଷ|ସାଢ଼େ ତିନିଶହ|ବାର ହଜାର
        ஆயிரத்து ஐநூறு|ரெண்டாயிரத்து ஐநூறு|ஒன்றரை லட்சம்|ரெண்டரை லட்சம்|முன்னூற்று ஐம்பது|பன்னிரண்டாயிரம்
        పదిహేను వందల|రెండున్నర వేల|లక్షన్నర|రెండున్నర లక్షల|మూడు వందల యాభై|పన్నెండు వేల
        ಹದಿನೈದು ನೂರು|ಎರಡೂವರೆ ಸಾವಿರ|ಒಂದೂವರೆ ಲಕ್ಷ|ಎರಡೂವರೆ ಲಕ್ಷ|ಮುನ್ನೂರ ಐವತ್ತು|ಹನ್ನೆರಡು ಸಾವಿರ
        ആയിരത്തി അഞ്ഞൂറ്|രണ്ടായിരത്തി അഞ്ഞൂറ്|ഒന്നര ലക്ഷം|രണ്ടര ലക്ഷം|മുന്നൂറ്റി അമ്പത്|പന്ത്രണ്ടായിരം
    """),
    "around": _lists("""
        before|after
        से पहले|के बाद
        आधी|नंतर
        પહેલાં|પછી
        ਤੋਂ ਪਹਿਲਾਂ|ਤੋਂ ਬਾਅਦ
        আগে|পরে
        ପୂର୍ବରୁ|ପରେ
        முன்னாடி|அப்புறம்
        ముందు|తర్వాత
        ಮುಂಚೆ|ನಂತರ
        മുമ്പ്|ശേഷം
    """),
    "unit": _lists("""
        hours|days|weeks|months
        घंटे|दिन|हफ़्ते|महीने
        तास|दिवस|आठवडे|महिने
        કલાક|દિવસ|અઠવાડિયાં|મહિના
        ਘੰਟੇ|ਦਿਨ|ਹਫ਼ਤੇ|ਮਹੀਨੇ
        ঘণ্টা|দিন|সপ্তাহ|মাস
        ଘଣ୍ଟା|ଦିନ|ସପ୍ତାହ|ମାସ
        மணி நேரம்|நாள்|வாரம்|மாசம்
        గంటలు|రోజులు|వారాలు|నెలలు
        ಗಂಟೆಗಳ ಕಾಲ|ದಿನ|ವಾರ|ತಿಂಗಳು
        മണിക്കൂർ|ദിവസം|ആഴ്ച|മാസം
    """),
}
# English says the hour, and ours the half: they stand at the same place.
WORDS["half"] = WORDS["hour"]
WORDS |= {"b": WORDS["a"], "other": WORDS["name"], "day2": WORDS["day"]}

_CHANGES = {  # which facts of a sentence may be changed, or which two change places
    "dose": [("a", "b")],
    "not_that": [("a", "b")],
    "comes": ["name", "day"],
    "comes_not": ["name", "day"],
    "sugar": [],
    "eats": [],
    "kin": ["kin"],
    "gave": ["name", "other", ("name", "other")],
    "two_come": ["name", "day", ("name", "other")],
    "month": ["month"],
    "when": ["soon"],
    "half": ["hour"],
    "money": ["amount"],
    "food": ["around"],
    "stays": ["unit"],
}
_OPPOSITES = {"comes": "comes_not", "sugar": "sugar_not", "eats": "eats_not"}
_OPPOSITES |= {not_: yes for yes, not_ in _OPPOSITES.items()}
KINDS = [*SAY]


def _said(kind: str, language: Language, facts: dict[str, int]) -> str:
    found = {name: WORDS[name][language][at] for name, at in facts.items()}
    return SAY[kind][language].format(**found, half=found.get("hour", ""))


def _facts(kind: str, pick: random.Random) -> dict[str, int]:
    names = [name for name in WORDS if f"{{{name}}}" in SAY[kind][Language.ENGLISH]]
    facts = {name: pick.randrange(len(WORDS[name][Language.ENGLISH])) for name in names}
    for one, two in (("a", "b"), ("name", "other"), ("day", "day2")):
        while two in facts and facts[one] == facts[two]:
            facts[two] = pick.randrange(len(WORDS[two][Language.ENGLISH]))
    return facts


def right(kind: str, source: Language, target: Language, seed: int) -> tuple[str, str]:
    facts = _facts(kind, random.Random(f"{kind}{seed}"))
    return _said(kind, source, facts), _said(kind, target, facts)


def wrong(kind: str, source: Language, target: Language, seed: int) -> Iterator[tuple]:
    """What was changed, what was said, and the wrong translation of it."""
    pick = random.Random(f"{kind}{seed}")
    facts = _facts(kind, pick)
    said = _said(kind, source, facts)
    if other := _OPPOSITES.get(kind):
        yield "not", said, _said(other, target, facts)
    for change in _CHANGES.get(kind, _CHANGES.get(other or "", [])):
        if isinstance(change, tuple):
            one, two = change
            changed = facts | {one: facts[two], two: facts[one]}
            yield "+".join(change), said, _said(kind, target, changed)
            continue
        many = len(WORDS[change][Language.ENGLISH])
        taken = {facts[change], facts.get("other") if change == "name" else None}
        taken |= {facts.get("name") if change == "other" else None}
        taken |= {facts.get("day2") if change == "day" else None}
        new = pick.choice([at for at in range(many) if at not in taken])
        yield change, said, _said(kind, target, facts | {change: new})
