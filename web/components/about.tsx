"use client";

import { type FormEvent, useEffect, useState } from "react";
import { api, explain, useLoad } from "@/lib/api";
import { htmlLang, type Language } from "@/lib/languages";
import { askVersion } from "@/lib/phone-app";
import { field, hint, label, primary } from "@/lib/ui";
import { Fold } from "./fold";
import { useMe, useWords } from "./screens";

/** `next.config.ts` puts it in when the website is built. */
const WEBSITE = process.env.WEB_VERSION ?? "";
const LONGEST = 1000;

type Reply = {
  id: number;
  wrote: string;
  language: Language;
  reply: string;
  replied_at: string;
  was_read: boolean;
};

/** Which version this is, and a few words to whoever makes the app. An answer to them comes here, with
 * a mark until this is opened, and nowhere else. */
export function About() {
  const words = useWords();
  const t = words.about;
  const [phoneApp, setPhoneApp] = useState("");
  const [wrote, setWrote] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  useEffect(() => askVersion(setPhoneApp), []);
  const { data: replies } = useLoad<Reply[]>("/api/feedback/replies");
  const [read, setRead] = useState(false);
  const isNew = !read && replies?.some((one) => !one.was_read);

  function opened() {
    if (!isNew || !replies) return;
    setRead(true);
    // The newest is first. If this fails, the mark is back the next time.
    const json = { up_to: replies[0].replied_at };
    api("/api/feedback/replies/read", { method: "POST", json }).catch(() => {});
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    try {
      // `told`: the hint below says that name and email go with it.
      const version = [WEBSITE, phoneApp].filter(Boolean).join(", ");
      await api("/api/feedback", { method: "POST", json: { wrote, version, told: true } });
      setWrote("");
      setSent(true);
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Fold
      open={useMe()?.deactivated} // they were sent here to write
      onOpen={opened}
      title={
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {t.title}
          {isNew && (
            <span className="rounded-full bg-accent px-3 text-lg text-white">
              {t.newAnswer}
            </span>
          )}
        </span>
      }
    >
      {replies?.map((one) => (
        <article key={one.id} className="flex flex-col gap-1 border-l-4 border-accent pl-4">
          <h3 className={label}>{t.answer}</h3>
          <p className="text-xl whitespace-pre-wrap wrap-anywhere">{one.reply}</p>
          <p className={`${hint} wrap-anywhere`}>
            {t.youWrote}: <span lang={htmlLang(one.language)}>{one.wrote}</span>
          </p>
        </article>
      ))}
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
