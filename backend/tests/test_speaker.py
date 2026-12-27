"""A message in the user's own voice speaks of them correctly, or isn't sent. No model is asked."""

import asyncio
import runpy
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest

from elefonto import store
from elefonto.api import messages as module
from elefonto.config import ROOT
from elefonto.core import limits, speaker
from elefonto.core.language import Language
from elefonto.core.speaker import MAN, NOT_SHOWN, WOMAN
from elefonto.sarvam import prism, translate

from .fake_sarvam import as_105b_takes_it
from .test_api import client, database, room_state  # noqa: F401
from .test_messages import BASE, world  # noqa: F401
from .test_rules import person

ENGLISH, HINDI, TAMIL = Language.ENGLISH, Language.HINDI, Language.TAMIL
MARATHI, GUJARATI, PUNJABI = Language.MARATHI, Language.GUJARATI, Language.PUNJABI
COMING = "I will come tomorrow"
AS_MAN, AS_WOMAN, AS_NEITHER = "मैं कल आऊँगा", "मैं कल आऊँगी", "मुझे कल आना है"
OF = {AS_MAN: MAN, AS_WOMAN: WOMAN, AS_NEITHER: NOT_SHOWN}


def chances(who: str, sure: float = 0.97) -> dict:
    rest = (1 - sure) / 2
    return {"probabilities": dict.fromkeys((MAN, WOMAN, NOT_SHOWN), rest) | {who: sure}}


class Models:
    """The translation model and 105B give these texts in turn. Prism reads them rightly, unless a
    test says otherwise."""

    def __init__(self, translated=(), chat=(), *, same=0.97, reads=None, own=NOT_SHOWN):
        self.left = {"translate": list(translated), "chat": list(chat)}
        self.asked: list[tuple[str, dict]] = []
        self.same, self.reads, self.own = same, reads or {}, own
        self.text = SimpleNamespace(translate=self._translate)
        self.chat = SimpleNamespace(completions=self._chat)
        self.decisions = SimpleNamespace(create=self._decide)

    @property
    def steps(self):
        return [step for step, _ in self.asked if step != "prism"]

    def _next(self, step, request):
        self.asked.append((step, request))
        text = self.left[step].pop(0)
        if isinstance(text, Exception):
            raise text
        return text

    async def _translate(self, **request):
        return SimpleNamespace(translated_text=self._next("translate", request))

    async def _chat(self, **request):
        as_105b_takes_it(request)
        content = self._next("chat", request)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    async def _decide(self, *, model, state, questions):
        self.asked.append(("prism", state))
        found = {"line_1": self.same and {"noul": self.same}}
        if "message" in state:
            found["speaker"] = chances(self.own) if isinstance(self.own, str) else self.own
        else:
            text = state["translated_1"]
            found["speaker"] = self.reads.get(text) or chances(OF.get(text, NOT_SHOWN))
        if any(answer is None for answer in found.values()):
            raise httpx.ConnectError("down")
        answers = {key: SimpleNamespace(model_dump=lambda x=found[key]: x) for key in questions}
        return SimpleNamespace(answers=answers)


def say(models, speaks_as=None, said=COMING, source=ENGLISH, target=HINDI):
    return asyncio.run(translate.in_their_words(models, source, target, said, speaks_as))


def asks(models, **given) -> bool:
    """Whether it stops to ask who is speaking."""
    with pytest.raises(translate.WhoSpeaks):
        say(models, **given)
    return True


# --- known


@pytest.mark.parametrize(
    ("speaks_as", "told", "text"), [(MAN, "Male", AS_MAN), (WOMAN, "Female", AS_WOMAN)]
)
def test_sarvam_is_told_who_speaks(speaks_as, told, text):
    models = Models([text])
    assert say(models, speaks_as) == (text, speaks_as)
    assert models.asked[0][1]["speaker_gender"] == told
    assert models.steps == ["translate"]


def test_the_wrong_form_gets_one_try_with_105b_that_names_the_right_one():
    models = Models([AS_WOMAN], [AS_MAN])
    assert say(models, MAN) == (AS_MAN, MAN)
    assert models.steps == ["translate", "chat"]
    request = models.asked[2][1]
    assert "The sender is a man" in request["messages"][0]["content"]
    assert request["reasoning_effort"] is None


def test_the_wrong_form_twice_is_refused():
    models = Models([AS_WOMAN], [AS_WOMAN, AS_MAN])
    assert say(models, MAN) is None
    assert models.steps == ["translate", "chat"]


