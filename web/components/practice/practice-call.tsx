"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { CallLanguagePicker } from "@/components/call-language";
import { Foot } from "@/components/foot";
import { GoogleSignIn } from "@/components/keep-space";
import { LogoMark } from "@/components/logo/logo-mark";
import { Petals } from "@/components/petals";
import { type Recap, RecapBody } from "@/components/recap-body";
import { useScreenLanguage, useWords } from "@/components/screens";
import type { NoLive } from "@/lib/practice/instead";
import { CALL_LANGUAGE } from "@/lib/call-languages";
import { ALL_LANGUAGES, htmlLang, type Language } from "@/lib/languages";
import type { LogoState } from "@/lib/logo-motion";
import { fromBrowser } from "@/lib/offer";
import { linesIn, loadLines } from "@/lib/practice/lines";
import { aiHere, answer, CAST, JOIN_MS, join, leave, type Line, type Lines, notNow, otherWay, type State } from "@/lib/practice/story";
import { usePractice } from "@/lib/practice/use-practice";
import { card, hint, primary, quiet, secondary, title } from "@/lib/ui";
import { AtHerWindow } from "./picture";

type Props = {
  /** The languages of calls that may be chosen here. The recorded call is there in all of them. */
  offered?: Language[];
  /** The one it starts with. Otherwise it is that of the screens. For English ones, the browser's own, or Hindi. */
  first?: Language;
  /** There is no live call right now, which brought them here. Said kindly, never as an error. */
  full?: NoLive | null;
  /** They chose another language for the call. */
  onLanguage?: (language: Language) => void;
  /** Below the button, before the call: other ways to try. */
  others?: React.ReactNode;
  /** After a call: what to do now, with the one main button. */
  next: React.ReactNode;
};

/** The pictures leave room for the words on a phone, and more of it on a short one. */
const SMALL = {
  before: "@max-3xl:max-h-[24svh]",
  calling: "@max-3xl:max-h-[15svh] @max-3xl:short:max-h-[11svh]",
  over: "@max-3xl:max-h-20",
};

function logoFor({ scene, ...state }: State): LogoState {
  switch (scene) {
    case "ringing":
      return "ringing";
    case "opening":
      return "hello";
    case "asking":
      return "join";
    case "company":
      return "company";
    case "together":
      return aiHere({ scene, ...state }) ? "company" : "together";
    case "talked":
    case "recap":
      return "goodbye";
    default:
      return "calm";
  }
}

/** Someone may not have taken up the landing page's offer of their language, and still speak it. */
const ofBrowser = () => fromBrowser(navigator.languages);
const never = () => () => {};

/** What she would leave behind: made up and written by hand, in the language of the screens. */
function recapOf(lines: Lines): Recap {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(19, 0, 0, 0);
  return {
    state: "ready",
    mood: "bright",
    mood_reason: lines.bloomed,
    mood_reason_code: null,
    notes: [
      { kind: "message", text: lines.jar },
      { kind: "story", text: lines.bloomed },
      { kind: "plan", text: lines.kamla },
    ],
    question: lines.picture,
    suggested_at: tomorrow.toISOString(),
    trend: [],
    call_today: false,
    has_words: false,
  };
}

/**
 * A made-up call from the first ring to its end, which anyone can go through alone. It says what the
 * real one does, but nobody is called, and nothing leaves the browser or is kept.
 */
