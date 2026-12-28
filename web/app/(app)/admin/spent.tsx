"use client";

import { type PointerEvent, useState } from "react";
import { Fold } from "@/components/fold";
import { hint, label } from "@/lib/ui";
import { rupees, used, type Used } from "./money";
import { dayOf, t } from "./texts";

export type Part = { name: string; rupees: number | null; requests: number; used: Used[] };
export type Costs = {
  since: string | null;
  today: number;
  month: number;
  /** Of the last 28 days, like everything below. */
  lately: number;
  days: { day: string; rupees: number }[];
  services: Part[];
  features: Part[];
};

/** What was used and what it cost: of everything, or of one account. */
export function Spent({ costs }: { costs: Costs }) {
  if (!costs.since || !costs.services.length) return <p className={hint}>{t.nothingUsed}</p>;
  return (
    <>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
        <Figure name={t.today} value={rupees(costs.today)} />
        <Figure name={t.month} value={rupees(costs.month)} />
        <Figure name={t.lately} value={rupees(costs.lately)} />
      </dl>
      <Days days={costs.days} />
      <Parts title={t.byService} parts={costs.services} names={t.services} />
      <Parts title={t.byFeature} parts={costs.features} names={t.uses} />
    </>
  );
}

export function Figure({ name, value }: { name: string; value: string | number }) {
  return (
    <div className="flex min-w-0 flex-col">
      <dt className={hint}>{name}</dt>
      <dd className="text-2xl font-semibold wrap-anywhere">{value}</dd>
    </div>
  );
}

const WIDE = 100; // percent

/** One column for each day. The one that is pointed at or touched is named above, and all of them
 * are in the list below, for whoever can't point. */
function Days({ days }: { days: Costs["days"] }) {
  const [at, setAt] = useState(days.length - 1);
  const most = Math.max(...days.map((one) => one.rupees));
  const shown = days[at] ?? days[days.length - 1];
  function choose(event: PointerEvent<HTMLDivElement>) {
    const { left, width } = event.currentTarget.getBoundingClientRect();
    const found = Math.floor(((event.clientX - left) / width) * days.length);
    setAt(Math.min(days.length - 1, Math.max(0, found)));
  }
  return (
    <div className="flex flex-col gap-2">
      <h3 className={label}>{t.eachDay}</h3>
      <p className="text-lg">
        {dayOf(shown.day)}: <span className="font-semibold">{rupees(shown.rupees)}</span>
      </p>
      <p className={hint}>{t.highest(rupees(most))}</p>
      <div
        role="img"
        aria-label={t.chart(rupees(most))}
        onPointerMove={choose}
        onPointerDown={choose}
        className="flex h-28 items-end border-b border-foreground/20"
      >
        {days.map((one, n) => (
          // The whole height can be pointed at, not only the column.
          <span key={one.day} className="flex h-full min-w-0 flex-1 items-end justify-center px-px">
            <span
              className={`w-full max-w-6 rounded-t bg-accent ${n === at ? "" : "opacity-60"}`}
              style={{ height: `${most ? (one.rupees / most) * WIDE : 0}%` }}
            />
          </span>
        ))}
      </div>
      <p className={`${hint} flex justify-between gap-3`}>
        <span>{dayOf(days[0].day)}</span>
        <span>{t.today}</span>
      </p>
      <Fold title={t.inNumbers}>
        <Rows rows={[...days].reverse().map((one) => [dayOf(one.day), rupees(one.rupees)])} />
      </Fold>
    </div>
  );
}

type PartsProps = { title: string; parts: Part[]; names: Record<string, string> };

/** The dearest first, each with a bar as long as its share. */
function Parts({ title, parts, names }: PartsProps) {
  const most = Math.max(...parts.map((one) => one.rupees ?? 0));
  return (
    <div className="flex flex-col gap-2">
      <h3 className={label}>{title}</h3>
      <ul className="flex flex-col">
        {parts.map((one) => (
          <li key={one.name} className="flex flex-col gap-1 border-t border-foreground/10 py-2">
            <p className="flex items-baseline justify-between gap-4 text-lg">
              <span className="min-w-0">{names[one.name] ?? one.name}</span>
              <span className="shrink-0 font-semibold tabular-nums">
                {one.rupees === null
                  ? one.name === "livekit"
                    ? t.onlyMinutes
                    : t.noPrice
                  : rupees(one.rupees)}
              </span>
            </p>
            {one.rupees !== null && most > 0 && (
              <span
                aria-hidden="true"
                className="h-1.5 rounded-r bg-accent"
                style={{ width: `${(one.rupees / most) * WIDE}%` }}
              />
            )}
            <p className={hint}>
              {[...one.used.map(used), one.requests > 0 && t.requests(one.requests)]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Rows({ rows }: { rows: [string, string | number][] }) {
  return (
    <dl className="flex flex-col">
      {rows.map(([name, value]) => (
        <div
          key={name}
          className="flex items-baseline justify-between gap-4 border-t border-foreground/10 py-2 text-lg"
        >
          <dt className="min-w-0 wrap-anywhere">{name}</dt>
          <dd className="shrink-0 font-semibold tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