def test_words_that_show_neither_are_fine_for_everyone():
    assert say(Models([AS_NEITHER]), WOMAN).text == AS_NEITHER


# --- not known


def test_nobody_is_guessed_when_it_is_not_known():
    models = Models([], [AS_NEITHER])
    assert say(models) == (AS_NEITHER, None)
    assert "must not show it" in models.asked[0][1]["messages"][0]["content"]
    assert models.steps == ["chat"]


def test_a_form_that_shows_it_is_tried_twice_and_then_refused():
    models = Models([], [AS_WOMAN, AS_MAN, AS_NEITHER])
    assert asks(models)
    assert models.steps == ["chat", "chat"]


@pytest.mark.parametrize("text", ["मैं कल आऊँगा/आऊँगी", "मैं कल आऊँगा(गी)"])
def test_two_forms_at_once_are_refused(text):
    assert asks(Models([], [text] * 2, reads={text: chances(NOT_SHOWN)}))


def test_other_brackets_are_refused_without_asking():
    assert say(Models([], ["कल आना है (पक्का)"] * 2)) is None


def test_plain_code_sees_a_form_that_prism_missed():
    missed = {AS_WOMAN: chances(NOT_SHOWN, 1.0)}
    assert asks(Models([], [AS_WOMAN] * 2, reads=missed))
    assert say(Models([AS_WOMAN], [AS_WOMAN], reads=missed), MAN) is None


def test_prism_has_to_be_sure_that_nothing_shows():
    unsure = {AS_NEITHER: chances(NOT_SHOWN, 0.7)}
    assert asks(Models([], [AS_NEITHER] * 2, reads=unsure))
    maybe_woman = {AS_NEITHER: {"probabilities": {MAN: 0.6, WOMAN: 0.3, NOT_SHOWN: 0.1}}}
    assert say(Models([AS_NEITHER], [AS_NEITHER], reads=maybe_woman), MAN) is None


def test_it_asks_only_when_the_form_is_all_that_is_wrong():
    """Who speaks can't mend anything else, so then the user isn't asked."""
    down = httpx.ConnectError("down")
    assert asks(Models([], [down, AS_MAN]))
    assert asks(Models([], [AS_MAN, down]))
    assert say(Models([], [down, down])) is None
    assert say(Models([], [AS_MAN] * 2, same=0.5)) is None  # another meaning
    assert say(Models([], [AS_MAN] * 2, same=None)) is None  # Prism didn't answer
    assert say(Models([], [AS_MAN] * 2, reads={AS_MAN: {"probabilities": {}}})) is None
    wrong = "मैं 9:45 बजे आऊँगा"
    models = Models([], [wrong] * 2, reads={wrong: chances(MAN)})
    assert say(models, said="I will come at 8:45") is None
    assert say(Models([AS_WOMAN], [AS_WOMAN]), MAN) is None  # it is known already


# --- their own words


@pytest.mark.parametrize("shown", [MAN, WOMAN])
def test_their_own_words_can_show_it(shown):
    models = Models(["મારે કાલે આવવું છે"], own=shown)
    found = say(models, said=AS_MAN, source=HINDI, target=GUJARATI)
    assert found.who == shown
    assert models.asked[0] == ("prism", {"message": AS_MAN})
    assert models.asked[1][1]["speaker_gender"] == {MAN: "Male", WOMAN: "Female"}[shown]


def test_words_that_only_may_show_it_count_as_not_known():
    maybe = chances(MAN, 0.6)
    models = Models([], ["મારે કાલે આવવું છે"], own=maybe)
    assert say(models, said=AS_NEITHER, source=HINDI, target=GUJARATI).who is None
    assert models.steps == ["chat"]


def test_what_the_user_chose_comes_before_their_words():
    models = Models(["મારે કાલે આવવું છે"], own=WOMAN)
    assert say(models, MAN, said=AS_WOMAN, source=HINDI, target=GUJARATI).who == MAN
    assert "message" not in models.asked[1][1]


def test_english_and_tamil_are_not_asked_who_wrote_them():
    """They don't show it, and a name or a voice never decides."""
    models = Models([], [AS_NEITHER], own=MAN)
    assert say(models, said="நாளைக்கு வரேன்", source=TAMIL).who is None
    assert [state for step, state in models.asked if step == "prism" and "message" in state] == []


# --- checks that fail


def test_without_prism_nothing_is_sent():
    assert say(Models([AS_MAN], [AS_MAN], same=None), MAN) is None
    assert say(Models([], [AS_NEITHER] * 2, same=None)) is None
    unread = Models(["મારે કાલે આવવું છે"], own=None)
    assert say(unread, said=AS_MAN, source=HINDI, target=GUJARATI) is None
    assert unread.steps == []


