"use client";

import { useState } from "react";
import { api, explain, useLoad } from "@/lib/api";
import { sayGoodbye } from "@/lib/farewell";
import { forgetFamilyCalls } from "@/lib/family/kept";
import { forgetPhoneCalls } from "@/lib/phones";
import { forgetGreeting } from "@/lib/greeting";
import { stopHere } from "@/lib/notify";
import type { Me } from "@/lib/people";
import { danger, secondary } from "@/lib/ui";
import { leavePhoneApp } from "./phone-app";
import { remember, useWords } from "./screens";

/** The last thing in Settings. It says what goes before the first press, and asks once more. */
export function DeleteEverything() {
  const words = useWords();
  const t = words.voice;
  const { data: me } = useLoad<Me>("/api/me");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  async function forget() {
    setBusy(true);
    setFailed(null);
    try {
      await api("/api/me", { method: "DELETE" });
      await stopHere();
      leavePhoneApp();
      forgetGreeting();
      forgetFamilyCalls();
      forgetPhoneCalls();
      sayGoodbye(t.forgotten);
      remember("en");
      // The front page, loaded afresh and in place of this one, so that Back can't show it again.
      window.location.replace("/");
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label={t.forgetMe}
      className="flex flex-col gap-4 rounded-2xl border-2 border-danger px-5 py-5"
    >
      <p className="flex items-center gap-3 text-xl font-semibold text-danger">
        <svg viewBox="0 0 24 24" aria-hidden className="size-8 shrink-0 fill-none stroke-current stroke-2">
          <path d="M12 3 22 20H2Z M12 10v4 M12 17v.01" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="min-w-0 wrap-anywhere">{t.forgetMeWarning}</span>
      </p>
      {me?.has_line && <p className="text-lg font-semibold">{t.forgetMeLine}</p>}
      {asking ? (
        <>
          <p role="status" className="text-xl font-semibold">
            {t.forgetMeSure}
          </p>
          {/* The safe one comes first, so that a double tap can't delete anything. */}
          <button type="button" disabled={busy} className={secondary} onClick={() => setAsking(false)}>
            {words.keepIt}
          </button>
          <button type="button" disabled={busy} className={danger} onClick={() => void forget()}>
            {t.forgetMeConfirm}
          </button>
        </>
      ) : (
        <button type="button" className={danger} onClick={() => setAsking(true)}>
          {t.forgetMeConfirm}
        </button>
      )}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, t.forgetMeFailed, words)}
        </p>
      )}
    </section>
  );
}
