"use client";

import { type FormEvent, useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { useWords } from "@/components/screens";
import { api, ApiError, useLoad } from "@/lib/api";
import { field, heading, label, quiet, secondary } from "@/lib/ui";

/** The owner names the accounts that may use the phone line. Only those with access are listed. */
export function PhoneAccess() {
  const words = useWords();
  const t = words.access;
  const { data: emails, failed: notLoaded, reload } = useLoad<string[]>("/api/access");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [given, setGiven] = useState<string | null>(null);
  const [failed, setFailed] = useState<"unknown" | "failed" | null>(null);
  if (!emails) return notLoaded ? <LoadFailed error={notLoaded} onRetry={reload} /> : null;

  async function change(who: string, allowed: boolean) {
    setBusy(true);
    setGiven(null);
    setFailed(null);
    try {
      await api("/api/access", { method: "PUT", json: { email: who, allowed } });
      if (allowed) {
        setGiven(who);
        setEmail("");
      }
      reload();
    } catch (reason) {
      const unknown = reason instanceof ApiError && reason.detail === "unknown";
      setFailed(unknown ? "unknown" : "failed");
    } finally {
      setBusy(false);
    }
  }

  function give(event: FormEvent) {
    event.preventDefault();
    void change(email.trim(), true);
  }

  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.title}</h2>
      <form onSubmit={give} className="flex flex-col gap-3">
        <label className="flex flex-col gap-2">
          <span className={label}>{t.email}</span>
          <input
            type="email"
            required
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            className={field}
          />
        </label>
        <button type="submit" disabled={busy || !email.trim()} className={secondary}>
          {t.give}
        </button>
      </form>
      <p role="status" className="text-xl wrap-anywhere empty:hidden">
        {given && t.given(given)}
      </p>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {failed === "unknown" ? t.unknown : words.didntSave}
        </p>
      )}
      {emails.length > 0 && (
        <ul className="flex flex-col divide-y divide-foreground/10">
          {emails.map((one) => (
            <li key={one} className="flex flex-wrap items-center justify-between gap-x-4 py-2">
              <span className="min-w-0 text-lg wrap-anywhere">{one}</span>
              <button
                type="button"
                disabled={busy}
                aria-label={`${t.take}: ${one}`}
                onClick={() => void change(one, false)}
                className={quiet}
              >
                {t.take}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
