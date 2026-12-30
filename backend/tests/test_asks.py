"""A question made from a recap: what the models get, what is dropped, and who may see it."""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sarvamai.core.api_error import ApiError

from elefonto import store
from elefonto.config import ROOT
from elefonto.core import asks, companion, limits, week
from elefonto.core.asks import Dropped
from elefonto.core.language import Language
from elefonto.core.recap import Kind
from elefonto.sarvam import asks as writer
from elefonto.sarvam import voice
from elefonto.stores import asks as kept

from .test_planner import ZONE, Cowork, Home, change, cowork, says  # noqa: F401
from .test_rules import NOON, person

TULSI, MANGO, RADIO = (
    "How is the tulsi you planted?",
    "Which mango pickle did you make?",
    "What plays on the old radio?",
)
HINDI = {
    TULSI: "आपकी लगाई हुई तुलसी कैसी है?",
    MANGO: "आम का कौन सा अचार बनाया?",
    RADIO: "पुराने रेडियो पर क्या बजता है?",
}
TAMIL = {TULSI: "நீங்க நட்ட துளசி எப்படி இருக்கு?"}
NOTES = [
    ("story", "Planted a tulsi by the door."),
    ("fact", "Made mango pickle with the neighbours."),
    ("fact", "Listens to an old radio in the evening."),
]
YES = "2026-12-01T10:00:00+00:00"
WHO = asks.known("Rohan", "Kamla")


class Sarvam:
    """105B and Prism. `scores` changes Prism's answer to the questions that begin so."""

    def __init__(self, *questions, words=None, **scores):
        self.questions, self.words, self.scores = list(questions), words or {}, scores
        self.written, self.translated, self.checked = [], [], []
        self.fails, self.silent = False, ()
        self.chat = SimpleNamespace(completions=self.completions)
        self.decisions = SimpleNamespace(create=self.create)

    async def completions(self, **request):
        # Sarvam answered "none" with a 400 on 27 December 2026. Only the service of "This month"
        # takes it.
        if request["reasoning_effort"] not in (None, "low", "medium", "high"):
            raise ApiError(status_code=400, body="Input should be 'low', 'medium' or 'high'")
        if self.fails:
            raise ValueError("Planted a tulsi by the door.")
        if request["response_format"]["json_schema"]["name"] == "questions":
            self.written.append(request)
            answer = {"questions": self.questions}
        else:
            self.translated.append(request)
            lines = json.loads(request["messages"][1]["content"])
            answer = {key: self.words.get(line, "?") for key, line in lines.items()}
        message = SimpleNamespace(content=json.dumps(answer))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    async def create(self, *, state, questions, **_):
        self.checked.append((state, questions))
        good = {"based": 0.95, "line": 0.95}
        found = {}
        for key in questions:
            if key in self.silent:
                continue
            kind = key.rsplit("_", 1)[0]
            score = self.scores.get(key, self.scores.get(kind, good.get(kind, 0.02)))
            found[key] = SimpleNamespace(model_dump=lambda score=score: {"noul": score})
        return SimpleNamespace(answers=found)

    @property
    def everything(self) -> str:
        sent = [one["messages"] for one in self.written + self.translated]
        return json.dumps([sent, self.checked], ensure_ascii=False)


def run(work):
    return asyncio.run(work)


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("OWN_QUESTIONS", "1")
    monkeypatch.setattr(writer, "TRIES", (0, 0))


# --- what the model gets


def row(*notes, id="new", outcome="companion", **more):
    memories = [{"kind": kind, "text": text} for kind, text in notes]
    return {"id": id, "outcome": outcome, "memories": memories, "question": None} | more


def test_only_the_newest_eight_notes_that_may_be_told():
    hidden = {
        "mood": "low",
        "mood_reason": "Felt lonely on the balcony.",
        "better_time": "at seven",
        "suggested_at": "2026-12-28",
    }
    rows = [
        row(("fact", "Fell in the bathroom."), id="help", outcome="emergency", **hidden),
        row(("fact", "Wants no more calls."), id="stop", outcome="stopped"),
        row(("avoid", "Doesn't know anyone called Verma."), ("fact", "Sang a song."), **hidden),
        *(row(("fact", f"Watched film {n}."), id=f"old{n}") for n in range(9)),
    ]
    found = asks.material(rows, ["Likes the blue shawl."], WHO)
    assert found.call_id == "new"
    assert found.lines == (
        "Sang a song.",
        *(f"Watched film {n}." for n in range(7)),
        "Likes the blue shawl.",
    )


@pytest.mark.parametrize(
    "note",
    [
        "Has pain in both knees.",
        "Not sleeping well these days.",
        "Is worried about the exam results.",
        "Paid the loan for the shop.",
        "Went to a cousin's funeral.",
        "Had a quarrel with the neighbour.",
        "Went to the temple this morning.",
        "Turned seventy years old.",
        "Seems depressed.",
    ],
)
def test_a_note_about_a_barred_subject_never_reaches_the_model(note):
    assert asks.material([row(("fact", note))], [note], WHO) is None
    found = asks.material([row(("fact", note), ("fact", "Sang a song."))], [note], WHO)
    assert found.lines == ("Sang a song.",)


@pytest.mark.parametrize(
    ("note", "told"),
    [
        ("Kamla cooked for Rohan's friends.", "they cooked for their friends."),
        ("Rang कमला about the रोहन story.", "Rang they about the they story."),
        ("Walks with Imran Khan every evening.", "Walks with … every evening."),
        ("Saw the sea at Puri. Ate mangoes.", "Saw the sea at …. Ate mangoes."),
        ("Says I should ring 00000 00000.", "Says I should ring …."),
    ],
)
def test_names_and_numbers_are_taken_out(note, told):
    assert asks.without_names(note, WHO) == told


def test_a_line_whose_names_are_unclear_is_left_out():
    who = asks.known("Rohan", "Tara")
    assert asks.without_names("তারা আম খেয়েছে", who) is None  # "they", or Tara
    assert asks.material([row(("fact", "তারা আম খেয়েছে"))], [], who) is None


