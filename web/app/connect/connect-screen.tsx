"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Adult } from "@/app/(app)/people/[id]/connection";
import { Side } from "@/components/alone";
import { AgreeToTerms } from "@/components/agree-to-terms";
import { Choice } from "@/components/choice";
import { Fold } from "@/components/fold";
import { GoogleSignIn } from "@/components/keep-space";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { Wordmark } from "@/components/logo/wordmark";
import { OwnHours } from "@/components/own-hours";
import { LanguageChoice, useWords } from "@/components/screens";
import { ApiError, api, explain, useLoad } from "@/lib/api";
import { appLink, getsApp } from "@/lib/invitation";
import { accountWords, type Me, type Person, RELATIONS, relationName } from "@/lib/people";
import { inPhoneApp } from "@/lib/phone-app";
import { ownZone } from "@/lib/times";
import { hint, primary, secondary, title } from "@/lib/ui";

const KEPT = "connect"; // the code, while they are at Google
type Found = {
  name: string;
  state: "open" | "own" | "already";
  knows: boolean;
  writes: boolean;
  /** The two can write to each other too, so this page says so before their yes. */
  texts: boolean;
};
type Loaded = { code: string; found: Found | null; me: Me | null; people: Person[] };

/** The code is after the # in the link. It stays in this tab, and goes once it has been used. */
function theCode() {
  const code = window.location.hash.slice(1);
  if (!code) return sessionStorage.getItem(KEPT) ?? "";
  sessionStorage.setItem(KEPT, code);
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  return code;
}

async function load(): Promise<Loaded> {
  const code = theCode();
  const me = await api<Me>("/api/me").catch((error) => {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  });
  const people = me?.signed_in ? await api<Person[]>("/api/people") : [];
  const found = await api<Found>("/api/connect/look", { method: "POST", json: { code } }).catch(
    (error) => {
      if (error instanceof ApiError && [404, 422].includes(error.status)) return null;
      throw error;
    },
  );
  return { code, found, me, people };
}

export function ConnectScreen() {
  const words = useWords();
  const t = words.account;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [failed, setFailed] = useState(false);
  const [turn, setTurn] = useState(0);
  const [agreed, setAgreed] = useState(false);

  useEffect(() => {
    let active = true;
    load().then(
      (found) => active && setLoaded(found),
      () => active && setFailed(true),
    );
    return () => {
      active = false;
    };
  }, [turn]);

  if (!loaded) {
    if (!failed) return <Loading />;
    const again = () => {
      setFailed(false);
      setTurn(turn + 1);
    };
    return <LoadFailed error onRetry={again} />;
  }
  const { found, me } = loaded;
  if (agreed) return <TheirHours />;
  const open = found?.state === "open" ? found : null;
  const why = found && found.state !== "open" ? t[found.state] : t.gone;
  return (
    <>
      <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-8 lg:self-start">
        <Wordmark className="h-14 self-center lg:self-start" />
        <LanguageChoice withoutSpace={!me} />
        {open && (
          <header className="flex flex-col gap-3">
            <h1 className={title}>{t.wants(open.name)}</h1>
            <p className="text-xl">{accountWords(words, open.texts).means}</p>
            {open.writes && <p className="text-xl">{words.kept.invite(open.name)}</p>}
          </header>
        )}
      </div>
      <Side>
        {!open ? (
          <div className="flex flex-1 flex-col justify-center gap-6">
            <p className="text-2xl">{why}</p>
            {me && (
              <Link href="/people" className={secondary}>
                {words.backToPeople}
              </Link>
            )}
          </div>
        ) : me?.signed_in ? (
          <Accept {...loaded} found={open} onAgreed={() => setAgreed(true)} />
        ) : (
          <ComeIn code={loaded.code} />
        )}
      </Side>
    </>
  );
}

const never = () => () => {};

