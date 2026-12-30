"use client";

import { useState } from "react";
import { NumberForm, useNumber } from "@/components/number-form";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import type { Me, Person } from "@/lib/people";
import { heading, quiet } from "@/lib/ui";

/** So that the AI knows them when they ring the user's number. Only its ending ever comes back. */
export function TheirNumber({ person, onDone }: { person: Person; onDone: () => void }) {
  const words = useWords();
  const t = words.line;
  const { data: me } = useLoad<Me>("/api/me");
  const [changing, setChanging] = useState(false);
  const { busy, problem, save } = useNumber(person, onDone);
  if (!me?.has_line) return null;
  // The shared number is switched off. What was saved for it stays theirs to change and remove.
  const paused = me.paused?.includes("shared_line");
  if (paused && !person.phone_ending) return null;

  function done() {
    setChanging(false);
    onDone();
  }

  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.title}</h2>
      {!paused && (
        <p className="text-xl">
          {t.about} {person.is_adult && t.chats}
        </p>
      )}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {person.phone_ending && !changing ? (
        <>
          <p className="text-xl font-semibold">{t.ending(person.phone_ending)}</p>
          <div className="flex flex-wrap gap-x-6">
            <button type="button" disabled={busy} className={quiet} onClick={() => setChanging(true)}>
              {t.change}
            </button>
            <button type="button" disabled={busy} className={quiet} onClick={() => save("")}>
              {t.forget}
            </button>
          </div>
        </>
      ) : (
        <NumberForm
          person={person}
          onDone={done}
          onCancel={changing ? () => setChanging(false) : undefined}
        />
      )}
    </section>
  );
}
