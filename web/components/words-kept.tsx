"use client";

import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { Keep } from "@/lib/keep-words";
import type { Me } from "@/lib/people";
import { hint, quiet } from "@/lib/ui";
import { useWords } from "./screens";

const PATH = "/api/words";
type Choice = { keep: Keep | null; undecided: boolean };

/**
 * The words of chats are kept for a new account until it says no. Reading this is what switches it on,
 * once: before that nothing is written down, whichever way they signed in. `always` is for setup, which
 * says it again to someone who comes back to that step.
 */
export function WordsKept({ me, always }: { me: Me; always?: boolean }) {
  return me.can_keep_words && !me.paused?.includes("words") ? <Told always={always} /> : null;
}

function Told({ always }: { always?: boolean }) {
  const words = useWords();
  const t = words.kept;
  const { data } = useLoad<Choice>(PATH);
  const [state, setState] = useState<"" | "on" | "off" | "failed">("");
  const undecided = data?.undecided ?? false;

  useEffect(() => {
    if (!undecided) return;
    let here = true;
    api(PATH, { method: "PUT", json: { keep: "30_days" } }).then(
      () => here && setState((now) => now || "on"),
      () => null, // then it stays off, and they are asked the next time
    );
    return () => {
      here = false;
    };
  }, [undecided]);

  async function dont() {
    try {
      await api(PATH, { method: "PUT", json: { keep: null } });
      setState("off");
    } catch {
      setState("failed");
    }
  }

  if (state === "off") {
    return (
      <p role="status" className={hint}>
        {t.title}: {t.off}
      </p>
    );
  }
  if (!state && !(always && data?.keep === "30_days")) return null;
  return (
    <section className="flex flex-col gap-1">
      <p className="text-xl">{t.words}</p>
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      <button type="button" onClick={dont} className={`${quiet} self-start`}>
        {t.dont}
      </button>
    </section>
  );
}
