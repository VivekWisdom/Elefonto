"use client";

import { type FormEvent, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { card, field, heading, hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { t, whose } from "./texts";

export type Line = {
  line: "first" | "second";
  shared: boolean;
  /** Names of settings on the server, never what is in them. */
  missing: string[];
  account: { name: string; email: string | null } | null;
  gone: boolean;
  linked_here: boolean;
  alerts: boolean;
  join: boolean;
  only_my_people: boolean;
};
type Props = { lines: Line[]; canLink: boolean; onChange: () => void };

export function PhoneNumbers({ lines, canLink, onChange }: Props) {
  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.numbers}</h2>
      {lines.map((line) => (
        <div key={line.line} className={`${card} flex flex-col gap-3`}>
          <h3 className="text-xl font-semibold">{line.shared ? t.shared : t.own}</h3>
          <About line={line} />
          {canLink && !line.shared && !line.missing.length && (
            <LinkIt line={line} onChange={onChange} />
          )}
        </div>
      ))}
    </section>
  );
}

function About({ line }: { line: Line }) {
  if (line.missing.length) {
    return (
      <>
        <p className="text-lg font-semibold">{t.notSetUp}</p>
        <p className={`${hint} wrap-anywhere`}>{t.missing(line.missing)}</p>
      </>
    );
  }
  const { alerts, join, only_my_people } = line;
  const on = [t.alerts(alerts), ...(line.shared ? [] : [t.join(join), t.onlyMine(only_my_people)])];
  return (
    <>
      {line.gone && (
        <p role="alert" className="border-l-4 border-danger pl-4 text-xl font-semibold">
          {t.gone}
        </p>
      )}
      {line.shared && <p className="text-lg">{t.forNamed}</p>}
      {line.account && (
        <p className="text-xl wrap-anywhere">{whose(line.account.name, line.account.email)}</p>
      )}
      <p className={hint}>
        {on.join(" · ")}
        {!line.shared && !line.linked_here && ` · ${t.byServer}`}
      </p>
    </>
  );
}

type Found = { id: number; name: string; email: string };

/** The email first, and then one question with the name of the account. */
function LinkIt({ line, onChange }: { line: Line; onChange: () => void }) {
  const [typing, setTyping] = useState(false);
  const [email, setEmail] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setDone(null);
    setFailed(null);
    try {
      await work();
    } catch (reason) {
      const why = reason instanceof ApiError ? reason.detail : null;
      if (why === "look_again") setFound(null);
      setFailed(why === "unknown" ? t.unknown : why === "look_again" ? t.again : t.failed);
    } finally {
      setBusy(false);
    }
  }

  function look(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      setFound(await api<Found>("/api/admin/line/look", { method: "POST", json: { email: email.trim() } }));
    });
  }

  const link = ({ id, name, email: theirs }: Found) =>
    run(async () => {
      await api("/api/admin/line", { method: "PUT", json: { email: theirs, id } });
      setDone(t.linked(name));
      stop();
      onChange();
    });

  function stop() {
    setTyping(false);
    setFound(null);
    setEmail("");
  }

  return (
    <>
      {found ? (
        <AskFirst
          question={t.linkTo(found.name, found.email)}
          yes={t.linkYes(found.name)}
          busy={busy}
          onYes={() => void link(found)}
          onNo={stop}
        >
          <p className="text-lg">{t.stays}</p>
          {line.join && <p className="text-lg">{t.joinStays}</p>}
        </AskFirst>
      ) : typing ? (
        <form onSubmit={look} className="flex flex-col gap-3">
          <label className="flex flex-col gap-2">
            <span className={label}>{t.email}</span>
            <input
              type="email"
              required
              autoFocus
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
            {t.look}
          </button>
        </form>
      ) : (
        <button type="button" onClick={() => setTyping(true)} className={secondary}>
          {t.link}
        </button>
      )}
      <Said done={done} failed={failed} />
    </>
  );
}