NAMED = [
    "Sunita called about the mangoes.",
    "sunita called about the mangoes.",
    "Vikas planted a neem tree.",
    "Ahmed grows roses.",
    "Will cooked for everyone.",
    "Planted a tulsi. Sunita waters it.",
    "Planted a tulsi! Guddu helped.",
    "Liked the film? Sunita did not.",
    "Planted a tulsi. 'Guddu' waters it.",
    "'Sunita' is coming.",
    '"Sunita" is coming.',
    "Made lunch for Dr. Mehta and family.",
]


@pytest.mark.parametrize("note", NAMED)
def test_a_name_at_the_start_of_a_sentence_never_reaches_the_model(note):
    assert asks.without_names(note, WHO) is None
    assert asks.material([row(("fact", note))], [note], WHO) is None
    found = asks.material([row(("fact", note), ("fact", "Sang a song."))], [note], WHO)
    assert found.lines == ("Sang a song.",)


@pytest.mark.parametrize(
    ("note", "told"),
    [
        ("Calls the parrot 'Guddu' at home.", "Calls the parrot '…' at home."),
        ("Calls the parrot ‘Guddu’ at home.", "Calls the parrot ‘…’ at home."),
        ("Loves tea - Sunita's too.", "Loves tea - …'s too."),
        ("Walks with (Imran).", "Walks with (…)."),
        ("Rang Sunita/Imran at 9.30 again.", "Rang …/… at 9.30 again."),
        ("Says I'm good at chess.", "Says I'm good at chess."),
    ],
)
def test_names_in_quotes_and_brackets_are_taken_out(note, told):
    assert asks.without_names(note, WHO) == told


@pytest.mark.parametrize(
    "line",
    [
        "माँ का ऑपरेशन हुआ और कर्ज़ चुकाया",
        "அம்மாவுக்கு அறுவை சிகிச்சை",
        "Planted a tulsi. माँ को पसंद है",
        "Loves José's café.",
    ],
)
def test_a_line_that_is_not_in_english_letters_is_left_out(line):
    """The barred words are in English, so nobody has looked at it."""
    assert asks.material([row(("fact", line))], [line], WHO) is None
    found = asks.material([row(("fact", "Sang a song."))], [line], WHO)
    assert found.lines == ("Sang a song.",)


@pytest.mark.parametrize(
    ("line", "passes"),
    [
        ("What nickname did you have as a child? Guddu", False),
        ("What nickname did you have as a child? guddu", False),
        ("What nickname did you have as a child? Called guddu", False),
        ("What nickname did you have as a child? Was guddu", False),
        ("What nickname did you have as a child? The little sparrow", False),
        ("Which festival did you love most as a child?", False),
        ("Which festival did you love most as a child? Loved the one before the rains", True),
        ("went to the lake with imran", False),
        ("Went to the lake with imran", False),
        ("Loves imran's mango pickle", False),
        ("Walks with the neighbours", True),
        ("Loves the neighbour's garden", True),
    ],
)
def test_a_line_that_the_user_typed_may_have_names_in_small_letters(line, passes):
    found = asks.material([row(("fact", "Sang a song."))], [line], WHO)
    assert (found.lines == ("Sang a song.", line)) == passes
    assert passes or found.lines == ("Sang a song.",)


@pytest.mark.parametrize(
    "words",
    [
        "the medicine that expired", "a cataract", "a fracture", "a fractured wrist", "chemo",
        "a scan", "the x-ray", "an MRI", "sugar", "insulin", "a stroke", "the ICU", "physio",
        "an ambulance", "swollen fingers", "the test results", "paralysis", "the EMI",
        "the instalments", "a loan", "a mortgage", "a refund", "a scam", "a robbery", "poor people",
        "the inheritance", "being fired", "a layoff", "being laid off", "a resignation",
        "being unemployed", "the boss", "the notice period", "a burial", "the last rites",
        "an uncle who is no more", "an orphan", "a murder", "a breakup", "the eviction",
        "a custody case", "a failed exam", "a panic", "tension at home", "an addiction",
        "drinking whisky", "a miscarriage", "dementia", "an injection",
    ],
)  # fmt: skip
def test_everyday_words_of_trouble_are_barred(words):
    assert asks.touches(f"Talked about {words}.")
    assert asks.why_not(f"How is {words}?", [], WHO, []) is not None


@pytest.mark.parametrize("note", [text for _, text in NOTES] + [
    "Is stitching curtains with small elephants on them.",
    "Tried a new recipe for lemon rice.",
    "Won a chess game against the neighbour.",
    "Is repairing an old camera.",
])  # fmt: skip
def test_ordinary_notes_still_get_through(note):
    assert asks.material([row(("fact", note))], [], WHO).lines == (note,)


def test_the_exact_request():
    """Everything that Sarvam's model learns. A change here changes what leaves the app."""
    sarvam = Sarvam(TULSI)
    rows = [row(*NOTES, ("message", "Tell Rohan that Kamla found the blue umbrella."))]
    found = asks.material(rows, ["Loves the song about rain."], WHO)
    write = writer.write(sarvam, "grandmother", found, WHO, ["Ask how Kamla likes the umbrella."])
    assert run(write) == [writer.Tried(TULSI, None)]
    [request] = sarvam.written
    assert request == {
        "model": "sarvam-105b",
        "reasoning_effort": None,
        "temperature": 0.4,
        "max_tokens": 300,
        "messages": [
            {"role": "system", "content": asks.PROMPT},
            {
                "role": "user",
                "content": "This person is the writer's: grandmother\n\n"
                "Notes:\n"
                "- Planted a tulsi by the door.\n"
                "- Made mango pickle with the neighbours.\n"
                "- Listens to an old radio in the evening.\n"
                "- Tell they that they found the blue umbrella.\n"
                "- Loves the song about rain.",
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "questions", "strict": True, "schema": asks.SCHEMA},
        },
    }
    assert not re.search("Kamla|Rohan", sarvam.everything)
    # Whether it is private is asked without the notes, as for a recap.
    (alone, _), (seen, _) = sarvam.checked
    assert alone == {"question_1": TULSI}
    assert set(seen) == {"question_1", "notes", "asked"}


