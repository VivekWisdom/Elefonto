"use client";

import { useEffect, useState } from "react";
import { useWords } from "@/components/screens";
import { explain } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import { afterHim, isQuiet, isSpeaking, unlock } from "@/lib/elephant-voice";
import { hearSentence, openEar } from "@/lib/hear-yes";
import { hint, primary } from "@/lib/ui";

/** What comes by itself once he has said his line: the second thing they asked for. */
export function Then({ onNow }: { onNow: () => void }) {
  useEffect(() => {
    let here = true;
    async function go() {
      await new Promise((done) => setTimeout(done, isQuiet() ? 2500 : 600)); // time to read it
      await afterHim();
      if (here) onNow();
    }
    void go();
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, for the thing before it
  }, []);
  return null;
}

type Props = {
  /** Sends what they said. null: somebody spoke, and it couldn't be read. A rejection is shown.
   * `over`: they spoke up while he was speaking. */
  onSaid: (clip: Blob | null, over: boolean) => Promise<void>;
  /** Waits for a press first, as after two sentences that led to nothing: a television, perhaps. */
  waits: boolean;
  /** They may speak up while he does, and then he stops. */
  overHim?: boolean;
  /** For a browser that can't tell how loud it is: then a press ends each sentence. */
  otherwise: React.ReactNode;
  /** What one can say, beside the line on a phone. */
  example?: string;
};

/**
 * While he stays open: he listens again as soon as he has said his answer. The microphone is on only
 * while this says so, with `overHim` also while he speaks. He stops by himself after a silence, when the tab is hidden and when it rings.
 */
export function Listen({ onSaid, waits, overHim = false, otherwise, example }: Props) {
  const words = useWords();
  const t = words.tell;
  const [state, setState] = useState<"soon" | "on" | "checking" | "off" | "deaf">(waits ? "off" : "soon");
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(waits ? 0 : 1); // 0: not before a press

  useEffect(() => {
    if (!round) return;
    let here = true;
    async function listen() {
      let over = overHim;
      try {
        for (;;) {
          await new Promise((done) => setTimeout(done, 50)); // he begins once the answer is drawn
          if (!over) await afterHim();
          if (!here) return;
          const heard = await hearSentence(() => here && setState("on"), () => !here, over);
          if (!here) return;
          if (heard === "hushed" && isSpeaking()) {
            over = false; // he had something more to say, or he would hear himself
            continue;
          }
          if (typeof heard === "string") return setState(heard === "deaf" ? "deaf" : "off");
          setState("checking");
          await onSaid(heard.said, heard.over);
          return;
        }
      } catch (reason) {
        if (!here) return;
        const refused = isMicrophoneDenied(reason);
        setError(refused ? words.record.allowMicrophone : explain(reason, words.record.failed, words));
        setState("off");
      }
    }
    void listen();
    return () => {
      here = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a new round only by a press
  }, [round]);

  if (state === "deaf") return otherwise;
  return (
    <div className="flex flex-col gap-3 max-lg:contents">
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {/* It stays in view while a long form passes under it. */}
      <div className={`flex min-w-0 items-baseline gap-2 max-lg:sticky max-lg:top-0 max-lg:z-10 max-lg:bg-background ${state === "off" ? "max-lg:hidden" : ""}`}>
        <p role="status" className={`${state === "on" ? "listens" : ""} min-h-7 text-xl font-semibold`}>
          {state === "on" ? (
            <>
              <span className="wide:hidden">{t.hears}</span>
              <span className="hidden wide:inline">{t.hearing}</span>
            </>
          ) : state === "checking" ? (
            words.oneMoment
          ) : (
            ""
          )}
        </p>
        {state === "on" && example && (
          <p className="min-w-0 flex-1 truncate text-lg text-muted wide:hidden">“{example}”</p>
        )}
      </div>
      {state === "off" ? (
        <button
          type="button"
          className={primary}
          onClick={() => {
            unlock();
            openEar();
            setError(null);
            setState("soon");
            setRound(round + 1);
          }}
        >
          {words.moment.say}
        </button>
      ) : (
        <p className={`${hint} hidden wide:block`}>{t.silence}</p>
      )}
    </div>
  );
}
