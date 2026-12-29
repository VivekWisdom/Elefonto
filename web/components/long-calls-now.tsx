"use client";

import { useEffect } from "react";
import { useLoad } from "@/lib/api";
import { PATH, type Told } from "@/lib/long-calls";
import { useMe, useWords } from "./screens";

const LOOK_MS = 30_000;

/** On Today: who of the user's people is on a long call, because a notification is easy to miss. */
export function LongCallsNow() {
  const words = useWords();
  const { data, reload } = useLoad<Told[]>(useMe()?.can_watch_calls ? `${PATH}/told` : null);

  useEffect(() => {
    const look = () => {
      if (document.visibilityState === "visible") reload();
    };
    const timer = setInterval(look, LOOK_MS);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [reload]);

  if (!data?.length) return null;
  return (
    <div role="status" className="flex flex-col gap-3">
      {data.map(({ id, name }) => (
        // A plain load, because the page reads the ID from the address.
        <a
          key={id}
          href={`/long-call#${id}`}
          className="flex min-h-14 items-center justify-between gap-4 rounded-2xl border-2 border-accent px-5 py-3 text-xl font-semibold wrap-anywhere wide:bg-white"
        >
          {words.longCalls.onOne(name)}
          <span aria-hidden>→</span>
        </a>
      ))}
    </div>
  );
}