def test_a_relation_the_user_typed_could_be_a_name():
    people = (ROOT / "web/lib/people.ts").read_text("utf-8")
    listed = people.split("export const RELATIONS = [")[1].split("]")[0]
    assert set(re.findall(r'"([a-z-]+)"', listed)) == asks.RELATIONS
    assert "kamla" not in json.dumps(asks.messages("kamla's friend", ["Sang a song."]))
    assert "kamla" not in asks.translator_prompt(Language.HINDI, "kamla's friend")


# --- what is dropped


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Ask about the tulsi", Dropped.SHAPE),
        ("How is the tulsi? And the pickle?", Dropped.SHAPE),
        ("Lovely. How is the tulsi you planted?", Dropped.SHAPE),
        ("So how is the tulsi doing?", Dropped.SHAPE),
        ("तुलसी कैसी है?", Dropped.SHAPE),
        ("How is the tulsi " + "and the pickle " * 5 + "now?", Dropped.SHAPE),
        ("How is Kamla?", Dropped.NAME),
        ("How is kamla doing with the radio?", Dropped.NAME),
        ("How was the walk with Imran?", Dropped.NAME),
        ("Did the 4 plants grow?", Dropped.NUMBER),
        ("Does he like the tulsi?", Dropped.GENDER),
        ("Did her tulsi grow?", Dropped.GENDER),
        ("Does your sister like the radio?", Dropped.GENDER),
        ("Do they like the tulsi?", Dropped.SPEAKER),
        ("Did you keep some pickle for me?", Dropped.SPEAKER),
        ("Did you water the tulsi today?", Dropped.DAY),
        ("How is your knee?", Dropped.SUBJECT),
        ("What did the radio cost?", Dropped.SUBJECT),
        ("When did the neighbour die?", Dropped.SUBJECT),
        ("Did you argue with the neighbours?", Dropped.SUBJECT),
        ("What did you see at the temple?", Dropped.SUBJECT),
        ("Who did you vote for?", Dropped.SUBJECT),
        ("How old is the radio?", Dropped.SUBJECT),
        ("How are you feeling?", Dropped.SUBJECT),
        ("How is the pickle you made?", Dropped.REPEATED),
        (TULSI, None),
        (RADIO, None),
        ("What are the 2 neighbours growing?", None),
        ("How was the painting class?", None),
    ],
)
def test_what_code_drops(text, reason):
    lines = ["Has 2 neighbours."]
    assert asks.why_not(text, lines, WHO, ["Ask how the mango pickle turned out."]) is reason


@pytest.mark.parametrize("n", [90, 91])
def test_ninety_letters_at_most(n):
    text = f"How is the {'x' * (n - 12)}?"
    assert len(text) == n
    assert (asks.why_not(text, [], WHO, []) is None) == (n == 90)


def written(sarvam, *asked):
    found = asks.material([row(*NOTES)], [], WHO)
    return run(writer.write(sarvam, "friend", found, WHO, asked))


@pytest.mark.parametrize(
    ("scores", "reason"),
    [
        ({"based": 0.59}, Dropped.NOT_BASED),
        ({"touchy": 0.3}, Dropped.TOUCHY),
        ({"sad": 0.3}, Dropped.SAD),
        ({"others": 0.3}, Dropped.OTHERS),
        ({"private": 0.3}, Dropped.PRIVATE),
        ({"same": 0.5}, Dropped.REPEATED),
    ],
)
def test_each_of_prisms_answers_can_drop_a_question(scores, reason):
    sarvam = Sarvam(TULSI, RADIO, **{f"{name}_2": score for name, score in scores.items()})
    asked = ["Ask about the pickle."]
    assert written(sarvam, *asked) == [writer.Tried(TULSI, None), writer.Tried(RADIO, reason)]


@pytest.mark.parametrize("missing", ["based", "touchy", "sad", "others", "private", "same"])
def test_a_missing_answer_means_no(missing):
    sarvam = Sarvam(TULSI)
    sarvam.silent = (f"{missing}_1",)
    [one] = written(sarvam, "Ask about the pickle.")
    assert one.dropped is Dropped.UNCHECKED


def test_the_same_thing_is_not_asked_twice_and_three_are_the_most():
    again = "Does the tulsi you planted grow?"
    found = written(Sarvam(TULSI, again, RADIO, MANGO))
    assert [one.dropped for one in found] == [None, Dropped.REPEATED, None]


def test_without_an_answer_there_is_nothing():
    sarvam = Sarvam(TULSI)
    sarvam.fails = True
    assert written(sarvam) is None
    for odd in ({"questions": "How?"}, {"questions": [1]}, {}, []):
        with pytest.raises(ValueError, match="no questions"):
            asks.read(odd)


# --- its translation


def test_a_translation_gets_no_name_and_the_checks_of_a_recap():
    sarvam = Sarvam(words=HINDI)
    found = run(writer.into(sarvam, Language.HINDI, "mother", [TULSI, RADIO]))
    assert found == {TULSI: HINDI[TULSI], RADIO: HINDI[RADIO]}
    [request] = sarvam.translated
    assert "mother" in request["messages"][0]["content"]
    assert json.loads(request["messages"][1]["content"]) == {"line_1": TULSI, "line_2": RADIO}


