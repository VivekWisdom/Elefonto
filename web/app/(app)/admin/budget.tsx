"use client";

import { type FormEvent, useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { api, useLoad } from "@/lib/api";
import { field, hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { rupees, whole } from "./money";
import { t } from "./texts";

type Budget = {
  /** False before the database has the table. */
  ready: boolean;
  everyone: number | null;
  each: number | null;
  /** Today, by everyone together. */
  used: number;
  /** `Service` in the API: what has no price, so no limit notices it. */
  not_counted: string[];
};
type Limits = Pick<Budget, "everyone" | "each">;

const MOST = 1_000_000; // as in the API

/** The most that the app may cost in a day. `budget.py` decides what stops then. */
export function DailyLimit({ onChange }: { onChange: () => void }) {
  const { data, failed, reload } = useLoad<Budget>("/api/admin/budget");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  if (!data.ready) return <p className={hint}>{t.noTable}</p>;
  return (
    <Form
      now={data}
      onChange={() => {
        reload();
        onChange();
      }}
    />
  );
}

/** Null: nothing is typed, so no limit. Undefined: it is no amount. */
function amountIn(typed: string): number | null | undefined {
  const text = typed.replace(/[\s,₹]/g, "");
  if (!text) return null;
  const amount = Number(text);
  return /^\d+$/.test(text) && amount >= 1 && amount <= MOST ? amount : undefined;
}

function Form({ now, onChange }: { now: Budget; onChange: () => void }) {
  const [everyone, setEveryone] = useState(String(now.everyone ?? ""));
  const [each, setEach] = useState(String(now.each ?? ""));
  /** What would stop everything at once is asked about first. */
  const [asking, setAsking] = useState<(Limits & { everyone: number }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function save(limits: Limits) {
    setBusy(true);
    setFailed(null);
    try {
      await api("/api/admin/budget", { method: "PUT", json: limits });
      setDone(t.saved);
    } catch {
      setFailed(t.failed);
    } finally {
      setAsking(null);
      setBusy(false);
      onChange();
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setDone(null);
    const limits = { everyone: amountIn(everyone), each: amountIn(each) };
    if (limits.everyone === undefined || limits.each === undefined) return setFailed(t.wholeRupees);
    setFailed(null);
    const most = limits.everyone;
    if (most !== null && most !== now.everyone && now.used >= most) {
      return setAsking({ everyone: most, each: limits.each });
    }
    void save({ everyone: most, each: limits.each });
  }

  if (asking) {
    return (
      <AskFirst
        question={t.askLimit(whole(asking.everyone), rupees(now.used))}
        yes={t.setIt}
        busy={busy}
        onYes={() => void save(asking)}
        onNo={() => setAsking(null)}
      >
        <p className="text-lg">{t.stopsNow}</p>
      </AskFirst>
    );
  }
  const names = now.not_counted.map((one) => t.unpriced[one] ?? one);
  return (
    <>
      <p className="text-lg">{t.usedToday(rupees(now.used))}</p>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Amount name={t.forEveryone} value={everyone} onChange={setEveryone} />
        <Amount name={t.forEach} value={each} onChange={setEach} />
        <p className={hint}>
          {t.visitorsToo} {t.noneIfEmpty}
        </p>
        <button type="submit" disabled={busy} className={secondary}>
          {t.save}
        </button>
      </form>
      <Said done={done} failed={failed} />
      <p className={hint}>{t.uncounted(listed.format(names))}</p>
      <p className={hint}>{t.whatStops}</p>
      <p className={hint}>{t.whatGoesOn}</p>
    </>
  );
}

const listed = new Intl.ListFormat("en", { type: "conjunction" });

type AmountProps = { name: string; value: string; onChange: (value: string) => void };

function Amount({ name, value, onChange }: AmountProps) {
  return (
    <label className="flex flex-col gap-2">
      <span className={label}>{name}</span>
      <input
        type="text"
        inputMode="numeric"
        maxLength={12}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete="off"
        className={field}
      />
    </label>
  );
}
