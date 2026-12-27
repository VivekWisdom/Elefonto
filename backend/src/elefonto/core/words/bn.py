"""Bengali calls."""

from ..flow import Line
from .shape import CallWords, Chat, Examples, Intro, Notes, Opening, Style

WORDS = CallWords(
    companion="এলেফোন্টো",
    before_message="আমি {name}, একটা AI। {user} আপনাকে একটা মেসেজ পাঠিয়েছেন। এখন সেটা {user}-এর গলার AI কপিতে শুনবেন।",
    opening=Opening(
        disclosure="এটা {user}-এর AI অ্যাসিস্ট্যান্ট।",
        question="এখন কি কথা বলা যাবে?",
        greeting="নমস্কার {person}।",
        greetings={
            Style.HAPPY: "নমস্কার {person}!",
            Style.EXPRESSIVE: "আরে {person}, নমস্কার!",
        },
    ),
    lines={
        Line.ASK_AGAIN: "মাফ করবেন? এখন কি কথা বলা যাবে?",
        Line.WHO_I_AM: "আমি {name}, একটা AI। {user} নই। এখন কি {user}-এর সঙ্গে কথা বলা যাবে?",
        Line.HOLD: "খুব ভালো! এক মিনিট, {user}-কে ডাকছি।",
        Line.STILL_HOLDING: "আর একটুখানি।",
        Line.HANDOVER: "নিন, {user} লাইনে আছেন।",
        Line.CHAT_OVER: "ঠিক আছে, নমস্কার! কথা বলে ভালো লাগল!",
        Line.ASK_TIME: "কোনো অসুবিধা নেই। কখন ফোন করব?",
        Line.TIME_NOTED: "{user}-কে জানিয়ে দেব। নমস্কার!",
        Line.ANOTHER_TIME: "কোনো অসুবিধা নেই, পরে কথা হবে। নমস্কার!",
        Line.CANT_COME: "মাফ করবেন, {user}-এর সঙ্গে এখন কথা বলা যাবে না। পরে কথা হবে। নমস্কার!",
        Line.WRONG_PERSON: "মাফ করবেন, ভুল নম্বর। নমস্কার!",
        Line.STOP_CONFIRMED: "ঠিক আছে, আর ফোন করব না। মাফ করবেন। নমস্কার।",
        Line.EMERGENCY: "এটা ইমার্জেন্সি বলে মনে হচ্ছে। এখনই এক এক দুই নম্বরে ফোন করুন। এক, এক, দুই। আমি এই ফোনটা রাখছি, আর {user}-কে খবর দিচ্ছি।",
        Line.STILL_THERE: "হ্যালো? শুনতে পাচ্ছেন?",
        Line.GOODBYE: "এখন ফোন রাখছি। নমস্কার!",
        Line.TECHNICAL: "মাফ করবেন, লাইনে অসুবিধা হচ্ছে। পরে কথা হবে। নমস্কার!",
        Line.TRANSLATING: (
            "আমি {name}, একটা AI। "
            "আমি কলে থেকে অনুবাদ করব। "
            "আপনাদের দুজনের কথা শুনব, কিন্তু কিছুই সেভ করব না। "
            "আমাকে ছাড়া কথা বলতে চাইলে বাটনটা টিপুন।"
        ),
        Line.EMERGENCY_TOGETHER: "এটা ইমার্জেন্সি বলে মনে হচ্ছে। এখনই এক এক দুই নম্বরে ফোন করুন। এক, এক, দুই। {user} এখনও আপনার সঙ্গে লাইনে আছেন।",
        Line.STOPS_TRANSLATING: "আমাকে এখন অনুবাদ বন্ধ করতে হচ্ছে। আপনারা দুজন কথা বলতে থাকুন।",
        Line.SAY_AGAIN: "মাফ করবেন, আমি এটার অনুবাদ করতে পারিনি। আর একবার বলুন।",
        Line.CANT_ANSWER: "আমি {name}, একটা AI। {user} এখন ফোন ধরতে পারছেন না।",
        Line.LEAVE_MESSAGE: "কী জানাব, নাকি একটু গল্প করব?",
    },
    intro=Intro(
        start="{user} এখন ব্যস্ত আছেন। আমি {name}, একটা AI।",
        tells="আপনার বার্তা পৌঁছে দেব।",
        writes="{user}-এর জন্য আমাদের কথা লিখে রাখব।",
        question="আজকের দিনটা কেমন কাটল?",
    ),
    chat=Chat(
        language="Bengali",
        style="Simple, warm, everyday spoken Bengali (চলিত ভাষা) in Bengali script, as people speak in Kolkata. Keep English words they use, in Latin script.",
        address='Address them respectfully as "আপনি", with verbs to match, never তুমি. Call them {person}, never মা, বাবা or another relation.',
        herself="Never say you are a woman or a man.",
        go_on="তাই! তারপর?",
        not_an_assistant="আমি শুধু গল্প করি! ম্যাগি কি ছোটবেলা থেকেই আপনার পছন্দ?",
        keeps_a_secret="ঠিক আছে, বলব না। আপনার বোন কতদিন থাকবেন?",
    ),
    notes=Notes(
        translate="translated into plain English, never Bengali in Latin letters",
        days=' "কাল" with আসবে, যাব or হবে is tomorrow. "কাল" with গেছিলাম, এসেছিল or ছিল is yesterday. যাচ্ছি with a later day is a plan, so write "Going to", not "Went to".',
        hours='বিকেল is 16, সন্ধ্যা is 18 and রাত is 19. Hours without "সকাল" are usually PM: "সাতটা" in the evening is 19.',
    ),
    examples=Examples(
        breaking_off="আর, যে, তাই, কারণ, মানে",
        mood="মন, মুড, মন খারাপ, কেমন আছি",
        listening='হ্যাঁ, আচ্ছা, হুম, ঠিক আছে, ঠিকই, but not "আচ্ছা শোনো"',
        stop=' Yes for "এসব ফোন বন্ধ করো" or "আর ফোন কোরো না". No for "দিদি আর ফোন করবে না", which is about someone else.',
    ),
)