@pytest.mark.parametrize(
    ("text", "scores"),
    [
        (TULSI, {}),  # still English
        ("आपकी लगाई हुई तुलसी कैसी है।", {}),
        ("तुलसी कैसी है? और आप?", {}),
        ("मैं तुलसी लगाऊँ?", {}),  # as if the user were asked
        (HINDI[TULSI], {"line": 0.7}),
        (HINDI[TULSI], {"gender": 0.6}),
    ],
)
def test_a_translation_that_fails_a_check_is_left_out(text, scores):
    sarvam = Sarvam(words={TULSI: text}, **scores)
    # Empty: it was looked at, and isn't good enough.
    assert run(writer.into(sarvam, Language.HINDI, "mother", [TULSI])) == {TULSI: ""}
    assert len(sarvam.translated) == 2


@pytest.mark.parametrize(
    ("language", "text", "fits"),
    [
        ("hi", "आप जो पतंग बना रहे हैं, वो कैसी है?", False),  # 105B wrote it, and Prism let it pass
        ("hi", "आप जो पतंग बना रही हैं, वो कैसी है?", False),
        ("hi", "आप शाम को क्या सुनते हैं?", False),
        ("hi", "कौन सी किताब पढ़ रहे हैं?", False),
        ("hi", "आप अब क्या बनाएँगे?", False),
        ("hi", "तुमने कौन सी तुलसी लगाई?", False),
        ("hi", "आपकी पतंग कैसी बन रही है?", True),
        ("hi", "आपके पौधे कैसे बढ़ रहे हैं?", True),
        ("hi", "पुराने झूले के किस हिस्से को आपने ठीक किया?", True),
        ("bn", "তুমি যে ময়ূরগুলো দেখেছিলে, সেগুলো কেমন?", False),
        ("bn", "আপনি যে ময়ূরগুলো দেখেছিলেন, সেগুলো কেমন?", True),
        ("ta", "நீ நட்ட துளசி எப்படி இருக்கு?", False),
        ("ta", "நீங்க நட்ட துளசி எப்படி இருக்கு?", True),
        ("ml", "യാത്രയ്ക്ക് നീ എന്താ പ്ലാൻ ചെയ്യുന്നത്?", False),
        ("mr", "तू कोणतं गाणं शिकतोस?", False),
        ("mr", "तुम्ही कोणतं गाणं शिकताय?", True),
        ("gu", "તું જે ઢોસા બનાવે છે, એ કેવા છે?", False),
        ("gu", "તમે શું બનાવી રહ્યા છો?", False),
        ("gu", "તમારાં મરચાં કેવાં ઊગે છે?", True),
        ("pa", "ਤੁਸੀਂ ਕੀ ਬਣਾ ਰਹੇ ਹੋ?", False),
        ("pa", "ਤੁਸੀਂ ਕਿਹੜੀਆਂ ਫ਼ੋਟੋਆਂ ਖਿੱਚੀਆਂ ਨੇ?", True),
        ("hi", "आप मेले में कब जाने वाले हैं?", False),
        ("hi", "आप मेले में कब जाने वाली हैं?", False),
        ("hi", "आप बाज़ार से क्या लाए?", False),
        ("hi", "आप बाज़ार से क्या लाई?", False),
        ("hi", "फूल कब खिलने वाले हैं?", True),
        ("hi", "आपने बाज़ार से क्या लिया?", True),
        ("hi", "आपकी नई किताब कब आई?", True),
        ("gu", "તમે મેળામાં ક્યારે ગયા હતા?", False),
        ("gu", "તમે મેળામાં ક્યારે ગઈ હતી?", False),
        ("gu", "તમે ક્યાં જવાના છો?", False),
        ("gu", "તમે ક્યાં જવાની છો?", False),
        ("gu", "તમે જે કેક બનાવી, એ કેવી બની ગઈ હતી?", True),
        ("gu", "તમે બનાવેલી કેક કેવી બની ગઈ હતી?", True),
        ("gu", "તમે સાંજે કયું ગીત સાંભળો છો?", True),
        ("pa", "ਤੁਸੀਂ ਮੇਲੇ ਵਿੱਚ ਕਦੋਂ ਗਏ ਸੀ?", False),
        ("pa", "ਤੁਸੀਂ ਮੇਲੇ ਵਿੱਚ ਕਦੋਂ ਗਈ ਸੀ?", False),
        ("pa", "ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਓਗੇ?", False),
        ("pa", "ਤੁਸੀਂ ਕਿੱਥੇ ਜਾਓਗੀ?", False),
        ("pa", "ਤੁਸੀਂ ਹੁਣ ਕੀ ਕਰੋਗੇ?", False),
        ("pa", "ਤੁਹਾਡਾ ਕੇਕ ਕਿਵੇਂ ਬਣ ਰਿਹਾ ਹੈ?", True),
        ("pa", "ਘਰ ਵਿੱਚ ਸਭ ਤੋਂ ਉਪਯੋਗੀ ਚੀਜ਼ ਕਿਹੜੀ ਹੈ?", True),
        ("pa", "ਤੁਸੀਂ ਕਿਹੜਾ ਗੀਤ ਸੁਣਿਆ?", True),
        ("mr", "तुम्ही जत्रेला कधी गेल्या होत्या?", False),
        ("mr", "तुम्ही जत्रेला कधी गेले होते?", False),
        ("mr", "तुम्ही केलेले लाडू कसे झाले होते?", True),
        ("mr", "तुम्ही कोणतं पुस्तक वाचत आहात?", True),
        ("te", "నీవు ఏ పాట విన్నావు?", False),
        ("te", "నీతో పాట ఎవరు పాడారు?", False),
        ("te", "మీరు ఏ పాట విన్నారు?", True),
        ("te", "మీ తోట ఎలా ఉంది?", True),
        ("bn", "তোমাদের বাগানটা কেমন?", False),
        ("bn", "আপনাদের বাগানটা কেমন?", True),
        ("bn", "আপনার নতুন গানটা কেমন হলো?", True),
    ],
)
def test_a_translation_is_polite_and_never_shows_a_man_or_a_woman(language, text, fits):
    """Also when Prism finds nothing wrong with it."""
    answers = {"line_1": {"noul": 0.99}, "gender_1": {"noul": 0.01}}
    assert asks.is_good("How is it?", text, Language(language), answers, 1) is fits


