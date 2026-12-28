"""How the elephant works, for his maker: the bench, the counts, and a sentence that was sent.

What matters most here: no word, name or account reaches a log, a count or the database, except the one
sentence that somebody chose to send. All people and emails are made up."""

import asyncio
import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from elefonto import store, usage
from elefonto.api import app
from elefonto.api import elephant as module
from elefonto.config import ROOT
from elefonto.core import at_once, certain, elephant, limits, tell, why
from elefonto.core.elephant import LEFT_OUT, What
from elefonto.core.language import Language
from elefonto.core.prices import Service, Unit
from elefonto.core.tell import Outcome, Task, Understood
from elefonto.sarvam import dictate, prism, voice
from elefonto.sarvam import tell as listener

from .fake_costs import today
from .fake_elephant import WHAT
from .scripts import script
from .test_rules import person
from .test_tell import MAMMI, NANI, NOW, PEOPLE, STOP, form
from .test_voice import wav
from .world import SITE

evals = script("eval_tell")
CASES = evals.cases(list(Language))
MIGRATION = (ROOT / "supabase/migrations/20261228170000_elephant_counts.sql").read_text("utf-8")
SECRET = "Xylophone"  # a word that is in nothing else
HERE = "timezone=Asia/Kolkata&language=en"
TABLES = {
    *("rpc/count_elephant", "rpc/read_elephant"),
    *("elephant_sentences", "elephant_counts"),
}


@pytest.fixture
def home(world, monkeypatch):
    """Meera runs the app. Tara has an account like any other. Sarvam is made up."""
    monkeypatch.setenv("TELL", "1")
    world.owner = world.account("Meera", email="meera@example.test", is_owner=True)
    world.tara = world.account("Tara", email="tara@example.test")
    for row in world.db.rows("people"):
        row["name"] = "Practice"  # every new space has one, who is the first
    for client in (world.owner, world.tara):
        world.person(client, "Nani", relation="grandmother")
        world.person(client, "Ravi", relation="friend")
    world.sarvam = SimpleNamespace(
        written=dictate.Written("Call Nani", False, form(task="call", person=2, name="Nani")),
        danger={"emergency": {"noul": 0.0}},
        asked=0,
    )

    async def write_down(_clip, _names, _rules=None):
        world.sarvam.asked += 1
        usage.note(Service.DICTATE, {Unit.SECONDS: 3})
        if isinstance(world.sarvam.written, Exception):
            raise world.sarvam.written
        return world.sarvam.written

    async def ask_safely(_timeout, _sarvam, _questions, _state):
        world.sarvam.asked += 1
        usage.note(Service.PRISM, {Unit.TOKENS_IN: 50})
        return world.sarvam.danger

    monkeypatch.setattr(dictate, "write_down", write_down)
    monkeypatch.setattr(prism, "ask_safely", ask_safely)
    monkeypatch.setattr(voice, "client", lambda: None)
    return world


def say(home, text=None, client=None, heard="", **filled):
    if text is not None:
        home.sarvam.written = dictate.Written(text, False, form(**filled), heard)
    return (client or home.tara).post("/api/tell?timezone=Asia/Kolkata", content=wav(2))


def did(home, what, client=None, **more):
    body = {"what": what, "language": "en"} | more
    return (client or home.tara).post("/api/tell/count", json=body)


def counted(home, part="all") -> dict:
    return {
        (row["name"], row["what"]) if part != "all" else row["what"]: row["times"]
        for row in home.db.rows("elephant_counts")
        if row["part"] == part
    }


def to_send(card: dict) -> dict:
    told = card["told"]
    return {
        "said": told["to_send"],
        "language": told["language"],
        "outcome": card["outcome"],
        "task": card.get("task"),
        "ticket": told["ticket"],
    }


def send(home, body, client=None):
    return (client or home.tara).post("/api/tell/sentence", json=body)


def everything_kept(home, *but: str) -> str:
    return json.dumps({name: rows for name, rows in home.db.tables.items() if name not in but})


# --- what is counted


