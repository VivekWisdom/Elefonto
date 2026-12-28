"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { goOnHere } from "@/lib/focus";
import type { Person } from "@/lib/people";
import { primary } from "@/lib/ui";
import { useWords } from "./screens";
import { whyItFailed } from "./voice-message";

/** Whether two connected accounts can write to each other: each says yes once (`core/chat.py`). */
export type Writing = "ask" | "wait" | "on";

type Props = {
  person: Person;
  writing: "ask" | "wait";
  onAgreed: (now: Writing) => void;
};

/** In the place of the box to write in, for two who were connected before there were texts. */
export function AgreeToWrite({ person, writing, onAgreed }: Props) {
  const words = useWords();
  const t = words.texts;
  const [busy, setBusy] = useState(false);
  const [pressed, setPressed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function agree() {
    setBusy(true);
    setPressed(true);
    setError(null);
    try {
      const path = `/api/people/${person.id}/chat/texts/agreed`;
      const now = await api<{ writing: Writing }>(path, { method: "POST" });
      onAgreed(now.writing);
    } catch (reason) {
      setError(whyItFailed(reason, words, true));
    } finally {
      setBusy(false);
    }
  }

  if (writing === "wait") {
    return (
      // The button they pressed is gone, so the keyboard goes on here. Not when the page opens.
      <div
        ref={pressed ? goOnHere : undefined}
        tabIndex={-1}
        role="status"
        className="flex flex-col gap-2 text-xl outline-none wrap-anywhere"
      >
        <p>{t.wait(person.name)}</p>
        <p>{t.tell}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xl">{t.ask}</p>
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      <button type="button" disabled={busy} className={primary} onClick={() => void agree()}>
        {t.yes}
      </button>
    </div>
  );
}
