"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Me, Person } from "@/lib/people";
import { useWords } from "./screens";

/** As `wanted()` in core/interpreter.py, apart from the choice itself. */
export const mayTranslate = (person: Person, me: Me) =>
  person.is_adult && !person.is_practice && person.language !== me.language;

/** Whether the AI stays on calls with this person. Saved at once. */
export function TranslateTick({ person }: { person: Person }) {
  const words = useWords();
  const [on, setOn] = useState(person.translate_calls);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function change(to: boolean) {
    setOn(to);
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/people/${person.id}`, { method: "PATCH", json: { translate_calls: to } });
    } catch {
      setOn(!to);
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="flex min-h-12 items-center gap-4 text-xl">
        <input
          type="checkbox"
          checked={on}
          disabled={busy}
          onChange={(event) => void change(event.target.checked)}
          className="size-6 shrink-0 accent-accent"
        />
        {words.personForm.translate}
      </label>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </div>
  );
}
