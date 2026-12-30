"use client";

import { useEffect, useRef, useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { api } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import type { Person } from "@/lib/people";
import { TEXT_PAGE } from "@/lib/to-them";
import { danger, field, hint, primary, secondary } from "@/lib/ui";
import { useWords } from "./screens";
import { useSpeech } from "./speech";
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
      person={person}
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
  person: Person;
  box: React.RefObject<HTMLTextAreaElement | null>;
  text: string;
  longest: number;
  busy: boolean;
  error: string | null;
  onChange: React.Dispatch<React.SetStateAction<string>>;
  onSend: () => void;
};

/** One line to write in, which grows with the words. They can be said instead. */
export function Writing({ person, box, text, longest, busy, error, onChange, onSend }: Writes) {
  const words = useWords();
  const t = words.chat;
  const speech = useSpeech(`/api/people/${person.id}/texts/say`, (said) =>
    onChange((now) => [now.trim(), said].filter(Boolean).join(" ").slice(0, longest)),
  );
  const listens = speech.state === "on";
  const problem = speech.error ?? error;
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      {/* Above the box, so that the button under their finger stays where it is. */}
      <p role="status" className={speech.state === "off" ? "sr-only" : hint}>
        {speech.state !== "off" && t.byVoice}
      </p>
      {/* "Send" is beside it, so nothing below moves once that goes, and a second tap lands nowhere:
          the microphone has the end of the line for itself, and never moves. */}
      <div className="flex items-end gap-2">
        <textarea
          ref={box}
          required
          rows={1}
          maxLength={longest}
          aria-label={t.write}
          placeholder={listens ? words.tell.hears : speech.state === "writing" ? words.calendar.writing : t.write}
          value={text}
          onChange={(event) => onChange(event.target.value)}
          className={`${field} field-sizing-content max-h-36 min-w-0 resize-none flex-1 py-3`}
        />
        {text.trim() && (
          <button
            type="submit"
            disabled={busy || speech.state !== "off"}
            className={`${primary} w-auto! min-h-14! px-5! text-xl!`}
          >
            {t.send}
          </button>
        )}
        <button
          type="button"
          aria-label={listens ? words.record.stop : words.family.saySpeak}
          disabled={busy || speech.state === "opening" || speech.state === "writing"}
          onClick={speech.press}
          className={`${listens ? danger : secondary} size-14! min-h-14! shrink-0 px-0!`}
        >
          <svg viewBox="0 0 24 24" aria-hidden className="size-7 fill-none stroke-current stroke-2">
            {listens ? (
              <rect x="7" y="7" width="10" height="10" rx="2" className="fill-current" />
            ) : (
              <>
                <rect x="9" y="3" width="6" height="11" rx="3" />
                <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
              </>
            )}
          </svg>
        </button>
      </div>
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
    </form>
  );
}
