"""The words that `facts.py` looks for, in each language: "not", family, days, units, before and after.

Only data. `|` stands between two words. `*` at the end is the rest of a word, at the beginning its
start, and a space is a space. `?` before a word: it may mean that, but needn't. The longest one
that fits counts, and what stands behind `none:` means nothing here, so that "అక్కడ" (there) is no
sister (అక్క).
"""
# ruff: noqa: SIM905  the word lists read better as text

from dataclasses import dataclass, field

from .language import Language


@dataclass(frozen=True)
class FactWords:
    no: str  # what says that something isn't so
    # Words that say it without a "not": "forget", "otherwise", "unwell". Beside one of them a "not"
    # that is there on one side only proves nothing.
    nearly_no: str
    kin: dict[str, str]  # what someone is to the speaker, as in `KIN`
    kin_endings: str = ""  # what may be glued to those, as a pattern
    elder: str = ""
    younger: str = ""
    days: dict[str, str] = field(default_factory=dict)  # "0", "1", "-1", "2", "-2", or two of them
    will: str = ""  # what shows, behind a word for both tomorrow and yesterday, which it is
    was: str = ""
    units: dict[str, str] = field(default_factory=dict)
    before: str = ""
    after: str = ""
    next: str = ""
    last: str = ""
    asks: str = ""  # a question also without its mark
    half: str = ""  # of something, where it stands alone


# Who someone is, one step at a time from "me": M and F are the mother and father, B and Z a brother
# and sister, S and D a son and daughter, H and W a husband and wife, and e and y the elder and the
# younger. MyZ is the mother's younger sister. Several stand together where a word means each of them.
KIN = {
    "": "",  # words that only look like one of these
    "mother": "M",
    "father": "F",
    "parents": "M F",
    "brother": "eB yB",
    "elder brother": "eB",
    "younger brother": "yB",
    "sister": "eZ yZ",
    "brother or sister": "eB yB eZ yZ",
    "elder sister": "eZ",
    "younger sister": "yZ",
    "son": "S",
    "daughter": "D",
    "child": "S D",
    "wife": "W",
    "husband": "H",
    "grandmother": "MM FM",
    "mother's mother": "MM",
    "father's mother": "FM",
    "grandfather": "MF FF",
    "mother's father": "MF",
    "father's father": "FF",
    "aunt": "FZ MyZ MeZ MBW FyBW FeBW",
    "father's sister": "FZ",
    "mother's sister": "MyZ MeZ",
    "mother's younger sister": "MyZ FyBW",
    "mother's elder sister": "MeZ FeBW",
    "father's sister, or mother's brother's wife": "FZ MBW SpM",
    "mother's brother's wife": "MBW",
    "father's younger brother's wife": "FyBW",
    "father's elder brother's wife": "FeBW",
    "uncle": "MB FyB FeB FZH MyZH MeZH",
    "mother's brother": "MB",
    "mother's brother, or father's sister's husband": "MB FZH SpF",
    "father's brother": "FyB FeB",
    "father's younger brother": "FyB",
    "father's elder brother": "FeB",
    "father's younger brother, or mother's younger sister's husband": "FyB MyZH",
    "father's elder brother, or mother's elder sister's husband": "FeB MeZH",
    "father's sister's husband": "FZH",
    "mother's sister's husband": "MyZH MeZH",
    "mother-in-law": "SpM",
    "father-in-law": "SpF",
    "daughter-in-law": "SW",
    "son-in-law": "DH",
    # In the south one word is both.
    "daughter-in-law, or niece": "SW BD ZD",
    "son-in-law, or nephew": "DH BS ZS",
    "sister-in-law": "eBW yBW HZ WZ HyBW HeBW",
    "brother-in-law": "eZH yZH HyB HeB WB",
    "grandson": "SS DS",
    "granddaughter": "SD DD",
    "grandchild": "SS DS SD DD",
    "nephew": "BS ZS",
    "niece": "BD ZD",
}

_ENGLISH_KIN = {
    "": "",  # words that only look like one of these
    "mother": "mother|mom|mum|mummy|mommy|mammi|mammy|mama|mamma|ma|amma|maa",
    "father": "father|dad|daddy|papa|pappa|appa|baba",
    "parents": "parents",
    "brother": "brother|?bro|?bhai",
    "sister": "sister|?sis",
    "son": "son|sons",
    "daughter": "daughter",
    "child": "?child|?kid|?baby|?dear",
    "wife": "wife|wife's",
    "husband": "husband",
    "grandmother": "grandmother|grandma|granny|gran|ajji|aaji|paati|patti|dida",
    "grandfather": "grandfather|grandpa|granddad|thatha|ajoba|dadu",
    "aunt": "aunt|aunty|auntie",
    "uncle": "uncle",
    "mother-in-law": "mother-in-law|mother in law",
    "father-in-law": "father-in-law|father in law",
    "daughter-in-law": "daughter-in-law|daughter in law",
    "son-in-law": "son-in-law|son in law",
    "sister-in-law": "sister-in-law|sister in law|bhabhi",
    "brother-in-law": "brother-in-law|brother in law",
    "grandson": "grandson",
    "granddaughter": "granddaughter",
    "grandchild": "grandchild|grandchildren|grandkids",
    "nephew": "nephew",
    "niece": "niece",
    # Many families say these in English too. "Mama" is a mother there, and an uncle in most of ours.
    "mother's mother": "nani",
    "father's mother": "dadi",
    "mother's father": "nana",
    "father's father": "dada",
    "elder sister": "didi|akka|chechi",
    "elder brother": "bhaiya|chettan",
    "father's sister": "bua|pishi|atya",
    "mother's sister": "mausi|masi|maasi|mashi|maushi",
    "mother's brother": "mama",
    "father's brother": "chacha|kaka",
    "father's younger brother's wife": "chachi|kaki",
    "mother's brother's wife": "mami",
}
_ENGLISH_ENDINGS = r"(?:'s|s'|s|ji)?"

