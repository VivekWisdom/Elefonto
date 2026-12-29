"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import { forToday, type GuardPage, type Sign, type StrangerCall } from "@/lib/guard";
import { clockIn, dateIn, dayAndMonth, ownZone } from "@/lib/times";
import { hint, quiet } from "@/lib/ui";
import { boxed } from "./columns";
import { FraudWarning } from "./fraud-warning";
import { useMe, useWords } from "./screens";

const REFRESH_MS = 30_000;

export function Signs({ signs }: { signs: Sign[] }) {
  const t = useWords().guard;
  if (!signs.length) return null;
  return (
    <div>
      <p className={hint}>{t.noticed}</p>
      <ul className="list-disc pl-6 text-lg">
        {signs.map((sign) => (
          <li key={sign}>{t.sign[sign]}</li>
        ))}
      </ul>
    </div>
  );
}

/** What the user reads of a call that is over, on Today, on the guard's page and after trying it. */
export function WhatHappened({
  call: { outcome, signs, worrying, unchecked, message },
}: {
  call: Pick<StrangerCall, "outcome" | "signs" | "worrying" | "unchecked" | "message">;
}) {
  const t = useWords().guard;
  return (
    <div className="flex w-full min-w-0 flex-col gap-3 wrap-anywhere">
      {outcome === "emergency" && (
        <p className="text-xl font-semibold text-danger">{t.danger}</p>
      )}
      {message && (
        <div>
          <p className={hint}>{t.said}</p>
          <p className="text-xl">“{message}”</p>
        </div>
      )}
      {worrying && <FraudWarning caution="fraud" />}
      {unchecked && <FraudWarning caution="unchecked" />}
      <Signs signs={signs} />
    </div>
  );
}

type ListProps = { calls: StrangerCall[]; onGone: () => void; open?: boolean };

/** One line for each, which opens. An emergency is open from the start. */
export function StrangerCalls({ calls, onGone, open }: ListProps) {
  const words = useWords();
  const t = words.guard;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const zone = ownZone();

  async function forget(id: string) {
    setBusy(true);
    setError(false);
    try {
      await api(`/api/guard/calls/${id}`, { method: "DELETE" });
      onGone();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {calls.map((call) => {
        const at = new Date(call.created_at);
        const red = call.outcome === "emergency" || call.worrying;
        return (
          <details
            key={call.id}
            open={open || call.outcome === "emergency"}
            className="border-t border-foreground/10 py-1 first-of-type:mt-2"
          >
            <summary className="min-h-12 cursor-pointer py-2 text-xl">
              <span className={`font-semibold ${red ? "text-danger" : ""}`}>
                {t.outcome[call.outcome]}
              </span>
              <span className={hint}>
                {" · "}
                {call.name && `${t.onPhoneOf(call.name)} · `}
                {dateIn(zone, at) !== dateIn(zone) && `${dayAndMonth(at, words)}, `}
                {clockIn(zone, at, words)}
              </span>
            </summary>
            <div className="flex flex-col items-start gap-2 pb-2">
              <WhatHappened call={call} />
              <button
                type="button"
                disabled={busy}
                className={quiet}
                onClick={() => forget(call.id)}
              >
                {words.line.remove}
              </button>
            </div>
          </details>
        );
      })}
      {error && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </>
  );
}

/** On Today. Nothing is asked for while the guard is off. */
export function StrangersToday() {
  const t = useWords().guard;
  const on = useMe()?.sees_guard === true;
  const { data, reload } = useLoad<GuardPage>(on ? "/api/guard" : null);
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    if (!on) return;
    const look = () => {
      setNow(Date.now());
      reload();
    };
    const first = setTimeout(() => setNow(Date.now()));
    const timer = setInterval(look, REFRESH_MS);
    window.addEventListener("focus", look);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
      window.removeEventListener("focus", look);
    };
  }, [on, reload]);

  const calls = data && now !== null ? forToday(data.calls, now) : [];
  if (!calls.length) return null;
  const urgent = calls.some((call) => call.outcome === "emergency");
  return (
    <section
      data-urgent={urgent || undefined}
      className={`rounded-2xl border-2 px-5 py-4 ${urgent ? "border-danger wide:bg-white" : `border-foreground/20 ${boxed}`}`}
    >
      <h2 className="text-xl font-semibold">
        <Link href="/guard" className="underline underline-offset-4">
          {t.calls}
        </Link>
      </h2>
      <StrangerCalls calls={calls} onGone={reload} />
    </section>
  );
}
