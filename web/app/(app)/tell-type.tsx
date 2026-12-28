"use client";

import { useState } from "react";
import { useWords } from "@/components/screens";
import { explain } from "@/lib/api";
import { field } from "@/lib/ui";

const LONGEST = 500; // as in core/elephant.py
const PATHS = {
  /** A keyboard. */
  type: "M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M7 14h10",
  /** A microphone. */
  speak: "M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  send: "M12 19V5M6 11l6-6 6 6",
};

const round =
  "flex size-12 shrink-0 items-center justify-center rounded-full focus-visible:outline-4 focus-visible:outline-foreground disabled:opacity-60";

function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-2">
      <path d={PATHS[name]} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** From speaking to typing, or back. */
export function Switch({ to, onPress }: { to: "type" | "speak"; onPress: () => void }) {
  const t = useWords().tell;
  return (
    <button type="button" aria-label={t[to]} title={t[to]} onClick={onPress} className={round}>
      <Icon name={to} />
    </button>
  );
}

type Props = {
  /** What they typed before, if he didn't understand it or it didn't arrive. */
  first: string;
  /** A rejection is shown, and what they typed stays. */
  onTyped: (text: string) => Promise<void>;
  /** The keyboard comes up at once. Not beside an answer, which it would cover on a phone. */
  atOnce: boolean;
  onSpeak: () => void;
};

/** For whoever can't speak just now. The microphone is off meanwhile, and he says nothing aloud. */
export function TypeIt({ first, onTyped, atOnce, onSpeak }: Props) {
  const words = useWords();
  const [text, setText] = useState(first);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await onTyped(text.trim());
    } catch (reason) {
      setError(explain(reason, words.tell.missed, words));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={send} className="flex flex-col gap-2">
      {error && (
        <p role="alert" className="text-lg text-danger">
          {error}
        </p>
      )}
      <div className="flex items-center gap-1">
        <input
          type="text"
          autoFocus={atOnce}
          maxLength={LONGEST}
          aria-label={words.tell.title}
          placeholder={words.tell.title}
          value={text}
          readOnly={busy}
          onChange={(event) => setText(event.target.value)}
          autoComplete="off"
          enterKeyHint="send"
          className={`${field} min-h-12! min-w-0 flex-1 px-3! text-lg!`}
        />
        {text.trim() ? (
          <button
            type="submit"
            aria-label={busy ? words.oneMoment : words.chat.send}
            disabled={busy}
            className={`${round} bg-accent text-white ${busy ? "motion-safe:animate-pulse" : ""}`}
          >
            <Icon name="send" />
          </button>
        ) : (
          <Switch to="speak" onPress={onSpeak} />
        )}
      </div>
    </form>
  );
}
