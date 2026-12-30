"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import { momentText, soon, type Timed } from "@/lib/timed-calls";
import { quiet } from "@/lib/ui";
import { AiLabel } from "./ai-label";
import { boxed } from "./columns";
import { useMe, useWords } from "./screens";

/** On Today: the calls that the AI makes by itself within the next days. Nothing to press but a skip.
 * `turn` changes whenever the page around it was read again: one that has rung goes from here. */
export function AiCallsSoon({ turn }: { turn?: unknown }) {
  const words = useWords();
  const { data, reload } = useLoad<Timed[]>(useMe()?.times_calls ? "/api/timed-calls" : null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => reload(), [turn, reload]);

  const calls = soon(data ?? []);
  if (!calls.length) return null;

  async function skip(id: string) {
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/timed-calls/${id}/skip`, { method: "POST" });
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
      reload();
    }
  }

  return (
    <section className={`flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}>
      <h2 className="flex">
        <AiLabel />
      </h2>
      <ul className="flex flex-col gap-2">
        {calls.map((call) => (
          <li key={call.id} className="flex flex-wrap items-center justify-between gap-x-4">
            <Link href={`/people/${call.person_id}`} className="text-xl wrap-anywhere">
              <span className="font-semibold">{call.name}</span>
              <span className="text-muted"> · {momentText(call.next_at as string, words)}</span>
            </Link>
            <button type="button" disabled={busy} className={quiet} onClick={() => skip(call.id)}>
              {words.timed.skip}
            </button>
          </li>
        ))}
      </ul>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </section>
  );
}