FACT_WORDS: dict[Language, FactWords] = {
    Language.ENGLISH: FactWords(
        no="not|no|none|never|nobody|nothing|nowhere|neither|nor|cannot|cant|dont|without|*n't",
        nearly_no=(
            "forget*|forgot*|remember*|miss*|avoid*|forbid*|forbade|refus*|stop*|quit|"
            "cancel*|unable|fail*|unless|until|till|otherwise|or else|else|instead|except|"
            "only|hardly|barely|rarely|sick|ill|unwell|unhappy|sad|impossible|wrong|bad|"
            "worse|closed|off|free|alone|lack*|lost|lose|losing|less|few|fewer|"
            "prevent*|of course|okay|ok|fine|alright|all right|no problem|no worries|"
            "never mind|don't worry|do not worry|can't wait|not only|oh no|or not|if not|"
            "why don't|why not|isn't it|aren't you|won't you|don't you|didn't you|"
            "haven't you|can't you|isn't he|isn't she|aren't they|doesn't he|doesn't she|"
            "didn't he|didn't she|wasn't it|unlikely|unsure|unsafe|unfortunately"
        ),
        kin=_ENGLISH_KIN,
        kin_endings=_ENGLISH_ENDINGS,
        elder="elder|older|big|eldest|oldest",
        younger="younger|little|small|youngest",
        days={
            "0": "today|today's|tonight|tonight's",
            "1": "tomorrow|tomorrow's",
            "-1": "yesterday|yesterday's|last night",
            "2": "day after tomorrow|in two days|in 2 days",
            "-2": "day before yesterday|two days ago|2 days ago",
        },
        units={
            "second": "second|seconds",
            "minute": "minute|minutes|mins|min",
            "hour": "hour|hours|hrs",
            "day": "day|days",
            "week": "week|weeks",
            "month": "month|months",
            "year": "year|years",
            "gram": "gram|grams|gms",
            "kilo": "kilo|kilos|kg|kgs|kilogram|kilograms",
            "metre": "metre|metres|meter|meters",
            "kilometre": "km|kms|kilometre|kilometres|kilometer|kilometers",
            "litre": "litre|litres|liter|liters",
            "millilitre": "ml|millilitre|millilitres|milliliter|milliliters",
            "milligram": "mg|milligram|milligrams",
            "tablet": "tablet|tablets|pill|pills",
            "spoon": "spoon|spoons|teaspoon|teaspoons|tablespoon|tablespoons|spoonful|spoonfuls",
            "rupee": "rupee|rupees|rs",
            "paisa": "paise|paisa",
            "dollar": "dollar|dollars",
        },
        before="before",
        after="after",
        next="next|coming|upcoming",
        last="last|previous|past",
        half="half",
        asks="",
    ),
    Language.HINDI: FactWords(
        no="नहीं|नही|नहि|नइ|मत|बिना|बिन|बग़ैर|बगैर|न|ना|नको",
        nearly_no=(
            "भूल*|याद*|छोड़*|छूट*|रोक*|रुक*|बंद*|बन्द*|मना|इनकार|इंकार|कैंसल|रद्द|वरना|"
            "वर्ना|अन्यथा|जब तक|तब तक|सिर्फ़|सिर्फ|केवल|के अलावा|की जगह|के बजाय|बीमार|उदास|"
            "असंभव|नामुमकिन|गलत|ग़लत|ख़राब|खराब|मुफ़्त|मुफ्त|अकेल*|कम|बच*|परहेज़|"
            "परहेज|ज़रूर|जरूर|ठीक है|कोई बात नहीं|नहीं तो|या नहीं|कि नहीं|की नहीं|है ना|"
            "हैं ना|हो ना|है न|हैं न|क्यों नहीं|क्यूँ नहीं|चिंता मत|चिंता न|फ़िक्र मत|"
            "फिक्र मत|फ़िक्र न|फिक्र न|न केवल|ग़ायब|गायब|ख़त्म|खत्म|निश्चिंत|मुश्किल*"
        ),
        kin={
            "mother": "माँ|मां|मा|मम्मी|मम्मा|अम्मा|अम्मी|माताजी|माता|माताजी",
            "father": "पापा|पिता|पिताजी|डैडी|डैड|बाबूजी|अब्बा|बाबा|पप्पा",
            "parents": "माता-पिता|माँ-बाप|मां-बाप|माँ-पापा|माता पिता|माँ बाप|मम्मी-पापा",
            "brother": "भाई|भाइयों|भइया|?भैया|?भाईसाहब|भाई साहब",
            "elder brother": "बड़े भैया|बड़े भाई|बड़ा भाई",
            "younger brother": "छोटे भाई|छोटा भाई",
            "sister": "बहन|बहनें|बहनों|बहिन",
            "elder sister": "दीदी|दीदियों|जीजी",
            "son": "बेटा|बेटे|बेटों|लड़के|लड़का",
            "daughter": "बेटी|बेटियाँ|बेटियां|बेटियों|बिटिया",
            "child": "?बच्चा|?बच्चे|?बच्चों|?बेटू",
            "wife": "पत्नी|बीवी|घरवाली|वाइफ़|वाइफ",
            "husband": "पति|शौहर|घरवाले|हस्बैंड|पतिदेव",
            "mother's mother": "नानी|नानीजी",
            "father's mother": "दादी|दादीजी",
            "mother's father": "नाना|नानाजी",
            "father's father": "दादा|दादाजी|दादू",
            "aunt": "आंटी|आँटी",
            "uncle": "अंकल",
            "father's sister": "बुआ|बुआजी|फूफी|फुफी|फुआ",
            "mother's sister": "मौसी|मौसीजी|मासी|ख़ाला|खाला",
            "mother's brother": "मामा|मामाजी",
            "mother's brother's wife": "मामी|मामीजी",
            "father's younger brother": "चाचा|चाचाजी|चाचू|काका",
            "father's younger brother's wife": "चाची|चाचीजी|काकी",
            "father's elder brother": "ताऊ|ताऊजी|ताया",
            "father's elder brother's wife": "ताई|ताईजी",
            "father's sister's husband": "फूफा|फूफाजी",
            "mother's sister's husband": "मौसा|मौसाजी",
            "mother-in-law": "सास|सासू माँ|सासुमाँ|सासू मां|सासूमाँ",
            "father-in-law": "ससुर|ससुरजी",
            "daughter-in-law": "बहू|बहु|बहुओं",
            "son-in-law": "दामाद|जमाई",
            "sister-in-law": "भाभी|भाभीजी|ननद|साली|देवरानी|जेठानी",
            "brother-in-law": "जीजा|जीजाजी|देवर|जेठ|साला|साले|बहनोई",
            "grandson": "पोता|पोते|नाती|नवासा",
            "granddaughter": "पोती|पोतियों|नातिन|नवासी",
            "nephew": "भतीजा|भतीजे|भांजा|भांजे|भानजा",
            "niece": "भतीजी|भांजी|भानजी",
        },
        kin_endings="",
        elder="बड़ा|बड़े|बड़ी",
        younger="छोटा|छोटे|छोटी",
        days={
            "0": "आज|आज ही",
            "1 -1": "कल",
            "1": "आने वाले कल|आनेवाले कल",
            "2 -2": "परसों|परसो",
        },
        will="*ूँगा|*ूंगा|*ूँगी|*ूंगी|*ेगा|*ेगी|*ेंगे|*ेंगी|*ोगे|*ोगी|*िएगा|होगा|होगी|होंगे|दूँगा|दूँगी|वाला|वाली|वाले|आना|जाना",
        was="था|थे|थी|थीं|गया|गए|गई|गयी|गये|आया|आए|आई|आयी|आये|हुआ|हुई|हुए|किया|की थी|दिया|दी|लिया|ली",
        units={
            "second": "सेकंड|सेकेंड",
            "minute": "मिनट|मिनटों|मिनिट",
            "hour": "घंटा|घंटे|घंटों|घण्टे|घण्टा",
            "day": "दिन|दिनों",
            "week": "हफ़्ता|हफ़्ते|हफ़्तों|हफ्ता|हफ्ते|हफ्तों|सप्ताह",
            "month": "महीना|महीने|महीनों|माह",
            "year": "साल|सालों|वर्ष|बरस",
            "gram": "ग्राम",
            "kilo": "किलो|किलोग्राम",
            "metre": "मीटर",
            "kilometre": "किलोमीटर|किमी",
            "litre": "लीटर",
            "millilitre": "मिलीलीटर|एमएल",
            "milligram": "मिलीग्राम|एमजी",
            "tablet": "गोली|गोलियाँ|गोलियां|गोलियों|टैबलेट|टेबलेट",
            "spoon": "चम्मच|चम्मचें",
            "rupee": "रुपये|रुपए|रुपया|रुपयों|रूपये|रूपए",
            "paisa": "पैसे|पैसा",
            "dollar": "डॉलर",
        },
        before="पहले|पूर्व",
        after="बाद|उपरांत",
        next="अगला|अगले|अगली|आने वाले|आने वाली|आगामी",
        last="पिछला|पिछले|पिछली|बीते|गत",
        half="आधा|आधी|आधे",
        asks="क्या|कब|कहाँ|कहां|कौन|कैसे|कैसा|कैसी|क्यों|क्यूँ|कितना|कितने|कितनी|किसे|किसको|किसने",
    ),
    Language.MARATHI: FactWords(
        no="नाही|नाहीत|नाहीये|नाहिये|नाहीच|नको|नका|नकोस|नकोत|नकोच|नव्हत*|नसत*|नसेल|नसलेल*|नये|न|ना|विना|शिवाय|*शिवाय|बिना",
        nearly_no=(
            "विसर*|आठवण*|सोड*|थांब*|बंद*|मनाई|मना|नकार*|रद्द|नाहीतर|अन्यथा|जोपर्यंत|"
            "तोपर्यंत|फक्त|केवळ|ऐवजी|आजारी|उदास|अशक्य|चूक|चुकीच*|खराब|मोफत|एकट*|कमी|"
            "टाळ*|नक्की|ठीक आहे|काही हरकत नाही|हरकत नाही|की नाही|का नाही|हो ना|आहे ना|"
            "काळजी करू नको|काळजी करू नका|काळजी नको|चिंता|पथ्य|वाचून|वगळ*|चुकव*|कधीच|"
            "मुश्किल*"
        ),
        kin={
            "mother": "आई|मम्मी|आईने|आईला",
            "father": "बाबा|बाबां|वडील|वडिलां|पप्पा|पप्पां|बाप|बापा",
            "parents": "आई-वडील|आई-वडिलां|आई वडील|आई-बाबा|आई बाबा|आईवडील",
            "brother": "भाऊ|भावा|भावां|भावाने",
            "elder brother": "दादा|दादां|मोठा भाऊ|मोठ्या भावा",
            "younger brother": "धाकटा भाऊ|लहान भाऊ|धाकट्या भावा|लहान भावा",
            "sister": "बहीण|बहिणी|बहिण",
            "elder sister": "ताई|मोठी बहीण|मोठ्या बहिणी",
            "younger sister": "धाकटी बहीण|लहान बहीण|धाकट्या बहिणी|लहान बहिणी",
            "son": "मुलगा|मुलगे|मुला|लेक",
            "daughter": "मुलगी|मुली|लेकी|लेक",
            "child": "?बाळ|?बाळा|?मुलं|?मुले|?मुलां",
            "wife": "बायको|पत्नी|बायकोने",
            "husband": "नवरा|नवऱ्या|पती|मिस्टर",
            "grandmother": "आजी",
            "grandfather": "आजोबा|आजोबां",
            "father's sister": "आत्या|आत्त्या|आते",
            "mother's sister": "मावशी",
            "mother's brother": "मामा|मामां",
            "mother's brother's wife": "मामी",
            "father's brother": "काका|काकां|चुलते",
            "aunt": "काकू|काकी|आंटी",
            "uncle": "अंकल",
            "mother-in-law": "सासू|सासूबाई|सासूबाईं",
            "father-in-law": "सासरे|सासऱ्या|सासऱ्यां",
            "daughter-in-law": "सून|सुने",
            "son-in-law": "जावई|जावया",
            "sister-in-law": "वहिनी|नणंद|नणंदे|मेहुणी",
            "brother-in-law": "भाऊजी|भावोजी|दीर|दिरा|मेहुणा|मेहुण्या",
            "grandson": "नातू|नातवा",
            "granddaughter": "नात|नाती",
            "nephew": "पुतण्या|भाचा|भाच्या",
            "niece": "पुतणी|भाची",
        },
        kin_endings=(
            r"ं?(?:ला|लाही|ने|नी|ना|नाही|चा|ची|चे|चं|च्या|शी|कडे|कडून|साठी|सोबत|बरोबर|हून|ही|च|जी|पासून|वर)?"
        ),
        elder="मोठा|मोठी|मोठ्या|थोरला|थोरली",
        younger="धाकटा|धाकटी|धाकट्या|लहान|छोटा|छोटी",
        days={
            "0": "आज|आजच|आजचा|आजची|आजचे",
            "1": "उद्या|उद्याच|उद्याचा|उद्याची|उद्याचे|उद्याला",
            "-1": "काल|कालच|कालचा|कालची",
            "2 -2": "परवा|परवाच|परवाला",
        },
        units={
            "second": "सेकंद|सेकंदां*",
            "minute": "मिनिट|मिनिटं|मिनिटे|मिनिटां*",
            "hour": "तास|तासां*|तासा*",
            "day": "दिवस|दिवसां*",
            "week": "आठवडा|आठवडे|आठवड्या*",
            "month": "महिना|महिने|महिन्या*",
            "year": "वर्ष|वर्षे|वर्षं|वर्षा*",
            "gram": "ग्रॅम|ग्राम",
            "kilo": "किलो",
            "metre": "मीटर",
            "kilometre": "किलोमीटर|किमी",
            "litre": "लिटर|लीटर",
            "millilitre": "मिलिलिटर|मिली",
            "milligram": "मिलिग्रॅम",
            "tablet": "गोळी|गोळ्या|गोळ्यां*",
            "spoon": "चमचा|चमचे|चमच्या*",
            "rupee": "रुपये|रुपया|रुपयां*",
            "paisa": "पैसे|पैसा",
            "dollar": "डॉलर",
        },
        before="आधी|*आधी|अगोदर|पूर्वी|*पूर्वी",
        after="*नंतर|मग",
        next="पुढचा|पुढची|पुढच्या|पुढील|पुढचे|येत्या|येणाऱ्या",
        last="मागचा|मागची|मागच्या|मागील|गेल्या|गेला|गेले",
        half="अर्धा|अर्धी|अर्धे|अर्ध्या|अर्धं|अर्धा-अर्धा",
        asks="का|काय|कधी|कुठे|कोण|कसा|कशी|कसे|कसं|किती|कोणाला|कोणी",
    ),
    Language.GUJARATI: FactWords(
        no="નથી|નહીં|નહિ|નહી|નઈ|ના|ન|વગર|વિના|નહોત*|ન્હોત*|નહિં",
        nearly_no=(
            "ભૂલ*|યાદ*|છોડ*|રોક*|બંધ*|મનાઈ|ના પાડ*|રદ|નહીંતર|નહિતર|નહીં તો|જ્યાં સુધી|"
            "ત્યાં સુધી|ફક્ત|માત્ર|સિવાય|બદલે|બીમાર|માંદ*|ઉદાસ|અશક્ય|ખોટ*|ખરાબ|મફત|"
            "એકલ*|ઓછ*|ટાળ*|ચોક્કસ|જરૂર|ઠીક છે|કંઈ વાંધો નહીં|વાંધો નહીં|વાંધો નહિ|કે નહીં|"
            "કે નહિ|છે ને|ખરું ને|હોં ને|ચિંતા|કેમ નહીં|પરહેજ|મુશ્કેલ*"
        ),
        kin={
            "mother": "મા|માતા|મમ્મી|બા|માતાજી",
            "father": "પપ્પા|પિતા|પિતાજી|બાપુ|બાપુજી|બાપા",
            "parents": "મા-બાપ|માતા-પિતા|મમ્મી-પપ્પા|માબાપ|મા બાપ",
            "brother": "ભાઈ|ભાઈઓ|ભાઇ",
            "elder brother": "મોટાભાઈ|મોટા ભાઈ|મોટો ભાઈ",
            "younger brother": "નાનો ભાઈ|નાના ભાઈ",
            "sister": "બહેન|બેન|બહેનો",
            "elder sister": "દીદી|મોટી બહેન|મોટીબહેન|મોટીબેન",
            "younger sister": "નાની બહેન|નાની બેન",
            "son": "દીકરો|દીકરા|દિકરો|દિકરા|છોકરો|છોકરા",
            "daughter": "દીકરી|દીકરીઓ|દિકરી|છોકરી",
            "child": "?બેટા|?બાળક|?બાળકો|?છોકરાં",
            "wife": "પત્ની|વહુ|ઘરવાળી",
            "husband": "પતિ|વર|ઘરવાળા",
            "mother's mother": "?નાની|નાનીમા",
            "father's mother": "દાદી|દાદીમા|દાદીમાં",
            "mother's father": "?નાના|નાનાજી",
            "father's father": "દાદા|દાદાજી",
            "aunt": "આંટી",
            "uncle": "અંકલ",
            "father's sister": "ફોઈ|ફોઇ|ફઈ|ફૂઈ|ફોઈબા",
            "mother's sister": "માસી|માશી",
            "mother's brother": "મામા",
            "mother's brother's wife": "મામી",
            "father's brother": "કાકા",
            "father's younger brother's wife": "કાકી",
            "father's elder brother": "મોટા કાકા|અદા|ભાભુજી",
            "father's elder brother's wife": "ભાભુ|મોટાં કાકી",
            "father's sister's husband": "ફુઆ|ફૂવા|ફુવા",
            "mother's sister's husband": "માસા",
            "mother-in-law": "સાસુ|સાસુમા|સાસુજી",
            "father-in-law": "સસરા|સસરાજી",
            "daughter-in-law": "વહુ|પુત્રવધૂ|પુત્રવધુ",
            "son-in-law": "જમાઈ",
            "sister-in-law": "ભાભી|નણંદ|સાળી|દેરાણી|જેઠાણી",
            "brother-in-law": "બનેવી|જીજાજી|દિયર|જેઠ|સાળો|સાળા",
            "grandson": "પૌત્ર|દોહિત્ર|દીકરાનો દીકરો|દીકરીનો દીકરો",
            "granddaughter": "પૌત્રી|દોહિત્રી|દીકરાની દીકરી|દીકરીની દીકરી",
            "nephew": "ભત્રીજો|ભત્રીજા|ભાણિયો|ભાણો|ભાણેજ|ભાણા",
            "niece": "ભત્રીજી|ભાણી|ભાણેજ",
        },
        kin_endings=r"(?:ને|એ|નો|ની|નું|ના|નાં|માં|થી|જી|ય|સાથે|નેય)?",
        elder="મોટા|મોટી|મોટો|મોટાં",
        younger="નાનો|નાનું",
        days={
            "0": "આજે|આજ|આજે જ|આજની|આજનો|આજના|આજનું",
            "1 -1": "કાલે|કાલ|કાલની|કાલનો",
            "1": "આવતીકાલે|આવતી કાલે|આવતીકાલ|આવતી કાલ",
            "-1": "ગઈકાલે|ગઈ કાલે|ગઈકાલ|ગઇકાલે",
            "2 -2": "પરમદિવસે|પરમ દિવસે|પરમદિવસ|પરમદહાડે",
        },
        will="*ીશ|*શે|*શું|*શો|હશે|થશે",
        was="હતો|હતી|હતું|હતા|હતાં|ગયો|ગઈ|ગયા|ગયું|આવ્યો|આવી|આવ્યા|આવ્યું|કર્યું|થયું|આપ્યું|લીધું",
        units={
            "second": "સેકન્ડ",
            "minute": "મિનિટ|મિનિટમાં|મિનિટે",
            "hour": "કલાક|કલાકે|કલાકમાં|કલાકનો|કલાકનું|કલાકની",
            "day": "દિવસ|દિવસે|દિવસમાં|દિવસની|દિવસનો|દિવસથી|દહાડા",
            "week": "અઠવાડિયું|અઠવાડિયા|અઠવાડિયામાં|અઠવાડિયે|અઠવાડિયાં",
            "month": "મહિનો|મહિના|મહિનામાં|મહિને",
            "year": "વર્ષ|વર્ષમાં|વર્ષે|વર્ષથી|વરસ",
            "gram": "ગ્રામ",
            "kilo": "કિલો",
            "metre": "મીટર",
            "kilometre": "કિલોમીટર|કિમી",
            "litre": "લિટર|લીટર",
            "millilitre": "મિલીલીટર|મિલિલીટર|એમએલ",
            "milligram": "મિલિગ્રામ|મિલીગ્રામ",
            "tablet": "ગોળી|ગોળીઓ|ટેબ્લેટ",
            "spoon": "ચમચી|ચમચા|ચમચો",
            "rupee": "રૂપિયા|રૂપિયો|રૂપિયાની|રૂપિયાનું",
            "paisa": "પૈસા",
            "dollar": "ડૉલર|ડોલર",
        },
        before="પહેલાં|પહેલા|અગાઉ",
        after="પછી|બાદ",
        next="આવતા|આવતી|આવતે|આગલા|આગામી|આવનારા",
        last="ગયા|ગઈ|ગયે|ગત|પાછલા",
        half="અડધો|અડધી|અડધું|અડધા|અડધે",
        asks="શું|ક્યારે|ક્યાં|કોણ|કેમ|કેવી|કેવું|કેટલા|કેટલી|કેટલું|કોને|કોણે",
    ),
    Language.PUNJABI: FactWords(
        no="ਨਹੀਂ|ਨਹੀ|ਨਈਂ|ਨਾ|ਨ|ਮਤ|ਬਿਨਾਂ|ਬਿਨਾ|ਬਗੈਰ|ਬਗ਼ੈਰ|ਨਾਹੀਂ",
        nearly_no=(
            "ਭੁੱਲ*|ਯਾਦ*|ਛੱਡ*|ਰੋਕ*|ਰੁਕ*|ਬੰਦ*|ਮਨ੍ਹਾ|ਮਨਾ|ਮਨਾਹੀ|ਇਨਕਾਰ|ਰੱਦ|ਵਰਨਾ|ਨਹੀਂ ਤਾਂ|"
            "ਜਦੋਂ ਤੱਕ|ਜਦ ਤੱਕ|ਉਦੋਂ ਤੱਕ|ਸਿਰਫ਼|ਸਿਰਫ|ਕੇਵਲ|ਦੀ ਥਾਂ|ਦੀ ਬਜਾਏ|ਬਿਮਾਰ|ਬੀਮਾਰ|ਉਦਾਸ|ਗਲਤ|"
            "ਗ਼ਲਤ|ਖ਼ਰਾਬ|ਖਰਾਬ|ਮੁਫ਼ਤ|ਮੁਫਤ|ਇਕੱਲ*|ਘੱਟ|ਬਚ*|ਪਰਹੇਜ਼|ਜ਼ਰੂਰ|ਜਰੂਰ|ਠੀਕ ਹੈ|"
            "ਕੋਈ ਗੱਲ ਨਹੀਂ|ਜਾਂ ਨਹੀਂ|ਕਿ ਨਹੀਂ|ਹੈ ਨਾ|ਹਨ ਨਾ|ਹੋ ਨਾ|ਚਿੰਤਾ|ਫ਼ਿਕਰ|ਫਿਕਰ|ਕਿਉਂ ਨਹੀਂ|"
            "ਖ਼ਤਮ|ਖਤਮ|ਮੁਸ਼ਕਲ*"
        ),
        kin={
            "mother": "ਮਾਂ|ਮਾਤਾ|ਮੰਮੀ|ਬੀਜੀ|ਬੇਬੇ|ਅੰਮੀ|ਮਾਤਾ ਜੀ",
            "father": "ਪਾਪਾ|ਪਿਤਾ|ਪਿਤਾ ਜੀ|ਡੈਡੀ|ਬਾਪੂ|ਬਾਪੂ ਜੀ|ਪਿਓ|ਭਾਪਾ|ਅੱਬਾ",
            "parents": "ਮਾਪੇ|ਮਾਪਿਆਂ|ਮਾਂ-ਪਿਓ|ਮਾਂ-ਬਾਪ|ਮਾਤਾ-ਪਿਤਾ|ਮੰਮੀ-ਪਾਪਾ|ਮੰਮੀ-ਡੈਡੀ",
            "brother": "ਭਰਾ|ਭਰਾਵਾਂ|?ਭਾਈ|ਵੀਰ|ਵੀਰ ਜੀ|ਵੀਰਾ|ਵੀਰੇ|?ਭਾਜੀ",
            "elder brother": "ਵੱਡੇ ਵੀਰ|ਵੱਡਾ ਭਰਾ|ਵੱਡੇ ਭਰਾ",
            "younger brother": "ਛੋਟਾ ਭਰਾ|ਛੋਟੇ ਭਰਾ|ਛੋਟੇ ਵੀਰ|ਛੋਟਾ ਵੀਰ",
            "sister": "ਭੈਣ|ਭੈਣਾਂ|ਭੈਣ ਜੀ",
            "elder sister": "ਦੀਦੀ|ਵੱਡੀ ਭੈਣ|ਭੈਣ ਜੀ",
            "younger sister": "ਛੋਟੀ ਭੈਣ",
            "son": "ਪੁੱਤਰ|?ਪੁੱਤ|ਮੁੰਡਾ|ਮੁੰਡੇ|ਬੇਟਾ|ਬੇਟੇ|ਪੁੱਤਰਾਂ",
            "daughter": "ਧੀ|ਧੀਆਂ|ਬੇਟੀ|ਕੁੜੀ",
            "child": "?ਬੱਚਾ|?ਬੱਚੇ|?ਬੱਚਿਆਂ|?ਨਿਆਣੇ",
            "wife": "ਪਤਨੀ|ਵਹੁਟੀ|ਘਰਵਾਲੀ|ਬੀਵੀ",
            "husband": "ਪਤੀ|ਘਰਵਾਲਾ|ਘਰਵਾਲੇ",
            "mother's mother": "ਨਾਨੀ|ਨਾਨੀ ਜੀ",
            "father's mother": "ਦਾਦੀ|ਦਾਦੀ ਜੀ",
            "mother's father": "ਨਾਨਾ|ਨਾਨਾ ਜੀ|ਨਾਨੇ",
            "father's father": "ਦਾਦਾ|ਦਾਦਾ ਜੀ|ਦਾਦੇ",
            "aunt": "ਆਂਟੀ|ਅੰਟੀ",
            "uncle": "ਅੰਕਲ",
            "father's sister": "ਭੂਆ|ਭੂਆ ਜੀ",
            "mother's sister": "ਮਾਸੀ|ਮਾਸੀ ਜੀ",
            "mother's brother": "ਮਾਮਾ|ਮਾਮਾ ਜੀ|ਮਾਮੇ",
            "mother's brother's wife": "ਮਾਮੀ|ਮਾਮੀ ਜੀ",
            "father's younger brother": "ਚਾਚਾ|ਚਾਚਾ ਜੀ|ਚਾਚੇ",
            "father's younger brother's wife": "ਚਾਚੀ|ਚਾਚੀ ਜੀ",
            "father's elder brother": "ਤਾਇਆ|ਤਾਇਆ ਜੀ|ਤਾਏ",
            "father's elder brother's wife": "ਤਾਈ|ਤਾਈ ਜੀ",
            "father's sister's husband": "ਫੁੱਫੜ|ਫੁੱਫੜ ਜੀ",
            "mother's sister's husband": "ਮਾਸੜ|ਮਾਸੜ ਜੀ",
            "mother-in-law": "ਸੱਸ",
            "father-in-law": "ਸਹੁਰਾ|ਸਹੁਰਾ ਸਾਹਿਬ|ਸਹੁਰੇ",
            "daughter-in-law": "ਨੂੰਹ",
            "son-in-law": "ਜਵਾਈ",
            "sister-in-law": "ਭਾਬੀ|ਭਰਜਾਈ|ਨਨਾਣ|ਨਣਾਨ|ਸਾਲੀ|ਦਰਾਣੀ|ਜਠਾਣੀ",
            "brother-in-law": "ਜੀਜਾ|ਜੀਜਾ ਜੀ|ਦਿਓਰ|ਦਿਉਰ|ਜੇਠ|ਸਾਲਾ|ਸਾਲੇ",
            "grandson": "ਪੋਤਾ|ਪੋਤੇ|ਦੋਹਤਾ|ਦੋਹਤੇ",
            "granddaughter": "ਪੋਤੀ|ਦੋਹਤੀ",
            "nephew": "ਭਤੀਜਾ|ਭਤੀਜੇ|ਭਾਣਜਾ|ਭਾਣਜੇ",
            "niece": "ਭਤੀਜੀ|ਭਾਣਜੀ",
        },
        elder="ਵੱਡਾ|ਵੱਡੇ|ਵੱਡੀ",
        younger="ਛੋਟਾ|ਛੋਟੇ|ਛੋਟੀ",
        days={
            "0": "ਅੱਜ|ਅੱਜ ਹੀ",
            "1 -1": "ਕੱਲ੍ਹ|ਕੱਲ|ਕਲ੍ਹ|ਕਲ",
            "1": "ਭਲਕੇ|ਭਲਕ",
            "2 -2": "ਪਰਸੋਂ|ਪਰਸੋ",
        },
        will="*ਾਂਗਾ|*ਾਂਗੀ|*ੇਗਾ|*ੇਗੀ|*ਣਗੇ|*ਣਗੀਆਂ|*ਾਂਗੇ|*ੋਗੇ|ਹੋਵੇਗਾ|ਹੋਵੇਗੀ",
        was="ਸੀ|ਸਨ|ਗਿਆ|ਗਈ|ਗਏ|ਆਇਆ|ਆਈ|ਆਏ|ਕੀਤਾ|ਹੋਇਆ|ਹੋਈ|ਦਿੱਤਾ|ਲਿਆ",
        units={
            "second": "ਸਕਿੰਟ",
            "minute": "ਮਿੰਟ|ਮਿੰਟਾਂ",
            "hour": "ਘੰਟਾ|ਘੰਟੇ|ਘੰਟਿਆਂ",
            "day": "ਦਿਨ|ਦਿਨਾਂ",
            "week": "ਹਫ਼ਤਾ|ਹਫ਼ਤੇ|ਹਫ਼ਤਿਆਂ|ਹਫਤਾ|ਹਫਤੇ|ਹਫਤਿਆਂ",
            "month": "ਮਹੀਨਾ|ਮਹੀਨੇ|ਮਹੀਨਿਆਂ",
            "year": "ਸਾਲ|ਸਾਲਾਂ",
            "gram": "ਗ੍ਰਾਮ",
            "kilo": "ਕਿਲੋ",
            "metre": "ਮੀਟਰ",
            "kilometre": "ਕਿਲੋਮੀਟਰ",
            "litre": "ਲੀਟਰ|ਲਿਟਰ",
            "millilitre": "ਮਿਲੀਲੀਟਰ|ਐਮਐਲ",
            "milligram": "ਮਿਲੀਗ੍ਰਾਮ",
            "tablet": "ਗੋਲੀ|ਗੋਲੀਆਂ",
            "spoon": "ਚਮਚਾ|ਚਮਚੇ|ਚਮਚ|ਚੱਮਚ",
            "rupee": "ਰੁਪਏ|ਰੁਪਿਆ|ਰੁਪਈਏ|ਰੁਪਿਆਂ",
            "paisa": "ਪੈਸੇ|ਪੈਸਾ",
            "dollar": "ਡਾਲਰ",
        },
        before="ਪਹਿਲਾਂ|ਪਹਿਲੇ",
        after="ਬਾਅਦ|ਪਿੱਛੋਂ|ਮਗਰੋਂ",
        next="ਅਗਲਾ|ਅਗਲੇ|ਅਗਲੀ|ਆਉਣ ਵਾਲੇ|ਆਉਂਦੇ",
        last="ਪਿਛਲਾ|ਪਿਛਲੇ|ਪਿਛਲੀ|ਬੀਤੇ|ਗਏ",
        half="ਅੱਧਾ|ਅੱਧੀ|ਅੱਧੇ",
        asks="ਕੀ|ਕਦੋਂ|ਕਿੱਥੇ|ਕੌਣ|ਕਿਵੇਂ|ਕਿਉਂ|ਕਿੰਨਾ|ਕਿੰਨੇ|ਕਿੰਨੀ|ਕਿਸ ਨੂੰ|ਕਿਸਨੂੰ",
    ),
    Language.BENGALI: FactWords(
        no=(
            "না|নেই|নয়|নয়|নই|নি|নাই|নও|নন|নহে|বিনা|ছাড়া|ছাড়া|ছাড়াই|নয়তো|"
            "*েনি|*িনি|*ইনি|*ওনি|*োনি|*য়নি|*য়নি|*বনা|*ছেনা|*রিনা|*াইনা|"
            "none:চিনি|তিনি|জিনি|মিনি|কিনি|শুনি|গিনি|বাজিনি|ইনি|উনি"
        ),
        nearly_no=(
            "ভুল*|ভোল*|ছাড়*|ছাড়*|থাম*|বন্ধ*|বারণ|নিষেধ*|মানা|বাতিল*|নইলে|নাহলে|না হলে|"
            "নয়তো|নয়তো|যতক্ষণ|যতদিন|শুধু|কেবল|মাত্র|বদলে|বাদে|অসুস্থ|খারাপ|অসম্ভব|"
            "বিনামূল্যে|একা*|কম|এড়িয়ে|এড়িয়ে|অবশ্যই|নিশ্চয়|নিশ্চয়|ঠিক আছে|"
            "কোনো ব্যাপার না|কোনও ব্যাপার না|অসুবিধা নেই|সমস্যা নেই|তাই না|নাকি|কি না|কিনা|"
            "চিন্তা|কেন না|বাদ|ফ্রি|পর্যন্ত|মুশকিল|নিশ্চিন্ত*|মনে রেখ*|মনে করে"
        ),
        kin={
            "mother": "মা|আম্মা|আম্মু|মাম্মি",
            "father": "বাবা|আব্বা|আব্বু|বাপি|পাপা",
            "parents": "মা-বাবা|বাবা-মা|বাবা মা|মা বাবা",
            "brother": "ভাই|ভাইয়া|ভাইয়া|ভাইয়ে|ভাইয়ে",
            "elder brother": "দাদা|বড় ভাই|বড়দা|বড়দা|বড় ভাই",
            "younger brother": "ছোট ভাই|ছোটভাই",
            "sister": "বোন|?বোনটি",
            "elder sister": "দিদি|আপা|আপু|বড় বোন|বড় বোন",
            "younger sister": "ছোট বোন|ছোটবোন",
            "son": "ছেলে|পুত্র",
            "daughter": "মেয়ে|মেয়ে|কন্যা",
            "child": "?বাবু|?সোনা|?বাচ্চা|?ছেলেমেয়ে|?ছেলেমেয়ে",
            "wife": "বউ|স্ত্রী|বৌ|গিন্নি",
            "husband": "স্বামী|বর|কর্তা",
            "grandmother": "দিদা|ঠাকুমা|নানি|দাদি|দিদিমা|ঠাম্মা|নানু",
            "mother's mother": "দিদা|দিদিমা|নানি",
            "father's mother": "ঠাকুমা|ঠাম্মা|দাদি",
            "grandfather": "দাদু|ঠাকুরদা|নানা",
            "aunt": "আন্টি|আন্টী",
            "uncle": "আঙ্কেল|আংকেল",
            "father's sister": "পিসি|পিসিমা|ফুফু",
            "mother's sister": "মাসি|মাসিমা|খালা",
            "mother's brother": "মামা",
            "mother's brother's wife": "মামি|মামিমা|মামী",
            "father's younger brother": "কাকা|কাকু|চাচা",
            "father's younger brother's wife": "কাকিমা|কাকি|কাকী|চাচি",
            "father's elder brother": "জেঠু|জেঠা|জ্যাঠা|জ্যাঠামশাই|জ্যাঠু",
            "father's elder brother's wife": "জেঠিমা|জেঠি|জ্যাঠাইমা|জ্যাঠিমা",
            "father's sister's husband": "পিসেমশাই|পিসে|ফুফা",
            "mother's sister's husband": "মেসো|মেসোমশাই|খালু",
            "mother-in-law": "শাশুড়ি|শাশুড়ি|শাশুড়ী",
            "father-in-law": "শ্বশুর|শ্বশুরমশাই",
            "daughter-in-law": "বউমা|বৌমা|পুত্রবধূ",
            "son-in-law": "জামাই",
            "sister-in-law": "বউদি|বৌদি|ভাবি|ননদ|শালি|শ্যালিকা",
            "brother-in-law": "জামাইবাবু|দেওর|দেবর|ভাসুর|শালা|শ্যালক|দুলাভাই",
            "grandson": "নাতি",
            "granddaughter": "নাতনি|নাতনী",
            "nephew": "ভাইপো|ভাগ্নে|ভাগনে|ভাতিজা",
            "niece": "ভাইঝি|ভাগ্নি|ভাগনি|ভাতিজি",
        },
        kin_endings=(r"(?:কে|কেও|কেই|র|রও|রা|রাও|দের|দেরকে|ের|য়ের|য়ের|েরা|য়েরা|য়েরা|টা|টি|ও|ই|য়ে|য়ে|ে)?"),
        elder="বড়|বড়|বড়ো",
        younger="ছোট|ছোটো",
        days={
            "0": "আজ|আজকে|আজকের|আজই|আজকেই",
            "1 -1": "কাল|কালকে|কালকের|কালই",
            "1": "আগামীকাল|আগামী কাল|আগামীকালের",
            "-1": "গতকাল|গত কাল|গতকালের|গতকালই",
            "2 -2": "পরশু|পরশুদিন|পরশুর",
        },
        will="*বো|*বে|*ব|*বেন|*বি",
        was="ছিল|ছিলেন|ছিলাম|গেছিল|গিয়েছিল|গেছে|গেল|*ছিল|*ছিলেন|*ছিলাম|এল|এলো|এসেছে|*েছে|*েছেন|*েছি|*লাম|*লেন",
        units={
            "second": "সেকেন্ড",
            "minute": "মিনিট|মিনিটের|মিনিটে",
            "hour": "ঘণ্টা|ঘন্টা|ঘণ্টার|ঘণ্টায়|ঘন্টার",
            "day": "দিন|দিনের|দিনে|দিনেই",
            "week": "সপ্তাহ|সপ্তাহে|সপ্তাহের",
            "month": "মাস|মাসে|মাসের",
            "year": "বছর|বছরের|বছরে",
            "gram": "গ্রাম",
            "kilo": "কিলো|কেজি",
            "metre": "মিটার",
            "kilometre": "কিলোমিটার|কিমি",
            "litre": "লিটার",
            "millilitre": "মিলিলিটার|এমএল",
            "milligram": "মিলিগ্রাম",
            "tablet": "ট্যাবলেট|বড়ি|বড়ি|ওষুধ খান",
            "spoon": "চামচ",
            "rupee": "টাকা|টাকার|টাকায়",
            "paisa": "পয়সা|পয়সা",
            "dollar": "ডলার",
        },
        before="আগে|আগেই|পূর্বে",
        after="পরে|পর|পরেই",
        next="আগামী|সামনের|পরের|আসছে",
        last="গত|আগের|গেল",
        half="আধা|অর্ধেক|আধ|আধখানা",
        asks="কি|কী|কখন|কবে|কোথায়|কোথায়|কে|কেমন|কেন|কত|কাকে|কটা",
    ),
    Language.ODIA: FactWords(
        no=(
            "ନାହିଁ|ନାହିଂ|ନାହି|ନାଇଁ|ନାଇ|ନାହାନ୍ତି|ନାହଁ|ନୁହେଁ|ନୁହଁ|ନୁହନ୍ତି|ନ|ନା|ବିନା|ନଥି*|ନଥା*|ନହେ*|"
            "*ବନି|*ିନି|*ୁନି|*ଇନି|*ାନି|*ନାହିଁ|*ନାହାନ୍ତି|*ନାହୁଁ|*ନଥିବା|"
            "none:ଚିନି|ତିନି|ଜିନି|ମିନି|ପାନି|ଜାନି|ନାନି"
        ),
        nearly_no=(
            "ଭୁଲ*|ମନେ*|ଛାଡ*|ଛାଡ଼*|ରୋକ*|ବନ୍ଦ*|ମନା|ବାରଣ|ନିଷେଧ|ରଦ୍ଦ|ବାତିଲ|ନହେଲେ|ନଚେତ୍|ନହେଲେ ତ|"
            "ପର୍ଯ୍ୟନ୍ତ|ଯାଏଁ|କେବଳ|ଖାଲି|ମାତ୍ର|ବଦଳରେ|ଅସୁସ୍ଥ|ଦେହ ଖରାପ|ଖରାପ|ଅସମ୍ଭବ|ଭୁଲ୍|ମାଗଣା|"
            "ଏକା*|କମ୍|କମ|ନିଶ୍ଚୟ|ଠିକ୍ ଅଛି|ଠିକ ଅଛି|କିଛି କଥା ନାହିଁ|ଅସୁବିଧା ନାହିଁ|ନା କଣ|"
            "ନା ନାହିଁ|କି ନାହିଁ|ଚିନ୍ତା|ଛଡ଼ା|ଛଡା|ବ୍ୟତୀତ|ମୁସ୍କିଲ"
        ),
        kin={
            "mother": "ମା|ମାଆ|ବୋଉ|ମମି|ମମ୍ମି|ମମ୍ମୀ|ମମୀ",
            "father": "ବାପା|ନନା|ପାପା|ବାବା",
            "parents": "ବାପା-ମା|ମା-ବାପା|ବାପାମା|ବାପା ମା|ମାବାପା|ମା ବାପା",
            "brother": "ଭାଇ|ଭାଇନା",
            "elder brother": "ବଡ଼ ଭାଇ|ବଡ ଭାଇ|ବଡ଼ଭାଇ",
            "younger brother": "ସାନ ଭାଇ|ସାନଭାଇ",
            "sister": "ଭଉଣୀ|ଭଉଣି",
            "elder sister": "ଅପା|ନାନୀ|ଦିଦି|ବଡ଼ ଭଉଣୀ|ବଡ ଭଉଣୀ",
            "younger sister": "ସାନ ଭଉଣୀ|ସାନଭଉଣୀ",
            "son": "ପୁଅ|ପୁଅମାନ",
            "daughter": "ଝିଅ|ଝିଅମାନ",
            "child": "?ପିଲା|?ପିଲାମାନ|?ପିଲାଏ|?ଧନ",
            "wife": "ସ୍ତ୍ରୀ|ପତ୍ନୀ",
            "husband": "ସ୍ୱାମୀ|ସ୍ଵାମୀ|ପତି",
            "grandmother": "ଆଈ|ଜେଜେମା|ଜେଜେମାଆ|ଆଇ",
            "mother's mother": "ଆଈ|ଆଇ",
            "father's mother": "ଜେଜେମା|ଜେଜେମାଆ|ବୁଢ଼ୀମା",
            "mother's father": "ଅଜା",
            "father's father": "ଜେଜେ|ଜେଜେବାପା",
            "aunt": "ଆଣ୍ଟି",
            "uncle": "ଅଙ୍କଲ",
            "father's sister": "ପିଉସୀ|ପିଇସୀ|ପିଉସି|ପିଇସି",
            "mother's sister": "ମାଉସୀ|ମାଉସି",
            "mother's brother": "ମାମୁଁ|ମାମୁ|ମାମୂ|ମାମା",
            "mother's brother's wife": "ମାଇଁ|ମାଈଁ",
            "father's younger brother": "କକା|କାକା|ଦାଦା|କକେଇ",
            "father's younger brother's wife": "ଖୁଡ଼ୀ|ଖୁଡୀ|କାକୀ",
            "father's elder brother": "ବଡ଼ବାପା|ବଡ଼ ବାପା|ବଡବାପା|ଦେଢ଼ା",
            "father's elder brother's wife": "ବଡ଼ବୋଉ|ବଡ଼ ବୋଉ|ବଡ଼ମା|ବଡ଼ ମା",
            "father's sister's husband": "ପିଉସା|ପିଇସା",
            "mother's sister's husband": "ମଉସା",
            "mother-in-law": "ଶାଶୁ",
            "father-in-law": "ଶଶୁର",
            "daughter-in-law": "ବୋହୂ|ବୋହୁ",
            "son-in-law": "ଜୋଇଁ|ଜ୍ୱାଇଁ|ଜ୍ଵାଇଁ",
            "sister-in-law": "ଭାଉଜ|ନଣନ୍ଦ|ଶାଳୀ",
            "brother-in-law": "ଭିଣୋଇ|ଦିଅର|ଶଳା|ଦେଢ଼ଶୁର",
            "grandson": "ନାତି",
            "granddaughter": "ନାତୁଣୀ|ନାତୁଣି",
            "nephew": "ପୁତୁରା|ଭଣଜା",
            "niece": "ଝିଆରୀ|ଭାଣିଜୀ|ଭାଣେଜୀ",
        },
        kin_endings=(r"(?:ଙ୍କୁ|ଙ୍କ|ଙ୍କର|ଙ୍କଠାରୁ|ଙ୍କଠୁ|ଙ୍କରି|ଙ୍କୁବି|କୁ|ର|ରେ|ମାନେ|ମାନଙ୍କୁ|ମାନଙ୍କ|ଟି|ଟା|ଟିଏ|ବି|ଓ)?"),
        elder="ବଡ଼|ବଡ",
        younger="ସାନ|ଛୋଟ",
        days={
            "0": "ଆଜି|ଆଜିର|ଆଜିହିଁ",
            "1 -1": "କାଲି|କାଲିର|କାଲିକି",
            "1": "ଆସନ୍ତାକାଲି|ଆସନ୍ତା କାଲି|ଆସନ୍ତାକାଲିର",
            "-1": "ଗତକାଲି|ଗତ କାଲି|ଗତକାଲିର",
            "2 -2": "ପଅରଦିନ|ପଅରିଦିନ|ପଅର ଦିନ|ପହରିଦିନ|ପରଦିନ",
        },
        will="*ିବି|*ିବ|*ିବେ|*ିବୁ|*ିବା|ହେବ|ହେବେ|ଯିବି|ଯିବ|ଯିବେ|*ବି|*ବେ",
        was="ଥିଲା|ଥିଲେ|ଥିଲି|*ଥିଲା|*ଥିଲେ|*ଥିଲି|ଗଲା|ଗଲେ|ଆସିଲା|ଆସିଲେ|କଲା|କଲେ|ହେଲା|*ିଲା|*ିଲେ|*ିଲି",
        units={
            "second": "ସେକେଣ୍ଡ",
            "minute": "ମିନିଟ୍|ମିନିଟ|ମିନିଟ୍‌|ମିନିଟରେ",
            "hour": "ଘଣ୍ଟା|ଘଣ୍ଟାରେ|ଘଣ୍ଟାର|ଘଣ୍ଟେ",
            "day": "ଦିନ|ଦିନର|ଦିନରେ|ଦିନିଆ",
            "week": "ସପ୍ତାହ|ସପ୍ତାହରେ|ସପ୍ତାହର",
            "month": "ମାସ|ମାସରେ|ମାସର",
            "year": "ବର୍ଷ|ବର୍ଷର|ବର୍ଷରେ",
            "gram": "ଗ୍ରାମ",
            "kilo": "କିଲୋ|କେଜି",
            "metre": "ମିଟର",
            "kilometre": "କିଲୋମିଟର|କିମି",
            "litre": "ଲିଟର",
            "millilitre": "ମିଲିଲିଟର",
            "milligram": "ମିଲିଗ୍ରାମ",
            "tablet": "ବଟିକା|ଟାବଲେଟ୍|ଟାବଲେଟ|ଟାବ୍‌ଲେଟ୍",
            "spoon": "ଚାମଚ|ଚାମୁଚ",
            "rupee": "ଟଙ୍କା|ଟଙ୍କାର|ଟଙ୍କାରେ",
            "paisa": "ପଇସା",
            "dollar": "ଡଲାର",
        },
        before="ପୂର୍ବରୁ|ଆଗରୁ|ଆଗ|ପୂର୍ବ",
        after="ପରେ|ପର|ପରେ ହିଁ",
        next="ଆସନ୍ତା|ଆର|ଆଗାମୀ",
        last="ଗତ|ଯାଇଥିବା",
        half="ଅଧା|ଅଧେ|ଅର୍ଦ୍ଧେକ|ଅଧଘଣ୍ଟା*",
        asks="କି|କଣ|କ'ଣ|କେବେ|କେଉଁଠି|କିଏ|କେମିତି|କାହିଁକି|କେତେ|କାହାକୁ|କେଉଁ",
    ),
    Language.TAMIL: FactWords(
        no=(
            "இல்ல|இல்லை|இல்லே|இல்லீங்க|இல்லாம*|இல்லாத*|இல்லன்னு|இல்லைன்னு|அல்ல|வேண்டாம்|வேணாம்|வேணா|"
            "வேண்டா|வேண்டாம்னு|வேணாம்னு|மாட்ட*|மாட்டா*|முடியாது|முடியாத*|கூடாது|கூடாத*|தெரியாது|தெரியாத*|"
            "*ாதீங்க|*ாதீங்கள்|*ாதீர்கள்|*ாதே|*ாது|*ாதுங்க|*ாம|*ாமல்|*ாமலே|*ாத|*வில்லை|*லைன்னு|*லைன்னா|*லன்னா|*லனா|"
            "*(?<=[க-ஹ])லை|*(?<=[க-ஹ])லைங்க|*(?<=[க-ஹ])ல|*(?<=[க-ஹ])லியா|*(?<=[க-ஹ])லையே|"
            "none:பல|தலை|கவலை|மலை|அலை|கலை|கடலை|விடுதலை|சிலை|உடல|நடல|நல்ல|மேல|போல|வெளியே|ஆமா|ஆமாம்|"
            "நம்ம|சும்மா|மாமா|அம்மா|*ம்மா|ராம|போது|எப்போது|இப்போது|அப்போது|மாது|சாது|சொல்ல|கொள்ள|ஒத்துக்கொள்ள|"
            "*ட்டாம|இல்லையா|இல்லியா|இல்லயா|காலையில|மாலையில|வேலை|விலை|நிலை|இலை|*ல்ல|பாதாம|தாத|காத|மாத|"
            "ஒருவேளை|பலகலை|அவசரமில்லாம"
        ),
        nearly_no=(
            "மற*|ஞாபக*|நினைவ*|விட்டு*|நிறுத்த*|நிறுத்து*|நிப்பாட்ட*|தவிர*|தடை|மறுத்த*|ரத்து|"
            "இல்லைன்னா|இல்லன்னா|இல்லாட்டி|இல்லையென்றால்|வரைக்கும்|வரை|மட்டும்|பதிலா*|"
            "உடம்பு சரியில்ல*|நோய்|வருத்த*|தப்பு|தவறு|மோச*|கெட்ட*|இலவச*|தனியா*|குறை*|"
            "கம்மி|கண்டிப்பா*|நிச்சயம்*|பரவாயில்ல*|பரவால்ல*|பிரச்சனை இல்ல*|பிரச்சினை இல்ல*|"
            "இல்லையா|இல்லியா|அல்லவா|கவலைப்படா*|கவலை*|ஏன் இல்ல*|முடிஞ்ச*|முடிந்த*|கஷ்ட*|"
            "போதும்"
        ),
        kin={
            "": "பாட்டில்*|மாமிச*|அப்பாவி*|தம்பட்ட*|பேரன்ப*|அக்காலம்|மகளிர்*",
            "mother": "அம்மா*|தாய்|தாயார்*|மம்மி*",
            "father": "அப்பா*|தந்தை*|நைனா|டாடி*",
            "parents": "அப்பா அம்மா*|அம்மா அப்பா*|பெற்றோர*|அம்மாப்பா*",
            "brother": "சகோதரன*|சகோதரர*|பிரதர்*",
            "elder brother": "அண்ணன*|அண்ணா*|அண்ணே|அண்ணாச்சி*|மூத்த சகோதர*",
            "younger brother": "தம்பி*|இளைய சகோதர*",
            "sister": "சகோதரி*|சிஸ்டர்*",
            "elder sister": "அக்கா*",
            "younger sister": "தங்கை*|தங்கச்சி*|தங்கைக்*",
            "son": "மகன*|மகன்|பையன*|பையன்|புள்ளை*",
            "daughter": "மகள*|மகள்|பொண்ணு*|பொண்ண*",
            "child": "?குழந்தை*|?பிள்ளை*|?பசங்க*|?கண்ணா|?கண்ணு|?செல்லம்",
            "wife": "மனைவி*|பொண்டாட்டி*|சம்சாரம்|மனைவிக்*",
            "husband": "கணவ*|புருஷ*|வீட்டுக்காரர*",
            "grandmother": "பாட்டி*|அம்மாச்சி*|அப்பத்தா*|ஆச்சி*|அம்மம்மா*|அப்பம்மா*|ஆயா*",
            "grandfather": "தாத்தா*",
            "aunt": "ஆன்ட்டி*|ஆண்டி*|ஆன்டி*",
            "uncle": "அங்கிள்*",
            "father's sister, or mother's brother's wife": "அத்தை*",
            "mother's younger sister": "சித்தி*|சின்னம்மா*",
            "mother's elder sister": "பெரியம்மா*",
            "mother's brother, or father's sister's husband": "மாமா*|தாய்மாமன*|தாய் மாமன*|தாய்மாமா*",
            "mother's brother's wife": "மாமி*",
            "father's younger brother, or mother's younger sister's husband": "சித்தப்பா*",
            "father's elder brother, or mother's elder sister's husband": "பெரியப்பா*",
            "mother-in-law": "மாமியார*|மாமியார்*",
            "father-in-law": "மாமனார*|மாமனார்*",
            "daughter-in-law, or niece": "மருமகள*|மருமக*",
            "son-in-law, or nephew": "மருமகன*|மருமகன்|மாப்பிள்ளை*|மாப்ள*",
            "sister-in-law": "அண்ணி*|நாத்தனார*|மைத்துனி*|கொழுந்தியா*|மச்சினி*",
            "brother-in-law": "அத்தான*|மச்சான*|மைத்துனர*|மைத்துனன*|கொழுந்தன*|மச்சின*",
            "grandson": "பேரன*|பேரன்|பேரப்பிள்ளை*",
            "granddaughter": "பேத்தி*",
            "grandchild": "பேரக்குழந்தை*|பேரப்புள்ளை*",
        },
        elder="மூத்த|பெரிய",
        younger="இளைய|சின்ன",
        days={
            "0": "இன்று|இன்னைக்கு*|இன்னிக்கு*|இன்றைக்கு|இன்றைய|இண்ணைக்கு|இன்றிரவு",
            "1": "நாளை|நாளைக்கு|நாளைக்கே|நாளைக்குத்|நாளைய",
            "-1": "நேற்று|நேத்து|நேத்திக்கு|நேத்தைக்கு|நேற்றைக்கு|நேற்றைய",
            "2": ("நாளன்னை*|நாளான்னை*|நாளை மறுநா*|நாளைக்கு மறுநா*|நாளைக்கழி*|நாளை மறுதின*|நாளைக் கழி*|நாளை கழி*"),
            "-2": "முந்தாநா*|முந்தாநே*|நேற்று முன்*|முந்தாநேத்து",
        },
        units={
            "second": "செகண்ட்*|வினாடி*|நொடி*",
            "minute": "நிமிட*|நிமிஷ*",
            "hour": "மணி நேர*|மணிநேர*|மணி நேரத்*",
            "day": "நாள்|நாளில்|நாளா*|நாட்க*|நாள்ல|நாளுக்கு*|நாட்கள்",
            "week": "வாரம்|வாரங்க*|வாரத்*|வாரமா*",
            "month": "மாசம்|மாதம்|மாசங்க*|மாதங்க*|மாசத்*|மாதத்*|மாசமா*",
            "year": "வருஷ*|வருட*|ஆண்டு*|ஆண்டுக*",
            "gram": "கிராம்*",
            "kilo": "கிலோ*",
            "metre": "மீட்டர்*",
            "kilometre": "கிலோமீட்டர்*|கிமீ",
            "litre": "லிட்டர்*",
            "millilitre": "மில்லி*|மிலி",
            "milligram": "மில்லிகிராம்*",
            "tablet": "மாத்திரை*",
            "spoon": "ஸ்பூன்*|கரண்டி*|தேக்கரண்டி*",
            "rupee": "ரூபாய்*|ரூபா*",
            "paisa": "பைசா*",
            "dollar": "டாலர்*",
        },
        before="முன்னாடி*|முன்பு*|முன்னர்|முன்|முன்னாலே*|முன்னால்|முன்னால",
        after="அப்புறம்*|பிறகு*|பின்|பின்பு*|பின்னாடி*|கழிச்சு|கழித்து|அப்பறம்*",
        next="அடுத்த|வர்ற|வரும்|வருகிற|வருகின்ற",
        last="போன|கடந்த|சென்ற",
        half="அரை|அரைமணி*|பாதி*",
        asks="என்ன|எப்போ|எப்போது|எங்க|எங்கே|யார்|யாரு|எப்படி|ஏன்|எத்தனை|எவ்வளவு|யாருக்கு|எப்ப|எந்த",
    ),
    Language.TELUGU: FactWords(
        no=(
            "లేదు|లేను|లేడు|లేరు|లేవు|లేము|లేకుండా*|లేని|కాదు|కాను|కావు|కారు|వద్దు|వొద్దు|"
            "ఒద్దు|వద్దని|రాదు|రాను|రాడు|రారు|రావు|రాలేను|*లేదు|*లేను|*లేడు|*లేరు|*లేము|*లేదని|*కండి|"
            "*లేకపో*|*కపోతే|*కపోవ*|*లేవు|*లేక|ఉండవు|*ద్దు|*ద్దని|*కోదు|*కోను|*కోడు|*కోరు|*కుండా|*కూడదు|*కూడదని|*దలచుకోలేదు|*దరదు|*గదు|*నివ్వదు|*ించను|*ించడు|*ించదు|*ించరు|*ించవు|*ించకు|తెలియదు|తెలీదు|తెలియని|ఉండదు|ఉండను|ఉండడు|"
            "ఉండరు|వెళ్ళను|వెళ్లను|వెళ్ళడు|వెళ్లడు|వెళ్ళదు|వెళ్లదు|వెళ్ళరు|వెళ్లరు|చేయను|చెయ్యను|చేయదు|చెయ్యదు|"
            "చేయడు|చెయ్యడు|చేయరు|చెయ్యరు|తినను|తినదు|తినడు|తినరు|తాగను|తాగదు|తాగడు|ఇవ్వను|ఇవ్వదు|ఇవ్వడు|ఇవ్వరు|"
            "తీసుకోను|తీసుకోదు|తీసుకోడు|తీసుకోరు|పట్టదు|పడదు|అవ్వదు|అవదు|అనను|చెప్పను|చెప్పడు|చెప్పదు|చెప్పరు|"
            "మాట్లాడను|మాట్లాడడు|మాట్లాడదు|మర్చిపోను|మర్చిపోకు*|మరచిపోకు*|మర్చిపోవద్దు|రాకు*|వెళ్ళకు*|వెళ్లకు*|"
            "చేయకు*|చెయ్యకు*|చెప్పకు*|తీసుకోకు*|ఇవ్వకు*|తినకు|తాగకు|మాట్లాడకు|అనుకోకు|పడకు|పెట్టకు|వేసుకోకు|"
            "none:కుండా|మండి|కండి|ముద్దు|హద్దు|పొద్దు|సద్దు|పెద్దు|లేక"
        ),
        nearly_no=(
            "మర్చిపో*|మరచిపో*|మరువ*|గుర్తు*|గుర్తుంచు*|వదిలే*|వదులు*|ఆపు*|ఆపే*|ఆగు*|మానే*|"
            "మానుకో*|నిషేధ*|రద్దు*|లేకపోతే|లేదంటే|లేదా|లేక|వరకు*|దాకా|మాత్రమే|కేవలం|బదులు*|"
            "ఒంట్లో బాగా*|జబ్బు*|బాధ*|అసాధ్యం|తప్పు*|చెడ*|ఉచిత*|ఒంటరి*|తక్కువ*|"
            "తప్పకుండా|ఖచ్చితంగా|తప్పక|సరే|పర్వాలేదు|ఫర్వాలేదు|పరవాలేదు|ఏం కాదు|కాదా|లేదా|"
            "కంగారు*|చింత*|దిగులు*|ఎందుకు కాదు|అయిపో*|తప్ప|కష్ట*|చాలు"
        ),
        kin={
            "mother": "అమ్మ|అమ్మకి|అమ్మకు|అమ్మని|అమ్మను|అమ్మతో|అమ్మా|అమ్మే|అమ్మది|అమ్మగారు|అమ్మగారి*|తల్లి*|మమ్మీ*",
            "father": "నాన్న|నాన్న*|తండ్రి*|డాడీ*",
            "parents": "అమ్మానాన్న*|అమ్మా నాన్న*|తల్లిదండ్రు*|అమ్మ నాన్న*",
            "brother": "సోదరుడు*|సోదరుడి*|బ్రదర్*",
            "elder brother": "అన్నయ్య*|?అన్న|అన్నకి|అన్నకు|అన్నతో|అన్నగారు|పెద్దన్న*",
            "younger brother": "తమ్ముడు*|తమ్ముడి*|తమ్ముళ్ళ*|తమ్ముళ్ల*",
            "sister": "సోదరి*|సిస్టర్*",
            "elder sister": "అక్క|అక్కకి|అక్కకు|అక్కతో|అక్కా|అక్కయ్య*|అక్కని|అక్కను|అక్కగారు",
            "younger sister": "చెల్లి|చెల్లికి|చెల్లితో|చెల్లెలు*|చెల్లెలి*|చెల్లెల్ల*|చెల్లిని",
            "son": "కొడుకు*|కొడుకి*|అబ్బాయి*|కుమారు*",
            "daughter": "కూతురు*|కూతురి*|కూతుళ్*|అమ్మాయి*|కుమార్తె*",
            "child": "?పిల్లలు*|?పిల్లల*|?పిల్ల*|?బిడ్డ*|?బాబు|?పాప|?కన్నా|?నాన్నా",
            "wife": "భార్య*|పెళ్ళాం|పెళ్లాం|ఆవిడ",
            "husband": "భర్త*|మొగుడు*|మొగుడి*",
            "mother's mother": "అమ్మమ్మ*",
            "father's mother": "నానమ్మ*|నాయనమ్మ*",
            "grandmother": "బామ్మ*|అవ్వ|అవ్వకి",
            "grandfather": "తాత|తాతయ్య*|తాతకి|తాతగారు|తాతగారి*|తాతకు|తాతతో",
            "aunt": "ఆంటీ*|ఆంటీకి",
            "uncle": "అంకుల్*",
            "father's sister": "మేనత్త*",
            "father's sister, or mother's brother's wife": "అత్త|అత్తయ్య*|అత్తకి|అత్తకు|అత్తని|అత్తతో|అత్తమ్మ*",
            "mother's younger sister": "పిన్ని*|పిన్నమ్మ*|చిన్నమ్మ*",
            "mother's elder sister": "పెద్దమ్మ*",
            "mother's brother": "మేనమామ*",
            "mother's brother, or father's sister's husband": "మామయ్య*|మావయ్య*|మామ|మామకి|మామకు|మామతో|మామగారు|మామగారి*",
            "father's younger brother, or mother's younger sister's husband": "బాబాయి*|బాబాయ్*|చిన్నాన్న*",
            "father's elder brother, or mother's elder sister's husband": "పెదనాన్న*|పెద్దనాన్న*|పెద్ద నాన్న*",
            "mother-in-law": "అత్తగారు*|అత్తగారి*",
            "daughter-in-law": "కోడలు*|కోడలి*|కోడళ్*",
            "son-in-law": "అల్లుడు*|అల్లుడి*",
            "sister-in-law": "వదిన*|మరదలు*|మరదలి*|ఆడపడుచు*",
            "brother-in-law": "బావ|బావగారు|బావగారి*|బావకి|బావకు|బావతో|మరిది*|బావమరిది*",
            "grandson": "మనవడు*|మనవడి*|మనుమడు*|మనుమడి*",
            "granddaughter": "మనవరాలు*|మనవరాలి*|మనుమరాలు*|మనుమరాలి*",
            "nephew": "మేనల్లుడు*|మేనల్లుడి*",
            "niece": "మేనకోడలు*|మేనకోడలి*",
        },
        elder="పెద్ద",
        younger="చిన్న",
        days={
            "0": "ఈరోజు*|ఈ రోజు|ఇవాళ*|ఇవ్వాళ*|నేడు|ఈ రాత్రి|ఈరోజే",
            "1": "రేపు|రేపే|రేపటి|రేపటికి|రేపటికల్లా",
            "-1": "నిన్న|నిన్నటి|నిన్ననే",
            "2": "ఎల్లుండి*|రేపు కాక ఎల్లుండి",
            "-2": "మొన్న|మొన్నటి",
        },
        units={
            "second": "సెకను*|సెకన్ల*|సెకండ్*",
            "minute": "నిమిషం|నిమిషాల*|నిమిషాలు|నిమిషాని*",
            "hour": "గంటలు|గంటసేపు|గంటల సేపు|గంటల్లో|గంటలో|గంట సేపు|గంటలపాటు|గంటలుగా",
            "day": "రోజు|రోజులు|రోజుల*|రోజుకి|రోజుకు",
            "week": "వారం|వారాల*|వారాలు|వారంలో|వారానికి",
            "month": "నెల|నెలలు|నెలల*|నెలకి|నెలకు|నెలలో",
            "year": "సంవత్సరం|సంవత్సరాల*|సంవత్సరాలు|ఏడాది*|ఏళ్ళ*|ఏళ్ల*|ఏళ్ళు|ఏళ్లు",
            "gram": "గ్రాము*|గ్రాముల*",
            "kilo": "కిలో*|కేజీ*",
            "metre": "మీటర్*|మీటర్ల*",
            "kilometre": "కిలోమీటర్*|కిమీ",
            "litre": "లీటర్*|లీటరు*",
            "millilitre": "మిల్లీలీటర్*|ఎంఎల్",
            "milligram": "మిల్లీగ్రాము*",
            "tablet": "మాత్ర*|టాబ్లెట్*|ట్యాబ్లెట్*|మాత్రలు",
            "spoon": "స్పూన్*|చెంచా*|స్పూన్లు",
            "rupee": "రూపాయ*|రూపాయలు",
            "paisa": "పైసలు|పైసా*",
            "dollar": "డాలర్*",
        },
        before="ముందు*|మునుపు|మునుపే",
        after="తర్వాత*|తరువాత*|తరవాత*|తర్వాతే|పిమ్మట",
        next="వచ్చే|రాబోయే|తర్వాతి|తరువాతి",
        last="పోయిన|గత|గడిచిన|కిందటి|క్రితం",
        half="అర|సగం|అరగంట*",
        asks="ఏమి|ఏం|ఏమిటి|ఎప్పుడు|ఎక్కడ|ఎవరు|ఎలా|ఎందుకు|ఎన్ని|ఎంత|ఎవరికి|ఏ",
    ),
    Language.KANNADA: FactWords(
        no=(
            "ಇಲ್ಲ|ಇಲ್ಲಾ|ಇಲ್ಲದ*|ಇಲ್ಲದೆ*|ಇಲ್ಲದೇ|ಅಲ್ಲ|ಅಲ್ಲದ*|ಬೇಡ*|ಬೇಡಿ|ಬಾರದು|ಬಾರದ*|ಕೂಡದು|ಆಗಲ್ಲ|ಆಗದು|ಆಗದ|"
            "ಗೊತ್ತಿಲ್ಲ|*ಲ್ಲ|*ಲ್ಲವಂತೆ|*ಲ್ಲವಾ|*ಲ್ಲವೆ|*ಲ್ಲವೇ|*ಲ್ಲಾ|*ಲ್ವಾ|*ಲ್ಲವೆಂದು|*ಬೇಡಿ|*ಬೇಡ|*ಬಾರದು|*ಬಾರದೆಂದು|*ದಿರಿ|*ದಂತೆ|*ಲಾಗದ*|*(?<!ಂ)ದಿದ್ದರೆ|*(?<!ಂ)ದಿದ್ದಾಗ|"
            "*ದೆಯೇ|*ಲಾರ*|ನನ್|"
            "none:ಓದಿದ್ದರೆ|ಓದಿದ್ದಾಗ|ಎಲ್ಲ|ಎಲ್ಲಾ|*ಲೆಲ್ಲ|*ರೆಲ್ಲ|*ಗಳೆಲ್ಲ|*ವೆಲ್ಲ|*ಯೆಲ್ಲ|*ದೆಲ್ಲ|*ನೆಲ್ಲ|ನಾವೆಲ್ಲ|*ೆಲ್ಲ|*ೆಲ್ಲಾ|ಬೆಲ್ಲ|ಬಲ್ಲ|ಅಲ್ವಾ|ಅಲ್ಲವೇ|"
            "ಅಲ್ಲವಾ|ಇಲ್ವಾ|ಇಲ್ಲವೇ|ಇಲ್ಲವಾ"
        ),
        nearly_no=(
            "ಮರೆ*|ಮರೆತ*|ನೆನಪ*|ಬಿಟ್ಟ*|ಬಿಡ*|ಬಿಡಿ|ನಿಲ್ಲಿಸ*|ತಡೆ*|ನಿಷೇಧ*|ಬೇಡವೆಂದ*|ರದ್ದು*|"
            "ಇಲ್ಲದಿದ್ದರೆ|ಇಲ್ಲಾಂದ್ರೆ|ಇಲ್ಲವಾದರೆ|ಇಲ್ಲ ಅಂದ್ರೆ|ವರೆಗೆ|ವರೆಗೂ|*ವರೆಗೆ|*ವರೆಗೂ|ಮಾತ್ರ|"
            "ಬರೀ|ಕೇವಲ|ಬದಲು|ಬದಲಿಗೆ|ಹುಷಾರಿ*|ಹುಷಾರ*|ಕಾಯಿಲೆ*|ಬೇಸರ*|ಅಸಾಧ್ಯ|ತಪ್ಪು*|ತಪ್ಪದೆ|ತಪ್ಪದೇ|"
            "ಕೆಟ್ಟ*|ಉಚಿತ*|ಒಂಟಿ*|ಕಡಿಮೆ*|ಖಂಡಿತ*|ಪರವಾಗಿಲ್ಲ|ತೊಂದರೆ ಇಲ್ಲ|ತೊಂದರೆಯಿಲ್ಲ|ಅಲ್ವಾ|"
            "ಅಲ್ಲವೇ|ಅಲ್ಲವಾ|ಇಲ್ವಾ|ಇಲ್ಲವೇ|ಇಲ್ಲವಾ|ಚಿಂತೆ*|ಚಿಂತಿ*|ಯಾಕೆ ಇಲ್ಲ|ಮುಗಿ*|ಹೊರತು|ಕಷ್ಟ*|"
            "ಸಾಕು|ಒಬ್ಬನೇ|ಒಬ್ಬಳೇ|ಒಬ್ಬರೇ"
        ),
        kin={
            "mother": "ಅಮ್ಮ|ಅಮ್ಮನ*|ಅಮ್ಮಾ|ಅಮ್ಮಂಗೆ|ತಾಯಿ*|ಮಮ್ಮಿ*",
            "father": "ಅಪ್ಪ|ಅಪ್ಪನ*|ಅಪ್ಪಾ|ಅಪ್ಪಂಗೆ|ತಂದೆ*|ಪಪ್ಪ*|ಡ್ಯಾಡಿ*",
            "parents": "ಅಪ್ಪ ಅಮ್ಮ*|ಅಪ್ಪ-ಅಮ್ಮ*|ಅಮ್ಮ ಅಪ್ಪ*|ತಂದೆ ತಾಯಿ*|ತಂದೆ-ತಾಯಿ*|ಅಪ್ಪಅಮ್ಮ*",
            "brother": "ಸಹೋದರ|ಸಹೋದರನ*",
            "elder brother": "ಅಣ್ಣ|ಅಣ್ಣನ*|ಅಣ್ಣಾ|ಅಣ್ಣಂಗೆ",
            "younger brother": "ತಮ್ಮನ*|?ತಮ್ಮ|ತಮ್ಮಂಗೆ",
            "sister": "ಸಹೋದರಿ*",
            "elder sister": "ಅಕ್ಕ|ಅಕ್ಕನ*|ಅಕ್ಕಾ|ಅಕ್ಕಂಗೆ",
            "younger sister": "ತಂಗಿ*",
            "son": "ಮಗ|ಮಗನ*|ಮಗನಿಗೆ|ಮಗಾ",
            "daughter": "ಮಗಳ*|ಮಗಳು",
            "child": "?ಮಗು*|?ಮಕ್ಕಳ*|?ಕಂದ|?ಪುಟ್ಟ",
            "wife": "ಹೆಂಡತಿ*|ಪತ್ನಿ*|ಹೆಂಡ್ತಿ*",
            "husband": "ಗಂಡ|ಗಂಡನ*|ಪತಿ*|ಯಜಮಾನರ*",
            "grandmother": "ಅಜ್ಜಿ*",
            "grandfather": "ಅಜ್ಜ|ಅಜ್ಜನ*|ಅಜ್ಜಾ|ತಾತ|ತಾತನ*|ತಾತಂಗೆ",
            "aunt": "ಆಂಟಿ*",
            "uncle": "ಅಂಕಲ್*",
            "father's sister": "ಸೋದರತ್ತೆ*|ಸೋದರ ಅತ್ತೆ*",
            "father's sister, or mother's brother's wife": "ಅತ್ತೆ*",
            "mother's younger sister": "ಚಿಕ್ಕಮ್ಮ*",
            "mother's elder sister": "ದೊಡ್ಡಮ್ಮ*",
            "mother's brother": "ಸೋದರಮಾವ*|ಸೋದರ ಮಾವ*",
            "mother's brother, or father's sister's husband": "ಮಾವ|ಮಾವನ*|ಮಾವಂಗೆ|ಮಾಮ|ಮಾಮನ*",
            "father's younger brother, or mother's younger sister's husband": "ಚಿಕ್ಕಪ್ಪ*",
            "father's elder brother, or mother's elder sister's husband": "ದೊಡ್ಡಪ್ಪ*",
            "daughter-in-law, or niece": "ಸೊಸೆ*",
            "son-in-law": "ಅಳಿಯ|ಅಳಿಯನ*",
            "sister-in-law": "ಅತ್ತಿಗೆ*|ನಾದಿನಿ*",
            "brother-in-law": "ಭಾವ|ಭಾವನಿಗೆ|ಭಾವನ|ಮೈದುನ*|ಬಾವ|ಬಾವನ*",
            "grandson": "ಮೊಮ್ಮಗ|ಮೊಮ್ಮಗನ*",
            "granddaughter": "ಮೊಮ್ಮಗಳ*",
            "grandchild": "ಮೊಮ್ಮಕ್ಕಳ*",
        },
        elder="ದೊಡ್ಡ|ಹಿರಿಯ",
        younger="ಚಿಕ್ಕ|ಕಿರಿಯ",
        days={
            "0": "ಇವತ್ತು*|ಇಂದು|ಇವತ್ತಿನ|ಈ ದಿನ|ಈವತ್ತು|ಇಂದಿನ",
            "1": "ನಾಳೆ|ನಾಳೆಯೇ|ನಾಳೆಗೆ|ನಾಳೆಯ",
            "-1": "ನಿನ್ನೆ|ನಿನ್ನೆಯ|ನಿನ್ನೆಯೇ",
            "2": "ನಾಡಿದ್ದು*|ನಾಳಿದ್ದು*|ನಾಡಿದ್ದಿನ",
            "-2": "ಮೊನ್ನೆ|ಮೊನ್ನೆಯ",
        },
        units={
            "second": "ಸೆಕೆಂಡ*",
            "minute": "ನಿಮಿಷ*",
            "hour": "ಗಂಟೆಗಳ*|ಗಂಟೆ ಕಾಲ|ತಾಸು*",
            "day": "ದಿನ|ದಿನಗಳ*|ದಿನದ*|ದಿನಕ್ಕೆ|ದಿನಕ್ಕೊ*",
            "week": "ವಾರ|ವಾರಗಳ*|ವಾರದ*|ವಾರಕ್ಕೆ",
            "month": "ತಿಂಗಳು*|ತಿಂಗಳ*",
            "year": "ವರ್ಷ|ವರ್ಷಗಳ*|ವರ್ಷದ*|ವರ್ಷಕ್ಕೆ",
            "gram": "ಗ್ರಾಂ*",
            "kilo": "ಕಿಲೋ*|ಕೆಜಿ*|ಕೆ.ಜಿ*",
            "metre": "ಮೀಟರ್*",
            "kilometre": "ಕಿಲೋಮೀಟರ್*|ಕಿ.ಮೀ*",
            "litre": "ಲೀಟರ್*",
            "millilitre": "ಮಿಲಿಲೀಟರ್*|ಎಂಎಲ್",
            "milligram": "ಮಿಲಿಗ್ರಾಂ*",
            "tablet": "ಮಾತ್ರೆ*",
            "spoon": "ಚಮಚ*|ಸ್ಪೂನ್*",
            "rupee": "ರೂಪಾಯಿ*",
            "paisa": "ಪೈಸೆ*|ಪೈಸಾ*",
            "dollar": "ಡಾಲರ್*",
        },
        before="ಮುಂಚೆ*|ಮೊದಲು*|ಮುನ್ನ",
        after="ನಂತರ*|ಆಮೇಲೆ*|ಬಳಿಕ*|ಆದ ಮೇಲೆ|ಆದಮೇಲೆ|*ದ ಮೇಲೆ",
        next="ಮುಂದಿನ|ಬರುವ|ಬರೋ",
        last="ಹೋದ|ಕಳೆದ|ಹಿಂದಿನ",
        half="ಅರ್ಧ*",
        asks="ಏನು|ಯಾವಾಗ|ಎಲ್ಲಿ|ಯಾರು|ಹೇಗೆ|ಯಾಕೆ|ಎಷ್ಟು|ಯಾರಿಗೆ|ಏಕೆ|ಯಾವ",
    ),
    Language.MALAYALAM: FactWords(
        no=(
            "ഇല്ല|ഇല്ലാ|ഇല്ലാതെ*|ഇല്ലാത്ത*|ഇല്ലെന്ന്|അല്ല|അല്ലാ|അല്ലാതെ|വേണ്ട|വേണ്ടാ|വേണ്ടെന്ന്|അരുത്|പാടില്ല|"
            "വയ്യ|വയ്യാ|അറിയില്ല|*ില്ല|*ില്ലെന്ന്|*ില്ലാതെ|*ില്ലാത്ത|*ില്ലെങ്കിൽ|*യല്ല|*ല്ലല്ലോ|*രുത്|*രുതെന്ന്|*രുതേ|*ാതെ|*ാതെയും|"
            "*(?<=[ക-ഹ])ണ്ട|*(?<=[ക-ഹ])ണ്ടാ|*ാത്ത|*ാത്തത്|*ാഞ്ഞ*|*ാതിരി*|*ന്നല്ല|*ല്ല|"
            "none:ഉണ്ട|രണ്ട|കണ്ട|കൊണ്ട|മിണ്ട|നല്ല|ജില്ല|വില്ല|മില്ല|ഇല്ലേ|അല്ലേ|അതല്ലേ|എല്ലാ|*നല്ല|*ുണ്ട|പണ്ട"
        ),
        nearly_no=(
            "മറന്ന*|മറക്ക*|ഓർ*|ഓർമ്മ*|വിട്ട*|വിട*|നിർത്ത*|തടയ*|വിലക്ക*|നിരോധ*|വിസമ്മതി*|"
            "റദ്ദ*|ഇല്ലെങ്കിൽ|അല്ലെങ്കിൽ|വരെ|*വരെ|മാത്രം|വെറും|പകരം|സുഖമില്ല*|സുഖം*|അസുഖ*|"
            "വിഷമ*|അസാധ്യ*|തെറ്റ*|ചീത്ത*|മോശ*|സൗജന്യ*|ഒറ്റ*|തനിച്ച*|കുറ*|"
            "തീർച്ചയായും|ഉറപ്പ*|സാരമില്ല|കുഴപ്പമില്ല|പ്രശ്നമില്ല|ഇല്ലേ|അല്ലേ|അതല്ലേ|"
            "വിഷമിക്ക*|പേടിക്ക*|ചിന്തി*|എന്തുകൊണ്ട് ഇല്ല|തീർന്ന*|ഒഴിവാക്ക*|ഒഴികെ|"
            "ബുദ്ധിമുട്ട*|മതി"
        ),
        kin={
            "mother": "അമ്മ|അമ്മയ*|അമ്മക്ക*|അമ്മേ|ഉമ്മ|ഉമ്മയ*|ഉമ്മക്ക്|മമ്മി*",
            "father": "അച്ഛൻ|അച്ഛന*|അച്ഛാ|അച്ഛനെ|അപ്പൻ|അപ്പന*|അപ്പ|ഉപ്പ|ഉപ്പയ*|ബാപ്പ*|പപ്പ|പപ്പയ*|ഡാഡി*|പിതാവ*",
            "parents": "അച്ഛനമ്മ*|അച്ഛനും അമ്മ*|മാതാപിതാ*|അമ്മയും അച്ഛ*",
            "brother": "സഹോദരൻ|സഹോദരന*|ആങ്ങള*",
            "brother or sister": "?സഹോദരങ്ങൾ|?സഹോദരങ്ങള*",
            "elder brother": "ചേട്ടൻ|ചേട്ടന*|ചേട്ടാ|ഏട്ടൻ|ഏട്ടന*|ഇക്ക|ഇക്കയ*|മൂത്ത സഹോദര*",
            "younger brother": "അനിയൻ|അനിയന*|അനുജൻ|അനുജന*|ഇളയ സഹോദരൻ|ഇളയ സഹോദരന*",
            "sister": "സഹോദരി*|പെങ്ങൾ|പെങ്ങള*",
            "elder sister": "ചേച്ചി*|മൂത്ത സഹോദരി*|ഇത്ത|ഇത്തയ*",
            "younger sister": "അനിയത്തി*|അനുജത്തി*|ഇളയ സഹോദരി*",
            "son": "മകൻ|മകന*|മോൻ|മോന*",
            "daughter": "മകൾ|മകള*|മോൾ|മോള*",
            "child": "?മോനേ|?മോളേ|?മക്കൾ|?മക്കള*|?കുട്ടി*|?കുഞ്ഞ്|?കുഞ്ഞിന*|?മോനെ|?മോളെ",
            "wife": "ഭാര്യ*",
            "husband": "ഭർത്താവ*",
            "grandmother": "അമ്മൂമ്മ*|മുത്തശ്ശി*|അമ്മച്ചി*|മുത്തശ്ശിയ*|ഉമ്മൂമ്മ*",
            "mother's mother": "അമ്മമ്മ*",
            "father's mother": "അച്ഛമ്മ*",
            "grandfather": "അപ്പൂപ്പൻ|അപ്പൂപ്പന*|മുത്തച്ഛൻ|മുത്തച്ഛന*|മുത്തശ്ശൻ|മുത്തശ്ശന*|അപ്പച്ചൻ|അപ്പച്ചന*",
            "aunt": "ആന്റി*",
            "uncle": "അങ്കിൾ*|അങ്കിള*",
            "father's sister": "അപ്പച്ചി*",
            "father's sister, or mother's brother's wife": "അമ്മായി*",
            "mother's younger sister": "കുഞ്ഞമ്മ*|ചിറ്റ|ചിറ്റയ*|ചെറിയമ്മ*|ഇളയമ്മ*|ചിറ്റമ്മ*|എളേമ്മ*",
            "mother's elder sister": "വല്യമ്മ*|വലിയമ്മ*|പേരമ്മ*",
            "mother's brother": "അമ്മാവൻ|അമ്മാവന*|മാമൻ|മാമന*|അമ്മാമൻ|അമ്മാമന*",
            "father's younger brother, or mother's younger sister's husband": (
                "ചിറ്റപ്പൻ|ചിറ്റപ്പന*|കൊച്ചച്ഛൻ|കൊച്ചച്ഛന*|ചെറിയച്ഛൻ|ചെറിയച്ഛന*|ഇളയച്ഛൻ|ഇളയച്ഛന*|എളേപ്പൻ"
            ),
            "father's elder brother, or mother's elder sister's husband": (
                "വല്യച്ഛൻ|വല്യച്ഛന*|വലിയച്ഛൻ|വലിയച്ഛന*|പേരപ്പൻ|പേരപ്പന*"
            ),
            "mother-in-law": "അമ്മായിയമ്മ*",
            "father-in-law": "അമ്മായിയച്ഛ*|അമ്മായിയപ്പ*",
            "daughter-in-law, or niece": "മരുമകൾ|മരുമകള*|മരുമോൾ|മരുമോള*",
            "son-in-law, or nephew": "മരുമകൻ|മരുമകന*|മരുമോൻ|മരുമോന*",
            "sister-in-law": "നാത്തൂൻ|നാത്തൂന*|ചേട്ടത്തി*|ഏട്ടത്തി*",
            "brother-in-law": "അളിയൻ|അളിയന*",
            "grandson": "കൊച്ചുമകൻ|കൊച്ചുമകന*|പേരക്കുട്ടി*|ചെറുമകൻ|ചെറുമകന*",
            "granddaughter": "കൊച്ചുമകൾ|കൊച്ചുമകള*|പേരക്കുട്ടി*|ചെറുമകൾ|ചെറുമകള*",
        },
        elder="മൂത്ത|വലിയ",
        younger="ഇളയ|ചെറിയ",
        days={
            "0": "ഇന്ന്|ഇന്നു|ഇന്നത്തെ|ഇന്നുതന്നെ",
            "1": "നാളെ|നാളത്തെ|നാളെത്തന്നെ|നാളെയും|നാളെയാകാതെ",
            "-1": "ഇന്നലെ|ഇന്നലത്തെ|ഇന്നലെയും",
            "2": "മറ്റന്നാ*",
            "-2": "മിനിഞ്ഞാ*",
        },
        units={
            "second": "സെക്കൻഡ*|സെക്കന്റ*",
            "minute": "മിനിറ്റ*|മിനിട്ട*|നിമിഷ*",
            "hour": "മണിക്കൂർ*|മണിക്കൂറ*",
            "day": "ദിവസം|ദിവസങ്ങ*|ദിവസത്ത*|ദിവസവും",
            "week": "ആഴ്ച|ആഴ്ചയ*|ആഴ്ചത്തേക്ക*|ആഴ്ചക*",
            "month": "മാസം|മാസങ്ങ*|മാസത്ത*",
            "year": "വർഷം|വർഷങ്ങ*|വർഷത്ത*|കൊല്ലം|കൊല്ലത്ത*",
            "gram": "ഗ്രാം*",
            "kilo": "കിലോ*",
            "metre": "മീറ്റർ*|മീറ്ററ*",
            "kilometre": "കിലോമീറ്റർ*|കിലോമീറ്ററ*",
            "litre": "ലിറ്റർ*|ലിറ്ററ*",
            "millilitre": "മില്ലിലിറ്റർ*|മില്ലി",
            "milligram": "മില്ലിഗ്രാം*",
            "tablet": "ഗുളിക*",
            "spoon": "സ്പൂൺ*|സ്പൂണ*|കരണ്ടി*",
            "rupee": "രൂപ|രൂപയ*|രൂപാ",
            "paisa": "പൈസ|പൈസയ*",
            "dollar": "ഡോളർ*|ഡോളറ*",
        },
        before="മുമ്പ*|മുൻപ*|മുന്നെ|മുന്നേ|ആദ്യം",
        after="ശേഷം*|കഴിഞ്ഞ്|കഴിഞ്ഞിട്ട്|പിന്നീട്|പിന്നെ|*കഴിഞ്ഞ്|കഴിഞ്ഞു",
        next="അടുത്ത|വരുന്ന",
        last="കഴിഞ്ഞ|പോയ",
        half="അര|പകുതി*|അരമണിക്കൂ*",
        asks="എന്ത്|എന്താ|എപ്പോൾ|എപ്പോഴാ|എവിടെ|ആര്|ആരാ|എങ്ങനെ|എന്തിന്|എത്ര|ആർക്ക്|എപ്പോ|ഏത്",
    ),
}

