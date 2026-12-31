"use client";

import type { Room } from "livekit-client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { alone, Named, Side } from "@/components/alone";
import { LogoMark } from "@/components/logo/logo-mark";
import { asFull, insteadOfLive } from "@/lib/practice/instead";
import { type CallStatus, isMicrophoneDenied, joinCall, talkWithoutAi } from "@/lib/call";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang } from "@/lib/languages";
import type { LogoState } from "@/lib/logo-motion";
import { mayAnswer } from "@/lib/their-side";
import { APP_PAGE, CALL_PAGE } from "@/lib/to-them";
import { Screens } from "@/components/screens";
import { TheirVoice } from "@/components/their-voice";
import { TryLink, TryMammi } from "@/components/try-link";
import { WrittenDown } from "@/components/written-down";
import { ForgetMe } from "./forget-me";
import { ReportVoice } from "./report-voice";
import { secondary } from "@/lib/ui";

type Phase =
  | "ready"
  | "connecting"
  | "live"
  | "ended"
  | "blocked"
  | "failed"
  | "stopped"
  | "busy"
  | "usedUp"
  | "over"
  | "notYours";

/** Nothing more can be done with this link, so there is no button to press again. */
const NO_MORE: Phase[] = ["usedUp", "over", "notYours"];

/** The elephant is the AI, so it leaves the logo only once the AI has left the call. */
function logoFor(phase: Phase, status: CallStatus | null, aiHere: boolean): LogoState {
  if (phase === "ready") return "ringing";
  if (phase === "live") {
    if (status?.state === "connected" && !aiHere) return "together";
    return !status || status.state === "opening" ? "hello" : "company";
  }
  const talked = status?.outcome === "connected" || status?.outcome === "companion";
  return phase === "ended" && talked ? "goodbye" : "calm";
}

/**
 * The page has no data about the person, so the link says which language to use, and whether the user
 * plays them in a `practice` call.
 */
