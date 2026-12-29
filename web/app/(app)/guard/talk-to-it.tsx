"use client";

import { useCallback, useEffect, useState } from "react";
import { useLine } from "@/app/talk/line";
import { useWords } from "@/components/screens";
import { api, limitReached } from "@/lib/api";
import { type Access, isMicrophoneDenied } from "@/lib/call";
import type { CallLanguage } from "@/lib/call-languages";
import { type Going, newSigns } from "@/lib/guard";
import { ALL_LANGUAGES } from "@/lib/languages";
import { danger, field, heading, hint, label, primary } from "@/lib/ui";

const LOOK_MS = 1000;

/** A real call with the voice, as a stranger. What it did is read from the server while it goes on. */
export function TalkToIt({ onEnd }: { onEnd: () => void }) {
  const words = useWords();
  const t = words.guard;
  const [language, setLanguage] = useState<CallLanguage | "">("");
  const [call, setCall] = useState<string | null>(null);
  const [going, setGoing] = useState<Going | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const look = useCallback(async (id: string) => {
    const found = await api<Going>(`/api/guard/calls/${id}`).catch(() => null);
    if (found) setGoing(found);
    return found;
  }, []);
  const { enter, hangUp } = useLine(() => {
    const id = call;
    setCall(null);
    // What it decided last is saved a moment after the line is closed.
    if (id) setTimeout(() => void look(id).then(onEnd), 2 * LOOK_MS);
  });

  useEffect(() => {
    if (!call) return;
    const timer = setInterval(() => void look(call), LOOK_MS);
    return () => clearInterval(timer);
  }, [call, look]);

  async function start() {
    setBusy(true);
    setError(null);
    setGoing(null);
    try {
      const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
      microphone.getTracks().forEach((track) => track.stop());
      const { id, ...access } = await api<Access & { id: string }>("/api/guard/calls", {
        method: "POST",
        json: { language: language || null },
      });
      setCall(id);
      await enter(access);
    } catch (reason) {
      setCall(null);
      setError(
        limitReached(reason, words) ??
          (isMicrophoneDenied(reason) ? words.ring.allowMicrophone : words.ring.couldntJoin),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className={heading}>{t.talk}</h2>
      <p className={hint}>{t.talkAbout}</p>
      <label className="flex flex-col gap-2">
        <span className={label}>{t.language}</span>
        <select
          value={language}
          disabled={busy || call !== null}
          onChange={(event) => setLanguage(event.target.value as CallLanguage | "")}
          className={field}
        >
          <option value="">{t.finds}</option>
          {ALL_LANGUAGES.map((one) => (
            <option key={one} value={one}>
              {words.callLanguages[one]}
            </option>
          ))}
        </select>
      </label>
      {call ? (
        <button type="button" className={danger} onClick={hangUp}>
          {words.ring.leave}
        </button>
      ) : (
        <button type="button" disabled={busy} className={primary} onClick={() => void start()}>
          {busy ? words.oneMoment : t.talk}
        </button>
      )}
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {going && (
        <ol aria-live="polite" className="flex flex-col gap-2 text-lg">
          {going.steps.map((step, at) => (
            <li key={at} className="border-l-4 border-foreground/20 pl-3 text-muted">
              {step.why && <p>{t.why[step.why]}</p>}
              {newSigns(going.steps[at - 1]?.signs ?? [], step.signs).map((sign) => (
                <p key={sign} className="font-semibold text-danger">
                  {t.sign[sign]}
                </p>
              ))}
            </li>
          ))}
          {going.outcome && (
            <li className="text-xl font-semibold">
              {t.over} · {t.outcome[going.outcome]}
            </li>
          )}
        </ol>
      )}
    </section>
  );
}
