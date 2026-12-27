"""Malayalam calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="എലെഫോന്റോ",
    before_message="ഞാൻ {name}, ഒരു AI ആണ്. {user} നിങ്ങൾക്ക് ഒരു സന്ദേശം അയച്ചിട്ടുണ്ട്. ഇനി അത് {user}-ന്റെ ശബ്ദത്തിന്റെ AI പകർപ്പിൽ കേൾക്കാം.",
    opening=Opening(
        disclosure="ഇത് {user}-ന്റെ AI അസിസ്റ്റന്റ് ആണ്.",
        question="ഇപ്പോൾ സംസാരിക്കാമോ?",
        greeting="നമസ്കാരം {person}.",
        greetings={
            Style.HAPPY: "നമസ്കാരം {person}!",
            Style.EXPRESSIVE: "ആഹാ {person}, നമസ്കാരം!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "ക്ഷമിക്കണം? ഇപ്പോൾ സംസാരിക്കാമോ?",
        Line.WHO_I_AM: "ഞാൻ {name}, ഒരു AI ആണ്. {user} അല്ല. ഇപ്പോൾ {user}-നോട് സംസാരിക്കാമോ?",
        Line.HOLD: "വളരെ സന്തോഷം! ഒരു മിനിറ്റ്, {user}-നെ വിളിക്കാം.",
        Line.STILL_HOLDING: "ഒരു നിമിഷം കൂടി.",
        Line.HANDOVER: "ഇതാ, {user} ലൈനിലുണ്ട്.",
        Line.CHAT_OVER: "ശരി, നമസ്കാരം! സംസാരിച്ചതിൽ സന്തോഷം!",
        Line.ASK_TIME: "സാരമില്ല. എപ്പോൾ വിളിക്കണം?",
        Line.TIME_NOTED: "{user}-നോട് പറയാം. നമസ്കാരം!",
        Line.ANOTHER_TIME: "സാരമില്ല, പിന്നെ സംസാരിക്കാം. നമസ്കാരം!",
        Line.CANT_COME: "ക്ഷമിക്കണം, {user}-നോട് ഇപ്പോൾ സംസാരിക്കാൻ പറ്റില്ല. പിന്നെ സംസാരിക്കാം. നമസ്കാരം!",
        Line.WRONG_PERSON: "ക്ഷമിക്കണം, റോങ് നമ്പർ. നമസ്കാരം!",
        Line.STOP_CONFIRMED: "ശരി, ഇനി വിളിക്കില്ല. ക്ഷമിക്കണം. നമസ്കാരം.",
        Line.EMERGENCY: "ഇത് എമർജൻസി ആണെന്ന് തോന്നുന്നു. ഇപ്പോൾത്തന്നെ ഒന്ന് ഒന്ന് രണ്ടിലേക്ക് വിളിക്കൂ. ഒന്ന്, ഒന്ന്, രണ്ട്. ഞാൻ ഈ ഫോൺ വെക്കുകയാണ്, {user}-നെ ഉടനെ അറിയിക്കുകയാണ്.",
        Line.STILL_THERE: "ഹലോ? കേൾക്കാമോ?",
        Line.GOODBYE: "ഫോൺ വെക്കുകയാണ്. നമസ്കാരം!",
        Line.TECHNICAL: "ക്ഷമിക്കണം, ലൈനിൽ തകരാറുണ്ട്. പിന്നെ സംസാരിക്കാം. നമസ്കാരം!",
        Line.TRANSLATING: (
            "ഞാൻ {name}, ഒരു AI ആണ്. "
            "ഞാൻ ഇവിടെ നിന്ന് വിവർത്തനം ചെയ്യാം. "
            "നിങ്ങൾ രണ്ടുപേരും പറയുന്നത് കേൾക്കും, പക്ഷേ ഒന്നും സേവ് ചെയ്യില്ല. "
            "ഞാനില്ലാതെ സംസാരിക്കണമെങ്കിൽ, ബട്ടൺ അമർത്തൂ."
        ),
        Line.EMERGENCY_TOGETHER: "ഇത് എമർജൻസി ആണെന്ന് തോന്നുന്നു. ഇപ്പോൾത്തന്നെ ഒന്ന് ഒന്ന് രണ്ടിലേക്ക് വിളിക്കൂ. ഒന്ന്, ഒന്ന്, രണ്ട്. {user} ഇപ്പോഴും നിങ്ങളുടെ കൂടെ ലൈനിലുണ്ട്.",
        Line.STOPS_TRANSLATING: "എനിക്ക് ഇപ്പോൾ വിവർത്തനം നിർത്തണം. നിങ്ങൾ രണ്ടുപേരും സംസാരം തുടരൂ.",
        Line.SAY_AGAIN: "ക്ഷമിക്കണം, എനിക്ക് ഇത് വിവർത്തനം ചെയ്യാൻ കഴിഞ്ഞില്ല. ഒന്നുകൂടി പറയൂ.",
        Line.CANT_ANSWER: "ഞാൻ {name}, ഒരു AI ആണ്. {user}-ന് ഇപ്പോൾ ഫോൺ എടുക്കാൻ പറ്റുന്നില്ല.",
        Line.LEAVE_MESSAGE: "എന്താ പറയേണ്ടത്, അതോ വെറുതെ സംസാരിക്കാമോ?",
    },
    intro=Intro(
        start="{user} ഇപ്പോൾ തിരക്കിലാണ്. ഞാൻ {name}, ഒരു AI ആണ്.",
        tells="നിങ്ങളുടെ സന്ദേശം അറിയിക്കാം.",
        writes="നമ്മുടെ സംസാരം {user}-ന് വേണ്ടി എഴുതിവെക്കാം.",
        question="ഇന്നത്തെ ദിവസം എങ്ങനെയുണ്ടായിരുന്നു?",
    ),
    chat=Chat(
        language="Malayalam",
        style="Simple, warm, everyday spoken Malayalam in Malayalam script, never formal written Malayalam. Keep English words they use, in Latin script.",
        address='Address them respectfully as "നിങ്ങൾ", never നീ. Call them {person}, never അമ്മ, അച്ഛൻ or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="ആണോ! എന്നിട്ട്?",
        not_an_assistant="ഞാൻ വെറുതെ വർത്തമാനം പറയാനാണ്! മാഗി നിങ്ങൾക്ക് ചെറുപ്പം മുതലേ ഇഷ്ടമാണോ?",
        keeps_a_secret="ശരി, പറയില്ല. നിങ്ങളുടെ ചേച്ചി എത്ര ദിവസം ഉണ്ടാകും?",
    ),
    notes=Notes(
        translate="translated into plain English, never Malayalam in Latin letters",
        days=' "നാളെ" is tomorrow and "ഇന്നലെ" is yesterday.',
        hours='രാവിലെ is 10, ഉച്ച is 14, വൈകുന്നേരം is 18 and രാത്രി is 19. Hours without "രാവിലെ" are usually PM: "ഏഴ് മണിക്ക്" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="പിന്നെ, എന്ന്, അതുകൊണ്ട്, കാരണം, അതായത്",
        mood="മനസ്സ്, മൂഡ്, വിഷമം, എങ്ങനെയുണ്ട്",
        listening="അതെ, ശരി, ഉം, ഓക്കേ, അതേയതെ",
        stop=' Yes for "ഈ ഫോൺ വിളി നിർത്തൂ" or "ഇനി വിളിക്കരുത്". No for "ചേച്ചി ഇനി വിളിക്കില്ല", which is about someone else.',
    ),
)
