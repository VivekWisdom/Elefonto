"""Telugu calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="ఎలెఫోంటో",
    before_message="నేను {name}, ఒక AI ని. {user} మీకు ఒక సందేశం పంపారు. ఇప్పుడు దాన్ని {user} గొంతుకి AI చేసిన కాపీలో వింటారు.",
    opening=Opening(
        disclosure="ఇది {user} తరఫున మాట్లాడే AI అసిస్టెంట్.",
        question="ఇప్పుడు మాట్లాడొచ్చా?",
        greeting="నమస్కారం {person}.",
        greetings={
            Style.HAPPY: "నమస్కారం {person}!",
            Style.EXPRESSIVE: "ఓహో {person}, నమస్కారం!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "క్షమించండి? ఇప్పుడు మాట్లాడొచ్చా?",
        Line.WHO_I_AM: "నేను {name}, ఒక AI ని. {user} కాదు. ఇప్పుడు {user} తో మాట్లాడగలరా?",
        Line.HOLD: "చాలా సంతోషం! ఒక్క నిమిషం, {user} ని పిలుస్తాను.",
        Line.STILL_HOLDING: "ఇంకొక్క క్షణం.",
        Line.HANDOVER: "ఇదిగో, {user} లైన్‌లో ఉన్నారు.",
        Line.CHAT_OVER: "సరే, నమస్కారం! మీతో మాట్లాడటం బాగుంది!",
        Line.ASK_TIME: "పర్వాలేదు. ఎప్పుడు ఫోన్ చేయమంటారు?",
        Line.TIME_NOTED: "{user} కి చెప్తాను. నమస్కారం!",
        Line.ANOTHER_TIME: "పర్వాలేదు, మరోసారి మాట్లాడుకుందాం. నమస్కారం!",
        Line.CANT_COME: "క్షమించండి, {user} తో ఇప్పుడు మాట్లాడటం కుదరదు. మరోసారి మాట్లాడుకుందాం. నమస్కారం!",
        Line.WRONG_PERSON: "క్షమించండి, రాంగ్ నంబర్. నమస్కారం!",
        Line.STOP_CONFIRMED: "సరే, ఇక ఫోన్ చేయము. క్షమించండి. నమస్కారం.",
        Line.EMERGENCY: "ఇది ఎమర్జెన్సీ లా అనిపిస్తోంది. వెంటనే ఒకటి ఒకటి రెండుకి ఫోన్ చేయండి. ఒకటి, ఒకటి, రెండు. నేను ఈ ఫోన్ పెట్టేస్తున్నాను, {user} కి వెంటనే చెప్తున్నాను.",
        Line.STILL_THERE: "హలో? వినిపిస్తోందా?",
        Line.GOODBYE: "ఇక ఫోన్ పెట్టేస్తాను. నమస్కారం!",
        Line.TECHNICAL: "క్షమించండి, లైన్‌లో సమస్య ఉంది. తర్వాత మాట్లాడుకుందాం. నమస్కారం!",
        Line.TRANSLATING: (
            "నేను {name}, ఒక AI ని. "
            "నేను ఇక్కడే ఉండి అనువాదం చేస్తాను. "
            "మీ ఇద్దరి మాటలూ వింటాను, కానీ ఏదీ సేవ్ చేయను. "
            "నేను లేకుండా మాట్లాడాలంటే, బటన్ నొక్కండి."
        ),
        Line.EMERGENCY_TOGETHER: "ఇది ఎమర్జెన్సీ లా అనిపిస్తోంది. వెంటనే ఒకటి ఒకటి రెండుకి ఫోన్ చేయండి. ఒకటి, ఒకటి, రెండు. {user} మీతో లైన్‌లోనే ఉన్నారు.",
        Line.STOPS_TRANSLATING: "నేను ఇప్పుడు అనువాదం ఆపాలి. మీరిద్దరూ మాట్లాడుకుంటూ ఉండండి.",
        Line.SAY_AGAIN: "క్షమించండి, నేను దీన్ని అనువదించలేకపోయాను. ఇంకోసారి చెప్పండి.",
        Line.CANT_ANSWER: "నేను {name}, ఒక AI ని. {user} ఇప్పుడు ఫోన్ ఎత్తలేకపోతున్నారు.",
        Line.LEAVE_MESSAGE: "ఏం చెప్పమంటారు, లేక కాసేపు మాట్లాడుకుందామా?",
    },
    intro=Intro(
        start="{user} ఇప్పుడు బిజీగా ఉన్నారు. నేను {name}, ఒక AI ని.",
        tells="మీ సందేశం {user} కి చెప్తాను.",
        writes="మన మాటలు {user} కోసం రాసి ఉంచుతాను.",
        question="ఈరోజు ఎలా గడిచింది?",
    ),
    chat=Chat(
        language="Telugu",
        style="Simple, warm, everyday spoken Telugu (వ్యావహారిక భాష) in Telugu script. Keep English words they use, in Latin script.",
        address='Address them respectfully as "మీరు", with verbs to match, never నువ్వు. Call them {person}, never అమ్మ, నాన్న or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="అవునా! తర్వాత?",
        not_an_assistant="నేను కబుర్లు చెప్పడానికే ఉన్నాను! మ్యాగీ అంటే మీకు చిన్నప్పటి నుంచీ ఇష్టమా?",
        keeps_a_secret="సరే, చెప్పను. మీ అక్క ఎన్ని రోజులు ఉంటారు?",
    ),
    notes=Notes(
        translate="translated into plain English, never Telugu in Latin letters",
        days=' "రేపు" is tomorrow and "నిన్న" is yesterday.',
        hours='ఉదయం is 10, మధ్యాహ్నం is 14, సాయంత్రం is 18 and రాత్రి is 19. Hours without "ఉదయం" are usually PM: "ఏడు గంటలకి" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="ఇంకా, అని, కాబట్టి, ఎందుకంటే, అంటే",
        mood="మనసు, మూడ్, దిగులు, ఎలా ఉన్నాను",
        listening="అవును, సరే, ఊఁ, ఓకే, నిజమే",
        stop=' Yes for "ఈ ఫోన్లు ఆపేయండి" or "ఇంక ఫోన్ చేయకండి". No for "అక్క ఇంక ఫోన్ చేయదు", which is about someone else.',
    ),
)
