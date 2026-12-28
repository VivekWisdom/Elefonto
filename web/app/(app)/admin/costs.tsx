"use client";

import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint, label } from "@/lib/ui";
import { rupees } from "./money";
import { type Costs, Rows, Spent } from "./spent";
import { dayOf, t, whose } from "./texts";

type AllCosts = Costs & {
  ready: boolean;
  prices_of: string;
  nobodys: number;
  most: { id: number; name: string; email: string | null; rupees: number }[];
};

/** What the whole service costs, and which accounts cost most. */
export function AllCosts() {
  const { data, failed, reload } = useLoad<AllCosts>("/api/admin/costs");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  if (!data.ready) return <p className={hint}>{t.notMeasured}</p>;
  return (
    <>
      <p className={hint}>
        {t.estimate(dayOf(data.prices_of))} {data.since && t.measured(dayOf(data.since))}
      </p>
      <Spent costs={data} />
      {data.since && (
        <div className="flex flex-col gap-2">
          <h3 className={label}>{t.mostCostly}</h3>
          <ol className="flex flex-col">
            {data.most.map((one) => (
              <li
                key={one.id}
                className="flex items-baseline justify-between gap-4 border-t border-foreground/10 py-2 text-lg"
              >
                <span className="min-w-0 wrap-anywhere">{whose(one.name, one.email)}</span>
                <span className="shrink-0 font-semibold tabular-nums">{rupees(one.rupees)}</span>
              </li>
            ))}
          </ol>
          <Rows rows={[[t.nobodys, rupees(data.nobodys)]]} />
          <p className={hint}>{t.whatIsNobodys}</p>
        </div>
      )}
    </>
  );
}
