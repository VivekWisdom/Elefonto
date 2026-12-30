"use client";

import { type FormEvent, useState } from "react";
import { ApiError, api, useLoad } from "@/lib/api";
import { whyNoPhone } from "@/lib/phones";
import { field, hint, label, quiet, secondary } from "@/lib/ui";
import { Fold } from "./fold";
import { useWords } from "./screens";

const PATH = "/api/me/own-number";

/** The user's own number, for a call that comes to their phone. Only its ending comes back. `onSaved`:
 * something waits for it, so it stands open. */
export function OwnNumber({ onSaved }: { onSaved?: () => void }) {
  const words = useWords();
  const t = words.phones.own;
  const { data, reload } = useLoad<{ ending: string | null }>(PATH);
  const [changing, setChanging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return null;

  async function send(ask: { method: string; json?: unknown }) {
    setBusy(true);
    setProblem(null);
    try {
      await api(PATH, ask);
      setChanging(false);
      reload();
      if (ask.method === "PUT") onSaved?.();
    } catch (reason) {
      const { status = 0, detail = null } = reason instanceof ApiError ? reason : {};
      setProblem(status === 422 ? words.line.wrong : (whyNoPhone(detail, "", words) ?? words.didntSave));
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send({ method: "PUT", json: { phone: String(new FormData(event.currentTarget).get("phone")) } });
  }

  const inside = (
    <>
      <p className={hint}>{t.about}</p>
      {data.ending && <p className="text-xl font-semibold">{words.line.ending(data.ending)}</p>}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {(!data.ending || changing) && (
        <form onSubmit={save} className="flex flex-col gap-4">
          <label className="flex flex-col gap-2">
            <span className={label}>{t.number}</span>
            <input name="phone" type="tel" required maxLength={24} autoComplete="tel" className={field} />
          </label>
          <button type="submit" disabled={busy} className={secondary}>
            {words.save}
          </button>
          {changing && (
            <button type="button" className={quiet} onClick={() => setChanging(false)}>
              {words.cancel}
            </button>
          )}
        </form>
      )}
      {data.ending && !changing && (
        <div className="flex flex-wrap gap-x-6">
          <button type="button" disabled={busy} className={quiet} onClick={() => setChanging(true)}>
            {words.line.change}
          </button>
          <button type="button" disabled={busy} className={quiet} onClick={() => send({ method: "DELETE" })}>
            {words.line.forget}
          </button>
        </div>
      )}
    </>
  );
  return onSaved ? inside : <Fold title={t.title}>{inside}</Fold>;
}
