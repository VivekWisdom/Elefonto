"use client";

import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint } from "@/lib/ui";
import { type Costs, Rows, Spent } from "./spent";
import { dayOf, t } from "./texts";

type Known = {
  last_used_on: string | null;
  calls_month: number;
  /** `Kind` in `core/limits.py`. */
  limits_reached: string[];
  costs: Costs;
};

/** How much one account uses. Nothing here says with whom, or what was said. */
export function OneAccount({ id }: { id: number }) {
  const { data, failed, reload } = useLoad<Known>(`/api/admin/accounts/${id}`);
  if (!data) {
    if (failed && failed !== true && failed.status === 409) return <p className={hint}>{t.notMeasured}</p>;
    return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  }
  const names: Record<string, string> = t.limits;
  const reached = data.limits_reached.map((one) => names[one] ?? one);
  return (
    <>
      <Rows
        rows={[
          [t.lastDay, data.last_used_on ? dayOf(data.last_used_on) : t.notSeen],
          [t.callsMonth, data.calls_month],
        ]}
      />
      <p className="text-lg">{reached.length ? t.reached(reached) : t.noneReached}</p>
      <Spent costs={data.costs} />
    </>
  );
}
