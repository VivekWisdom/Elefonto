"use client";

import { useEffect, useState } from "react";
import { useWords } from "@/components/screens";
import { explain } from "@/lib/api";
import { isMicrophoneDenied } from "@/lib/call";
import { afterHim, isSpeaking, unlock } from "@/lib/elephant-voice";
import { hearSentence, openEar } from "@/lib/hear-yes";
import { hint, primary } from "@/lib/ui";

type Props = {
  /** Sends what they said. null: somebody spoke, and it couldn't be read. A rejection is shown. */
  onSaid: (clip: Blob | null) => Promise<void>;
  /** Waits for a press first, as after two sentences that led to nothing: a television, perhaps. */
  waits: boolean;
  /** For a browser that can't tell how loud it is: then a press ends each sentence. */
  otherwise: React.ReactNode;
};

/**
 * While he stays open: he listens again as soon as he has said his answer. The microphone is on only
 * while this says so. He stops by himself after a silence, when the tab is hidden and when it rings.
 */
export function Listen({ onSaid, waits, otherwise }: Props) {
  const words = useWords();
  const t = words.tell;
  const [state, setState] = useState<"soon" | "on" | "checking" | "off" | "deaf">(waits ? "off" : "soon");
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(waits ? 0 : 1); // 0: not before a press

  useEffect(() => {
    if (!round) return;
    let here = true;
    async function listen() {
      try {
        for (;;) {
          await new Promise((done) => setTimeout(done, 50)); // he begins once the answer is drawn
          await afterHim();
          if (!here) return;
          const heard = await hearSentence(() => here && setState("on"), () => !here);
          if (!here) return;
          if (heard === "hushed" && isSpeaking()) continue; // he had something more to say
          if (typeof heard === "string") return setState(heard === "deaf" ? "deaf" : "off");
          setState("checking");
          await onSaid(heard.said);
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
    <div className="flex flex-col gap-3">
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      <p role="status" className={`${state === "on" ? "listens" : ""} min-h-7 text-xl font-semibold`}>
        {state === "on" ? t.hearing : state === "checking" ? words.oneMoment : ""}
      </p>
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
        <p className={hint}>{t.silence}</p>
      )}
    </div>
  );
}