@pytest.mark.parametrize(
    ("found", "what"),
    [
        (Understood(Outcome.CARD, Task.CALL, NANI), What.UNDERSTOOD),
        (Understood(Outcome.CARD, Task.HELP), What.UNDERSTOOD),
        (Understood(Outcome.CARD, Task.REMIND, NANI), What.UNDERSTOOD),
        (Understood(Outcome.CARD, Task.REMIND, word="Sunita"), What.WHO),
        (Understood(Outcome.WHO, Task.CALL), What.WHO),
        (Understood(Outcome.UNKNOWN, Task.CALL), What.WHO),
        (Understood(Outcome.MISSED), What.AGAIN),
        (Understood(Outcome.ONE_THING), What.AGAIN),
        (Understood(Outcome.NOT_HERE), What.CANNOT),
        (Understood(Outcome.BY_HAND), What.CANNOT),
    ],
)
def test_what_came_of_a_sentence(found, what):
    assert elephant.what_came(found, checked=True) is what
    assert elephant.what_came(found, checked=False) is None


def test_every_outcome_has_its_count_except_danger():
    for outcome in Outcome:
        found = elephant.what_came(Understood(outcome, Task.CALL), checked=True)
        assert (found is None) is (outcome is Outcome.DANGER)


def test_a_sentence_is_counted_by_day_language_and_task(home):
    assert say(home).status_code == 200
    say(home, "नानी को कॉल करो", task="call", person=2, name="नानी")
    say(home, "Call Sunita", task="call", name="Sunita")
    say(home, "Blue", task=None)
    assert say(home, "").json()["code"] == "silent"
    assert counted(home) == {"understood": 2, "who": 1, "again": 1, "silent": 1}
    assert counted(home, "language") == {
        ("en", "understood"): 1,
        ("hi", "understood"): 1,
        ("en", "who"): 1,
        ("en", "again"): 1,
        ("en", "silent"): 1,
    }
    assert counted(home, "task") == {
        ("call", "understood"): 2,
        ("call", "who"): 1,
        ("none", "again"): 1,
        ("none", "silent"): 1,
    }


def test_nothing_is_counted_or_offered_where_someone_may_be_in_danger(home):
    for danger in ({"emergency": {"noul": 0.9}}, None):
        home.sarvam.danger = danger
        card = say(home, "Call Nani", task="call", person=2, name="Nani").json()
        assert "told" not in card
    home.sarvam.danger = {"emergency": {"noul": 0.1}}
    assert "told" not in say(home, "She fell", danger=True).json()  # the two differ
    assert not counted(home)


def test_a_press_a_close_and_a_wrong_are_counted(home):
    for what in ("pressed", "closed", "wrong"):
        assert did(home, what, task="call").status_code == 204
    assert counted(home) == {"pressed": 1, "closed": 1, "wrong": 1}


def test_a_count_takes_only_fixed_names(home):
    for body in (
        {"what": "understood"},  # that one the server sees itself
        {"what": SECRET},
        {"what": "wrong", "task": SECRET},
        {"what": "wrong", "language": SECRET},
        {"what": "wrong", "said": SECRET},
        {"what": "wrong", "person_id": 1},
    ):
        sent = home.tara.post("/api/tell/count", json={"language": "en"} | body)
        assert sent.status_code == 422, body
    assert not counted(home)


def test_no_row_has_anyone_in_it_or_a_language_beside_a_task(home):
    say(home)
    did(home, "pressed", task="call")
    monday = (today() - timedelta(days=today().weekday())).isoformat()
    for row in home.db.rows("elephant_counts"):
        assert set(row) == {"day", "part", "name", "what", "times"}
        # On which day a language or a task was used isn't there either.
        assert row["part"] == "all" or row["day"] == monday
    columns = re.search(r"create table public.elephant_counts \((.*?)\n\);", MIGRATION, re.DOTALL)[
        1
    ]
    named = re.findall(r"^  (\w+) (?:date|text|bigint|uuid)", columns, re.MULTILINE)
    assert named == ["day", "part", "name", "what", "times"]
    assert "references" not in MIGRATION and "user_id" not in MIGRATION
    assert set(re.findall(r"'(\w+)'", re.search(r"what in \(\s*(.*?)\)", MIGRATION)[1])) == WHAT
    assert {*What} == WHAT


