"use client";

import { useState } from "react";
import { useWords } from "@/components/screens";
import { ApiError, api, limitReached } from "@/lib/api";
import type { Person } from "@/lib/people";
import { whyNoPhone } from "@/lib/phones";
import { secondary } from "@/lib/ui";

/** The AI rings their ordinary phone, once, for this one press. */
export function RingNow({ person, onDone }: { person: Person; onDone: () => void }) {
  const words = useWords();
  const t = words.aiLine;
  const [busy, setBusy] = useState(false);
  const [late, setLate] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  function why(error: unknown) {
    const limit = limitReached(error, words);
    if (limit) return limit;
    if (!(error instanceof ApiError)) return words.didntSave;
    if (error.status === 422) return words.line.wrong;
    // Someone with an account chose hours. As for a call in the app, only a press says so.
    const here = ["silent", "other_number", "other_country", "no_minutes", "too_many_calls"];
    return here.includes(String(error.detail)) ? whyNoPhone(error.detail, person.name, words) : null;
  }

  async function ring() {
    setBusy(true);
    setProblem(null);
    try {
      await api(`/api/people/${person.id}/phone-ring`, { method: "POST", json: { confirmed: late } });
      onDone();
    } catch (error) {
      if (error instanceof ApiError && error.detail === "outside_their_times") setLate(true);
      else {
        setProblem(why(error));
        // The rest is a call that was tried today, or a rule that changed: the server says which.
        onDone();
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className="text-xl">{t.ringAbout}</p>
      {(problem || late) && (
        <p role="alert" className="text-xl text-danger">
          {problem ?? t.notTheirTime}
        </p>
      )}
      <button type="button" disabled={busy} className={secondary} onClick={ring}>
        {t.ringNow}
      </button>
    </>
  );
}
