"use client";

import type { Caution } from "@/lib/guard";
import { useWords } from "./screens";

/** Beside what a stranger said. It never advises more than this: core/guard.py says why. */
export function FraudWarning({ caution }: { caution?: Caution }) {
  const t = useWords().guard;
  if (!caution) return null;
  if (caution === "unchecked") return <p className="text-lg font-semibold">{t.unchecked}</p>;
  return (
    <div className="flex flex-col gap-1 rounded-2xl border-2 border-danger px-4 py-3">
      <p className="text-xl font-semibold text-danger">{t.mayBeFraud}</p>
      <p className="text-lg">{t.warning}</p>
      <p className="text-lg font-semibold">{t.fraudLine}</p>
    </div>
  );
}