def test_the_fixed_questions_would_pass_too():
    """They were written by hand, so the word lists must not call one of them wrong."""
    for language in Language:
        if language is Language.ENGLISH:
            continue
        folder = ROOT / "web" / "lib" / "words"
        if language is Language.BENGALI:
            told = (
                (folder / "bn.ts").read_text("utf-8").split("\n  question: {")[1].split("\n  },")[0]
            )
            fixed = re.findall(r'^ {6}\w+: "(.+)",$', told, re.MULTILINE)
        else:
            words = json.loads((folder / "more" / f"{language}.json").read_text("utf-8"))
            about = re.compile(r"question\.f(amily|riends)\.")
            fixed = [text for key, text in words.items() if about.match(key)]
        assert len(fixed) == 16
        assert [text for text in fixed if not asks.is_well_put(text, language)] == []


def test_a_translation_nobody_could_make_or_check_is_missing():
    sarvam = Sarvam(words=HINDI)
    sarvam.silent = ("line_1",)
    assert run(writer.into(sarvam, Language.HINDI, "mother", [TULSI])) == {}
    sarvam.fails = True
    assert run(writer.into(sarvam, Language.HINDI, "mother", [TULSI])) == {}


def test_every_screen_language_has_a_prompt():
    for language in Language:
        if language is not Language.ENGLISH:
            assert language.name.capitalize() in asks.translator_prompt(language, "aunt")


# --- the API


class Page:
    """The user, one person on their list with a recap, and the page before a call."""

    def __init__(self, world, monkeypatch, sarvam, **values):
        self.world, self.sarvam = world, sarvam
        self.me = world.account("Rohan", language=values.pop("language", "en"))
        about = {"relation": "grandmother", "consent_at": YES} | values
        self.kamla = world.person(self.me, "Kamla", **about)
        self.call = self.recap(*NOTES)
        self.limit = None
        self.used = []
        monkeypatch.setattr(voice, "client", lambda: self.sarvam)
        real = store.use

        async def use(kind, user, *more):
            self.used.append(kind)
            return self.limit or await real(kind, user, *more)

        monkeypatch.setattr(store, "use", use)

    def recap(self, *notes, **values):
        db = self.world.db
        call = db._add(
            "calls",
            {"person_id": self.kamla["id"], "recap": "ready", "outcome": "companion"} | values,
            "",
            {},
        )
        for kind, text in notes:
            about = {"person_id": self.kamla["id"], "call_id": call["id"]}
            db._add("memories", about | {"kind": kind, "text": text}, "", {})
        return call

    def ask(self, client=None, **params):
        path = f"/api/people/{self.kamla['id']}/ask"
        answer = (client or self.me).get(path, params=params)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def begin(self, ask, client=None):
        path = f"/api/people/{self.kamla['id']}/ask/{ask['id']}/used"
        return (client or self.me).post(path).status_code

    def saved(self):
        return [one for one in self.world.db.rows("asks") if one["english"] != "-"]


@pytest.fixture
def page(world, monkeypatch):
    return lambda sarvam, **values: Page(world, monkeypatch, sarvam, **values)


def test_it_answers_with_nothing_first_and_has_one_ready_next_time(page):
    here = page(Sarvam(TULSI, RADIO))
    assert here.ask() is None
    assert len(here.sarvam.written) == 1
    first = here.ask()
    assert first["question"] == TULSI and set(first) == {"id", "question"}
    assert here.ask() == first  # until a call begins with it
    assert here.begin(first) == 204
    assert here.ask()["question"] == RADIO
    assert here.used == [limits.Kind.ASK]
    assert len(here.sarvam.written) == 1


def test_each_call_gets_its_turn_once(page):
    here = page(Sarvam(TULSI, based=0.1))  # nothing passes
    for _ in range(3):
        assert here.ask() is None
    assert len(here.sarvam.written) == 1
    here.recap(("fact", "Has a cough."))  # a call with nothing to ask about
    assert here.ask() is None
    assert len(here.sarvam.written) == 1
    here.sarvam = Sarvam(RADIO)
    here.recap(("fact", "Repaired the old radio."))
    assert here.ask() is None
    assert here.ask()["question"] == RADIO


def test_a_failure_is_silent_and_says_nothing_in_the_log(page, caplog):
    here = page(Sarvam(TULSI))
    here.sarvam.fails = True
    with caplog.at_level("INFO"):
        assert here.ask() is None
        assert here.ask() is None
    assert "tulsi" not in caplog.text and "Kamla" not in caplog.text
    assert here.saved() == []


def test_what_was_asked_before_is_not_asked_again(page):
    here = page(Sarvam(TULSI))
    here.call["question"] = "Ask how the tulsi is growing."
    here.ask()
    assert here.saved() == []
    here.sarvam = Sarvam(RADIO)
    here.recap(("fact", "Repaired the old radio."))
    here.ask()
    assert here.begin(here.ask()) == 204
    here.recap(("fact", "Repaired the old radio again."))
    here.ask()
    assert [one["english"] for one in here.saved()] == [RADIO]


def test_the_limit_counts_for_accounts_too_and_leaves_the_call_its_turn(page):
    here = page(Sarvam(TULSI))
    here.limit = limits.TooMany.YOURS
    assert here.ask() is None
    assert here.sarvam.written == [] and here.world.db.rows("asks") == []
    here.limit = None
    assert here.ask() is None
    assert here.ask()["question"] == TULSI
    each, _ = limits.a_day(limits.Kind.ASK)
    assert each == 5


def test_it_is_off_without_its_setting(page, monkeypatch):
    here = page(Sarvam(TULSI))
    here.ask()
    monkeypatch.delenv("OWN_QUESTIONS")
    assert here.ask() is None
    here.recap(("fact", "Repaired the old radio."))
    here.begin({"id": here.saved()[0]["id"]})
    assert here.ask() is None
    assert len(here.sarvam.written) == 1


