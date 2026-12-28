"use client";

import { useRef, useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { Person } from "@/lib/people";
import type { Writing as State } from "./agree-to-write";
import type { Text } from "./chat";
import { useWords } from "./screens";
import { whyItFailed } from "./voice-message";
import { Writing } from "./write-text";

const LONGEST = 1000; // as in core/chat.py

type Props = {
  person: Person;
  onSent: (sent: Text) => void;
  /** They connected anew on another page, so a yes is missing again. */
  onNotAgreed: (now: State) => void;
};

/** To someone with an account who is connected with the user: it is in their app at once. */
export function WriteDirectly({ person, onSent, onNotAgreed }: Props) {
  const words = useWords();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  /** We may not know whether it arrived. Sent again with the same ID, it arrives once. */
  const tried = useRef<{ id: string; text: string } | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    if (tried.current?.text !== text) tried.current = { id: crypto.randomUUID(), text };
    try {
      const path = `/api/people/${person.id}/chat/texts`;
      const sent = await api<Text>(path, { method: "POST", json: tried.current });
      tried.current = null;
      // What they typed while it was being sent is still there for the next one.
      setText((now) => (now.startsWith(text) ? now.slice(text.length).trimStart() : now));
      onSent(sent);
      box.current?.focus(); // the button they pressed is gone
    } catch (reason) {
      const detail = reason instanceof ApiError ? reason.detail : null;
      if (detail === "texts_ask" || detail === "texts_wait") {
        onNotAgreed(detail === "texts_ask" ? "ask" : "wait");
      } else setError(whyItFailed(reason, words, true));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Writing
      box={box}
      text={text}
      longest={LONGEST}
      busy={busy}
      error={error}
      onChange={setText}
      onSend={() => void send()}
    />
  );
}