/** On Android the app comes first, because only that can ring. Then an account, in either. */
function ComeIn({ code }: { code: string }) {
  const t = useWords().account;
  const app = useSyncExternalStore(never, () => getsApp(navigator.userAgent, inPhoneApp()), () => null);
  const signIn = (
    <>
      <p className="text-xl">{t.signIn}</p>
      <GoogleSignIn to="connect" className={app ? secondary : primary} />
    </>
  );
  if (!app) return <section className="flex flex-col gap-4">{signIn}</section>;
  return (
    <section className="flex flex-col gap-4">
      <a href={app} className={primary}>
        {t.getApp}
      </a>
      <p className={hint}>{t.getAppHint}</p>
      <a href={appLink(code)} className={secondary}>
        {t.openApp}
      </a>
      <Fold title={t.withoutApp}>{signIn}</Fold>
    </section>
  );
}

/**
 * The one thing left to choose. Then they are done: nobody who only came to talk has to go through
 * the whole setup. Someone who chose their hours before doesn't see this.
 */
function TheirHours() {
  const router = useRouter();
  const words = useWords();
  const { data: mine } = useLoad<{ hours: object | null }>("/api/me/hours");
  const chosen = Boolean(mine?.hours);

  useEffect(() => {
    if (chosen) router.replace("/");
  }, [chosen, router]);

  if (!mine || chosen) return <Loading />;
  return (
    <div className="flex flex-1 flex-col gap-5">
      <h1 className={title}>{words.account.hours}</h1>
      <OwnHours save={words.save} onSaved={() => router.replace("/")} />
    </div>
  );
}

const NEW = "new";

/** They choose who this is to them. What the sender wrote about them is never shown. */
function Accept({
  code,
  found,
  me,
  people,
  onAgreed,
}: Loaded & { found: Found; onAgreed: () => void }) {
  const words = useWords();
  const t = words.account;
  // Only people whom an account could belong to.
  const listed = people.filter(
    (one) =>
      !one.is_practice &&
      !one.is_sample &&
      one.is_adult &&
      one.connection === "none" &&
      !one.stopped &&
      !one.may_have_stopped,
  );
  const [who, setWho] = useState(listed.length ? "" : NEW);
  const [relation, setRelation] = useState("");
  const [adult, setAdult] = useState(me?.said_adult ?? false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  async function accept(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    const them = found.knows ? {} : who === NEW ? { relation } : { person_id: Number(who) };
    try {
      await api("/api/connect/accept", {
        method: "POST",
        json: { code, agreed: true, adult, timezone: ownZone(), texts: found.texts, ...them },
      });
      sessionStorage.removeItem(KEPT);
      // They have begun nothing else, so nothing is left to set up. If this fails, setup opens.
      if (me?.setup_step === "how") {
        await api("/api/me/setup", { method: "PUT", json: { step: "done" } }).catch(() => null);
      }
      onAgreed();
    } catch (reason) {
      setFailed(reason);
      setBusy(false);
    }
  }

  const gone = failed instanceof ApiError && failed.status === 404;
  return (
    <form onSubmit={accept} className="flex flex-col gap-6">
      {!found.knows && listed.length > 0 && (
        <Choice name={t.listed} value={who} onChange={setWho}>
          {listed.map((one) => (
            <option key={one.id} value={one.id}>
              {one.name}
            </option>
          ))}
          <option value={NEW}>{t.addNew}</option>
        </Choice>
      )}
      {!found.knows && who === NEW && (
        <Choice name={words.personForm.relation} value={relation} onChange={setRelation}>
          {RELATIONS.map((one) => (
            <option key={one} value={one}>
              {relationName(one, words)}
            </option>
          ))}
        </Choice>
      )}
      {!me?.said_adult && <Adult on={adult} onChange={setAdult} />}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {gone ? t.gone : explain(failed, words.didntSave, words)}
        </p>
      )}
      <button type="submit" disabled={busy || !adult} className={primary}>
        {busy ? words.oneMoment : t.agree}
      </button>
      <AgreeToTerms />
      <Link href="/" className={secondary}>
        {words.ring.notNowButton}
      </Link>
    </form>
  );
}