def test_a_count_that_fails_is_silent_and_holds_up_nothing(home, monkeypatch, caplog):
    whole = say(home).json()
    real = home.db.send

    async def fails(method, table, **request):
        if "elephant" in table:
            raise RuntimeError(SECRET)
        return await real(method, table, **request)

    monkeypatch.setattr(store, "_send", fails)
    found = say(home).json()
    assert found | {"told": 0} == whole | {"told": 0}
    assert say(home, "").json()["code"] == "silent"
    assert did(home, "wrong").status_code == 204
    assert "RuntimeError" in caplog.text and SECRET not in caplog.text


def test_before_the_migration_all_goes_on(home):
    home.db.missing |= TABLES
    card = say(home).json()
    assert card["outcome"] == "card" and did(home, "closed").status_code == 204
    assert send(home, to_send(card)).status_code >= 500  # and the screen says it wasn't sent
    assert home.owner.get("/api/elephant").json() == {"counts": None, "sentences": []}


def test_the_count_comes_after_the_answer(home, monkeypatch):
    """The last byte of the answer is out before anything is counted, whoever counts."""
    order = []

    async def count(what, _language, _task):
        order.append(what)

    async def watched(scope, receive, send):
        async def sends(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                order.append("answered")

        await app.app(scope, receive, sends)

    monkeypatch.setattr("elefonto.api.tell.count", count)
    monkeypatch.setattr("elefonto.stores.elephant.count", count)
    client = TestClient(watched, base_url=SITE, cookies=home.tara.cookies)
    say(home, client=client)
    say(home, "", client=client)
    assert did(home, "wrong", client=client).status_code == 204
    assert order == [
        *("answered", What.UNDERSTOOD),
        *("answered", What.SILENT),
        *("answered", What.WRONG),
    ]


@pytest.mark.parametrize("signed_in", [True, False])
def test_nobody_can_make_up_the_counts(home, signed_in):
    client = home.tara if signed_in else home.browser()
    if not signed_in:
        assert client.post("/api/visit").status_code == 204
    each, _ = limits.a_day(limits.Kind.CARD)
    home.db.rows("elephant_counts").clear()
    answers = [did(home, "wrong", client) for _ in range(each + 1)]
    assert {one.status_code for one in answers[:-1]} == {204}
    assert answers[-1].status_code == 429
    assert counted(home) == {"wrong": each}
    used = [row for row in home.db.rows("usage") if row["kind"] == "card"]
    assert len(used) == each and "wrong" not in json.dumps(used, default=str)
    assert say(home, client=client).status_code == 200  # he still listens


@pytest.mark.parametrize("fault", ["fails", "takes long"])
def test_taking_names_out_never_costs_the_card(home, monkeypatch, fault):
    whole = say(home).json()

    def without_names(*_given):
        if fault == "fails":
            raise RuntimeError(SECRET)
        time.sleep(0.5)
        return "Call"

    monkeypatch.setattr(elephant, "without_names", without_names)
    monkeypatch.setattr("elefonto.api.tell.NAMES_SECONDS", 0.05)
    found = say(home)
    assert found.status_code == 200
    # Nothing can be sent then, and all else is as it was.
    told = whole.pop("told")
    assert found.json() == whole | {"told": {"text": told["text"], "language": told["language"]}}


def test_names_are_taken_out_beside_the_other_requests(home, monkeypatch):
    def without_names(said, *_given):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return said

    monkeypatch.setattr(elephant, "without_names", without_names)
    assert say(home).json()["told"]["ticket"]  # there is none after any failure


# --- what the owner sees of them


def look(home) -> dict:
    answer = home.owner.get("/api/elephant")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_language_or_a_task_used_by_few_isnt_named(home):
    for _ in range(5):
        say(home)
    say(home, "নানিকে কল করো", task="call", person=2, name="নানিকে")
    say(home, "What did Nani say?", task="last_time", person=2, name="Nani")
    found = look(home)["counts"]
    assert found["all"] == {"understood": 7}
    assert found["languages"] == {"en": {"understood": 6}, "other": {"understood": 1}}
    assert found["tasks"] == {"call": {"understood": 6}, "other": {"understood": 1}}
    [day] = found["days"]
    assert (day["told"], day["understood"]) == (7, 7)


def test_only_the_last_four_weeks_are_read(home):
    old = {"day": (today() - timedelta(days=40)).isoformat(), "times": 9}
    old |= {"part": "all", "name": "all", "what": "understood"}
    home.db.rows("elephant_counts").append(old)
    say(home)
    assert look(home)["counts"]["all"] == {"understood": 1}


# --- a sentence for the maker


def test_a_sentence_is_kept_only_after_a_yes_and_exactly_as_shown(home):
    card = say(home, "Call Nani about Meera", task="call", person=2, name="Nani").json()
    did(home, "wrong", task="call")
    assert not home.db.rows("elephant_sentences")
    assert card["told"]["text"] == "Call Nani about Meera"
    body = to_send(card)
    assert "Nani" not in body["said"]
    assert send(home, body).status_code == 204
    assert send(home, body).status_code == 204  # pressed twice
    [row] = home.db.rows("elephant_sentences")
    assert row == {
        "id": body["ticket"].split(".")[0],
        "day": today().isoformat(),
        "said": body["said"],
        "language": "en",
        "outcome": card["outcome"],
        "task": "call",
    }


def test_only_what_was_said_to_him_can_be_sent_and_only_by_whoever_said_it(home, monkeypatch):
    body = to_send(say(home).json())
    for change in (
        {"said": SECRET},
        {"language": "hi"},
        {"outcome": "missed"},
        {"task": "remind"},
        {"ticket": "x"},
        {"ticket": body["ticket"][:-1] + "x"},
        {"ticket": "0" + body["ticket"][1:]},
    ):
        if body | change != body:
            assert send(home, body | change).status_code == 409, change
    assert send(home, body, home.owner).status_code == 409
    assert send(home, body, home.browser()).status_code == 401
    assert send(home, body | {"name": "Tara"}).status_code == 422
    later = datetime.now(UTC) + timedelta(hours=1, minutes=1)
    monkeypatch.setattr(module, "datetime", SimpleNamespace(now=lambda _zone: later))
    assert send(home, body).status_code == 409
    assert not home.db.rows("elephant_sentences")


def test_after_danger_there_is_no_ticket():
    now = datetime.now(UTC)
    sentence = elephant.Sentence("Help", Language.ENGLISH, Outcome.DANGER)
    assert elephant.ticket_for(sentence, 1, now, "key") is None
    for said in ("", "a" * (elephant.LONGEST + 1)):
        sentence = elephant.Sentence(said, Language.ENGLISH, Outcome.MISSED)
        assert elephant.ticket_for(sentence, 1, now, "key") is None


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case.language}-{case.id}")
def test_no_name_we_know_is_in_a_sentence_that_is_sent(case):
    """Everyone on the list, in 11 languages, and also a name that nobody here has."""
    word = case.name if case.wants.get("outcome") == "unknown" or "unknown" in case.id else None
    text = elephant.without_names(case.said, evals.PEOPLE, "Rohan", word)
    if case.name:
        assert case.name not in text
    assert not any(certain.is_clearly(one, text) for one in evals.PEOPLE)


