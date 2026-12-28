"use client";

import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint, label } from "@/lib/ui";
import { en } from "@/lib/words/en";
import { t as own } from "./texts";

const t = en.numbers;
const { notCounted } = own;

type Ended = { talked: number; answered: number; ended: { outcome: string; calls: number }[] };
type Period = {
  days: number;
  real: Ended;
  practice: Ended;
  /** Calls that the AI answered on a phone number. */
  rang: number;
  faults: Record<string, number>;
};

/** Whether the app gets people talking, and what broke. Nothing here is about anyone. */
export function Counts() {
  const { data, failed, reload } = useLoad<Period[]>("/api/numbers");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <>
      <p className={hint}>{notCounted}</p>
      {data.map((period) => (
        <section key={period.days} className="flex flex-col gap-4 border-t border-foreground/10 pt-4">
          <h3 className="text-xl font-semibold">{t.days(period.days)}</h3>
          <HowTheyEnded counts={period.real} />
          {period.rang > 0 && <p className="text-lg">{t.rang(period.rang)}</p>}
          <WhatBroke faults={period.faults} />
          {period.practice.ended.length > 0 && (
            <Fold title={t.practice}>
              <Rows
                rows={period.practice.ended.map(({ outcome, calls }) => [
                  (t.outcomes as Record<string, string>)[outcome] ?? t.outcomes.other,
                  calls,
                ])}
              />
            </Fold>
          )}
        </section>
      ))}
    </>
  );
}

function HowTheyEnded({ counts }: { counts: Ended }) {
  const names: Record<string, string> = t.outcomes;
  return (
    <>
      <div className="flex flex-col gap-1">
        <p className="text-xl font-semibold text-balance">
          {counts.answered ? t.talked(counts.talked, counts.answered) : t.none}
        </p>
        {counts.answered > 0 && <p className={hint}>{t.answered}</p>}
      </div>
      {counts.ended.length > 0 && (
        <div className="flex flex-col gap-2">
          <h4 className={label}>{t.ended}</h4>
          <Rows
            rows={counts.ended.map(({ outcome, calls }) => [names[outcome] ?? names.other, calls])}
          />
        </div>
      )}
    </>
  );
}

export function WhatBroke({ faults }: { faults: Record<string, number> }) {
  const names: Record<string, string> = { ...t.faults, ...own.faults };
  const found = Object.entries(faults);
  return (
    <div className="flex flex-col gap-2">
      <h4 className={label}>{t.broke}</h4>
      {found.length ? (
        <Rows rows={found.map(([kind, times]) => [names[kind] ?? t.outcomes.other, times])} />
      ) : (
        <p className="text-lg">{t.nothingBroke}</p>
      )}
    </div>
  );
}

function Rows({ rows }: { rows: [string, number][] }) {
  return (
    <dl className="flex flex-col">
      {rows.map(([name, count], at) => (
        <div
          key={at}
          className="flex items-baseline justify-between gap-4 border-t border-foreground/10 py-2 text-lg"
        >
          <dt>{name}</dt>
          <dd className="font-semibold tabular-nums">{count}</dd>
        </div>
      ))}
    </dl>
  );
}
