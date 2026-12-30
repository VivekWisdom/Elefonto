"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { Avatar } from "@/components/avatar";
import { Back } from "@/components/back";
import { Column, Columns, sheet } from "@/components/columns";
import { Loading } from "@/components/loading";
import { useAsked, useMe, useWords } from "@/components/screens";
import { api, explain } from "@/lib/api";
import { familyLink, type Hosting, hosting, keepHosting } from "@/lib/family/kept";
import { goOnHere } from "@/lib/focus";
import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES, nameInList } from "@/lib/languages";
import { card, danger, field, heading, hint, label, primary, secondary, title } from "@/lib/ui";

type Someone = { identity: string; name: string; language: Language | null; host: boolean };
type View = { ends_at: string; state: "open" | "full"; code: string; people: Someone[] };

const LOOK_MS = 5000;

/** Makes the one link of a family call, and shows who has come. Nobody is rung from here. */
export function StartFamilyCall() {
  const words = useWords();
  const t = words.familyCall;
  const router = useRouter();
  const me = useMe();
  const asked = useAsked();
  // Undefined until the browser has been asked. The page itself is made beforehand.
  const [call, setCall] = useState<Hosting | null | undefined>(undefined);
  const may = me?.can_family_call;

  // eslint-disable-next-line react-hooks/set-state-in-effect -- only the browser knows
  useEffect(() => setCall(hosting()), []);
  useEffect(() => {
    if (asked && !may) router.replace("/people");
  }, [asked, may, router]);

  if (!me || !may || call === undefined) return <Loading />;
  return (
    <>
      <Back to="/people">{words.backToPeople}</Back>
      {call ? (
        <Open key={call.id} call={call} onChange={setCall} />
      ) : (
        <Columns>
          <Column>
            <header className="flex flex-col gap-3">
              <h1 className={title}>{t.title}</h1>
              <p className="text-xl">{t.about}</p>
              <p className="text-xl font-semibold">{t.nobodyRung}</p>
            </header>
          </Column>
          <Column className={sheet}>
            <Make first={me.language === "en" ? null : me.language} onMade={setCall} />
          </Column>
        </Columns>
      )}
    </>
  );
}

/** `first`: English screens say nothing about what somebody speaks, so then they choose. */
function Make({ first, onMade }: { first: Language | null; onMade: (call: Hosting) => void }) {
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
    try {
      const made = await api<Omit<Hosting, "language">>("/api/family", { method: "POST", json: { language } });
      const call = { ...made, language };
      keepHosting(call);
      onMade(call);
    } catch (reason) {
      setFailed(reason);
      setBusy(false);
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

/** The link to send, and who is there. The one who made it goes in like everyone else. */
function Open({ call, onChange }: { call: Hosting; onChange: (call: Hosting | null) => void }) {
  const words = useWords();
  const t = words.familyCall;
  const [people, setPeople] = useState<Someone[]>([]);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const { id, code, host_key } = call;

  const over = useCallback(() => {
    keepHosting(null);
    onChange(null);
  }, [onChange]);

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

  async function end() {
    setBusy(true);
    setFailed(false);
    const response = await asHost(id, host_key, "DELETE").catch(() => null);
    if (response?.ok || response?.status === 404) return over();
    setBusy(false);
    setFailed(true);
  }

  return (
    <div ref={goOnHere} tabIndex={-1} className="flex flex-col gap-6 outline-none wide:w-(--wide) wide:max-w-none!">
      <Columns>
        <Column>
          <header className="flex flex-col gap-3">
            <h1 className={title}>{t.open}</h1>
            <p className="text-xl">{t.nobodyRung}</p>
          </header>
          <SendLink
            message={t.message}
            language={words.language}
            link={familyLink(code, window.location.href)}
            note={t.works}
          />
        </Column>
        <Column>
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
        </Column>
      </Columns>
    </div>
  );
}

/** With the host's key in a header, never in an address, which ends up in logs. */
const asHost = (id: string, key: string, method = "GET") =>
  fetch(`/api/family/${id}`, { method, headers: { "X-Host-Key": key } });
