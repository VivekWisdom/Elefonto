"use client";

import { useEffect } from "react";
import { useLoad } from "@/lib/api";
import { useMe, useWords } from "./screens";

type OnTheLine = { id: string; name: string };

const LOOK_MS = 5_000; // a call with the AI lasts a few minutes at most

/** Who is on the phone with the AI right now. A press opens the page of the call, as the alert does. */
export function OnTheLine() {
  const words = useWords();
  const { data, reload } = useLoad<OnTheLine[]>(useMe()?.has_line ? "/api/live" : null);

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

  return (
    // Always there, so that a screen reader notices when someone rings.
    <div role="status" className="flex flex-col gap-3 empty:hidden">
      {data?.map(({ id, name }) => (
        // A plain load, because that page reads the call's ID from the address.
        <a
          key={id}
          href={`/live#${id}`}
          className="flex min-h-14 items-center justify-between gap-4 rounded-2xl border-2 border-accent px-5 py-3 text-xl font-semibold wrap-anywhere wide:bg-white"
        >
          {words.live.title(name)}
          <span aria-hidden>→</span>
        </a>
      ))}
    </div>
  );
}
