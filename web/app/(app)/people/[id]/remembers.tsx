"use client";

import { useState } from "react";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { useMe, useWords } from "@/components/screens";
import { api, useLoad } from "@/lib/api";
import { htmlLang, langOf } from "@/lib/languages";
import { type Person, remembersMore } from "@/lib/people";
import { dayAndMonth } from "@/lib/times";
import { REMEMBERS } from "@/lib/to-them";
import { field, hint, primary, quiet, secondary } from "@/lib/ui";

type Line = { id: string; text: string; is_plan: boolean; by_user: boolean; heard_at: string };
type View = { on: boolean; told: boolean; lines: Line[] };

const LONGEST = 160; // as in core/lasting.py

/** Everything the AI remembers of someone for longer than a few chats. The user can put a line right or
 * have it forgotten. */
export function Remembers({ person }: { person: Person }) {
  const words = useWords();
  const t = words.remembers;
  const me = useMe();
  const path = `/api/people/${person.id}/remembers`;
  const { data, reload } = useLoad<View>(path);
  const [editing, setEditing] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send(work: () => Promise<unknown>) {
    setBusy(true);
    setFailed(false);
    try {
      await work();
      setEditing(null);
      reload();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  if (!data) return null;
  const on = data.on && remembersMore(me);
  // Before a yes to calls the message for that one asks for this too.
  const asks = on && !data.told && Boolean(person.consent_at) && !person.stopped;
  if (!data.lines.length && !(on && data.told) && !asks) return null;
  return (
    <Fold title={t.title}>
      <div className="flex flex-col gap-4">
        {!on && <p className="text-xl">{t.paused}</p>}
        {asks && <AskAboutIt person={person} busy={busy} onYes={() => void send(() => api(`${path}/yes`, { method: "POST", json: { agreed: true } }))} />}
        {on && data.told && !data.lines.length && <p className="text-xl">{t.none}</p>}
        {data.lines.length > 0 && <p className={hint}>{t.about}</p>}
        <ul className="flex flex-col divide-y divide-foreground/10">
          {data.lines.map((line) => (
            <li key={line.id} className="flex flex-col gap-2 py-3">
              {editing === line.id ? (
                <form
                  className="flex flex-col gap-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void send(() => api(`${path}/${line.id}`, { method: "PUT", json: { text } }));
                  }}
                >
                  <label className="flex flex-col gap-2">
                    <span className={hint}>{t.correctHint}</span>
                    <input
                      required
                      autoFocus
                      maxLength={LONGEST}
                      value={text}
                      onChange={(event) => setText(event.target.value)}
                      className={field}
                    />
                  </label>
                  <button type="submit" disabled={busy || !text.trim()} className={primary}>
                    {words.save}
                  </button>
                  <button type="button" disabled={busy} className={quiet} onClick={() => setEditing(null)}>
                    {words.cancel}
                  </button>
                </form>
              ) : (
                <>
                  <p lang={langOf(line.text)} className="text-xl">
                    {line.text}
                  </p>
                  <p className={hint}>
                    {[line.is_plan && t.plan, line.by_user ? t.yours : dayAndMonth(new Date(line.heard_at), words)]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  <div className="flex flex-wrap gap-x-6">
                    <button
                      type="button"
                      disabled={busy}
                      className={quiet}
                      onClick={() => {
                        setText(line.text);
                        setEditing(line.id);
                      }}
                    >
                      {t.correct}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      className={quiet}
                      onClick={() => void send(() => api(`${path}/${line.id}`, { method: "DELETE" }))}
                    >
                      {t.forget}
                    </button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
        {failed && (
          <p role="alert" className="text-xl text-danger">
            {words.didntSave}
          </p>
        )}
        {data.lines.length > 0 && (
          <Confirm
            ask={t.forgetAll}
            warning={t.forgetWarning}
            confirm={t.forgetAll}
            busy={busy}
            onConfirm={() => send(() => api(path, { method: "DELETE" }))}
          />
        )}
      </div>
    </Fold>
  );
}

/** For someone who agreed to calls before, or in their own account. The yes is theirs: the user asks them. */
function AskAboutIt({ person, busy, onYes }: { person: Person; busy: boolean; onYes: () => void }) {
  const words = useWords();
  const t = words.askFirst;
  const [saidYes, setSaidYes] = useState(false);
  const [copied, setCopied] = useState(false);
  const message = REMEMBERS[person.language].ask(person.name);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xl">{words.remembers.askThem}</p>
      <p lang={htmlLang(person.language)} className="border-l-4 border-accent py-1 pl-4 text-xl">
        {message}
      </p>
      <button
        type="button"
        className={secondary}
        onClick={() => navigator.clipboard.writeText(message).then(() => setCopied(true))}
      >
        {copied ? words.copied : t.copyMessage}
      </button>
      <label className="flex items-start gap-4 text-xl">
        <input
          type="checkbox"
          checked={saidYes}
          onChange={(event) => setSaidYes(event.target.checked)}
          className="mt-1 size-6 shrink-0 accent-accent"
        />
        {t.saidYes(person.name)}
      </label>
      <button type="button" disabled={busy || !saidYes} className={primary} onClick={onYes}>
        {t.save}
      </button>
    </div>
  );
}
