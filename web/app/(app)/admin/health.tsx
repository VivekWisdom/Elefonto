"use client";

import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint, label } from "@/lib/ui";
import { WhatBroke } from "./counts";
import { Rows } from "./spent";
import { t, when } from "./texts";

type Health = {
  /** Null when it didn't answer. */
  database_ms: number | null;
  faults: Record<string, number> | null;
  cleaned_at: string | null;
  clean_up_late: boolean;
  /** Null while it is switched off on the server. */
  unused: { first: number; second: number; not_told: number } | null;
  settings: { group: string; settings: { name: string; there: boolean }[] }[];
};

/** Whether the service is well. Never what is in a setting. */
export function HowItIs() {
  const { data, failed, reload } = useLoad<Health>("/api/admin/health");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const every = data.settings.flatMap((group) => group.settings);
  const groups: Record<string, string> = t.settingGroups;
  return (
    <>
      <Rows
        rows={[
          [t.database, data.database_ms === null ? t.noAnswer : t.fast(data.database_ms)],
          [t.cleanUp, data.cleaned_at ? when(data.cleaned_at) : t.notNoted],
        ]}
      />
      {data.clean_up_late && (
        <p role="alert" className="border-l-4 border-danger pl-4 text-lg font-semibold">
          {t.late}
        </p>
      )}
      {data.unused && (
        <>
          <h3 className={label}>{t.unused}</h3>
          <Rows
            rows={[
              [t.unusedFirst, String(data.unused.first)],
              [t.unusedSecond, String(data.unused.second)],
              [t.unusedNotTold, String(data.unused.not_told)],
            ]}
          />
          <p className={hint}>{t.unusedAbout}</p>
        </>
      )}
      <h3 className={label}>{t.last7}</h3>
      {data.faults ? <WhatBroke faults={data.faults} /> : <p className="text-lg">{t.noAnswer}</p>}
      <Fold title={t.onServer(every.filter((one) => one.there).length, every.length)}>
        <p className={hint}>{t.onlyNames}</p>
        {data.settings.map(({ group, settings }) => (
          <div key={group} className="flex flex-col gap-2">
            <h3 className={label}>{groups[group] ?? group}</h3>
            <Rows rows={settings.map(({ name, there }) => [name, there ? t.yes : t.no])} />
          </div>
        ))}
      </Fold>
    </>
  );
}
