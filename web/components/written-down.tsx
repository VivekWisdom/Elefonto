"use client";

import { useCallback, useEffect, useState } from "react";
import type { CallLanguage } from "@/lib/call-languages";
import { CALL_PAGE, WRITTEN_DOWN } from "@/lib/to-them";
import { quiet, secondary } from "@/lib/ui";

type View = { writes_for: string | null; refused: boolean; saved: boolean };

/** Shows our server that "Don't write it down" was pressed in this browser. Only then can it be
 * taken back: whoever made the call has the link too. */
const PROOFS = "words-refused";
const HOW_MANY = 20;
const ASK_EVERY_MS = 6000;
const ASK_TIMES = 10;

function proofs(): string {
  try {
    return localStorage.getItem(PROOFS) ?? "";
  } catch {
    return ""; // a browser that keeps nothing
  }
}

function remember(proof: string) {
  try {
    const all = [proof, ...proofs().split(",")].filter(Boolean).slice(0, HOW_MANY);
    localStorage.setItem(PROOFS, all.join(","));
  } catch {
    // Then the no still counts. Only the way back is gone.
  }
}

async function ask(path: string, method = "GET", json?: object) {
  const kept = proofs();
  const response = await fetch(path, {
    method,
    headers: {
      ...(kept && { "X-Words-Proof": kept }),
      ...(json && { "Content-Type": "application/json" }),
    },
    body: json && JSON.stringify(json),
  });
  if (!response.ok) throw new Error("that didn't work");
  return response.status === 204 ? null : response.json();
}

/**
 * For whoever talks to the AI: that the chat is written down, a no to it, and deleting what is there.
 * Nothing shows when the user never switched it on.
 */
export function WrittenDown({
  language,
  direct,
  after,
}: {
  language: CallLanguage;
  /** A call from someone with an account. Otherwise the call's ID is after the # of the page. */
  direct?: string;
  /** The chat is over. */
  after?: boolean;
}) {
  const t = WRITTEN_DOWN[language];
  const { reportNo, reportFailed } = CALL_PAGE[language];
  const [view, setView] = useState<View | null>(null);
  const [state, setState] = useState<"" | "busy" | "asking" | "failed" | "deleted">("");

  const path = useCallback(() => {
    const id = encodeURIComponent(direct ?? window.location.hash.slice(1));
    return direct ? `/api/direct/${id}/words` : `/api/calls/${id}/words`;
  }, [direct]);

  useEffect(() => {
    let active = true;
    ask(path()).then(
      (found) => active && setView(found),
      () => null, // the AI says it on the call too
    );
    return () => {
      active = false;
    };
  }, [path]);

  // Right after a chat it isn't there yet: the lines are looked at first.
  const waiting = Boolean(after && view?.writes_for && !view.saved);
  useEffect(() => {
    if (!waiting) return;
    let asked = 0;
    const timer = setInterval(() => {
      if (++asked >= ASK_TIMES) clearInterval(timer);
      ask(path()).then(
        (found) => setView(found),
        () => null,
      );
    }, ASK_EVERY_MS);
    return () => clearInterval(timer);
  }, [waiting, path]);

  async function change(run: () => Promise<unknown>, then: "" | "deleted" = "") {
    setState("busy");
    try {
      await run();
      setView(await ask(path()));
      setState(then);
    } catch {
      setState("failed");
    }
  }

  const refuse = async () => remember((await ask(`${path()}/refuse`, "POST")).proof);
  const allow = () => ask(`${path()}/allow`, "POST", { proof: proofs() });

  if (!view) return null;
  const busy = state === "busy";
  const says = view.writes_for ? t.writes(view.writes_for) : view.refused ? t.off : null;
  if (!(says && !after) && !view.saved && !state) return null;
  return (
    <section className="flex w-full flex-col items-center gap-2 text-center">
      {says && !after && state !== "asking" && (
        <>
          <p className="text-lg">{says}</p>
          <button
            type="button"
            disabled={busy}
            className={secondary}
            onClick={() => void change(view.writes_for ? refuse : allow)}
          >
            {view.writes_for ? t.dont : t.again}
          </button>
        </>
      )}
      {view.saved &&
        (state === "asking" ? (
          <div className="flex w-full flex-col gap-3">
            <button
              type="button"
              autoFocus
              className={secondary}
              onClick={() => setState("")}
            >
              {reportNo}
            </button>
            <button
              type="button"
              className={`${secondary} text-danger`}
              onClick={() => void change(() => ask(path(), "DELETE"), "deleted")}
            >
              {t.removeYes}
            </button>
          </div>
        ) : (
          <button
            type="button"
            disabled={busy}
            className={quiet}
            onClick={() => setState("asking")}
          >
            {t.remove}
          </button>
        ))}
      <p role="status" className="text-lg font-semibold empty:hidden">
        {state === "deleted" && t.removed}
      </p>
      {state === "failed" && (
        <p role="alert" className="text-lg text-danger">
          {reportFailed}
        </p>
      )}
    </section>
  );
}