def test_half_an_answer_from_prism_is_no_answer():
    assert speaker.said_by({}) is speaker.said_by(None) is None
    assert speaker.said_by({"speaker": {}}) is None
    for who in (MAN, WOMAN, None):
        for answers in (None, {}, {"speaker": {}}, {"speaker": {"probabilities": {}}}):
            assert not speaker.fits(AS_NEITHER, HINDI, who, answers)
    assert not speaker.fits(AS_MAN, HINDI, MAN, {"speaker": {"probabilities": {MAN: 0.9}}})


def test_the_meaning_and_the_numbers_are_still_checked():
    assert say(Models([AS_MAN], [AS_MAN], same=0.5), MAN) is None
    said, right, wrong = "I will come at 8:45", "मैं 8:45 बजे आऊँगा", "मैं 9:45 बजे आऊँगा"
    reads = {text: chances(MAN) for text in (right, wrong)}
    assert say(Models([wrong], [right], reads=reads), MAN, said=said).text == right
    assert say(Models([wrong], [wrong], reads=reads), MAN, said=said) is None


def test_a_model_that_fails_leaves_the_other_try():
    models = Models([httpx.ConnectError("down")], [AS_MAN])
    assert say(models, MAN).text == AS_MAN


def test_a_translator_that_hangs_leaves_time_for_105b(monkeypatch):
    async def hangs(**_request):
        await asyncio.sleep(60)

    monkeypatch.setattr(translate, "MODEL_SECONDS", 0.01, raising=False)
    monkeypatch.setattr(translate, "OWN_SECONDS", 1)
    models = Models([], [AS_MAN])
    models.text = SimpleNamespace(translate=hangs)
    assert say(models, MAN) == (AS_MAN, MAN)


@pytest.mark.parametrize("signs", ["[गी]", "<गी>", "{गी}"])
def test_what_is_checked_is_what_is_spoken(signs):
    """A voice never gets these signs, and without them the two forms run into one word."""
    assert say(Models([AS_MAN + signs], [AS_MAN + signs]), MAN) is None
    models = Models([], ["<b>मुझे</b> कल  आना है"] * 2)
    checked = [say(models), *(state for step, state in models.asked if step == "prism")]
    assert checked[0] is None or checked[0].text == checked[-1]["translated_1"]
    assert say(Models(["நாளைக்கு [வரேன்]"]), target=TAMIL) is None
    assert say(Models(["நாளைக்கு  வரேன்\n"]), target=TAMIL).text == "நாளைக்கு வரேன்"


def test_it_gives_up_in_time(monkeypatch):
    async def forever(*_given):
        await asyncio.sleep(60)

    monkeypatch.setattr(translate, "OWN_SECONDS", 0.01)
    monkeypatch.setattr(translate, "_as_said", forever)
    assert say(Models(), MAN) is None


def test_no_word_reaches_the_logs(caplog):
    with caplog.at_level("INFO"):
        say(Models([AS_WOMAN], [httpx.ConnectError("down")]), MAN)
    assert caplog.text
    assert "come" not in caplog.text and "कल" not in caplog.text


# --- everything else stays as it was


def test_other_languages_keep_their_path():
    models = Models(["நாளைக்கு வரேன்"])
    assert say(models, MAN, target=TAMIL).text == "நாளைக்கு வரேன்"
    assert "speaker_gender" not in models.asked[0][1]
    assert models.steps == ["translate"]


def test_someone_elses_words_are_translated_without_a_word_about_who_speaks():
    """An answer, and in recaps a better time."""
    models = Models([AS_WOMAN, AS_WOMAN])
    assert asyncio.run(translate.message(models, ENGLISH, HINDI, COMING)) == AS_WOMAN
    rohan = person(language="en")
    assert asyncio.run(translate.into(models, HINDI, rohan, [], [COMING])) == {COMING: AS_WOMAN}
    requests = [request for step, request in models.asked if step == "translate"]
    assert all("speaker_gender" not in request for request in requests)
    assert all(set(state) == {"original_1", "translated_1"} for step, state in models.asked[1::2])


# --- the forms themselves


