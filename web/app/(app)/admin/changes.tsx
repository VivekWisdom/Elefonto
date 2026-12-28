"use client";

import { useEffect, useRef } from "react";
import { LoadFailed } from "@/components/load-failed";
import { useLoad } from "@/lib/api";
import { hint } from "@/lib/ui";
import { type Change, changed, t, when } from "./texts";

/** Who changed what and when, the newest first. Nobody can change it. `of`: read again when new. */
export function Changes({ of }: { of: object }) {
  const { data, failed, reload } = useLoad<Change[]>("/api/admin/log");
  const read = useRef(of);
  useEffect(() => {
    if (read.current === of) return;
    read.current = of;
    reload();
  }, [of, reload]);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : null;
  if (!data.length) return <p className={hint}>{t.noChanges}</p>;
  return (
    <>
      <p className={hint}>{t.keptFor}</p>
      <ul className="flex flex-col divide-y divide-foreground/10">
        {data.map((one, at) => (
          <li key={at} className="flex flex-col gap-1 py-2">
            <p className="text-lg wrap-anywhere">{changed(one)}</p>
            <p className={`${hint} wrap-anywhere`}>
              {when(one.at)} · {one.by ?? t.deleted}
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}