# Between two parts of a sentence that each say something of their own.
AND_BUT = {
    Language.ENGLISH: "and|but|or|then|while",
    Language.HINDI: "और|लेकिन|मगर|पर|या|फिर|तो|बल्कि",
    Language.MARATHI: "आणि|पण|किंवा|मग|तर|व",
    Language.GUJARATI: "અને|પણ|કે|પછી|તો|ને",
    Language.PUNJABI: "ਅਤੇ|ਤੇ|ਪਰ|ਜਾਂ|ਫਿਰ|ਤਾਂ",
    Language.BENGALI: "আর|এবং|কিন্তু|বা|তারপর|তো|ও",
    Language.ODIA: "ଆଉ|ଏବଂ|କିନ୍ତୁ|ବା|ତାପରେ|ଓ|ହେଲେ",
    Language.TAMIL: "மற்றும்|ஆனா|ஆனால்|அல்லது|அப்புறம்",
    Language.TELUGU: "మరియు|కానీ|కాని|లేదా|తర్వాత|ఇంకా",
    Language.KANNADA: "ಮತ್ತು|ಆದರೆ|ಅಥವಾ|ಆಮೇಲೆ|ಹಾಗೂ",
    Language.MALAYALAM: "പക്ഷേ|പക്ഷെ|എന്നാൽ|അല്ലെങ്കിൽ|പിന്നെ|ഒപ്പം",
}