@pytest.mark.parametrize(
    ("language", "man", "woman"),
    [
        (HINDI, "मैं कल फ़ोन करूँगा।", "मैं कल फ़ोन करूँगी।"),
        (HINDI, "मैं आ रहा हूँ, रुको", "मैं आ रही हूं, रुको"),
        (HINDI, "रोज़ याद करता हूँ", "रोज़ याद करती हूँ"),
        (MARATHI, "मी उद्या येतो", "मी उद्या येते."),
        (MARATHI, "मी जेवतोय", "मी जेवतेय"),
        # What is sent, and "only for today", end like a woman's form.
        (MARATHI, "मी पत्ते पाठवतो", "मी पत्ते पाठवते"),
        (MARATHI, "मी आजपुरते थांबतो", "मी आजपुरते थांबते"),
        (GUJARATI, "હું આવી રહ્યો છું", "હું આવી રહી છું"),
        (PUNJABI, "ਮੈਂ ਕੱਲ੍ਹ ਆਵਾਂਗਾ।", "ਮੈਂ ਕੱਲ੍ਹ ਆਵਾਂਗੀ।"),
        (PUNJABI, "ਮੈਂ ਆ ਰਿਹਾ ਹਾਂ", "ਮੈਂ ਆ ਰਹੀ ਹਾਂ"),
    ],
)
def test_plain_code_knows_the_unmistakable_forms(language, man, woman):
    assert speaker.plainly_shown(man, language) == {MAN}
    assert speaker.plainly_shown(woman, language) == {WOMAN}


@pytest.mark.parametrize(
    ("language", "text"),
    [
        (HINDI, "मैंने मिठाई बनाई थी"),
        (HINDI, "मैं गुजराती हूँ"),
        (HINDI, "मम्मी, मैं आरती हूँ"),
        (HINDI, "मैं विजेता हूँ"),
        (PUNJABI, "ਮੈਂ ਨੰਦਾ ਹਾਂ"),
        (HINDI, "मैं भी ठीक ही हूँ"),
        (HINDI, "दीदी आ रही है"),
        (HINDI, "क्या आप आएँगी?"),
        (MARATHI, "मी उद्या येईन"),
        (MARATHI, "मी आणले होते"),
        (MARATHI, "मी सांगितले नव्हते"),
        (MARATHI, "मी केले असते"),
        (MARATHI, "मी ते करेन"),
        (GUJARATI, "હું ગુજરાતી છું"),
        (GUJARATI, "હું કાલે આવીશ"),
        (PUNJABI, "ਮੈਂ ਕੱਲ੍ਹ ਆਉਣਾ ਹੈ"),
        (PUNJABI, "ਅਸੀਂ ਆਵਾਂਗੇ"),
    ],
)
def test_and_nothing_else(language, text):
    assert speaker.plainly_shown(text, language) == set()


@pytest.mark.parametrize("language", list(speaker.FORMS))
def test_the_examples_say_what_they_are_for(language):
    forms = speaker.FORMS[language]
    assert WOMAN not in speaker.plainly_shown(forms.man, language)
    assert MAN not in speaker.plainly_shown(forms.woman, language)
    assert not speaker.plainly_shown(forms.neither, language)
    asked = speaker.question("translated_1", language)["speaker"]
    # Prism needs the whole definition here, and answers with these three.
    assert all(part in asked["instructions"] for part in (forms.man, forms.woman, forms.neither))
    assert set(asked["criteria"]) == {MAN, WOMAN, NOT_SHOWN}


# --- the page


@pytest.fixture
def page(world, monkeypatch):  # noqa: F811
    """Drafts, with what was asked for. Prism's yes to "is it English?" is `english`."""
    seen = {"english": {"english": {"noul": 0.99}}, "limits": [], "own": [], "back": []}
    seen["says"] = translate.Spoken(AS_MAN, MAN)

    async def ask_safely(_seconds, _sarvam, questions, _state):
        assert questions is speaker.IS_ENGLISH
        return seen["english"]

    async def in_their_words(_sarvam, source, target, said, speaks_as):
        seen["own"].append((source, target, said, speaks_as))
        if seen["says"] is translate.WhoSpeaks:
            raise translate.WhoSpeaks
        return seen["says"]

    async def back(_sarvam, _source, _target, _said, who=None):
        seen["back"].append(who)
        return "I will come tomorrow."

    async def use(kind, _user):
        seen["limits"].append(kind)

    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(translate, "in_their_words", in_their_words)
    monkeypatch.setattr(translate, "message", back)
    monkeypatch.setattr(store, "use", use)

    def draft(text, mine="hi", theirs="hi", **user):
        both = world["database"]
        both["user"] = replace(both["user"], language=mine, is_owner=False, **user)
        both["person"] = person(language=theirs)
        return world["client"].post(f"{BASE}/draft", json={"text": text})

    seen["draft"] = draft
    return seen