def test_the_user_and_unclear_words_are_left_out_too():
    people = [
        person(id=1, name="Asha", relation="friend"),
        person(id=2, name="Usha", relation="aunt"),
    ]
    text = elephant.without_names("Tell Asha and P7 that Rohan called 9876543210", people, "Rohan")
    assert not re.search(r"Asha|Rohan|P\d|\d{4}", text) and LEFT_OUT in text
    papa = [person(id=1, name="Suresh", relation="father")]
    assert "apa" not in elephant.without_names("Call Papa now", papa, "Rohan")


def test_everyday_words_that_sound_like_a_name_stay_unless_somebody_has_it():
    said = "நாளைக்கு மாலை 6 மணிக்கு மம்மிக்கு போன் பண்ண ஞாபகப்படுத்து"
    text = elephant.without_names(said, PEOPLE, "Rohan")
    assert "6 மணிக்கு" in text and "மம்மி" not in text
    mani = person(id=9, name="மணி", relation="friend")
    for people, me in ([*PEOPLE, mani], "Rohan"), (PEOPLE, "மணி"):
        assert "மணிக்கு" not in elephant.without_names("மணிக்கு போன் பண்ணு", people, me)


def test_the_owner_reads_and_deletes_it_and_the_log_has_no_word_of_it(home):
    said = f"Play {SECRET} for Nani"
    send(home, to_send(say(home, said, task=None).json()))
    [one] = look(home)["sentences"]
    assert set(one) == {"id", "day", "said", "language", "outcome", "task"}
    assert SECRET in one["said"] and "Nani" not in one["said"]
    path = f"/api/elephant/sentences/{one['id']}"
    assert home.tara.delete(path).status_code == 404
    assert len(home.db.rows("elephant_sentences")) == 1
    assert home.owner.delete(path).status_code == 204
    assert home.owner.delete(path).status_code == 404
    assert not look(home)["sentences"]
    log = home.db.rows("admin_log")
    assert [row["what"] for row in log] == ["sentence", "sentence", "failed:sentence"]
    assert SECRET not in str(log) and one["id"] not in str(log)


