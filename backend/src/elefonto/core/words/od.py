"""Odia calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="ଏଲେଫୋଣ୍ଟୋ",
    before_message="ମୁଁ {name}, ଗୋଟିଏ AI। {user} ଆପଣଙ୍କ ପାଇଁ ଗୋଟିଏ ବାର୍ତ୍ତା ପଠାଇଛନ୍ତି। ଏବେ ତାହା {user}ଙ୍କ ସ୍ୱରର AI କପିରେ ଶୁଣିବେ।",
    opening=Opening(
        disclosure="ଏହା {user}ଙ୍କ AI ଆସିଷ୍ଟାଣ୍ଟ।",
        question="ଏବେ କଥା ହୋଇପାରିବ କି?",
        greeting="ନମସ୍କାର {person}।",
        greetings={
            Style.HAPPY: "ନମସ୍କାର {person}!",
            Style.EXPRESSIVE: "ଆରେ {person}, ନମସ୍କାର!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "କ୍ଷମା କରିବେ? ଏବେ କଥା ହୋଇପାରିବ କି?",
        Line.WHO_I_AM: "ମୁଁ {name}, ଗୋଟିଏ AI। {user} ନୁହେଁ। ଏବେ {user}ଙ୍କ ସହ କଥା ହୋଇପାରିବ କି?",
        Line.HOLD: "ବହୁତ ଭଲ! ଗୋଟିଏ ମିନିଟ୍, {user}ଙ୍କୁ ଡାକୁଛି।",
        Line.STILL_HOLDING: "ଆଉ ଟିକିଏ ରୁହନ୍ତୁ।",
        Line.HANDOVER: "ନିଅନ୍ତୁ, {user} ଲାଇନରେ ଅଛନ୍ତି।",
        Line.CHAT_OVER: "ଠିକ୍ ଅଛି, ନମସ୍କାର! କଥା ହୋଇ ଭଲ ଲାଗିଲା!",
        Line.ASK_TIME: "କିଛି ଅସୁବିଧା ନାହିଁ। କେବେ ଫୋନ୍ କରିବୁ?",
        Line.TIME_NOTED: "{user}ଙ୍କୁ ଜଣାଇଦେବି। ନମସ୍କାର!",
        Line.ANOTHER_TIME: "କିଛି ଅସୁବିଧା ନାହିଁ, ଆଉ କେବେ। ନମସ୍କାର!",
        Line.CANT_COME: "କ୍ଷମା କରିବେ, {user}ଙ୍କ ସହ ଏବେ କଥା ହୋଇପାରିବ ନାହିଁ। ଆଉ କେବେ। ନମସ୍କାର!",
        Line.WRONG_PERSON: "କ୍ଷମା କରିବେ, ଭୁଲ ନମ୍ବର। ନମସ୍କାର!",
        Line.STOP_CONFIRMED: "ଠିକ୍ ଅଛି, ଆଉ ଫୋନ୍ କରିବୁ ନାହିଁ। କ୍ଷମା କରିବେ। ନମସ୍କାର।",
        Line.EMERGENCY: "ଏହା ଏମର୍ଜେନ୍ସି ଭଳି ଲାଗୁଛି। ଏବେ ହିଁ ଏକ ଏକ ଦୁଇ ନମ୍ବରକୁ ଫୋନ୍ କରନ୍ତୁ। ଏକ, ଏକ, ଦୁଇ। ମୁଁ ଏହି ଫୋନ୍ ରଖୁଛି, ଆଉ {user}ଙ୍କୁ ଖବର ଦେଉଛି।",
        Line.STILL_THERE: "ହେଲୋ? କଥା ଶୁଭୁଛି କି?",
        Line.GOODBYE: "ଏବେ ଫୋନ୍ ରଖୁଛି। ନମସ୍କାର!",
        Line.TECHNICAL: "କ୍ଷମା କରିବେ, ଲାଇନରେ ଅସୁବିଧା ହେଉଛି। ପରେ କଥା ହେବା। ନମସ୍କାର!",
        Line.TRANSLATING: (
            "ମୁଁ {name}, ଗୋଟିଏ AI। "
            "ମୁଁ ଏଠାରେ ରହି ଅନୁବାଦ କରିବି। "
            "ଆପଣ ଦୁହିଁଙ୍କ କଥା ଶୁଣିବି, କିନ୍ତୁ କିଛି ସେଭ୍ କରିବି ନାହିଁ। "
            "ମୋ ବିନା କଥା ହେବାକୁ ଚାହିଁଲେ, ବଟନ୍ ଦବାନ୍ତୁ।"
        ),
        Line.EMERGENCY_TOGETHER: "ଏହା ଏମର୍ଜେନ୍ସି ଭଳି ଲାଗୁଛି। ଏବେ ହିଁ ଏକ ଏକ ଦୁଇ ନମ୍ବରକୁ ଫୋନ୍ କରନ୍ତୁ। ଏକ, ଏକ, ଦୁଇ। {user} ଏବେ ବି ଆପଣଙ୍କ ସହ ଲାଇନରେ ଅଛନ୍ତି।",
        Line.STOPS_TRANSLATING: "ମୋତେ ଏବେ ଅନୁବାଦ ବନ୍ଦ କରିବାକୁ ପଡ଼ିବ। ଆପଣ ଦୁହେଁ କଥା ହେଉଥାନ୍ତୁ।",
        Line.SAY_AGAIN: "କ୍ଷମା କରିବେ, ମୁଁ ଏହାର ଅନୁବାଦ କରିପାରିଲି ନାହିଁ। ଆଉ ଥରେ କୁହନ୍ତୁ।",
        Line.CANT_ANSWER: "ମୁଁ {name}, ଗୋଟିଏ AI। {user} ଏବେ ଫୋନ୍ ଉଠାଇପାରୁନାହାନ୍ତି।",
        Line.LEAVE_MESSAGE: "କ'ଣ ଜଣାଇବି, ନା ଟିକେ ଗପ କରିବା?",
    },
    intro=Intro(
        start="{user} ଏବେ ବ୍ୟସ୍ତ ଅଛନ୍ତି। ମୁଁ {name}, ଗୋଟିଏ AI।",
        tells="ଆପଣଙ୍କ ବାର୍ତ୍ତା ପହଞ୍ଚାଇଦେବି।",
        writes="ଆମ କଥା {user}ଙ୍କ ପାଇଁ ଲେଖି ରଖିବି।",
        question="ଆଜି ଦିନଟା କେମିତି କଟିଲା?",
    ),
    chat=Chat(
        language="Odia",
        style="Simple, warm, everyday spoken Odia in Odia script, never Hindi or Bengali. Keep English words they use, in Latin script.",
        address='Address them respectfully as "ଆପଣ", with verbs to match, never ତୁ or ତୁମେ. Call them {person}, never ବୋଉ, ବାପା or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="ଆଚ୍ଛା! ତା'ପରେ?",
        not_an_assistant="ମୁଁ ଖାଲି ଗପ କରେ! ମ୍ୟାଗି ଆପଣଙ୍କୁ ପିଲାଦିନରୁ ଭଲ ଲାଗେ କି?",
        keeps_a_secret="ଠିକ୍ ଅଛି, କହିବି ନାହିଁ। ଆପଣଙ୍କ ଭଉଣୀ କେତେ ଦିନ ରହିବେ?",
    ),
    notes=Notes(
        translate="translated into plain English, never Odia in Latin letters",
        days=' "ଆସନ୍ତାକାଲି", or "କାଲି" with a future verb, is tomorrow. "ଗତକାଲି", or "କାଲି" with a past verb, is yesterday.',
        hours='ସକାଳ is 10, ଦ୍ୱିପହର is 14, ସନ୍ଧ୍ୟା is 18 and ରାତି is 19. Hours without "ସକାଳ" are usually PM: "ସାତଟା" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="ଆଉ, ଯେ, ତେଣୁ, କାରଣ, ମାନେ",
        mood="ମନ, ମୁଡ୍, ମନ ଖରାପ, କେମିତି ଅଛି",
        listening="ହଁ, ଆଚ୍ଛା, ହୁଁ, ଠିକ୍ ଅଛି, ଠିକ୍ କଥା",
        stop=' Yes for "ଏ ଫୋନ୍ ବନ୍ଦ କରନ୍ତୁ" or "ଆଉ ଫୋନ୍ କରନ୍ତୁ ନାହିଁ". No for "ଭଉଣୀ ଆଉ ଫୋନ୍ କରିବନି", which is about someone else.',
    ),
)
