"use client";

import { type FormEvent, useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { api, useLoad } from "@/lib/api";
import { htmlLang, type Language } from "@/lib/languages";
import { field, hint, label, secondary } from "@/lib/ui";
import { en } from "@/lib/words/en";
import { Said } from "./ask-first";
import { small } from "./features";
import { day, t, whose } from "./texts";

type Thought = {
  id: number;
  wrote: string;
  version: string;
  language: Language;
  created_at: string;
  /** Only if the page told them so before they sent it. */
  name?: string | null;
  email?: string | null;
  done?: boolean;
  reply?: string | null;
  was_read?: boolean;
};
/** Not `ready`: before the database can hold an answer. */
type Thoughts = { ready: boolean; written: Thought[] };

const LONGEST = 1000; // `Words` in the API

/** What people think of the app, the open ones first. `onChange`: the numbers above count them. */
export function Wrote({ onChange }: { onChange: () => void }) {
  const { data, failed, reload } = useLoad<Thoughts>("/api/feedback");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : null;
  if (!data.written.length) return <p className={hint}>{t.nobodyWrote}</p>;
  function changed() {
    reload();
    onChange();
  }
  return (
    <ul className="flex flex-col divide-y divide-foreground/10">
      {data.written.map((one) => (
        <One key={one.id} thought={one} canAnswer={data.ready} onChange={changed} />
      ))}
    </ul>
  );
}

type OneProps = { thought: Thought; canAnswer: boolean; onChange: () => void };

function One({ thought, canAnswer, onChange }: OneProps) {
  const { id, wrote, version, language, created_at, name, email, done, reply, was_read } = thought;
  const [answering, setAnswering] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function change(json: { done: boolean; reply?: string }) {
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/admin/feedback/${id}`, { method: "PUT", json });
      setAnswering(false);
      setText("");
      onChange();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  function send(event: FormEvent) {
    event.preventDefault();
    void change({ done: true, reply: text });
  }

  return (
    <li className="flex flex-col gap-2 py-4">
      <p lang={htmlLang(language)} className="text-xl whitespace-pre-wrap wrap-anywhere">
        {wrote}
      </p>
      <p className={`${hint} wrap-anywhere`}>
        {[
          name && whose(name, email ?? null),
          day(created_at),
          version && en.about.version(version),
          done && t.done,
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {reply && (
        <div className="border-l-4 border-foreground/20 pl-4">
          <p className={hint}>{was_read ? t.answerRead : t.answerUnread}</p>
          <p className="text-lg whitespace-pre-wrap wrap-anywhere">{reply}</p>
        </div>
      )}
      {canAnswer && !answering && (
        <div className="flex flex-wrap gap-3">
          <button type="button" disabled={busy} onClick={() => setAnswering(true)} className={small}>
            {reply ? t.answerAgain : t.answer}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void change({ done: !done })}
            className={small}
          >
            {done ? t.openAgain : t.markDone}
          </button>
        </div>
      )}
      {answering && (
        <form onSubmit={send} className="flex flex-col gap-3">
          <label className="flex flex-col gap-2">
            <span className={label}>{t.yourAnswer}</span>
            <textarea
              required
              autoFocus
              rows={3}
              maxLength={LONGEST}
              value={text}
              onChange={(event) => setText(event.target.value)}
              className={`${field} py-3`}
            />
          </label>
          <p className={hint}>{reply ? t.takesItsPlace : t.whereTheyRead}</p>
          <button type="submit" disabled={busy || !text.trim()} className={secondary}>
            {t.sendAnswer}
          </button>
          <button type="button" disabled={busy} onClick={() => setAnswering(false)} className={secondary}>
            {t.cancel}
          </button>
        </form>
      )}
      <Said failed={failed ? t.failed : null} />
    </li>
  );
}
