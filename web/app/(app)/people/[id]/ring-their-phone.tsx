"use client";

import { type FormEvent, useState } from "react";
import { AskFirst } from "@/components/ask-first";
import { Fold } from "@/components/fold";
import { useMe, useWords } from "@/components/screens";
import { ApiError, api, limitReached, useLoad } from "@/lib/api";
import type { Person, Refusal } from "@/lib/people";
import { field, hint, label, secondary } from "@/lib/ui";

type OnlyHere = "adults_only" | "other_language" | "no_number" | "not_told" | "not_checked";
type State = "ringing" | "connected" | "no_answer" | "busy" | "failed" | "unknown";
type Ring = { on: boolean; cannot: Refusal | OnlyHere | null; state: State | null };

const ONLY_HERE: string[] = ["adults_only", "other_language", "no_number", "not_told", "not_checked"];

/** The AI rings an ordinary phone, once, for this one press. Hidden until the server allows it. */
export function RingTheirPhone({ person }: { person: Person }) {
  const words = useWords();
  const t = words.aiLine;
  const path = `/api/people/${person.id}/phone-ring`;
  const { data: ring, reload } = useLoad<Ring>(useMe()?.rings_phones ? path : null);
  const [busy, setBusy] = useState(false);
  const [late, setLate] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // Someone who hasn't said yes sees why nothing can be pressed here. The other reasons are on this
  // page already.
  const noYet = ring?.cannot === "no_consent" && !person.is_practice;
  if (!ring?.on || (ring.cannot && !noYet && !ONLY_HERE.includes(ring.cannot) && !ring.state)) return null;

  function why(error: unknown) {
    const limit = limitReached(error, words);
    if (limit) return limit;
    if (!(error instanceof ApiError)) return words.didntSave;
    if (error.status === 422) return words.line.wrong;
    const { detail } = error;
    // Someone with an account chose hours. As for a call in the app, only a press says so.
    if (detail === "silent") return words.account.silent(person.name);
    return detail === "other_number" || detail === "other_country" ? t[detail] : null;
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const phone = String(new FormData(event.currentTarget).get("phone"));
    setBusy(true);
    setProblem(null);
    try {
      await api(path, { method: "POST", json: { phone, confirmed: late } });
      reload();
    } catch (error) {
      if (error instanceof ApiError && error.detail === "outside_their_times") setLate(true);
      else {
        setProblem(why(error));
        // The rest is a call that was tried today, or a rule that changed: the server says which.
        reload();
      }
    } finally {
      setBusy(false);
    }
  }

  // A call that nobody could check comes before how it seemed to go. A yes can wait until tomorrow, if
  // today's try is gone.
  const unchecked = ring.cannot === "not_checked";
  const asks = unchecked || (ring.cannot === "not_told" && !ring.state);
  const said = ring.state ?? (ring.cannot as OnlyHere | "no_consent" | null);
  return (
    <Fold title={t.ringTitle} open={unchecked || Boolean(ring.state)}>
      {asks ? (
        <>
          <p className="text-xl">{unchecked ? t.not_checked : t.not_told}</p>
          {/* Whoever was rung knew of it, so after such a call the question is only whether it may go on. */}
          <AskFirst person={person} forPhone again={unchecked} onDone={reload} />
        </>
      ) : said ? (
        <p role="status" className="text-xl">
          {said === "no_consent" ? words.whyNot.no_consent : t[said]}
        </p>
      ) : (
        <form onSubmit={send} className="flex flex-col gap-4">
          <p className="text-xl">{t.ringAbout}</p>
          <label className="flex flex-col gap-2">
            <span className={label}>{t.ringNumber}</span>
            <input
              name="phone"
              type="tel"
              required
              maxLength={24}
              autoComplete="off"
              className={field}
            />
            <span className={hint}>{t.ringKept}</span>
          </label>
          {(problem || late) && (
            <p role="alert" className="text-xl text-danger">
              {problem ?? t.notTheirTime}
            </p>
          )}
          <button type="submit" disabled={busy} className={secondary}>
            {t.ringNow}
          </button>
        </form>
      )}
    </Fold>
  );
}