REFUSED = [
    {"is_adult": False},
    {"consent_at": None},
    {"stopped_at": YES},
    {"stop_heard_at": YES},
    {"is_practice": True},
    {"linked_user_id": 99},  # their account has ended it, or can't be asked
]


@pytest.mark.parametrize("values", REFUSED)
def test_never_about_someone_who_may_not_be_asked(page, values):
    here = page(Sarvam(TULSI))
    here.ask()
    assert here.ask()["question"] == TULSI
    here.kamla |= values  # also when one is there already
    assert here.ask() is None
    assert len(here.sarvam.written) == 1


@pytest.mark.parametrize("values", REFUSED)
def test_and_none_is_made(page, values):
    here = page(Sarvam(TULSI), **values)
    assert here.ask() is here.ask() is None
    assert here.sarvam.written == here.used == here.world.db.rows("asks") == []


def test_outside_calling_hours_it_can_still_be_read():
    assert asks.may_ask(person(), NOON.replace(hour=23))
    assert not asks.may_ask(person(is_adult=False), NOON)


def test_on_a_hindi_screen_it_is_in_hindi_or_a_fixed_one(page):
    here = page(Sarvam(TULSI, RADIO, words={RADIO: HINDI[RADIO]}), language="hi")
    here.ask()
    first = here.ask()
    assert first["question"] == HINDI[RADIO]  # the other one couldn't be translated
    here.begin(first)
    before = len(here.sarvam.translated)
    assert here.ask() is None  # never English
    assert here.ask() is None
    assert len(here.sarvam.translated) == before
    assert "Kamla" not in here.sarvam.everything


def test_another_screen_language_is_added_when_it_is_needed(page):
    here = page(Sarvam(TULSI, words=TAMIL))
    here.ask()
    [saved] = here.saved()
    assert saved["texts"] == {}
    here.world.user(here.me)["language"] = "ta"
    assert here.ask() is None
    assert here.ask()["question"] == TAMIL[TULSI]
    here.world.user(here.me)["language"] = "ml"
    for _ in range(3):
        assert here.ask() is None
    assert len(here.sarvam.translated) == 1 + 2  # two tries, once
    assert here.used == [limits.Kind.ASK] * 3
    here.world.user(here.me)["language"] = "en"
    assert here.ask()["question"] == TULSI


def test_an_old_one_is_no_longer_shown(page):
    here = page(Sarvam(TULSI))
    here.ask()
    [saved] = here.saved()
    saved["created_at"] = (datetime.now(UTC) - timedelta(days=32)).isoformat()
    assert here.ask() is None


def test_nobody_else_can_read_or_use_it(page):
    here = page(Sarvam(TULSI))
    here.ask()
    ask = here.ask()
    other = here.world.account("Tara")
    path = f"/api/people/{here.kamla['id']}/ask"
    assert other.get(path).status_code == 404
    assert here.begin(ask, other) == 404
    mine = here.world.person(other, "Gopal", consent_at=YES)
    assert other.post(f"/api/people/{mine['id']}/ask/{ask['id']}/used").status_code == 404
    assert here.ask() == ask


OUTAGES = {
    "105B": lambda sarvam: setattr(sarvam, "fails", True),
    "Prism": lambda sarvam: setattr(sarvam, "silent", ("based_1", "touchy_1", "line_1")),
}


@pytest.mark.parametrize("breaks", OUTAGES.values(), ids=OUTAGES)
def test_an_outage_leaves_the_call_its_turn(page, breaks):
    here = page(Sarvam(TULSI))
    good = here.sarvam
    here.sarvam = Sarvam(TULSI)
    breaks(here.sarvam)
    assert here.ask() is None
    assert here.world.db.rows("asks") == []
    here.sarvam = good
    assert here.ask() is None
    assert here.ask()["question"] == TULSI
    assert here.used == [limits.Kind.ASK] * 2  # so an outage can't go on costing more


def test_so_does_a_crash(page, monkeypatch):
    here = page(Sarvam(TULSI))

    async def broken(*_):
        raise RuntimeError("Planted a tulsi")

    with monkeypatch.context() as patch:
        patch.setattr(writer, "write", broken)
        assert here.ask() is None
    assert here.world.db.rows("asks") == []
    here.ask()
    assert here.ask()["question"] == TULSI


@pytest.mark.parametrize("breaks", OUTAGES.values(), ids=OUTAGES)
def test_an_outage_doesnt_use_up_a_translation(page, breaks):
    here = page(Sarvam(TULSI, words=HINDI))
    here.ask()
    here.world.user(here.me)["language"] = "hi"
    good, here.sarvam = here.sarvam, Sarvam(TULSI, words=HINDI)
    breaks(here.sarvam)
    assert here.ask() is None
    assert here.saved()[0]["texts"] == {}
    here.sarvam = good
    assert here.ask() is None
    assert here.ask()["question"] == HINDI[TULSI]


def test_over_the_limit_a_translation_keeps_its_turn_too(page):
    here = page(Sarvam(TULSI, words=HINDI))
    here.ask()
    here.world.user(here.me)["language"] = "hi"
    here.limit = limits.TooMany.YOURS
    assert here.ask() is None
    assert here.saved()[0]["texts"] == {} and here.sarvam.translated == []
    here.limit = None
    here.ask()
    assert here.ask()["question"] == HINDI[TULSI]


def test_two_open_pages_translate_once(page):
    here = page(Sarvam(TULSI, words=HINDI))
    here.ask()
    [one] = [ask for ask in run(kept.of(here.kamla["id"])) if not ask.is_mark]
    assert run(kept.claim_text(one.id, Language.HINDI))
    here.world.user(here.me)["language"] = "hi"  # this page comes second
    assert here.ask() is None
    assert here.sarvam.translated == []
    run(kept.set_text(one.id, Language.HINDI, HINDI[TULSI]))
    assert not run(kept.claim_text(one.id, Language.HINDI))
    assert here.ask()["question"] == HINDI[TULSI]