# What stands behind someone to whom something is done or given. In English they come after the one
# who does it, and in our languages anywhere.
TO_SOMEONE = {
    Language.ENGLISH: "",  # there it stands before them
    Language.HINDI: "को|से",
    Language.MARATHI: "*ला|*ना|*शी",
    Language.GUJARATI: "*ને|*થી",
    Language.PUNJABI: "ਨੂੰ|ਤੋਂ",
    Language.BENGALI: "*কে",
    Language.ODIA: "*ଙ୍କୁ|*କୁ|ଙ୍କୁ|କୁ",
    Language.TAMIL: "*க்கு|*ை|*கிட்ட|*டம்|கிட்ட",
    Language.TELUGU: "*కి|*కు|*ని|*ను|కి|ని",
    Language.KANNADA: "*ಗೆ|*ನ್ನು|*ಂಗೆ",
    Language.MALAYALAM: "*ക്ക്|*ന്|*െ|*ട്",
}

BEFORE_SOMEONE = (
    "to|for|from|with|tell|told|ask|asked|give|gave|call|called|help|bring|brought|meet|met"
)

# First names that many people have, in English letters and as they are written in Hindi: all our
# alphabets write them alike, one letter for one letter. `~` stands before one that is a word too, such
# as सीमा (a border) or प्रकाश (light): nobody misses it. A name that isn't here is only found where
# English writes it with a capital.
NAMES = """
abhishek अभिषेक, aditi अदिति, aditya आदित्य, ajay अजय, ajit अजित, akash ~आकाश, akshay अक्षय, amar ~अमर,
amit अमित, amrita अमृता, anand ~आनंद, anil अनिल, anita अनीता, anjali ~अंजलि, ankit ~अंकित, ankita ~अंकिता,
anu अनु, anuradha अनुराधा, anusha अनुषा, aparna अपर्णा, arjun अर्जुन, arun अरुण, aruna अरुणा, arvind अरविंद,
aryan आर्यन, asha ~आशा, ashok अशोक, ashwin अश्विन, avinash अविनाश, babita बबीता, balaji बालाजी,
bharat ~भारत, bharati ~भारती, bhavana ~भावना, bhaskar भास्कर, bhavesh भावेश, bindu ~बिंदु, chandan ~चंदन,
chetan ~चेतन, chitra ~चित्रा, damodar दामोदर, darshan ~दर्शन, deepa ~दीपा, deepak दीपक, deepika दीपिका,
devi ~देवी, dhruv ~ध्रुव, dilip दिलीप, dinesh दिनेश, divya ~दिव्या, fatima फातिमा, ganesh ~गणेश,
gaurav ~गौरव, gauri गौरी, gayatri गायत्री, geeta गीता, girish गिरीश, gopal गोपाल, govind गोविंद,
gurpreet गुरप्रीत, hari ~हरि, harish हरीश, harpreet हरप्रीत, harsh ~हर्ष, hema हेमा, hemant हेमंत,
imran इमरान, indira इंदिरा, irfan इरफान, jagdish जगदीश, jaya ~जया, jayesh जयेश, jyoti ~ज्योति,
kabir कबीर, kailash ~कैलाश, kalpana ~कल्पना, kalyani कल्याणी, kamal ~कमल, kamala कमला, karan ~करण,
karthik कार्तिक, karthika कार्तिका, kavita कविता, kavya ~काव्या, keerthi ~कीर्ति, ketan केतन, kiran ~किरण,
kishore किशोर, krishna ~कृष्ण, kumar ~कुमार, kunal कुणाल, lakshman लक्ष्मण, lakshmi लक्ष्मी, lalit ललित,
lalita ललिता, lata लता, leela ~लीला, madhav माधव, madhavi माधवी, madhu ~मधु, mahesh महेश, mala ~माला,
mamta ~ममता, mani ~मणि, manish मनीष, manisha मनीषा, manju मंजू, manjula मंजुला, manoj मनोज, maya ~माया,
meena मीना, meenakshi मीनाक्षी, meera मीरा, mohan मोहन, mohit मोहित, mukesh मुकेश, mukta ~मुक्ता,
murali ~मुरली, nagesh नागेश, namrata ~नम्रता, nandini नंदिनी, narayan ~नारायण, narendra नरेंद्र, naresh नरेश,
naveen ~नवीन, neelam ~नीलम, neeraj ~नीरज, neeta नीता, neha नेहा, nikhil निखिल, nilesh नीलेश,
nirmala निर्मला, nisha ~निशा, nitin नितिन, padma ~पद्मा, pallavi ~पल्लवी, pankaj पंकज, parvati पार्वती,
pavithra ~पवित्रा, pooja ~पूजा, poonam ~पूनम, pradeep प्रदीप, prakash ~प्रकाश, pramod प्रमोद, prasad ~प्रसाद,
prashant ~प्रशांत, praveen ~प्रवीण, preeti ~प्रीति, prem ~प्रेम, priya ~प्रिया, priyanka प्रियंका, radha राधा,
raghu रघु, rahim रहीम, rahul राहुल, raj ~राज, raja ~राजा, rajan राजन, rajesh राजेश, rajni ~रजनी,
raju राजू, rakesh राकेश, ram ~राम, rama ~रमा, raman रमण, ramesh रमेश, ramya रम्या, rani ~रानी,
rashid रशीद, rashmi ~रश्मि, ravi रवि, reena रीना, rekha ~रेखा, renuka रेणुका, revathi रेवती, ritu ~ऋतु,
rohan रोहन, rohit रोहित, roopa ~रूपा, sachin सचिन, sagar ~सागर, sahil ~साहिल, salim सलीम, salma सलमा,
sameer ~समीर, sandeep संदीप, sandhya ~संध्या, sangeeta संगीता, sanjay संजय, sanjana संजना, santosh ~संतोष,
sapna ~सपना, sarita सरिता, saroja सरोजा, satish सतीश, savita सविता, seema ~सीमा, shabana शबाना,
shailesh शैलेश, shalini शालिनी, shankar शंकर, shanti ~शांति, sharad ~शरद, sharmila शर्मिला, shilpa ~शिल्पा,
shiva ~शिव, shobha ~शोभा, shreya ~श्रेया, shruti ~श्रुति, shweta ~श्वेता, shyam श्याम, siddharth सिद्धार्थ,
simran ~सिमरन, sita सीता, smita ~स्मिता, sneha ~स्नेहा, sonia सोनिया, srinivas श्रीनिवास, subhash सुभाष,
sudha ~सुधा, sudhir सुधीर, sujata सुजाता, suman ~सुमन, sumit सुमित, sundar ~सुंदर, sunil सुनील,
sunita सुनीता, suraj ~सूरज, suresh सुरेश, sushil ~सुशील, sushma सुषमा, swapna ~स्वप्ना, swati ~स्वाति,
tara ~तारा, tarun ~तरुण, tulsi ~तुलसी, uday ~उदय, uma उमा, umesh उमेश, urmila उर्मिला, usha ~उषा,
vaishali वैशाली, vandana ~वंदना, vani ~वाणी, varun वरुण, vasant ~वसंत, vasanthi वासंती, venkatesh वेंकटेश,
vidya ~विद्या, vijay ~विजय, vijaya ~विजया, vikas ~विकास, vikram विक्रम, vimala विमला, vinay ~विनय,
vinod विनोद, vishal ~विशाल, vivek ~विवेक, yash ~यश, yogesh योगेश, zoya ज़ोया,
aarav आरव, ahmed अहमद, aisha आयशा, ali ~अली, ananya अनन्या, anirban अनिर्बान, aniket अनिकेत, arindam अरिंदम,
arnav अर्णव, asif आसिफ, balwinder बलविंदर, bhavik भाविक, bhupinder भूपिंदर, bijoy बिजय, biswajit विश्वजीत,
chirag ~चिराग, daljeet दलजीत, debashish देवाशीष, diya ~दिया, farhan फरहान, farida फरीदा, george जॉर्ज,
gulab ~गुलाब, gurmeet गुरमीत, hardik ~हार्दिक, harbhajan हरभजन, hetal हेतल, hiral हिरल, ishita इशिता,
jagannath ~जगन्नाथ, jamuna जमुना, jaspreet जसप्रीत, jayanti ~जयंती, jignesh जिग्नेश, john जॉन, joseph जोसेफ,
kannan कन्नन, karthikeyan कार्तिकेयन, kinjal किंजल, kuldeep कुलदीप, malati मालती, mangesh मंगेश,
manjunath मंजुनाथ, manpreet मनप्रीत, mary मैरी, mehul मेहुल, mithun मिथुन, mohammed मोहम्मद, moumita मौमिता,
murugan मुरुगन, muthu ~मुत्तु, nagaraj नागराज, namdev नामदेव, nasreen नसरीन, padmaja पद्मजा, palani पलनी,
paresh परेश, prachi प्राची, pratik ~प्रतीक, prasenjit प्रसेनजित, raghavendra राघवेंद्र, rajeev राजीव,
ramaswamy रामस्वामी, riya रिया, rubina रुबीना, sajith साजिथ, sarala ~सरला, saravanan सरवणन, savitri सावित्री,
selvi सेल्वी, senthil सेंथिल, shabnam ~शबनम, shaji शाजी, sharda ~शारदा, shivakumar शिवकुमार, sourav सौरव,
sreeja श्रीजा, subrata सुब्रत, sudipta सुदीप्त, sukhwinder सुखविंदर, sushant सुशांत, swapnil स्वप्निल,
tanya तान्या, tapas तापस, thomas थॉमस, trupti ~तृप्ति, tukaram तुकाराम, venkat वेंकट, vihaan विहान,
yusuf यूसुफ, zainab जैनब
"""
# Written in another way in one of our alphabets.
NAMES_ALSO = """
lakshmi லட்சுமி, krishna கிருஷ்ணா, priya பிரியா, priyanka பிரியங்கா, pradeep பிரதீப், prakash பிரகாஷ்,
praveen பிரவீன், prasad பிரசாத், preeti பிரீத்தி, divya திவ்யா, ravi ਰਵੀ, vidya বিদ্যা, saroja சரோஜா,
arun ਅਰੁਣ, usha உஷா, geeta గీతా, anjali అంజలి, venkatesh வெங்கடேஷ், siddharth சித்தார்த், lata லதா
"""
# The beginnings of everyday words that look like one of them: "you" in Telugu is Meera with a U.
NOT_NAMES = """
మీరు మీరే మీరూ మీరం తారు ಅನ್ನು ಅನು വരും വരുന്ന വരുമ് വരുത് ഗീതം कुणाला कुणाचा कुणाची करण करना करणे करणा
নিতে নেহি রিং ରିଙ୍ଗ ଅନୁଭ ਨੀਲਾ ਨੀਲੀ ਕਰਨ ਦਿੱਤ ਮਨਜ਼ੂਰ मंजूर મંજૂર ମଞ୍ଜୁର ମଣିଷ மஞ்சள் வருண வருவ அனுப்ப சொன்ன ସାଜି അനുവ
అనుకు అనుమ അനുഭ অনুভ অনুম অনুব অনুর अनुभ अनुम अनुव અનુભ અનુમ અનુવ அனுப அனும ಅನುಭ ಅನುಮ ಅನುವ రాజీ రాజి
"""
# What has a capital in English too, and is nobody.
NO_PERSON = frozenset(
    """
    january february march april may june july august september october november december india indian
    english hindi bengali tamil telugu kannada malayalam marathi gujarati punjabi odia god sir madam
    doctor dr mr mrs ms diwali holi eid christmas pongal onam dussehra navratri rakhi america american
    uk usa london delhi mumbai chennai kolkata bangalore bengaluru hyderabad kerala punjab gujarat bengal
    goa okay yes no hello hi thanks whatsapp google facebook youtube phone tv ok i'm i'll i've i'd
    press start find write saved chat
    """.split()
)
# What a name can have behind it, written as `facts._letters` reads it.
_NAME_ENDINGS_NORTH = "(?:ji|jI)?"
NAME_ENDINGS = {
    Language.ENGLISH: "",
    Language.HINDI: _NAME_ENDINGS_NORTH,
    Language.PUNJABI: _NAME_ENDINGS_NORTH,
    Language.MARATHI: "a?(?:lA|ne|nI|ni|cA|ci|ce|cyA|ca|si|kade|kaDe|kaDUn|kaDun|sAThi|sobat|barobar|cyAsAThi|lAc|hi|c)?",
    Language.GUJARATI: "a?(?:ne|no|ni|nu|nun|nA|nAn|mAn|thi|e|bhAi|ben|bhAine|benne|sAthe|bhAie|e)?",
    Language.BENGALI: "(?:a?(?:ke|keo|ki|kei|ra|r|der|o|i|dA|di|dAke|dike|rA)|e|er|era|yer|er|r)?",
    Language.ODIA: "a?(?:nku|nka|nkar|nk|ku|ra|r|re|bi|o|nkaThAru|nkaThu)?",
    Language.TAMIL: "(?:u|a|v|y)?(?:.{0,2}kk?u|E|Ey?|OTa|oTa|Ota|kiTTa|kiTa|aAl|Al|um|Eyum|.{0,2}kkum|in|inn|inoTa|iTam|e|A|O|nnu|kkAka|n|TTa)?",
    Language.TELUGU: "(?:u|a|A)?(?:ki|ku|ni|nu|to|tO|gAru|gAriki|gAri|kosam|kosan|dagara|daggara|ne|e|kI|kU|kUDA)?",
    Language.KANNADA: "(?:u|a|i|A)?(?:nige|ge|nannu|annu|na|n|ninda|ige|jote|avaru|avarige|avara|gU|ne|U|u|yannu|ya|nU)?",
    Language.MALAYALAM: "(?:a|i|A)?(?:nu|ne|inu|ine|inte|intey|nRe|nte|kku|ykku|ye|yuTe|uTe|yoTu|oTu|oT|noT|um|yum|yuM|n|yuT|ykk|kk|yoT|inT|int|nT|ne|ne|e)?",
}