export function CallScreen({ language, practice }: { language: CallLanguage; practice: boolean }) {
  const words = CALL_PAGE[language];
  const router = useRouter();
  const [phase, setPhase] = useState<Phase>("ready");
  const [status, setStatus] = useState<CallStatus | null>(null);
  const [aiHere, setAiHere] = useState(true);
  const [otherHere, setOtherHere] = useState(false);
  const [caption, setCaption] = useState<string | null>(null);
  const [theySpeak, setTheySpeak] = useState(false);
  // Until the server has said whether this browser may answer a practice call, it shows no button.
  const [looking, setLooking] = useState(practice);
  const roomRef = useRef<Room | null>(null);

  useEffect(() => {
    if (!practice) return;
    let active = true;
    mayAnswer().then((may) => {
      if (!active) return;
      if (!may) setPhase("notYours");
      setLooking(false);
    });
    return () => {
      active = false;
    };
  }, [practice]);

  useEffect(() => () => void roomRef.current?.disconnect(), []);

  async function answer() {
    setPhase("connecting");
    setStatus(null);
    setCaption(null);
    try {
      // The call ID sits after the # so that it never reaches a server log.
      const id = window.location.hash.slice(1);
      const response = await fetch(`/api/calls/${encodeURIComponent(id)}/answer`, {
        method: "POST",
      });
      if (response.status === 403) return setPhase("notYours");
      if (response.status === 409) return setPhase("stopped");
      // An hour old, answered as often as it can be, or 422: a part of the address was lost on the way.
      if (response.status === 404 || response.status === 422) return setPhase("over");
      if (response.status === 429) {
        // Only a full line is worth trying again soon. The others are limits for the day.
        const { detail } = await response.json().catch(() => ({}));
        if (practice) return router.replace(insteadOfLive(asFull(detail) ?? "busy", language));
        return setPhase(detail === "busy" ? "busy" : "usedUp");
      }
      if (!response.ok) throw new Error("the call could not be answered");
      roomRef.current = await joinCall(await response.json(), {
        onAudio: () => setPhase("live"),
        onStatus: setStatus,
        onAi: setAiHere,
        onOther: setOtherHere,
        waitsForHelp: true,
        loud: true, // the AI says first that it is one, and that has to be heard
        onCaption: setCaption,
        onSpeaking: setTheySpeak,
        onEnd: () => {
          roomRef.current = null;
          setPhase("ended");
        },
      });
    } catch (error) {
      setPhase(isMicrophoneDenied(error) ? "blocked" : "failed");
    }
  }

  const inCall = phase === "connecting" || phase === "live";
  const emergency = status?.outcome === "emergency";
  const translating = phase === "live" && status?.state === "translating";
  const connected = translating || (phase === "live" && status?.state === "connected");
  const stopped = phase === "stopped" || (phase === "ended" && status?.outcome === "stopped");
  const button =
    "flex min-h-20 w-full items-center justify-center rounded-full px-8 text-3xl font-semibold text-white focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

  return (
    <main
      lang={htmlLang(language)}
      className={`${alone} items-center justify-between gap-8 px-6 py-14 text-center`}
    >
      {!emergency && <Named mark />}
      <div className="flex flex-1 flex-col justify-center gap-4">
        {!emergency && (
          <LogoMark state={logoFor(phase, status, aiHere)} className="mb-4 size-36 self-center lg:self-start" />
        )}
        <h1 aria-live="polite" className="text-4xl leading-snug font-semibold text-balance">
          {emergency
            ? words.callNow112
            : connected
              ? words.bothOnLine
              : looking
                ? words.connecting
                : phase === "over"
                  ? APP_PAGE[language].expired
                  : words[phase]}
        </h1>
        {phase === "notYours" && <p className="text-2xl text-muted">{words.notYoursText}</p>}
        {!emergency && !looking && (phase === "ready" || inCall) && (
          <p className="text-2xl text-muted">
            {!connected
              ? words.aiWillTalk
              : translating
                ? words.aiIsTranslating
                : aiHere
                ? words.aiIsLeaving
                : words.aiHasLeft}
          </p>
        )}
        {emergency && inCall && !aiHere && !otherHere && (
          // Or they go on talking to the AI and wait for an answer.
          <p className="text-2xl text-muted">{words.aiHasLeft}</p>
        )}
        {emergency && inCall && !aiHere && (
          <p className="text-2xl">{otherHere ? words.bothOnLine : words.lineStaysOpen}</p>
        )}
        {translating && <TheirVoice speaks={theySpeak} />}
        {translating && caption && <p className="text-3xl">{caption}</p>}
      </div>
      <Side>
        {translating && (
          <button
            type="button"
            onClick={() => void talkWithoutAi(window.location.hash.slice(1)).catch(() => null)}
            className={`${secondary} min-h-16 text-2xl`}
          >
            {words.withoutAi}
          </button>
        )}
        {emergency ? (
          <div className="flex w-full flex-col gap-4">
            {/* It leaves the call too, so that nothing here gets in the way of the one to 112. */}
            <a
              href="tel:112"
              onClick={() => void roomRef.current?.disconnect()}
              className={`${button} bg-danger`}
            >
              {words.call112}
            </a>
            {inCall && (
              <button
                type="button"
                onClick={() => void roomRef.current?.disconnect()}
                className={`${secondary} min-h-16 text-2xl`}
              >
                {words.hangUp}
              </button>
            )}
          </div>
        ) : (
          !stopped && !looking && !NO_MORE.includes(phase) && (
            <button
              type="button"
              onClick={inCall ? () => void roomRef.current?.disconnect() : answer}
              className={`${button} ${inCall ? "bg-danger" : "bg-accent"}`}
            >
              {inCall ? words.hangUp : phase === "ready" ? words.talk : words.talkAgain}
            </button>
          )
        )}
        {practice && ["blocked", "failed", "over"].includes(phase) && (
          <Screens space={false}>
            <TryLink />
          </Screens>
        )}
        {phase === "notYours" && (
          <Screens space={false}>
            <TryMammi className="w-full" />
          </Screens>
        )}
        {!inCall && !emergency && !looking && (
          <div className="flex w-full flex-col gap-4">
            {!stopped && phase !== "notYours" && (
              <WrittenDown key={phase === "ended" ? "after" : "before"} after={phase === "ended"} language={language} />
            )}
            {!stopped && phase !== "notYours" && <ForgetMe language={language} />}
            <ReportVoice words={words} />
          </div>
        )}
      </Side>
    </main>
  );
}
