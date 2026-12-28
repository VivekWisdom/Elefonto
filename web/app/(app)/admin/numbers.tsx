"use client";

import { useEffect, useRef } from "react";
import { LoadFailed } from "@/components/load-failed";
import { useLoad } from "@/lib/api";
import { hint } from "@/lib/ui";
import { rupees } from "./money";
import { Figure } from "./spent";
import { t } from "./texts";

type Numbers = {
  accounts: number;
  new_week: number;
  active_today: number;
  active_7: number;
  active_28: number;
  calls_today: number;
  rupees_today: number;
  rupees_month: number;
  open_feedback: number;
  faults_today: number;
};

/** How the service is doing, before anything can be pressed. `of`: read again when new. */
export function Numbers({ of }: { of: object }) {
  // Null before the database has the tables.
  const { data, failed, reload } = useLoad<{ numbers: Numbers | null }>("/api/admin/overview");
  const read = useRef(of);
  useEffect(() => {
    if (read.current === of) return;
    read.current = of;
    reload();
  }, [of, reload]);
  if (failed && !data) return <LoadFailed error={failed} onRetry={reload} />;
  if (!data) return null;
  const found = data.numbers;
  if (!found) return <p className={hint}>{t.notMeasured}</p>;
  const count = (many: number) => many.toLocaleString("en-IN");
  const all: [string, string][] = [
    [t.inAll, count(found.accounts)],
    [t.newWeek, count(found.new_week)],
    [t.callsToday, count(found.calls_today)],
    [t.activeToday, count(found.active_today)],
    [t.active7, count(found.active_7)],
    [t.active28, count(found.active_28)],
    [t.costToday, rupees(found.rupees_today)],
    [t.costMonth, rupees(found.rupees_month)],
    [t.openFeedback, count(found.open_feedback)],
    [t.faultsToday, count(found.faults_today)],
  ];
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
      {all.map(([name, value]) => (
        <Figure key={name} name={name} value={value} />
      ))}
    </dl>
  );
}
