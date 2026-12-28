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
  /** It is the account of whoever reads this. */
  yours: boolean;
  linked_here: boolean;
  alerts: boolean;
  /** Whether its account has a browser or a phone that an alert can reach. */
  reaches: boolean;
  join: boolean;
  /** Join is set up, but rings the phone of another account. */
  join_elsewhere: boolean;
  only_my_people: boolean;
};
type Props = { lines: Line[]; canLink: boolean; firstSpace: boolean; onChange: () => void };

export function PhoneNumbers({ lines, canLink, firstSpace, onChange }: Props) {
  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.numbers}</h2>
      {lines.map((line) => (
        <div key={line.line} className={`${card} flex flex-col gap-3`}>
          <h3 className="text-xl font-semibold">{line.shared ? t.shared : line.yours ? t.own : t.first}</h3>
          <About line={line} />
          {canLink && !line.shared && !line.missing.length && (
            <LinkIt line={line} firstSpace={firstSpace} onChange={onChange} />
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
  const unheard = !line.shared && (line.gone || !line.reaches);
  const on = [
    !unheard && t.alerts(line.alerts),
    !line.shared && !line.join_elsewhere && t.join(line.join),
    !line.shared && t.onlyMine(line.only_my_people),
    !line.shared && !line.linked_here && t.byServer,
  ];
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
      {line.account && unheard && <Unheard name={line.account.name} />}
      <p className={hint}>{on.filter(Boolean).join(" · ")}</p>
      {line.join_elsewhere && <p className={hint}>{t.noJoin}</p>}
    </>
  );
}

function Unheard({ name }: { name: string }) {
  return <p className="border-l-4 border-danger pl-4 text-lg font-semibold">{t.unheard(name)}</p>;
}

type Whose = { email: string } | { first_space: true };
type Found = { id: number; name: string; email: string | null; reaches: boolean; join: boolean };
type LinkProps = { line: Line; firstSpace: boolean; onChange: () => void };

/** The email first, and then one question with the name of the account. */
function LinkIt({ line, firstSpace, onChange }: LinkProps) {
  /** Once it was open, the button that comes back gets the keyboard. */
  const [opened, setOpened] = useState(false);
  const [typing, setTyping] = useState(false);
  const [email, setEmail] = useState("");
  const [found, setFound] = useState<(Found & { whose: Whose }) | null>(null);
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
      if (found) onChange(); // nobody knows how far it got
      const why = reason instanceof ApiError ? reason.detail : null;
      if (why === "look_again") setFound(null);
      setFailed(why === "unknown" ? t.unknown : why === "look_again" ? t.again : t.failed);
    } finally {
      setBusy(false);
    }
  }

  const look = (whose: Whose) =>
    run(async () => {
      const it = await api<Found>("/api/admin/line/look", { method: "POST", json: whose });
      setFound({ ...it, whose });
    });

  function send(event: FormEvent) {
    event.preventDefault();
    void look({ email: email.trim() });
  }

  const link = ({ id, name, whose }: Found & { whose: Whose }) =>
    run(async () => {
      await api("/api/admin/line", { method: "PUT", json: { ...whose, id } });
      setDone(t.linked(name));
      stop();
      onChange();
    });

  function stop() {
    setFailed(null);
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
          <p className="text-lg">{t.defaultName}</p>
          {!found.reaches && <Unheard name={found.name} />}
          {(line.join || line.join_elsewhere) && !found.join && <p className="text-lg">{t.noJoin}</p>}
        </AskFirst>
      ) : typing ? (
        <form onSubmit={send} className="flex flex-col gap-3">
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
          {firstSpace && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void look({ first_space: true })}
              className={secondary}
            >
              {t.firstSpace}
            </button>
          )}
          <button type="button" disabled={busy} onClick={stop} className={secondary}>
            {t.keep}
          </button>
        </form>
      ) : (
        <button
          type="button"
          autoFocus={opened}
          onClick={() => {
            setTyping(true);
            setOpened(true);
          }}
          className={secondary}
        >
          {t.link}
        </button>
      )}
      <Said done={done} failed={failed} />
    </>
  );
}
