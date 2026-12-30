"use client";

import { useEffect, useRef, useState } from "react";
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

/** To someone without an account. The user sends the link to it themselves. */
export function WriteText({ person, onSent }: { person: Person; onSent: () => void }) {
  const words = useWords();
  const t = words.chat;
  const [text, setText] = useState("");
  const [link, setLink] = useState<Link | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const next = useRef<HTMLParagraphElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const had = useRef(link);

  // The button they pressed is gone, so the keyboard goes on to what has come instead.
  useEffect(() => {
    if (had.current === link) return;
    had.current = link;
    (link ? next : box).current?.focus();
  }, [link]);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      // As it was typed: nothing is tidied up on the way.
      setLink(await api<Link>(`/api/people/${person.id}/texts`, { method: "POST", json: { text } }));
      // What they typed while it was being sent is still there for the next one.
      setText((now) => (now.startsWith(text) ? now.slice(text.length).trimStart() : now));
      onSent();
    } catch (reason) {
      setError(whyItFailed(reason, words, true));
    } finally {
      setBusy(false);
    }
  }

  if (link) {
    return (
      <div className="flex flex-col gap-3" aria-live="polite">
        <p ref={next} tabIndex={-1} className="text-xl font-semibold outline-none">
          {t.sendLink}
        </p>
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

type Writes = {
  box: React.RefObject<HTMLTextAreaElement | null>;
  text: string;
  longest: number;
  busy: boolean;
  error: string | null;
  onChange: (text: string) => void;
  onSend: () => void;
};

/** One line to write in, which grows with the words. */
export function Writing({ box, text, longest, busy, error, onChange, onSend }: Writes) {
  const t = useWords().chat;
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      {/* "Send" is beside it, so nothing below moves once that goes, and a second tap lands nowhere. */}
      <div className="flex items-end gap-2">
        <textarea
          ref={box}
          required
          rows={1}
          maxLength={longest}
          aria-label={t.write}
          placeholder={t.write}
          value={text}
          onChange={(event) => onChange(event.target.value)}
          className={`${field} field-sizing-content max-h-36 min-w-0 resize-none flex-1 py-3`}
        />
        {text.trim() && (
          <button type="submit" disabled={busy} className={`${primary} w-auto! min-h-14! px-5! text-xl!`}>
            {t.send}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
    </form>
  );
}