def refused(found) -> bool:
    return (found.status_code, found.json()["detail"]) == (422, "not_translated")


def test_the_users_choice_reaches_the_translation(page):
    assert page["draft"](COMING, speaks_as=WOMAN).json()["says"] == AS_MAN
    assert page["own"] == [(ENGLISH, HINDI, COMING, WOMAN)]
    assert page["back"] == [MAN]  # what was found out also helps the text shown back


def test_what_could_not_be_said_correctly_is_refused(page):
    page["says"] = None
    assert refused(page["draft"](COMING))
    assert page["back"] == []


def test_the_page_is_told_when_only_the_form_is_missing(page):
    page["says"] = translate.WhoSpeaks
    found = page["draft"](COMING)
    assert (found.status_code, found.json()["detail"]) == (422, "who_speaks")
    assert page["back"] == []


@pytest.mark.parametrize(("mine", "theirs"), [("hi", "ta"), ("en", "hi"), ("hi", "en")])
@pytest.mark.parametrize("answer", [{"english": {"noul": 0.02}}, {}, None])
def test_hindi_in_latin_letters_is_never_taken_for_english(page, mine, theirs, answer):
    page["english"] = answer
    assert refused(page["draft"]("Main kal aaunga", mine, theirs))
    assert page["own"] == []
    assert page["limits"] == [limits.Kind.TRANSLATE]  # Prism costs something too


def test_real_english_goes_on_as_it_was(page):
    found = page["draft"](COMING, "hi", "en").json()
    assert (found["says"], found["back"], page["own"]) == (COMING, None, [])


@pytest.mark.parametrize(("text", "mine", "theirs"), [(COMING, "en", "en"), (AS_WOMAN, "hi", "hi")])
def test_the_same_language_asks_no_model(page, text, mine, theirs):
    page["english"] = None
    assert page["draft"](text, mine, theirs).json()["says"] == text
    assert page["limits"] == page["own"] == []


def test_messages_are_still_off_unless_switched_on(page, monkeypatch):
    monkeypatch.delenv("OWN_VOICE_MESSAGES")
    assert page["draft"](COMING).status_code == 404
    assert module.is_on() is False


# --- the score (`scripts/eval_message_gender.py`)


def test_the_score_tells_right_from_wrong_and_calls_nothing_when_pretending(capsys):
    script = runpy.run_path(str(ROOT / "scripts/eval_message_gender.py"))
    judge = script["judge"]
    for language, forms in speaker.FORMS.items():
        for man, woman in zip(forms.man.split(", "), forms.woman.split(", "), strict=True):
            assert (judge(man, language, MAN), judge(man, language, WOMAN)) == ("right", "WRONG")
            assert (judge(woman, language, WOMAN), judge(woman, language, MAN)) == (
                "right",
                "WRONG",
            )
            assert judge(man, language, None) == judge(woman, language, None) == "WRONG"
        for neither in forms.neither.split(", "):
            assert [judge(neither, language, who) for who in script["WHO"]] == ["right"] * 3
    # Here the verb agrees with "tiredness", so only a reader can tell.
    assert judge("मुझे बहुत थकान हो गई", HINDI, None) == "read it"
    assert judge("ਮੈਨੂੰ ਥਕਾਵਟ ਹੋ ਗਈ", PUNJABI, MAN) == "read it"
    assert judge("मैं थक गई", HINDI, None) == judge("कल आऊँगी", HINDI, MAN) == "WRONG"
    assert not any("tired" in line for line in script["LINES"])
    asyncio.run(script["main"]([HINDI], show=False, sarvam=script["Pretend"]()))
    told = capsys.readouterr().out
    assert "30 texts: 60 to 120 Sarvam requests" in told
    assert "hi, not known: {'right': 8, 'WRONG': 0, 'read it': 0, 'asks': 1, 'refused': 1}" in told
    assert (
        "all: {'right': 25, 'WRONG': 1, 'read it': 0, 'asks': 1, 'refused': 3}, 0 requests made"
        in told
    )


def test_the_scores_own_waits_are_not_counted_as_the_models_time(monkeypatch):
    script = runpy.run_path(str(ROOT / "scripts/eval_message_gender.py"))

    async def no_wait(_seconds):
        raise AssertionError("it waits while the clock of a request runs")

    models = Models([AS_WOMAN], [AS_MAN])
    sarvam = script["Sarvam"](models)
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    assert asyncio.run(sarvam.say(COMING, HINDI, MAN)) == AS_MAN
    assert sarvam.count == 4
