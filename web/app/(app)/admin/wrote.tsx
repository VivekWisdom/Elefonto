"use client";

import { LoadFailed } from "@/components/load-failed";
import { useLoad } from "@/lib/api";
import { htmlLang, type Language } from "@/lib/languages";
import { hint } from "@/lib/ui";
import { en } from "@/lib/words/en";
import { day, t } from "./texts";

type Thought = {
  id: number;
  wrote: string;
  version: string;
  language: Language;
  created_at: string;
};

/** What people think of the app, the newest first. Never who wrote it. */
export function Wrote() {
  const { data, failed, reload } = useLoad<Thought[]>("/api/feedback");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : null;
  if (!data.length) return <p className={hint}>{t.nobodyWrote}</p>;
  return (
    <ul className="flex flex-col divide-y divide-foreground/10">
      {data.map((one) => (
        <li key={one.id} className="flex flex-col gap-1 py-4">
          <p lang={htmlLang(one.language)} className="text-xl whitespace-pre-wrap wrap-anywhere">
            {one.wrote}
          </p>
          <p className={hint}>
            {day(one.created_at)}
            {one.version && ` · ${en.about.version(one.version)}`}
          </p>
        </li>
      ))}
    </ul>
  );
}
