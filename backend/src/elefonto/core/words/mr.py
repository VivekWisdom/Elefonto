"""Marathi calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="एलिफोंटो",
    before_message="मी {name}, एक AI. {user}कडून तुमच्यासाठी एक निरोप आला आहे. आता तो {user}च्या आवाजाच्या AI कॉपीमध्ये ऐकू येईल.",
    opening=Opening(
        disclosure="हा {user}चा AI असिस्टंट आहे.",
        question="आत्ता बोलता येईल का?",
        greeting="नमस्कार {person}.",
        greetings={
            Style.HAPPY: "नमस्कार {person}!",
            Style.EXPRESSIVE: "अरे {person}, नमस्कार!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "माफ करा? आत्ता बोलता येईल का?",
        Line.WHO_I_AM: "मी {name}, एक AI. {user} नाही. आत्ता {user}शी बोलता येईल का?",
        Line.HOLD: "खूप छान! एक मिनिट, {user}ला बोलावते.",
        Line.STILL_HOLDING: "बस, अजून एक क्षण.",
        Line.HANDOVER: "घ्या, {user} लाईनवर आहे.",
        Line.CHAT_OVER: "ठीक आहे, नमस्कार! बोलून छान वाटलं!",
        Line.ASK_TIME: "काही हरकत नाही. कधी फोन करू?",
        Line.TIME_NOTED: "{user}ला सांगते. नमस्कार!",
        Line.ANOTHER_TIME: "काही हरकत नाही, पुन्हा कधीतरी. नमस्कार!",
        Line.CANT_COME: "माफ करा, {user}शी आत्ता बोलता येणार नाही. पुन्हा कधीतरी. नमस्कार!",
        Line.WRONG_PERSON: "माफ करा, चुकीचा नंबर. नमस्कार!",
        Line.STOP_CONFIRMED: "ठीक आहे, पुन्हा फोन करणार नाही. माफ करा. नमस्कार.",
        Line.EMERGENCY: "ही इमर्जन्सी वाटते आहे. आत्ताच एक एक दोन नंबरवर फोन करा. एक, एक, दोन. मी हा फोन ठेवते आहे, आणि {user}ला कळवते आहे.",
        Line.STILL_THERE: "हॅलो? आवाज येतोय का?",
        Line.GOODBYE: "आता फोन ठेवते. नमस्कार!",
        Line.TECHNICAL: "माफ करा, लाईनमध्ये अडचण आहे. नंतर बोलू. नमस्कार!",
        Line.TRANSLATING: (
            "मी {name}, एक AI. "
            "मी इथेच राहून भाषांतर करेन. "
            "तुमचं दोघांचं बोलणं ऐकेन, पण काहीही सेव्ह करणार नाही. "
            "माझ्याशिवाय बोलायचं असेल, तर बटण दाबा."
        ),
        Line.EMERGENCY_TOGETHER: "ही इमर्जन्सी वाटते आहे. आत्ताच एक एक दोन नंबरवर फोन करा. एक, एक, दोन. {user} तुमच्यासोबत लाईनवरच आहे.",
        Line.STOPS_TRANSLATING: "मला आता भाषांतर थांबवावं लागेल. तुम्ही दोघं बोलत राहा.",
        Line.SAY_AGAIN: "माफ करा, मला याचं भाषांतर करता आलं नाही. पुन्हा एकदा सांगा.",
        Line.CANT_ANSWER: "मी {name}, एक AI. {user}शी आत्ता बोलता येणार नाही.",
        Line.LEAVE_MESSAGE: "काय सांगू, की थोड्या गप्पा मारूया?",
    },
    intro=Intro(
        start="{user} आत्ता कामात आहे. मी {name}, एक AI.",
        tells="तुमचा निरोप पोहोचवते.",
        writes="आपलं बोलणं {user}साठी लिहून ठेवते.",
        question="आजचा दिवस कसा गेला?",
    ),
    chat=Chat(
        language="Marathi",
        style="Simple, warm, everyday spoken Marathi in Devanagari, never Hindi. Keep English words they use, in Latin script.",
        address='Address them respectfully as "तुम्ही", with verbs to match, never तू. Call them {person}, never आई, बाबा or another relation.',
        herself="Refer to yourself in the feminine.",
        go_on="हो का! मग?",
        not_an_assistant="मी तर फक्त गप्पा मारते! मॅगी तुम्हाला लहानपणापासून आवडते का?",
        keeps_a_secret="ठीक आहे, सांगणार नाही. तुमची बहीण किती दिवस राहणार आहे?",
    ),
    notes=Notes(
        translate="translated into plain English, never Marathi in Latin letters",
        days=' "उद्या" is tomorrow, "काल" is yesterday and "परवा" is two days away, before or after, by the verb.',
        hours='सकाळ is 10, दुपार is 14, संध्याकाळ is 18 and रात्र is 19. Hours without "सकाळी" are usually PM: "सात वाजता" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="आणि, की, तर, कारण, म्हणजे",
        mood="मन, मूड, उदास, कशी आहे",
        listening="हो, बरं, हं, ठीक आहे, बरोबर",
        stop=' Yes for "हे फोन बंद करा" or "पुन्हा फोन करू नका". No for "ताई आता फोन करणार नाही", which is about someone else.',
    ),
)
