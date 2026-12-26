"use client";

import { useState } from "react";
import type { CALL_PAGE } from "@/lib/to-them";
import { quiet, secondary } from "@/lib/ui";

type Props = { words: (typeof CALL_PAGE)[keyof typeof CALL_PAGE] };

/** For whoever got the call. It asks once more, because the copy is deleted at once. */
export function ReportVoice({ words }: Props) {
  const [step, setStep] = useState<"closed" | "asking" | "sending" | "failed" | "done">("closed");

  async function report() {
    setStep("sending");
    // The call ID sits after the #, as for answering.
    const id = encodeURIComponent(window.location.hash.slice(1));
    const response = await fetch(`/api/calls/${id}/report-voice`, { method: "POST" }).catch(() => null);
    setStep(response?.ok ? "done" : "failed");
  }

  if (step === "done") {
    return (
      <p role="status" className="text-xl">
        {words.reported}
      </p>
    );
  }
  if (step === "closed") {
    return (
      <button type="button" onClick={() => setStep("asking")} className={quiet}>
        {words.report}
      </button>
    );
  }
  return (
    <div className="flex w-full flex-col gap-3">
      <p className="text-xl">{words.reportAsk}</p>
      {step === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.reportFailed}
        </p>
      )}
      <button
        type="button"
        onClick={report}
        disabled={step === "sending"}
        className={`${secondary} text-danger`}
      >
        {words.reportYes}
      </button>
      <button
        type="button"
        onClick={() => setStep("closed")}
        disabled={step === "sending"}
        className={quiet}
      >
        {words.reportNo}
      </button>
    </div>
  );
}
