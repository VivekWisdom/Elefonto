"use client";

import { useEffect, useRef } from "react";
import { LoadFailed } from "@/components/load-failed";
import { useLoad } from "@/lib/api";
import { hint } from "@/lib/ui";
import { rupees, whole } from "./money";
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
  /** The most for everyone together. Null: no limit. */
  rupees_a_day: number | null;
  open_feedback: number;
  faults_today: number;
};

const NEARLY = 80; // percent, when a notification comes too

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
  const most = found.rupees_a_day;
  const share = most ? Math.floor((found.rupees_today / most) * 100) : 0;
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
    <>
      {most !== null && (
        <div className={share < NEARLY ? "" : "border-l-4 border-danger pl-4"}>
          <p className="text-lg font-semibold">
            {t.usedOf(rupees(found.rupees_today), whole(most), share)}
          </p>
          {share >= 100 && <p className="text-lg">{t.limitReached}</p>}
        </div>
      )}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 wide:grid-cols-5">
        {all.map(([name, value]) => (
          <Figure key={name} name={name} value={value} />
        ))}
      </dl>
    </>
  );
}
