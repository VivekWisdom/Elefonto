"use client";

import { type FormEvent, useState } from "react";
import { api, explain } from "@/lib/api";
import { accountWords } from "@/lib/people";
import { hint, label, quiet, secondary } from "@/lib/ui";
import { Marked } from "./marked";
import { useWords } from "./screens";

const REASONS = ["harassment", "fraud", "threat", "other"] as const;
type Reason = (typeof REASONS)[number];

type Props = {
  /** Of the text, in the user's own chat. */
  path: string;
  name: string;
  /** It can be opened, so it can go along. */
  readable: boolean;
  /** The two are connected now, so there is something to end. */
  connected: boolean;
  onEnded: () => void;
};

/**
 * Tells the maker of the app about a text that another account wrote. The text itself goes along only
 * with its own tick, and the other one never learns of it.
 */
export function ReportText({ path, name, readable, connected, onEnded }: Props) {
  const words = useWords();
  const t = words.report;
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState<Reason | null>(null);
  const [withText, setWithText] = useState(false);
  const [end, setEnd] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const [sent, setSent] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    try {
      const ends = connected && end;
      await api(`${path}/report`, {
        method: "POST",
        json: { reason, with_text: readable && withText, end: ends },
      });
      setSent(true);
      if (ends) onEnded();
    } catch (error) {
      setFailed(error);
    } finally {
      setBusy(false);
    }
  }

  const help = (
    <p className="text-lg">
      <Marked text={t.help}>
        {(number) => (
          <a
            href={`tel:${number}`}
            className="-m-2 inline-block p-2 font-semibold text-danger underline focus-visible:outline-4 focus-visible:outline-foreground"
          >
            {number}
          </a>
        )}
      </Marked>
    </p>
  );
  if (sent) {
    return (
      <div className="flex flex-col gap-2">
        <p role="status" className="text-lg font-semibold">
          {words.about.thanks}
        </p>
        {help}
      </div>
    );
  }
  if (!asking) {
    return (
      <button type="button" className={quiet} onClick={() => setAsking(true)}>
        {t.ask}
      </button>
    );
  }
  return (
    <form onSubmit={send} className="flex flex-col gap-4 py-2">
      <fieldset className="flex flex-col gap-1">
        <legend className={`${label} mb-1`}>{t.why}</legend>
        {REASONS.map((one) => (
          <Tick key={one} kind="radio" on={reason === one} onChange={() => setReason(one)}>
            {t[one]}
          </Tick>
        ))}
      </fieldset>
      {readable && (
        <Tick kind="checkbox" on={withText} onChange={setWithText}>
          {t.withText}
        </Tick>
      )}
      <p className={hint}>{t.seen}</p>
      {connected && (
        <Tick kind="checkbox" on={end} onChange={setEnd}>
          {words.account.end}
          <span className={`block ${hint}`}>{accountWords(words, true).endWarning(name)}</span>
        </Tick>
      )}
      {help}
      {failed !== null && (
        <p role="alert" className="text-lg text-danger">
          {explain(failed, words.didntSave, words)}
        </p>
      )}
      <button type="submit" disabled={busy} className={secondary}>
        {t.send}
      </button>
      <button type="button" disabled={busy} className={quiet} onClick={() => setAsking(false)}>
        {words.cancel}
      </button>
    </form>
  );
}

type TickProps = {
  kind: "radio" | "checkbox";
  on: boolean;
  onChange: (on: boolean) => void;
  children: React.ReactNode;
};

function Tick({ kind, on, onChange, children }: TickProps) {
  return (
    <label className="flex min-h-11 items-start gap-3 py-1 text-lg">
      <input
        type={kind}
        // The browser itself asks for a reason.
        required={kind === "radio"}
        name={kind === "radio" ? "why" : undefined}
        checked={on}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-1 size-6 shrink-0 accent-accent"
      />
      <span>{children}</span>
    </label>
  );
}