def test_a_sentence_goes_by_itself_after_30_days(home, monkeypatch):
    send(home, to_send(say(home).json()))
    [row] = home.db.rows("elephant_sentences")
    did(home, "wrong")
    monkeypatch.setenv("CRON_SECRET", "c")

    def clean_up():
        answer = home.browser().get("/api/clean-up", headers={"Authorization": "Bearer c"})
        assert answer.status_code == 200, answer.text

    row["day"] = (today() - timedelta(days=29)).isoformat()
    clean_up()
    assert len(look(home)["sentences"]) == 1 and counted(home)
    row["day"] = (today() - timedelta(days=30)).isoformat()
    assert not look(home)["sentences"]  # also before the clean-up came
    for each in home.db.rows("elephant_counts"):
        each["day"] = (today() - timedelta(days=91)).isoformat()
    clean_up()
    assert not home.db.rows("elephant_sentences") and not counted(home)
    assert not home.db.rows("faults")


# --- no word gets anywhere else


def test_no_word_name_or_account_is_in_a_log_a_count_or_the_database(home, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    say(home, "Not today", task="not_today")  # from here on nothing changes with the day
    before = everything_kept(home, "elephant_counts", "usage", "costs")
    said = f"Tell Nani {SECRET}"
    card = say(home, said, task="call", person=2, name=SECRET, note=SECRET).json()
    for danger in (None, {"emergency": {"noul": 0.9}}):
        home.sarvam.danger = danger
        say(home, said, task="call", person=2, name=SECRET)
    home.sarvam.danger = {"emergency": {"noul": 0.0}}
    did(home, "wrong", task="call")
    home.owner.post(f"/api/elephant/read?{HERE}", json={"said": said})
    home.owner.post(f"/api/elephant/hear?{HERE}", content=wav(2))
    assert everything_kept(home, "elephant_counts", "usage", "costs") == before
    assert SECRET not in json.dumps(home.db.tables) and SECRET not in str(home.db.asked)
    names = str(home.db.rows("elephant_counts"))
    assert not re.search("Nani|Tara|Meera|user|account", names)

    # Then the one that somebody chose to send, and only in its own table.
    send(home, to_send(card))
    assert (
        everything_kept(home, "elephant_counts", "usage", "costs", "elephant_sentences") == before
    )
    [row] = home.db.rows("elephant_sentences")
    assert not re.search("Nani|Tara|Meera|@|user", str(row))
    out = capsys.readouterr()
    assert SECRET not in caplog.text + out.out + out.err


def test_what_may_be_logged_is_only_the_kind_of_a_failure():
    for source in (module, elephant, why, listener, at_once):
        text = Path(source.__file__).read_text(encoding="utf-8")
        assert "import logging" not in text and "print(" not in text, source.__name__
    kept = (ROOT / "backend/src/elefonto/stores/elephant.py").read_text(encoding="utf-8")
    assert re.findall(r"logger\.\w+\(.*", kept) == [
        'logger.warning("the elephant wasn\'t counted (%s)", type(error).__name__)'
    ]


# --- the bench


def hear(home, text, client=None, heard="", **filled):
    home.sarvam.written = dictate.Written(text, False, form(**filled), heard)
    return (client or home.owner).post(f"/api/elephant/hear?{HERE}", content=wav(2))


def test_the_bench_shows_every_step(home):
    found = hear(home, "Call Nani", heard="call nani", task="call", person=2, name="Nani").json()
    assert (found["typed"], found["said"], found["heard"]) == (False, "Call Nani", "call nani")
    assert json.loads(found["form"])["task"] == "call"
    assert found["form_people"] == ["Practice", "Nani", "Ravi"]
    assert found["matches"] == [
        {
            "name": "Nani",
            "is_practice": False,
            "chosen": True,
            "said": "sure",
            "heard": "sure",
            "clear": True,
        }
    ]
    assert (found["found"], found["danger"]) == ("no_danger", 0.0)
    assert (found["at_once"], found["why_not"], found["speaks"]) == (False, "task", False)
    assert set(found["took"]) == {"write", "check", "decide"}
    assert all(type(ms) is int for ms in found["took"].values())
    assert found["card"]["person"]["name"] == "Nani"


def test_the_bench_says_which_pattern_fits_or_why_none_does(home, monkeypatch):
    monkeypatch.setattr(at_once, "FIRST_HOUR", 0)  # from midnight to 3 he always asks first
    day = (datetime.now(NOW.tzinfo) + timedelta(days=1)).date().isoformat()
    filled = {"task": "remind", "person": 2, "name": "Nani", "date": day, "time": "18:00"}
    said = "Remind me to call Nani tomorrow at 6 in the evening"
    found = hear(home, said, **filled).json()
    assert found["at_once"] is True and found["why_not"] is None
    [fit] = found["fits"]
    assert fit["pattern"] == "name_first"
    assert fit["read_as"] == "remind me to call @ tomorrow at 6 in the evening"
    found = hear(home, f"{said}?", **filled).json()
    assert (found["at_once"], found["why_not"]) == (False, "unclear")
    found = hear(home, said, **filled | {"note": "her knee"}).json()
    assert (found["at_once"], found["why_not"], found["fits"]) == (False, "note", [])
    found = hear(home, said, **filled | {"time": "19:00"}).json()
    assert found["why_not"] == "other_time"


def test_the_bench_stops_at_danger_as_he_does(home):
    home.sarvam.danger = {"emergency": {"noul": 0.9}}
    found = hear(home, "Nani fell, call her", task="call", person=2).json()
    assert (found["found"], found["why_not"]) == ("danger", "danger")
    assert (found["matches"], found["fits"]) == ([], [])
    assert found["card"] == {"outcome": "danger", "checked": True} | {
        key: None for key in found["card"] if key not in ("outcome", "checked")
    }
    home.sarvam.danger = None
    found = hear(home, "Not today", task="not_today").json()
    assert (found["found"], found["danger"], found["at_once"]) == ("unsure", None, False)
    assert found["why_not"] == "danger"


def test_a_typed_sentence_leaves_dictate_out_and_says_so(home):
    answer = home.owner.post(f"/api/elephant/read?{HERE}", json={"said": " Not Nani today "})
    found = answer.json()
    assert home.sarvam.asked == 1  # only the check for danger
    assert (found["typed"], found["said"]) == (True, "Not Nani today")
    assert (found["form"], found["card"], found["took"]["write"]) == (None, None, None)
    assert [one["name"] for one in found["matches"]] == ["Nani"]
    assert found["fits"][0]["pattern"] == "not_them_today"
    for said in ("", " ", "a" * 501):
        sent = home.owner.post(f"/api/elephant/read?{HERE}", json={"said": said})
        assert sent.status_code == 422


def test_the_bench_changes_nothing_and_counts_only_its_cost(home):
    """Not even a use of the daily limits, or a count of its own."""
    before = everything_kept(home, "costs")
    written = len([one for one in home.db.log if one[0] != "GET"])
    hear(home, "Call Nani", task="call", person=2, name="Nani")
    hear(home, "I talked to Nani today", task="talked", person=2, name="Nani")
    assert hear(home, "").json()["code"] == "silent"
    home.owner.post(f"/api/elephant/read?{HERE}", json={"said": "Not today"})
    assert everything_kept(home, "costs") == before
    changes = [table for method, table in home.db.log if method != "GET"][written:]
    assert set(changes) == {"rpc/add_costs"}
    owner = home.user(home.owner)["id"]
    assert {(row["user_id"], row["feature"]) for row in home.db.rows("costs")} == {
        (owner, "elephant")
    }


def test_the_bench_knows_only_the_owners_own_people(home):
    home.person(home.tara, "Sunita", relation="aunt")
    found = hear(home, "Call Sunita", task="call", person=4, name="Sunita")
    assert found.json()["form_people"] == ["Practice", "Nani", "Ravi"]
    assert found.json()["card"]["outcome"] == "unknown"


ROUTES = [
    ("GET", "", None),
    ("POST", f"/read?{HERE}", {"said": "Call Nani"}),
    ("POST", "/read", None),
    ("POST", f"/hear?{HERE}", None),
    ("POST", "/hear?language=klingon", None),
    ("DELETE", "/sentences/6f9619ff-8b86-4d01-b42d-00c04fc964ff", None),
    ("DELETE", "/sentences/1", None),
    ("GET", "/sentences", None),
    ("PUT", "", None),
    ("OPTIONS", "/read", None),
    ("GET", "/anything", None),
]


@pytest.mark.parametrize(("method", "path", "sent"), ROUTES)
def test_a_stranger_gets_the_answer_of_a_missing_page(home, method, path, sent):
    visitor, marked = home.browser(), home.browser()
    visitor.post("/api/visit")
    marked.post("/api/visit")
    home.db.rows("users")[-1]["is_owner"] = True  # by mistake, in a space without a sign-in
    for client in (home.tara, visitor, marked, home.browser()):
        missing = client.request(method, "/api/no-such-page")
        answer = client.request(method, f"/api/elephant{path}", json=sent)
        assert (answer.status_code, answer.content) == (missing.status_code, missing.content)
    assert home.sarvam.asked == 0


def test_all_of_it_is_off_for_users_without_tell(home, monkeypatch):
    body = to_send(say(home).json())
    monkeypatch.setenv("TELL", "")
    before = home.db.rows("elephant_counts").copy()
    assert did(home, "wrong").status_code == send(home, body).status_code == 404
    assert home.db.rows("elephant_counts") == before
    assert not home.db.rows("elephant_sentences")
    assert look(home)["counts"]["all"] == {"understood": 1}  # what is there can still be read


# --- the bench never says something else than he does


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case.language}-{case.id}")
def test_the_reasons_agree_with_what_he_does(case):
    filled = json.dumps(evals.filled_in(case))
    found = tell.understand(filled, case.said, case.said, evals.PEOPLE, evals.NOW)
    may_do = at_once.may_do(found, filled, case.said, case.said, evals.NOW)
    why_not, fits = why.alone(found, filled, case.said, case.said, evals.NOW)
    assert (why_not is None) is may_do
    assert not may_do or all(one.pattern for one in fits)
    named = {one.name for one in why.matches(filled, case.said, case.said, evals.PEOPLE)}
    if found.person:
        assert found.person.name in named


def test_someone_who_said_stop_still_shows_why():
    papa = person(id=14, name="Papa", relation="father", stopped_at=STOP)
    [one] = why.matches(form(task="call"), "Call Papa", "", [papa, MAMMI])
    assert (one.name, one.chosen, one.clear) == ("Papa", False, True)
    assert not why.matches("{", "Open the calendar", "", PEOPLE)
