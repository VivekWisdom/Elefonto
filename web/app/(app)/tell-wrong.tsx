"use client";

import { useState } from "react";
import { useWords } from "@/components/screens";
import { api } from "@/lib/api";
import { goOnHere } from "@/lib/focus";
import { langOf } from "@/lib/languages";
import { wrong } from "@/lib/tally";
import type { Card } from "@/lib/tell";
import { hint, quiet, secondary } from "@/lib/ui";

/**
 * "That's wrong", below whatever he understood. The press only counts. Then a second question asks
 * whether this one sentence may go to the maker, and shows exactly what would. Nothing goes without
 * that yes. `card` is as the server sent it: the proof fits only that. `onPress` ends his listening for
 * a spoken yes, which would otherwise answer the question that stood here before.
 */
export function Wrong({ card, onPress }: { card: Card; onPress: () => void }) {
  const words = useWords();
  const t = words.tell;
  const { told, outcome, task } = card;
  const [step, setStep] = useState<"no" | "ask" | "busy" | "failed" | "counted" | "sent">("no");
  if (!told) return null;
  const { to_send, ticket, language } = told;

  function press() {
    onPress();
    wrong(card);
    setStep(to_send && ticket ? "ask" : "counted");
  }

  async function send() {
    setStep("busy");
    try {
      const json = { said: to_send, language, outcome, task: task ?? null, ticket };
      await api("/api/tell/sentence", { method: "POST", json });
      setStep("sent");
    } catch {
      setStep("failed");
    }
  }

  if (step === "no") {
    return (
      <button type="button" onClick={press} className={quiet}>
        {t.wrong}
      </button>
    );
  }
  if (step === "counted" || step === "sent") {
    return (
      <p ref={goOnHere} tabIndex={-1} className="text-xl outline-none">
        {step === "sent" ? words.about.thanks : t.counted}
      </p>
    );
  }
  return (
    <div
      role="group"
      aria-labelledby="may-send"
      aria-describedby="to-send send-hint"
      className="flex flex-col gap-3 border-t border-foreground/10 pt-4"
    >
      <p className={hint}>{t.counted}</p>
      <h2 id="may-send" className="text-xl font-semibold">
        {t.maySend}
      </h2>
      <p
        id="to-send"
        lang={to_send && langOf(to_send)}
        className="border-l-4 border-accent pl-4 text-xl wrap-anywhere"
      >
        {to_send}
      </p>
      <p id="send-hint" className={hint}>
        {t.sendHint}
      </p>
      {step === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      <button
        ref={goOnHere}
        type="button"
        disabled={step === "busy"}
        onClick={() => setStep("counted")}
        // It is scrolled to, and both answers have to be above the tabs then.
        className={`${secondary} scroll-mb-44`}
      >
        {t.sendNo}
      </button>
      <button type="button" disabled={step === "busy"} onClick={send} className={secondary}>
        {t.sendYes}
      </button>
    </div>
  );
}