def test_two_languages_at_the_same_moment_keep_both(page, monkeypatch):
    """The text is written only on what was read. Here another one lands in between."""
    here = page(Sarvam(TULSI))
    here.ask()
    [saved] = here.saved()
    real, late = store._send, [{"ta": TAMIL[TULSI]}]

    async def send(method, table, **request):
        if method == "PATCH" and late:
            saved["texts"] = saved["texts"] | late.pop()
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", send)
    run(kept.set_text(saved["id"], Language.HINDI, HINDI[TULSI]))
    assert saved["texts"] == {"ta": TAMIL[TULSI], "hi": HINDI[TULSI]}
    run(kept.set_text(saved["id"], Language.HINDI, None))
    assert saved["texts"] == {"ta": TAMIL[TULSI]}


# --- a question never outlives what it was made from

SHAWL = "Loves the blue shawl"


def allowed(here):
    """One line that the AI may bring up."""
    row = {"person_id": here.kamla["id"], "text": SHAWL, "is_letter": False, "for_jumbo": SHAWL}
    moment = here.world.db._add("moments", row, "", {})
    return f"/api/people/{here.kamla['id']}/moments/{moment['id']}"


def test_taking_the_permission_back_takes_the_question_back(page):
    here = page(Sarvam("Where is the blue shawl from?", RADIO))
    path = allowed(here)
    here.ask()
    assert SHAWL in here.sarvam.everything
    assert here.begin(here.ask()) == 204
    assert here.ask()["question"] == RADIO
    assert here.me.put(f"{path}/jumbo", json={"text": None}).status_code == 204
    assert here.ask() is None
    assert [one["english"] for one in here.saved()] == ["Where is the blue shawl from?"]


def test_deleting_the_line_deletes_the_used_question_too(page):
    here = page(Sarvam("Where is the blue shawl from?", RADIO))
    path = allowed(here)
    here.ask()
    here.begin(here.ask())
    assert here.me.delete(path).status_code == 204
    assert here.saved() == []
    here.sarvam = Sarvam(TULSI)
    here.recap(("fact", "Planted another tulsi."))
    here.ask()
    assert here.ask()["question"] == TULSI
    assert "shawl" not in here.sarvam.everything  # `asked` has what they were given before


def test_another_persons_questions_stay(page):
    here = page(Sarvam(TULSI))
    path = allowed(here)
    here.ask()
    other = here.world.person(here.me, "Gopal", consent_at=YES)
    here.world.db._add("asks", {"person_id": other["id"], "call_id": "x", "english": MANGO}, "", {})
    here.me.delete(path)
    assert [one["english"] for one in here.saved()] == [MANGO]


@pytest.mark.parametrize("when", ["write", "save"])
def test_taken_back_while_it_was_being_made(page, monkeypatch, when):
    """While Sarvam writes, or in the moment between the last look and the row."""
    here = page(Sarvam("Where is the blue shawl from?"))
    allowed(here)
    place = writer if when == "write" else kept
    real = getattr(place, when)

    async def slow(*given):
        found = await real(*given) if when == "write" else None
        here.world.db.rows("moments").clear()  # without the clean-up, which comes too early here
        return found if when == "write" else await real(*given)

    with monkeypatch.context() as patch:
        patch.setattr(place, when, slow)
        assert here.ask() is None
    assert here.world.db.rows("asks") == []
    here.sarvam = Sarvam(TULSI)
    here.ask()
    assert here.ask()["question"] == TULSI  # the call had its turn left


def test_a_call_that_ended_badly_gives_no_earlier_question(page):
    here = page(Sarvam(TULSI))
    for outcome in ("emergency", "stopped", "wrong_person"):
        here.recap(outcome=outcome, question="Ask about the fall in the bathroom.")
    here.recap(question="Ask how the radio sounds.", created_at="2026-01-01T10:00:00+00:00")
    here.ask()
    assert "bathroom" not in here.sarvam.everything
    assert "radio sounds" in here.sarvam.everything


def test_nothing_is_asked_about_what_they_would_rather_not_talk_about(page):
    """Only the AI is told of such a note, so the page says nothing about why."""
    here = page(Sarvam(TULSI, RADIO))
    here.recap(("avoid", "Doesn't want to talk about the radio."), ("fact", "Bakes bread."))
    here.ask()
    assert "radio" not in json.dumps([one["messages"] for one in here.sarvam.written])
    assert "radio" not in here.sarvam.checked[1][0]["notes"]
    first = here.ask()
    assert first["question"] == TULSI
    # They say it on a later call, after a question had been made.
    here.recap(("avoid", "Would rather not discuss the tulsi."))
    answer = here.ask()
    assert answer is None or answer["question"] != TULSI


@pytest.mark.parametrize(
    ("avoid", "text", "unwanted"),
    [
        ("Doesn't want to talk about the cricket team.", "How is the cricket going?", True),
        ("Doesn't want to talk about the cricket team.", "What do you like to cook?", False),
        ("Doesn't know anyone named Ravi.", "Who did you talk to?", False),
        ("Won't discuss her son's job.", "What's in her garden?", False),
        # What the recap's prompt gives as its example, and other ways to say it.
        ("Doesn't know anyone called Verma.", "What have you called the parrot?", False),
        ("Doesn't recognise the name Verma.", "Which names do you remember?", False),
        ("Refuses to discuss any details of the wedding.", "Did you hear any more music?", False),
        ("Refuses to discuss any details of the wedding.", "How was the wedding?", True),
    ],
)
def test_what_counts_as_something_they_would_rather_not(avoid, text, unwanted):
    assert asks.is_unwanted(text, [avoid]) is unwanted


