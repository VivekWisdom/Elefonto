"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { CALL_PAGE, MESSAGE_LINK, MESSAGE_PAGE } from "@/lib/to-them";
import { danger, secondary } from "@/lib/ui";

type Props = { language: CallLanguage; code: () => string; onStopped: () => void };

/** Ends messages and calls from this person, as final as saying it. It asks once more. */
export function StopButton({ language, code, onStopped }: Props) {
  const t = MESSAGE_LINK[language];
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function stop() {
    setBusy(true);
    setFailed(false);
    try {
      await api("/api/messages/stop", { method: "POST", json: { code: code() } });
      onStopped();
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  if (!asking) {
    return (
      <button type="button" className={`${secondary} text-danger`} onClick={() => setAsking(true)}>
        {t.stop}
      </button>
    );
  }
  return (
    <section className="flex w-full flex-col gap-4 rounded-2xl border-2 border-danger px-5 py-5 text-left">
      <p role="status" className="text-xl font-semibold">
        {t.stopAsk}
      </p>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {MESSAGE_PAGE[language].failed}
        </p>
      )}
      {/* The safe one comes first, so that a double tap can't end anything. */}
      <button type="button" disabled={busy} className={secondary} onClick={() => setAsking(false)}>
        {CALL_PAGE[language].reportNo}
      </button>
      <button type="button" disabled={busy} className={danger} onClick={() => void stop()}>
        {t.stopYes}
      </button>
    </section>
  );
}
