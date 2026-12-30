"use client";

import { useState } from "react";
import { NumberForm, useNumber } from "@/components/number-form";
import { useWords } from "@/components/screens";
import type { Person } from "@/lib/people";
import { quiet } from "@/lib/ui";

type Props = {
  person: Person;
  /** We have only the scrambled form of it, and the AI can't ring that. So it is typed once more. */
  again: boolean;
  onDone: () => void;
};

/** One number for both ways: they ring the user, and the AI rings them. Only its ending comes back. */
export function TheirNumber({ person, again, onDone }: Props) {
  const words = useWords();
  const t = words.line;
  const [changing, setChanging] = useState(false);
  const { busy, problem, save } = useNumber(person, onDone);
  const saved = person.phone_ending;

  function done() {
    setChanging(false);
    onDone();
  }

  return (
    <>
      {saved && !again && <p className="text-xl font-semibold">{t.ending(saved)}</p>}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {(!saved || again || changing) && (
        <NumberForm person={person} onDone={done} onCancel={changing ? () => setChanging(false) : undefined} />
      )}
      {saved && !changing && (
        <div className="flex flex-wrap gap-x-6">
          {!again && (
            <button type="button" disabled={busy} className={quiet} onClick={() => setChanging(true)}>
              {t.change}
            </button>
          )}
          <button type="button" disabled={busy} className={quiet} onClick={() => save("")}>
            {t.forget}
          </button>
        </div>
      )}
    </>
  );
}