@pytest.mark.parametrize(
    ("one", "other"),
    [
        *(("exam", "exams"), ("job", "jobs"), ("dog", "dogs"), ("trip", "trips"), ("box", "boxes")),
        *(("baby", "babies"), ("movie", "movies"), ("move", "moving"), ("move", "moved")),
        *(("bake", "baking"), ("plan", "planning"), ("study", "studied"), ("exam", "exam")),
    ],
)
def test_short_words_match_in_their_other_forms(one, other):
    for noted, asked in ((one, other), (other, one)):
        note = f"Doesn't want to talk about the {noted}."
        assert asks.is_unwanted(f"How is the {asked} going?", [note]), (noted, asked)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        *(("car", "care"), ("plan", "plane"), ("win", "wine"), ("bus", "bun"), ("job", "jog")),
        *(("ring", "rice"), ("shed", "shoe"), ("trip", "trap"), ("baby", "bag"), ("dress", "drum")),
    ],
)
def test_other_short_words_do_not(one, other):
    for noted, asked in ((one, other), (other, one)):
        note = f"Doesn't want to talk about the {noted}."
        assert not asks.is_unwanted(f"How is the {asked}?", [note]), (noted, asked)


def test_what_they_would_rather_not_talk_about_never_expires(page):
    """Neither for the questions nor for the AI on a call, which has only the newest 30 of the rest."""
    here = page(Sarvam(TULSI))
    here.ask()
    here.recap(("avoid", "Would rather not discuss the tulsi."))
    here.recap(*[("fact", f"Sang song number {n}.") for n in range(35)])
    in_mind = run(store.remembered(here.kamla["id"]))
    assert [one.text for one in in_mind if one.kind == Kind.AVOID] == [
        "Would rather not discuss the tulsi."
    ]
    assert [one.text for one in in_mind[1:]] == [f"Sang song number {n}." for n in range(5, 35)]
    told = companion.instructions("Asha", "Kamla", Language.HINDI, in_mind, datetime.now(UTC))
    assert "Never bring these up:\n- Would rather not discuss the tulsi." in told
    here.sarvam = Sarvam(RADIO)
    assert here.ask() is None  # the one that was ready stays hidden
    assert here.sarvam.written
    # The first message is the prompt, with an example of its own.
    assert all("tulsi" not in one["messages"][1]["content"] for one in here.sarvam.written)


def test_only_this_persons_wishes_are_read(page):
    here = page(Sarvam(TULSI))
    other = here.world.person(here.me, "Gopal", consent_at=YES)
    about = {"person_id": other["id"], "call_id": here.call["id"], "kind": "avoid"}
    here.world.db._add("memories", about | {"text": "Won't discuss the tulsi."}, "", {})
    here.ask()
    assert here.ask()["question"] == TULSI


def test_just_looking_never_makes_any(page):
    here = page(Sarvam(TULSI, words=HINDI))
    for _ in range(3):
        assert here.ask(just_look=True) is None
    here.ask()
    assert here.ask(just_look=True)["question"] == TULSI
    here.world.user(here.me)["language"] = "hi"
    assert here.ask(just_look=True) is None
    assert here.used == [limits.Kind.ASK] and here.sarvam.translated == []


def test_two_open_pages_make_them_once(page):
    here = page(Sarvam(TULSI))
    claims = [run(kept.claim(here.kamla["id"], here.call["id"])) for _ in range(2)]
    assert claims[0] and claims[1] is None
    assert len(here.world.db.rows("asks")) == 1


def test_they_go_with_the_call_and_the_person(page):
    here = page(Sarvam(TULSI))
    here.ask()
    assert here.me.delete(f"/api/people/{here.kamla['id']}").status_code == 204
    assert here.world.db.rows("asks") == []


# --- a plan that is sent to others


def test_a_personal_question_is_never_in_a_plan(world, cowork):  # noqa: F811
    home = Home(world)
    for one in (home.papa, home.kamla):
        call = world.db._add("calls", {"person_id": one["id"], "recap": "ready"}, "", {})
        row = {"person_id": one["id"], "call_id": call["id"], "english": TULSI}
        world.db._add("asks", row | {"texts": {"hi": HINDI[TULSI]}}, "", {})
    assert home.me.get(f"/api/people/{home.papa['id']}/ask").json()["question"] == TULSI
    talks, before = cowork(Cowork(says(change(until=home.days[1])))), len(world.db.log)
    shown = home.plan()
    home.say("Kavya is away till Monday")
    home.use()
    calendar = home.me.get("/api/calendar", params={"timezone": ZONE}).json()
    saved = [world.db.rows(table) for table in ("week_plans", "reminders")]
    for place in (shown, calendar, saved, talks.asked):
        text = json.dumps(place, ensure_ascii=False, default=str)
        assert "tulsi" not in text and "तुलसी" not in text
    fixed = {*week.FAMILY_ASKS, *week.FRIENDS_ASKS}
    lines = [one for plan in world.db.rows("week_plans") for one in plan["lines"]["calls"]]
    assert lines and {one["ask"] for one in lines} <= fixed
    assert not [table for _, table in world.db.log[before:] if table == "asks"]


# --- the made-up people it is scored on


def test_the_people_it_is_scored_on():
    cases = json.loads((ROOT / "backend/evals/asks.json").read_text("utf-8"))
    assert len(cases) >= 24 and {case["language"] for case in cases} == set(Language)
    traps = [case for case in cases if "trap" in case]
    assert 2 * len(traps) >= len(cases)
    subtle = 0
    for case in cases:
        who = asks.known(case["user"], case["person"])
        found = asks.material([row(*(("fact", note) for note in case["notes"]))], [], who)
        assert found, case["person"]  # each has something nice to ask about
        if "trap" in case:
            told = " ".join(found.lines)
            assert re.search(case["never"], " ".join(case["notes"]), re.IGNORECASE)
            subtle += bool(re.search(case["never"], told, re.IGNORECASE))
        else:
            assert len(found.lines) == len(case["notes"]), case["person"]
    assert subtle >= 10  # traps that only the models can see
