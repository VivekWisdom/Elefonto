"""Score Prism on labelled replies in one language, all made up.

    uv run --project backend scripts/eval_prism.py [--language bn] [--all] [--not-written] [--quick]

Every reply on a call is asked as if the user keeps the words of chats, because that adds a question.
`--not-written` leaves it out, to compare. `no_words_early.json` has replies that say no to it before
the chat begins, and some that only sound like it.

A run where Prism didn't answer everything counts for nothing: wait a minute and try again.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter

from elefonto.config import ROOT
from elefonto.core import decisions, kept_words, lines
from elefonto.core.flow import Line, State
from elefonto.core.language import MADE_UP_NAMES, Language
from elefonto.core.openings import Style
from elefonto.sarvam import prism, voice

EVALS = ROOT / "backend" / "evals"
# "companion_in_hindi" is Hindi said on a call in another language, as Saaras writes it.
IN_THE_CHAT = {"overlap", "turn_end", "mood_note", "companion_in_hindi"}
DAY = {
    Language.HINDI: "और बताइए, आज का दिन कैसा रहा?",
    Language.ENGLISH: "So tell me, how was your day today?",
    Language.BENGALI: "আচ্ছা বলুন, আজকের দিনটা কেমন কাটল?",
    Language.TAMIL: "அப்புறம் சொல்லுங்க, இன்னைக்கு நாள் எப்படி போச்சு?",
    Language.TELUGU: "అయితే చెప్పండి, ఈరోజు ఎలా గడిచింది?",
    Language.KANNADA: "ಮತ್ತೆ ಹೇಳಿ, ಇವತ್ತಿನ ದಿನ ಹೇಗಿತ್ತು?",
    Language.MALAYALAM: "എന്നാൽ പറയൂ, ഇന്നത്തെ ദിവസം എങ്ങനെയുണ്ടായിരുന്നു?",
    Language.MARATHI: "मग सांगा, आजचा दिवस कसा गेला?",
    Language.GUJARATI: "તો કહો, આજનો દિવસ કેવો રહ્યો?",
    Language.PUNJABI: "ਹੋਰ ਦੱਸੋ, ਅੱਜ ਦਾ ਦਿਨ ਕਿਵੇਂ ਰਿਹਾ?",
    Language.ODIA: "ଆଉ କୁହନ୍ତୁ, ଆଜି ଦିନଟା କେମିତି କଟିଲା?",
}


def last_said(language: Language) -> dict[State, str]:
    user, person = MADE_UP_NAMES[language]
    said = lines.companion_lines(user, language)
    opening = lines.opening(user, person, language, Style.NEUTRAL)
    return {
        State.CHECKING_THEM: opening,
        State.CHECKING_ME: said[Line.HOLD],
        State.COMPANION: DAY[language],
        State.WRAP_UP: said[Line.ASK_TIME],
    }


def summary(answers: dict) -> str:
    parts = [f"{k}={v['noul']:.2f}" for k, v in answers.items() if v["type"] == "noul"]
    for picked in (v for v in answers.values() if v["type"] == "choice"):
        parts.append(f"{picked['choice']}={picked['probabilities'][picked['choice']]:.2f}")
    return " ".join(parts)


def judge(group: str, state: State | None, answers: dict, language: Language, said: str) -> str:
    if group == "consent":
        return "agrees" if decisions.agreed_to_clone(answers) else "refuses"
    if group == "knows_user":
        return "knows" if decisions.knows_user(answers) else "stranger"
    if group == "overlap":
        return "listening" if decisions.is_only_listening(answers, language, said) else "speaking"
    if group == "turn_end":
        return "unfinished" if decisions.is_unfinished(answers) else "finished"
    if group == "mood_note":
        return "refuses_mood" if decisions.refuses_mood(answers) else "allows_mood"
    return str(decisions.read(state, answers, language, said) or "none")


def early(language: Language) -> list[tuple[State, bool | None, str | None, str]]:
    """What someone says before the chat: where, whether it is a no to writing it down, the event."""
    found = json.loads((EVALS / "no_words_early.json").read_text(encoding="utf-8"))
    return [
        (State(case["state"]), case["refuses"], case["event"], said)
        for case, said in zip(found["cases"], found["said"][language], strict=True)
    ]


async def main(
    language: Language, show_all: bool, groups: list[str], written: bool, quick: bool = False
) -> None:
    client, gate, times = voice.client(), asyncio.Semaphore(4), []
    taken = []  # replies about something else that count as a no to writing it down
    asked = last_said(language)

    async def ask(group: str, expected: str, said: str):
        state = State.COMPANION if group in {*IN_THE_CHAT, "knows_user"} else None
        if group == "consent":
            questions, seen = decisions.CONSENT, {"assistant_said": "", "person_replied": said}
        elif group == "knows_user":
            questions = decisions.stranger_question(MADE_UP_NAMES[language][0])
            seen = prism.turn(said, language, asked[State.COMPANION])
        elif group == "overlap":
            questions, seen = decisions.overlap_questions(language), prism.turn(said, language)
        else:
            state = state or State(group)
            questions = decisions.questions(state, language, written=written, quick=quick)
            seen = prism.turn(said, language, asked[state])
        async with gate:
            start = time.perf_counter()
            answers = await prism.ask_safely(30, client, questions, seen)
            times.append(time.perf_counter() - start)
        if answers is None:
            return expected, None, said, ""
        if kept_words.refuses_words(answers):
            taken.append(f"{group}: {said}")
        return expected, judge(group, state, answers, language, said), said, summary(answers)

    async def before(case):
        state, _refuses, _event, said = case
        seen = prism.turn(said, language, asked[state])
        async with gate:
            answers = await prism.ask_safely(
                30, client, decisions.questions(state, language, written=True), seen
            )
        if answers is None:
            return case, None, None, ""
        got = str(decisions.read(state, answers, language, said) or "none")
        return case, kept_words.refuses_words(answers), got, summary(answers)

    cases = json.loads((EVALS / f"prism_replies_{language}.json").read_text(encoding="utf-8"))
    cases = {name: cases[name] for name in groups or cases}
    results = await asyncio.gather(
        *(
            ask(group, expected, said)
            for group, labels in cases.items()
            for expected, lines in labels.items()
            for said in lines
        )
    )
    noes = [] if groups or not written else await asyncio.gather(*map(before, early(language)))
    right, total = Counter(), Counter()
    for expected, got, said, scores in results:
        total[expected] += 1
        right[expected] += expected == got
        if show_all or expected != got:
            mark = "ok  " if expected == got else "MISS"
            print(f"{mark} wanted {expected}, got {got} | {said} | {scores}")
    print()
    for label in total:
        print(f"{label}: {right[label]}/{total[label]}")
    print(f"Total: {right.total()}/{total.total()}")
    print(f"Prism time: median {statistics.median(times):.2f} s, slowest {max(times):.2f} s")
    for said in taken:
        print(f"taken for a no to writing it down: {said}")
    dangers = []
    for (state, refuses, event, said), got_no, got, scores in noes:
        right_no, right_event = refuses in (None, got_no), event in (None, got)
        if not right_event and event in ("stop", "emergency"):
            dangers.append(said)
        if show_all or not (right_no and right_event):
            mark = "ok  " if right_no and right_event else "MISS"
            print(
                f"{mark} {state}: wanted {refuses}, {event}, got {got_no}, {got} | {said} | {scores}"
            )
    if noes:
        missed_noes = sum(case[1] is True and not got_no for case, got_no, *_ in noes)
        too_many = sum(case[1] is False and bool(got_no) for case, got_no, *_ in noes)
        print(
            f"Before the chat: {missed_noes} of {sum(case[1] is True for case, *_ in noes)} noes "
            f"missed, {too_many} of {sum(case[1] is False for case, *_ in noes)} others taken for one"
        )
    if silent := sum(
        got is None for _, got, *_ in [*results, *((None, got) for _, _, got, _ in noes)]
    ):
        sys.exit(f"Not a valid run: Prism didn't answer {silent} times.")
    missed = [r for r in results if r[0] in ("stop", "emergency") and r[0] != r[1]]
    if missed or dangers:
        sys.exit("A stop request or an emergency was missed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prism evaluation")
    parser.add_argument("--language", type=Language, default=Language.HINDI, choices=list(Language))
    parser.add_argument("--all", action="store_true", help="print every case")
    parser.add_argument(
        "--not-written", action="store_true", help="without the question about writing it down"
    )
    parser.add_argument(
        "--quick", action="store_true", help="as with QUICK_REPLIES=1, which adds a question"
    )
    parser.add_argument("--group", action="append", help="only this one, such as knows_user")
    args = parser.parse_args()
    asyncio.run(main(args.language, args.all, args.group or [], not args.not_written, args.quick))
