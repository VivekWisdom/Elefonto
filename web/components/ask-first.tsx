"use client";

import { useState } from "react";
import { api, useLoad } from "@/lib/api";
import { htmlLang } from "@/lib/languages";
import { type Person, remembersMore } from "@/lib/people";
import { messageAboutPhone, messageAsking } from "@/lib/to-them";
import { hint, primary, secondary } from "@/lib/ui";
import app from "../../app.config.json";
import { AboutThem } from "./about-them";
import { useKeepsWords } from "./keep-words";
import { useAsked, useMe, useWords } from "./screens";

type Props = {
  person: Person;
  /** They agreed before, so they know what it is about. */
  again?: boolean;
  /** Asked where the AI rings their ordinary phone: what it is about is written there already. */
  forPhone?: boolean;
  onDone: () => void;
};

/** Consent comes from the person. The user only notes it here. */
export function AskFirst({ person, again, forPhone, onDone }: Props) {
  const words = useWords();
  const t = words.askFirst;
  const [saidYes, setSaidYes] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const written = useKeepsWords();
  const me = useMe();
  const asked = useAsked() || me !== null; // the tour brings its own `me`
  // Whether the AI could ring their ordinary phone for this user. Then they have to know it before they
  // say yes. Until the server has answered there is no message, so that nobody copies the wrong one.
  // Hardly anyone can have phones rung (`rings_phones`), and for all the others nothing more is asked.
  const path = `/api/people/${person.id}`;
  const mayAsk = !again && !forPhone && person.is_adult;
  const asks = mayAsk && (me?.rings_phones || me?.calls_phones) === true;
  const ring = useLoad<{ asks?: boolean }>(asks ? `${path}/phone-ring` : null);
  const known = !mayAsk || (asked && (!asks || Boolean(ring.data || ring.failed)));
  const phone = forPhone || (asks && ring.data?.asks === true);
  // Where the AI can also ring by itself at set times, one yes is asked for all of it. Asked only
  // whether it may go on, their yes covers what it covered before: the server knows what that was.
  const timed = phone && !again && me?.times_calls === true;
  const connects = phone && !again && me?.connects_calls === true;
  // Someone with an account agreed to calls in the app, so there it is only about their ordinary phone.
  const connected = person.connection === "on";
  const remembers = mayAsk && !connected && remembersMore(me);
  const text =
    connected && forPhone
      ? messageAboutPhone(person.language, person.name, app.name, timed, connects)
      : messageAsking(person.language, person.name, person.is_adult, app.name, written, phone, timed, connects, remembers);

  if (person.details_missing) return <AboutThem person={person} onDone={onDone} />;

  async function save() {
    setBusy(true);
    setFailed(false);
    try {
      const to = timed ? "timed-calls/yes" : phone ? "phone-ring/yes" : "consent";
      await api(`${path}/${to}`, { method: "POST", json: phone ? { agreed: true, connects } : { agreed: true } });
      // A yes to the calls is saved by now. Without this one the AI only remembers less, and their page asks again.
      if (remembers) await api(`${path}/remembers/yes`, { method: "POST", json: { agreed: true } }).catch(() => null);
      onDone();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {!again && !forPhone && <p className="text-xl">{person.is_adult ? t.adult : t.minor}</p>}
      {remembers && <p className="text-xl">{words.remembers.tell}</p>}
      {!again && phone && (
        <p className="text-xl">
          {words.aiLine.tell}
          {connects && ` ${words.aiLine.tellConnects}`}
          {timed && ` ${words.timed.tell}`}
          {connected && ` ${words.aiLine.tellAccount}`}
        </p>
      )}
      {!again && known && (
        <details className="flex flex-col gap-3">
          <summary className="cursor-pointer py-2.5 text-xl font-semibold">{t.message}</summary>
          <p lang={htmlLang(person.language)} className="border-l-4 border-accent py-1 pl-4 text-xl">
            {text}
          </p>
          <button
            type="button"
            className={`${secondary} mt-3`}
            onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
          >
            {copied ? words.copied : t.copyMessage}
          </button>
        </details>
      )}
      <label className="flex items-start gap-4 text-xl">
        <input
          type="checkbox"
          checked={saidYes}
          onChange={(event) => setSaidYes(event.target.checked)}
          className="mt-1 size-6 shrink-0 accent-accent"
        />
        {!person.is_adult
          ? t.bothSaidYes(person.name)
          : again
            ? t.stillYes(person.name)
            : t.saidYes(person.name)}
      </label>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      <button type="button" disabled={busy || !saidYes || !known} className={primary} onClick={save}>
        {t.save}
      </button>
      {!again && !forPhone && <p className={hint}>{t.untilThen}</p>}
    </>
  );
}
