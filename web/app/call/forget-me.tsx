"use client";

import { useCallback, useEffect, useState } from "react";
import type { CallLanguage } from "@/lib/call-languages";
import { CALL_PAGE, REMEMBERS } from "@/lib/to-them";
import { quiet, secondary } from "@/lib/ui";

type View = { remembers: boolean; refused: boolean };

/** Shows our server that it was this browser. Only then can the AI be allowed to remember again: whoever
 * made the call has the link too. */
const PROOFS = "memory-refused";
const HOW_MANY = 20;

function proofs(): string {
  try {
    return localStorage.getItem(PROOFS) ?? "";
  } catch {
    return ""; // a browser that keeps nothing
  }
}

function keep(proof: string) {
  try {
    const all = [proof, ...proofs().split(",")].filter(Boolean).slice(0, HOW_MANY);
    localStorage.setItem(PROOFS, all.join(","));
  } catch {
    // Then it stays forgotten. Only the way back is gone.
  }
}

async function ask(to = "", json?: object) {
  const id = encodeURIComponent(window.location.hash.slice(1));
  const kept = proofs();
  const response = await fetch(`/api/calls/${id}/remembers${to}`, {
    method: to ? "POST" : "GET",
    headers: {
      ...(kept && { "X-Memory-Proof": kept }),
      ...(json && { "Content-Type": "application/json" }),
    },
    body: json && JSON.stringify(json),
  });
  if (!response.ok) throw new Error("that didn't work");
  return response.status === 204 ? null : response.json();
}

/** For whoever gets the calls: what the AI remembers of them goes, on the page of any call. They aren't
 * shown what it is, because anyone with the link could read it. */
export function ForgetMe({ language }: { language: CallLanguage }) {
  const t = REMEMBERS[language];
  const { reportNo, reportFailed } = CALL_PAGE[language];
  const [view, setView] = useState<View | null>(null);
  const [state, setState] = useState<"" | "busy" | "asking" | "failed">("");

  const look = useCallback(async () => setView(await ask()), []);
  useEffect(() => {
    let active = true;
    ask().then(
      (found) => active && setView(found),
      () => null, // nothing lasts here
    );
    return () => {
      active = false;
    };
  }, []);

  async function change(run: () => Promise<unknown>) {
    setState("busy");
    try {
      await run();
      await look();
      setState("");
    } catch {
      setState("failed");
    }
  }

  const forget = async () => {
    keep((await ask("/forget", {})).proof);
    setView({ remembers: false, refused: true }); // also in a browser that keeps no proof
  };
  const allow = () => ask("/allow", { proof: proofs() });

  if (!view) return null;
  return (
    <section className="flex w-full flex-col items-center gap-2 text-center">
      {view.refused && (
        <>
          <p role="status" className="text-lg font-semibold">
            {t.removed}
          </p>
          <button
            type="button"
            disabled={state === "busy"}
            className={quiet}
            onClick={() => void change(allow)}
          >
            {t.again}
          </button>
        </>
      )}
      {view.remembers &&
        (state === "asking" ? (
          <div className="flex w-full flex-col gap-3">
            <button type="button" autoFocus className={secondary} onClick={() => setState("")}>
              {reportNo}
            </button>
            <button
              type="button"
              className={`${secondary} text-danger`}
              onClick={() => void change(forget)}
            >
              {t.removeYes}
            </button>
          </div>
        ) : (
          <button
            type="button"
            disabled={state === "busy"}
            className={quiet}
            onClick={() => setState("asking")}
          >
            {t.remove}
          </button>
        ))}
      {state === "failed" && (
        <p role="alert" className="text-lg text-danger">
          {reportFailed}
        </p>
      )}
    </section>
  );
}
