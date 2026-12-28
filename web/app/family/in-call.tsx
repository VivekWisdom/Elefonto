"use client";

import { type RefObject, useEffect, useState } from "react";
import { LogoMark } from "@/components/logo/logo-mark";
import type { FamilyRoom, Snapshot } from "@/lib/family/call";
import type { Hosting } from "@/lib/family/kept";
import { aiIs, lastSpeaker, type Line, type Place } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";
import type { Language } from "@/lib/languages";
import { Captions, type Size } from "./captions";
import { More, Question } from "./more";
import { MicOff, MicOn, WhoIsHere } from "./who-is-here";

type Props = {
  words: FamilyWords;
  language: Language;
  now: Snapshot;
  places: Place[];
  lines: Line[];
  /** Which line the AI says right now, and whose it is. */
  aloud: { from: string; id: string } | null;
  /** Somebody, or the AI, wants to hear the last thing again. */
  askedBy: { name: string | null } | null;
  host: Hosting | null;
  room: RefObject<FamilyRoom | null>;
  onSpeak: (language: Language) => Promise<void>;
  onBringBack: () => Promise<void>;
  onNewLink: (code: string) => void;
  onEnded: () => void;
};

const button =
  "flex min-h-14 min-w-0 items-center wrap-break-word short:min-h-12 justify-center gap-2 rounded-full px-3 py-1 text-center text-lg leading-tight font-semibold disabled:opacity-50 focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground";
const plain = `${button} border-2 border-foreground/25 bg-white`;

/** How long the AI may be on its way. After that the page says that it isn't here, which is true. */
const COMING_MS = 25_000;

function useLate(coming: boolean) {
  const [late, setLate] = useState(false);
  useEffect(() => {
    if (!coming) return;
    const timer = setTimeout(() => setLate(true), COMING_MS);
    return () => {
      clearTimeout(timer);
      setLate(false);
    };
  }, [coming]);
  return late;
}

