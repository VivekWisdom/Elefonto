"use client";

import { LoadFailed } from "@/components/load-failed";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { htmlLang, type Language } from "@/lib/languages";
import { dayAndMonth } from "@/lib/times";
import { heading, hint } from "@/lib/ui";

type Thought = {
  id: number;
  wrote: string;
  version: string;
  language: Language;
  created_at: string;
};

/** What people think of the app, the newest first. Never who wrote it. */
export function Wrote() {
  const words = useWords();
  const { data, failed, reload } = useLoad<Thought[]>("/api/feedback");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : null;
  if (!data.length) return null;
  return (
    <section className="flex flex-col gap-2">
      <h2 className={heading}>{words.access.wrote}</h2>
      <ul className="flex flex-col divide-y divide-foreground/10">
        {data.map((one) => (
          <li key={one.id} className="flex flex-col gap-1 py-4">
            <p lang={htmlLang(one.language)} className="text-xl whitespace-pre-wrap wrap-anywhere">
              {one.wrote}
            </p>
            <p className={hint}>
              {dayAndMonth(new Date(one.created_at), words)}
              {one.version && ` · ${words.about.version(one.version)}`}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
