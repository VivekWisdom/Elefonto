"use client";

import { useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { api } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import type { Person } from "@/lib/people";
import { TEXT_PAGE } from "@/lib/to-them";
import { field, primary, secondary } from "@/lib/ui";
import { useWords } from "./screens";
import { whyItFailed } from "./voice-message";

const LONGEST = 300; // as in core/message.py

type Link = { code: string; language: CallLanguage };

/** One line to write in. The user sends the link to it themselves. */
export function WriteText({ person, onSent }: { person: Person; onSent: () => void }) {
  const words = useWords();
  const t = words.chat;
  const [text, setText] = useState("");
  const [link, setLink] = useState<Link | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      // As it was typed: nothing is tidied up on the way.
      setLink(await api<Link>(`/api/people/${person.id}/texts`, { method: "POST", json: { text } }));
      setText("");
      onSent();
    } catch (reason) {
      setError(whyItFailed(reason, words));
    } finally {
      setBusy(false);
    }
  }

  if (link) {
    return (
      <div className="flex flex-col gap-3" aria-live="polite">
        <p className="text-xl font-semibold">{t.sendLink}</p>
        <SendLink
          message={TEXT_PAGE[link.language].invite(person.name)}
          language={link.language}
          // The code sits after the # so that it never reaches a server log.
          link={`${window.location.origin}/message?in=${link.language}#${link.code}`}
          note={words.family.sayLink}
        />
        <button type="button" className={secondary} onClick={() => setLink(null)}>
          {t.another}
        </button>
      </div>
    );
  }
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <textarea
        required
        rows={1}
        maxLength={LONGEST}
        aria-label={t.write}
        placeholder={t.write}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className={`${field} field-sizing-content max-h-60 py-3`}
      />
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {text.trim() && (
        <button type="submit" disabled={busy} className={primary}>
          {t.send}
        </button>
      )}
    </form>
  );
}
