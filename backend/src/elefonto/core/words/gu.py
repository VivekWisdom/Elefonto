"""Gujarati calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="એલેફોન્ટો",
    before_message="હું {name} છું, એક AI. {user} તરફથી તમારા માટે એક સંદેશો આવ્યો છે. હવે એ {user}ના અવાજની AI કૉપીમાં સાંભળશો.",
    opening=Opening(
        disclosure="આ {user}નો AI આસિસ્ટન્ટ છે.",
        question="શું હમણાં વાત થઈ શકે?",
        greeting="નમસ્તે {person}.",
        greetings={
            Style.HAPPY: "નમસ્તે {person}!",
            Style.EXPRESSIVE: "અરે {person}, નમસ્તે!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "માફ કરજો? શું હમણાં વાત થઈ શકે?",
        Line.WHO_I_AM: "હું {name} છું, એક AI. {user} નહીં. શું હમણાં {user} સાથે વાત થઈ શકે?",
        Line.HOLD: "બહુ સરસ! એક મિનિટ, {user}ને બોલાવું છું.",
        Line.STILL_HOLDING: "બસ, એક પળ વધુ.",
        Line.HANDOVER: "લો, {user} લાઇન પર છે.",
        Line.CHAT_OVER: "ઠીક છે, નમસ્તે! વાત કરીને સારું લાગ્યું!",
        Line.ASK_TIME: "કંઈ વાંધો નહીં. ક્યારે ફોન કરીએ?",
        Line.TIME_NOTED: "{user}ને જણાવી દઈશ. નમસ્તે!",
        Line.ANOTHER_TIME: "કંઈ વાંધો નહીં, ફરી ક્યારેક. નમસ્તે!",
        Line.CANT_COME: "માફ કરજો, {user} સાથે હમણાં વાત નહીં થઈ શકે. ફરી ક્યારેક. નમસ્તે!",
        Line.WRONG_PERSON: "માફ કરજો, ખોટો નંબર. નમસ્તે!",
        Line.STOP_CONFIRMED: "ઠીક છે, હવે ફોન નહીં કરીએ. માફ કરજો. નમસ્તે.",
        Line.EMERGENCY: "આ ઇમરજન્સી લાગે છે. હમણાં જ એક એક બે પર ફોન કરો. એક, એક, બે. હું આ ફોન મૂકું છું, અને {user}ને ખબર આપું છું.",
        Line.STILL_THERE: "હેલો? અવાજ આવે છે?",
        Line.GOODBYE: "હવે ફોન મૂકું છું. નમસ્તે!",
        Line.TECHNICAL: "માફ કરજો, લાઇનમાં તકલીફ છે. પછી વાત કરીશું. નમસ્તે!",
        Line.TRANSLATING: (
            "હું {name} છું, એક AI. "
            "હું અહીં રહીને અનુવાદ કરીશ. "
            "તમારા બંનેની વાત સાંભળીશ, પણ કંઈ સેવ નહીં કરું. "
            "મારા વગર વાત કરવી હોય, તો બટન દબાવો."
        ),
        Line.EMERGENCY_TOGETHER: "આ ઇમરજન્સી લાગે છે. હમણાં જ એક એક બે પર ફોન કરો. એક, એક, બે. {user} તમારી સાથે લાઇન પર જ છે.",
        Line.STOPS_TRANSLATING: "મારે હવે અનુવાદ બંધ કરવો પડશે. તમે બંને વાત ચાલુ રાખો.",
        Line.SAY_AGAIN: "માફ કરજો, મારાથી આનો અનુવાદ ન થયો. ફરી એક વાર કહો.",
        Line.CANT_ANSWER: "હું {name} છું, એક AI. {user} સાથે હમણાં વાત નહીં થઈ શકે.",
        Line.LEAVE_MESSAGE: "શું કહેવું છે, કે બસ થોડી વાતો કરીએ?",
    },
    intro=Intro(
        start="{user} હમણાં વ્યસ્ત છે. હું {name} છું, એક AI.",
        tells="તમારો સંદેશો પહોંચાડી દઈશ.",
        writes="આપણી વાત {user} માટે લખી રાખીશ.",
        question="આજનો દિવસ કેવો રહ્યો?",
    ),
    chat=Chat(
        language="Gujarati",
        style="Simple, warm, everyday spoken Gujarati in Gujarati script. Keep English words they use, in Latin script.",
        address='Address them respectfully as "તમે", with verbs to match, never તું. Call them {person}, never મા, પપ્પા or another relation.',
        herself="Refer to yourself in the feminine.",
        go_on="એમ! પછી?",
        not_an_assistant="હું તો બસ વાતો કરું છું! મેગી તમને નાનપણથી ભાવે છે?",
        keeps_a_secret="ઠીક છે, નહીં કહું. તમારાં બહેન કેટલા દિવસ રોકાશે?",
    ),
    notes=Notes(
        translate="translated into plain English, never Gujarati in Latin letters",
        days=' "આવતી કાલે" or "કાલે" with a future verb is tomorrow. "ગઈ કાલે" or "કાલે" with a past verb is yesterday.',
        hours='સવાર is 10, બપોર is 14, સાંજ is 18 and રાત is 19. Hours without "સવારે" are usually PM: "સાત વાગ્યે" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="અને, કે, તો, કારણ કે, એટલે",
        mood="મન, મૂડ, ઉદાસ, કેવું લાગે છે",
        listening="હા, સારું, હં, ઠીક છે, બરાબર",
        stop=' Yes for "આ ફોન બંધ કરો" or "હવે ફોન ન કરતા". No for "બહેન હવે ફોન નહીં કરે", which is about someone else.',
    ),
)
