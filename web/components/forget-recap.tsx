"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { langOf } from "@/lib/languages";
import { Fold } from "./fold";
import type { Recap } from "./recap-body";
import { RemoveMessage } from "./remove-message";
import { useWords } from "./screens";

type Props = { recap: Recap; callId: string; personId: number; onForgotten: () => void };

/** One note that is wrong or that the user doesn't want kept, or the whole recap. */
export function ForgetRecap({ recap, callId, personId, onForgotten }: Props) {
  const words = useWords();
  const t = words.recap;
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function remove(what: string) {
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/people/${personId}/${what}`, { method: "DELETE" });
      onForgotten();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Fold title={t.forget}>
      {recap.notes.length > 0 && (
        <ul className="flex flex-col divide-y divide-foreground/10">
          {recap.notes.map((note) => (
            <li key={note.id} className="flex flex-col gap-1 py-3">
              <p lang={langOf(note.text)} className="text-xl">
                {note.text}
              </p>
              <RemoveMessage
                small
                ask={t.forgetNote}
                warning={t.forgetNoteWarning}
                busy={busy}
                onRemove={() => void remove(`notes/${note.id}`)}
              />
            </li>
          ))}
        </ul>
      )}
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {t.forgetFailed}
        </p>
      )}
      <RemoveMessage
        ask={t.forgetAll}
        warning={t.forgetAllWarning}
        busy={busy}
        onRemove={() => void remove(`recaps/${callId}`)}
      />
    </Fold>
  );
}
