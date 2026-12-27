"use client";

import { type FormEvent, useEffect, useState } from "react";
import { api, explain } from "@/lib/api";
import { askVersion } from "@/lib/phone-app";
import { field, hint, primary } from "@/lib/ui";
import { Fold } from "./fold";
import { useWords } from "./screens";

/** `next.config.ts` puts it in when the website is built. */
const WEBSITE = process.env.WEB_VERSION ?? "";
const LONGEST = 1000;

/** Which version this is, and a few words to whoever makes the app. */
export function About() {
  const words = useWords();
  const t = words.about;
  const [phoneApp, setPhoneApp] = useState("");
  const [wrote, setWrote] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  useEffect(() => askVersion(setPhoneApp), []);

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    try {
      const version = [WEBSITE, phoneApp].filter(Boolean).join(", ");
      await api("/api/feedback", { method: "POST", json: { wrote, version } });
      setWrote("");
      setSent(true);
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Fold title={t.title}>
      <form onSubmit={send} className="flex flex-col gap-4">
        <p id="about-hint" className={hint}>
          {t.hint}
        </p>
        <textarea
          required
          rows={4}
          maxLength={LONGEST}
          value={wrote}
          onChange={(event) => {
            setWrote(event.target.value);
            setSent(false);
          }}
          aria-label={t.title}
          aria-describedby="about-hint"
          className={`${field} py-3`}
        />
        <button type="submit" disabled={busy || !wrote.trim()} className={primary}>
          {busy ? words.oneMoment : t.send}
        </button>
        <p role="status" className="text-xl empty:hidden">
          {sent && t.thanks}
        </p>
        {failed !== null && (
          <p role="alert" className="text-xl text-danger">
            {explain(failed, words.didntSave, words)}
          </p>
        )}
      </form>
      <p className={hint}>
        {t.version(WEBSITE)}
        {phoneApp && <span className="block">{t.phone(phoneApp)}</span>}
      </p>
    </Fold>
  );
}
