"use client";

import { useCallback, useEffect, useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { Avatar } from "@/components/avatar";
import { useWords } from "@/components/screens";
import { api, ApiError, explain } from "@/lib/api";
import { dropHosting, familyLink, type Hosting, keepHosting } from "@/lib/family/kept";
import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES, nameInList } from "@/lib/languages";
import { card, danger, field, heading, hint, label, primary, secondary } from "@/lib/ui";

type Someone = { identity: string; name: string; language: Language | null; host: boolean };
type View = { ends_at: string; state: "open" | "full"; code: string; people: Someone[] };

const LOOK_MS = 5000;

type MakeProps = {
  /** English screens say nothing about what somebody speaks, so then they choose. */
  first: Language | null;
  /** The circle that the call is for. It has one open call at most, and a second press finds that. */
  circle?: number;
  onMade: (call: Hosting) => void;
  /** The circle has more people than fit into one call. */
  onTooMany?: () => void;
};

/** Makes the one link of a family call. Nobody is rung. */
export function MakeCall({ first, circle, onMade, onTooMany }: MakeProps) {
  const words = useWords();
  const t = words.familyCall;
  const [language, setLanguage] = useState(first);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  async function make(event: React.FormEvent) {
    event.preventDefault();
    if (!language) return;
    setBusy(true);
    setFailed(null);
    const of = circle === undefined ? {} : { circle_id: circle };
    try {
      const made = await api<Hosting>("/api/family", { method: "POST", json: { language, ...of } });
      const call = { ...made, language, ...of };
      keepHosting(call);
      onMade(call);
    } catch (reason) {
      setBusy(false);
      if (reason instanceof ApiError && reason.detail === "too_many" && onTooMany) return onTooMany();
      setFailed(reason);
    }
  }

  return (
    <form onSubmit={make} className="flex flex-col gap-6">
      <label className="flex flex-col gap-2">
        <span className={label}>{t.language}</span>
        <select
          required
          value={language ?? ""}
          onChange={(event) => setLanguage(event.target.value as Language)}
          className={field}
        >
          {!language && (
            <option value="" disabled>
              {words.personForm.choose}
            </option>
          )}
          {ALL_LANGUAGES.map((one) => (
            <option key={one} value={one} lang={htmlLang(one)}>
              {nameInList(one)}
            </option>
          ))}
        </select>
      </label>
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.welcome.failed, words)}
        </p>
      )}
      <button type="submit" disabled={busy || !language} className={primary}>
        {busy ? words.oneMoment : t.make}
      </button>
    </form>
  );
}

/** Who is in it, and ending it. `onChange` also gets a new link, or null once the call is over. */
export function useOpenCall(call: Hosting, onChange: (call: Hosting | null) => void) {
  const [people, setPeople] = useState<Someone[]>([]);
  const { id, code, host_key } = call;

  const over = useCallback(() => {
    dropHosting(id);
    onChange(null);
  }, [id, onChange]);

  useEffect(() => {
    let active = true;
    async function look() {
      if (document.visibilityState !== "visible") return;
      const response = await asHost(id, host_key).catch(() => null);
      if (!active || !response) return;
      if (response.status === 404) return over(); // ended in another window, or a day has passed
      if (!response.ok) return;
      const view: View = await response.json();
      if (!active) return;
      setPeople(view.people);
      if (view.code !== code) {
        const changed = { ...call, code: view.code };
        keepHosting(changed);
        onChange(changed);
      }
    }
    void look();
    const timer = setInterval(look, LOOK_MS);
    document.addEventListener("visibilitychange", look);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [call, id, code, host_key, onChange, over]);

  /** Whether it worked. */
  async function end() {
    const response = await asHost(id, host_key, "DELETE").catch(() => null);
    if (!response?.ok && response?.status !== 404) return false;
    over();
    return true;
  }
  return { people, end };
}

export function SendTheLink({ code }: { code: string }) {
  const { language, familyCall: t } = useWords();
  const link = familyLink(code, window.location.href);
  return <SendLink message={t.message} language={language} link={link} note={t.works} />;
}

/** Who is there, and the way in. The one who made it goes in like everyone else. */
export function WhoIsHere({ people, code }: { people: Someone[]; code: string }) {
  const t = useWords().familyCall;
  return (
    <section className={`${card} flex flex-col gap-3`}>
      <h2 className={heading}>{t.here}</h2>
      <ul role="status" className="flex flex-col gap-3">
        {people.length === 0 && <li className={hint}>{t.nobody}</li>}
        {people.map((one) => (
          <li key={one.identity} className="flex items-center gap-3">
            <Avatar id={one.name.length} name={one.name} />
            <span className="min-w-0 flex-1 text-xl font-semibold wrap-anywhere">{one.name}</span>
            {one.language && <span className={`${hint} shrink-0`}>{LANGUAGES[one.language].own}</span>}
          </li>
        ))}
      </ul>
      {/* A new page: a call has nothing around it. */}
      <a href={`/family#${code}`} className={primary}>
        {t.goIn}
      </a>
    </section>
  );
}

export function EndCall({ onEnd }: { onEnd: () => Promise<boolean> }) {
  const words = useWords();
  const t = words.familyCall;
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function end() {
    setBusy(true);
    setFailed(false);
    if (await onEnd()) return;
    setBusy(false);
    setFailed(true);
  }

  return (
    <>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.welcome.failed}
        </p>
      )}
      {asking ? (
        <div className="flex flex-col gap-3 rounded-2xl border-2 border-danger p-5">
          <p role="status" className="text-xl font-semibold">
            {t.endAsk}
          </p>
          {/* The safe one comes first, so that a double tap can't end anything. */}
          <button type="button" disabled={busy} className={secondary} onClick={() => setAsking(false)}>
            {words.cancel}
          </button>
          <button type="button" disabled={busy} className={danger} onClick={() => void end()}>
            {t.endYes}
          </button>
        </div>
      ) : (
        <button type="button" className={`${secondary} text-danger`} onClick={() => setAsking(true)}>
          {t.end}
        </button>
      )}
    </>
  );
}

/** With the host's key in a header, never in an address, which ends up in logs. */
const asHost = (id: string, key: string, method = "GET") =>
  fetch(`/api/family/${id}`, { method, headers: { "X-Host-Key": key } });