export function PracticeCall({ offered = ALL_LANGUAGES, first, onLanguage, full, others, next }: Props) {
  const words = useWords();
  const { practice: p, ring: r } = words;
  const reads = useScreenLanguage();
  const [picked, setPicked] = useState<Language | null>(null);
  const own = useSyncExternalStore(never, ofBrowser, () => undefined);
  const wanted = picked ?? first ?? (reads === "en" ? (own ?? "hi") : reads);
  const { state, change, language, secondsLeft, start, sound } = usePractice(wanted);
  const [mine, setMine] = useState(linesIn(reads)); // for whoever doesn't speak the call's language
  const heading = useRef<HTMLHeadingElement>(null);
  const said = useRef<HTMLDivElement>(null);
  const { scene, choice } = state;

  useEffect(() => {
    let active = true;
    loadLines(reads).then(
      () => active && setMine(linesIn(reads)),
      () => null, // without them the call is in its own language only
    );
    return () => {
      active = false;
    };
  }, [reads]);

  const over = scene === "talked" || scene === "recap";
  const calling = scene !== "before" && !over;
  // The button that was pressed is gone, so go on where the news is.
  useEffect(() => {
    if (scene !== "before") heading.current?.focus({ preventScroll: true });
  }, [scene]);

  // On a short phone the newest line and the buttons matter more than what is above them.
  useEffect(() => {
    if (calling) window.scrollTo(0, document.documentElement.scrollHeight);
    else if (over) window.scrollTo(0, 0);
  }, [state, calling, over]);

  const { them, you } = CALL_LANGUAGE[reads];
  const lines = linesIn(language);
  const last = state.said.at(-1);
  const here = aiHere(state);
  const [headline, note]: [string, string?] = {
    before: [p.title(them), p.text(you)] as [string, string?],
    ringing: [r.phoneRinging] as [string],
    opening: [r.answered(them), last === "opening" ? r.introducingInAi : r.askingIfFree] as [string, string],
    asking: [r.free(them), p.timeLeft] as [string, string],
    together: [r.talking(them), here ? r.aiLeaving : r.aiLeft] as [string, string],
    talked: [r.youTalked(them), p.noRecap] as [string, string],
    company: [r.withAi(them), state.ranOut ? `${p.ranOut} ${p.listenIn}` : p.listenIn] as [string, string],
    recap: [r.talkedToAi(them)] as [string],
  }[scene];

  /** A line of the call, with the same below it for someone who reads another language. */
  const both = (line: Line) => (
    <>
      <span lang={htmlLang(language)} className="block">
        {lines?.[line]}
      </span>
      {reads !== language && mine && (
        <span lang={htmlLang(reads)} className="mt-0.5 block text-lg leading-snug font-normal">
          {mine[line]}
        </span>
      )}
    </>
  );
  const names = { ai: "AI", companion: "AI", mammi: them, you, recap: "" };

  return (
    <div data-calling={calling || undefined} className="@container relative flex flex-1 flex-col">
      <div className="flex flex-1 flex-col gap-4 short:gap-3 @3xl:grid @3xl:grid-cols-2 @3xl:content-start @3xl:items-start @3xl:gap-x-12 @3xl:pt-[8svh]">
      <div className="flex flex-col gap-3 @max-3xl:contents @3xl:sticky @3xl:top-8">
        {/* In view the whole time, whatever is scrolled. */}
        <div className="sticky top-2 z-20 flex items-center justify-between gap-3">
          <p className="rounded-2xl bg-[#f2b134] px-4 py-1.5 text-lg leading-snug font-semibold text-[#2b211b] short:text-base">
            {p.label(them)}
          </p>
          {calling && sound.here && (
            <button
              type="button"
              aria-pressed={!sound.muted}
              aria-label={p.sound}
              onClick={() => sound.mute(!sound.muted)}
              className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-foreground/20 bg-background focus-visible:outline-4 focus-visible:outline-foreground"
            >
              <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M4 9h4l5-4v14l-5-4H4Z" />
                <path d={sound.muted ? "M17 9l5 6M22 9l-5 6" : "M16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11"} />
              </svg>
            </button>
          )}
        </div>
        <div className="on-green relative flex items-center justify-center gap-2 overflow-clip rounded-3xl p-3 md:p-5">
          <LogoMark
            state={logoFor(state)}
            left={scene === "asking" ? secondsLeft / (JOIN_MS / 1000) : 1}
            className={`w-2/5 max-w-40 ${SMALL[over ? "over" : calling ? "calling" : "before"]}`}
          />
          <AtHerWindow
            scene={scene}
            speaking={state.saying && last !== undefined && CAST[last] === "mammi"}
            className={`w-3/5 max-w-72 ${SMALL[over ? "over" : calling ? "calling" : "before"]}`}
          />
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-4">
        {full && scene === "before" && (
          <p role="status" className="border-l-4 border-accent pl-3 text-xl leading-snug font-semibold short:text-lg">
            {(full === "busy" ? p.allBusy : full === "away" ? p.away : p.doneToday)(them)}
          </p>
        )}
        <div aria-live={over ? undefined : "polite"} className="flex flex-col gap-1">
          <h1 ref={heading} tabIndex={-1} className={`${title} max-md:text-3xl max-md:short:text-2xl focus:outline-none`}>
            {headline}
          </h1>
          {note && !choice && <p className="text-xl leading-snug text-muted short:text-lg">{note}</p>}
        </div>
        {reads !== language && mine && ["ringing", "opening"].includes(scene) && (
          <p className="border-l-4 border-accent pl-3 text-lg leading-snug font-semibold">
            {p.twoLanguages(words.callLanguages[language], words.callLanguages[reads])}
          </p>
        )}
        {scene === "asking" && (
          <p className="text-6xl font-semibold text-accent tabular-nums" aria-hidden>
            {secondsLeft.toLocaleString(words.locale)}
          </p>
        )}

        {["opening", "together", "company"].includes(scene) && (
          <div
            ref={said}
            role="log"
            aria-label={p.said}
            tabIndex={-1}
            className="flex flex-1 flex-col justify-end gap-2 focus:outline-none @3xl:min-h-80 @3xl:flex-none"
          >
            {state.said.slice(-2).map((line, at, shown) => {
              const byYou = CAST[line] === "you";
              const old = at < shown.length - 1;
              return (
                <div
                  key={line}
                  className={`max-w-[92%] rounded-3xl px-4 py-2.5 ${byYou ? "self-end rounded-br-md bg-accent text-white" : `self-start rounded-bl-md ${CAST[line] === "mammi" ? "bg-white shadow-sm shadow-foreground/10" : "bg-[#dbe8df]"}`} ${old ? `opacity-70 @max-3xl:text-lg ${choice ? "@max-3xl:hidden" : ""}` : "said"} text-xl short:text-lg leading-snug font-semibold`}
                >
                  <span className="block text-base font-normal opacity-80">{names[CAST[line]]}</span>
                  {both(line)}
                </div>
              );
            })}
          </div>
        )}

        {scene === "before" && (
          <CallLanguagePicker
            title={words.callLanguage.tryWhich}
            value={wanted}
            offered={offered}
            onChange={(language) => {
              setPicked(language);
              onLanguage?.(language);
            }}
          />
        )}

        {scene === "recap" && (
          <>
            <div className={card}>
              <RecapBody recap={recapOf(mine ?? linesIn("en")!)} person={them} byHand />
            </div>
            <p className="rounded-3xl border-2 border-dashed border-foreground/30 px-5 py-3 text-xl">{p.private(them)}</p>
          </>
        )}

        {!sound.here && ["ringing", "opening"].includes(scene) && <p className={hint}>{p.noSound}</p>}
        {sound.refused && !over && (
          <button type="button" onClick={sound.allow} className={secondary}>
            {p.allowSound}
          </button>
        )}

        {scene === "before" && (
          <>
            <Foot>
              <button type="button" onClick={start} className={primary}>
                {r.call(them)}
              </button>
            </Foot>
            {full === "network_limit" && (
              <>
                <p className={hint}>{words.limits.network_limit}</p>
                <GoogleSignIn />
              </>
            )}
            {others}
          </>
        )}
        {scene === "asking" && (
          <Foot>
            <button type="button" onClick={() => change(join)} className={primary}>
              {r.join}
            </button>
            <button type="button" onClick={() => change(notNow)} className={secondary}>
              {r.notNowButton}
            </button>
          </Foot>
        )}
        {choice && (
          <Foot>
            <div role="group" aria-label={p.answer} className="flex flex-col gap-2">
              <p aria-hidden className={`${hint} short:hidden`}>
                {p.answer}
              </p>
              {choice.map((line) => (
                <button
                  key={line}
                  type="button"
                  onClick={() => {
                    change((now) => answer(now, line));
                    said.current?.focus({ preventScroll: true });
                  }}
                  className="min-h-14 rounded-3xl border-2 border-accent bg-white px-5 py-2 text-left text-xl leading-snug font-semibold short:text-lg focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground"
                >
                  {both(line)}
                </button>
              ))}
            </div>
          </Foot>
        )}
        {scene === "together" && !here && !choice && (
          <button type="button" onClick={() => change(leave)} className={quiet}>
            {r.leave}
          </button>
        )}
        {scene === "company" && (
          <Foot>
            <button type="button" onClick={() => change(join)} className={primary}>
              {r.join}
            </button>
            <button type="button" onClick={() => change(leave)} className={quiet}>
              {p.toRecap}
            </button>
          </Foot>
        )}
        {over && (
          <>
            {!(state.seen.together && state.seen.company) ? (
              <button type="button" onClick={() => change(otherWay)} className={secondary}>
                {scene === "talked" ? p.ifBusy : p.ifFree}
              </button>
            ) : (
              <button type="button" onClick={start} className={quiet}>
                {r.ringAgain}
              </button>
            )}
            {next}
          </>
        )}
      </div>
      </div>
      {scene === "talked" && <Petals className="absolute inset-x-0 top-0 h-svh" third="#e0ab74" />}
    </div>
  );
}