/** The call itself. Who is here never moves, and what was said last is the largest thing on it. */
export function InCall(props: Props) {
  const { words: t, language, now, places, lines, aloud, askedBy, host, room, onSpeak, onBringBack, onNewLink, onEnded } = props;
  const [size, setSize] = useState<Size>("normal");
  const [more, setMore] = useState(false);
  const [asked, setAsked] = useState<string | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [sending, setSending] = useState<"no" | "asking" | "sent">("no");
  const late = useLate(aiIs(now.status, now.ai) === "coming");
  const { me, status, ai } = now;

  useEffect(() => {
    if (!asked) return;
    const timer = setTimeout(() => setAsked(null), 5000);
    return () => clearTimeout(timer);
  }, [asked]);

  const found = aiIs(status, ai);
  const theAi = found === "coming" && late ? "away" : found;
  const last = lastSpeaker(lines, now.spoke, me.identity, places);
  const alone = !places.some((one) => one.here);
  const label = { here: t.aiHere, coming: t.aiComing, away: t.aiAway }[theAi];
  const why = theAi === "away" ? (status?.why ? t.why[status.why] : t.aiAwayAbout) : null;

  async function micPressed() {
    if (now.mic !== "none") return room.current?.mute(now.mic === "on");
    setBlocked((await room.current?.askForMic()) === "blocked");
  }

  // One line for whatever matters most right now, in one place.
  const notice = now.comingBack
    ? t.comingBack
    : askedBy
      ? askedBy.name
        ? t.asksAgain(askedBy.name)
        : t.aiAsksAgain
      : asked
        ? t.askedAgain(asked)
        : blocked && now.mic === "none"
          ? t.micBlocked
          : now.mic === "none"
            ? t.noMic
            : now.mic === "off"
              ? t.muted
              : status?.onlyWritten && theAi === "here"
                ? t.onlyWritten
                : why && !alone
                  ? why
                  : null;

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-2 px-3 pt-2 md:max-w-5xl md:gap-4 md:px-8 md:pt-6">
      <div className="flex items-center gap-2 tight:flex-wrap">
        <LogoMark state={theAi === "away" ? "together" : "company"} className="size-11 tight:hidden" />
        <h1
          role="status"
          className={`min-w-0 rounded-2xl px-3 py-1.5 text-lg leading-tight font-semibold ${theAi === "away" ? "bg-foreground/10" : "bg-[#f2b134]"}`}
        >
          {label}
        </h1>
        {/* It says itself, as soon as it is there, that there is this button. */}
        {theAi === "here" && (
          <button
            type="button"
            disabled={sending === "sent"}
            onClick={() => setSending("asking")}
            className="ml-auto min-h-12 rounded-full border-2 border-foreground/25 bg-white px-3 text-base leading-tight font-semibold wrap-break-word disabled:opacity-50"
          >
            {t.withoutAi}
          </button>
        )}
      </div>
      {theAi === "here" && sending === "asking" && (
        <Question
          words={t}
          ask={t.sendAiAsk}
          yes={t.sendAiYes}
          onNo={() => setSending("no")}
          onYes={() => {
            setSending("sent");
            void room.current?.sendAiAway().catch(() => setSending("no"));
            setTimeout(() => setSending("no"), 8000); // it is gone by then, or they may press again
          }}
        />
      )}
      <div className="flex flex-1 flex-col gap-2 md:grid md:grid-cols-[20rem_1fr] md:gap-8">
        <WhoIsHere words={t} me={me} places={places} aloud={aloud?.from ?? null} />
        <div className="flex min-h-0 flex-1 flex-col gap-2">
          {now.silent && (
            <button type="button" onClick={() => void room.current?.allowSound()} className={`${button} bg-accent text-white`}>
              {t.sound}
            </button>
          )}
          <p
            role="status"
            className={`rounded-2xl px-3 py-2 text-lg leading-snug font-semibold empty:hidden ${askedBy ? "bg-accent text-white" : "bg-foreground/10"}`}
          >
            {notice}
          </p>
          <Captions words={t} me={me.identity} language={language} lines={lines} aloud={aloud?.id ?? null} size={size}>
            {alone ? (
              <>
                <p className="text-2xl font-semibold text-foreground">{t.nobodyElse}</p>
                <p>{t.nobodyElseAbout}</p>
              </>
            ) : theAi === "away" ? null : (
              <p>{t.saidHere}</p>
            )}
          </Captions>
        </div>
      </div>
      <div className="sticky bottom-0 z-20 -mx-3 grid grid-cols-[repeat(auto-fit,minmax(min(100%,8.5rem),1fr))] gap-2 bg-background px-3 pt-1 pb-3 tight:static md:mx-0 md:px-0 md:pb-6">
        <button
          type="button"
          disabled={!last || now.comingBack}
          className={plain}
          onClick={() => {
            if (!last) return;
            setAsked(last.name);
            void room.current?.sayAgain(last.identity).catch(() => setAsked(null));
          }}
        >
          {t.again}
        </button>
        <button type="button" className={plain} onClick={() => setMore(true)}>
          {t.more}
        </button>
        <button
          type="button"
          disabled={now.comingBack}
          onClick={() => void micPressed()?.catch(() => null)}
          className={`${now.mic === "on" ? plain : `${button} bg-accent text-white`}`}
        >
          {now.mic === "on" ? <MicOn className="size-7 shrink-0" /> : <MicOff className="size-7 shrink-0" />}
          <span className="min-w-0">{now.mic === "none" ? t.useMic : now.mic === "on" ? t.mute : t.unmute}</span>
        </button>
        <button type="button" onClick={() => void room.current?.leave()} className={`${button} bg-danger text-white`}>
          {t.leave}
        </button>
      </div>
      {more && (
        <More
          words={t}
          language={language}
          myName={me.name}
          places={places}
          size={size}
          onSize={setSize}
          host={host}
          sentAway={status?.why === "stopped"}
          onSpeak={onSpeak}
          onBringBack={onBringBack}
          onNewLink={onNewLink}
          onEnded={onEnded}
          onClose={() => setMore(false)}
        />
      )}
    </main>
  );
}
