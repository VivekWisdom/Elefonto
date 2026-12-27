"use client";

import { goOnHere } from "@/lib/focus";
import type { SpeaksAs } from "@/lib/people";
import { hint, label, secondary } from "@/lib/ui";
import { useWords } from "./screens";

/**
 * The question of My voice, asked where a message needs it. Without "Without showing it", because
 * that is what just failed. Buttons, not a choice to tick: nothing is chosen until one is pressed.
 */
export function WhoSpeaks({
  busy,
  onChoose,
}: {
  busy: boolean;
  onChoose: (who: NonNullable<SpeaksAs>) => void;
}) {
  const t = useWords().speaks;
  return (
    <div
      role="group"
      tabIndex={-1}
      ref={goOnHere}
      aria-labelledby="who-speaks"
      aria-describedby="who-speaks-hint"
      aria-busy={busy}
      className="flex scroll-mb-28 flex-col gap-3 focus:outline-none" // clear of the tabs below
    >
      <p id="who-speaks" className={label}>
        {t.title}
      </p>
      <p id="who-speaks-hint" className={hint}>
        {t.hint}
      </p>
      {(["man", "woman"] as const).map((who) => (
        // Not `disabled`, which would take the keyboard's place away while it is saved.
        <button
          key={who}
          type="button"
          aria-disabled={busy}
          onClick={() => !busy && onChoose(who)}
          className={`${secondary} scroll-mb-28 aria-disabled:opacity-60`}
        >
          {t[who]}
        </button>
      ))}
    </div>
  );
}
