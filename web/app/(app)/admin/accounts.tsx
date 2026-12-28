"use client";

import { type FormEvent, useState } from "react";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { api, ApiError, useLoad } from "@/lib/api";
import { field, hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { small } from "./features";
import { day, t, whose } from "./texts";

type Account = {
  name: string;
  email: string | null;
  since: string;
  phone_access: boolean;
  is_admin: boolean;
  /** The first number answers for them. */
  has_line: boolean;
};

const PATH = "/api/admin/accounts";
const MOST = 50; // `SHOWN` in the API

/** Who has an account. The ones that may use the phone line first, then the newest. */
export function Accounts({ canSearch, onChange }: { canSearch: boolean; onChange: () => void }) {
  const { data: newest, failed: notLoaded, reload } = useLoad<Account[]>(PATH);
  const [typed, setTyped] = useState("");
  /** What was looked for, and who was found. */
  const [found, setFound] = useState<{ email: string; accounts: Account[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setFailed(null);
    try {
      await work();
    } catch (reason) {
      const two = reason instanceof ApiError && reason.detail === "two";
      setFailed(two ? t.two : t.failed);
    } finally {
      setBusy(false);
    }
  }

  async function look(email: string) {
    // In the body, so that no email ends up in an address.
    const accounts = await api<Account[]>(PATH, { method: "POST", json: { email } });
    setFound({ email, accounts });
  }

  function search(event: FormEvent) {
    event.preventDefault();
    const email = typed.trim();
    void run(async () => (email ? look(email) : setFound(null)));
  }

  const change = (email: string, allowed: boolean) =>
    run(async () => {
      await api("/api/access", { method: "PUT", json: { email, allowed } });
      onChange();
      reload();
      if (found) await look(found.email);
    });

  const shown = found?.accounts ?? newest;
  return (
    <Fold title={t.accounts}>
      {canSearch && (
        <form onSubmit={search} className="flex flex-col gap-3">
          <label className="flex flex-col gap-2">
            <span className={label}>{t.search}</span>
            <input
              type="text"
              inputMode="email"
              maxLength={320}
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              className={field}
            />
          </label>
          <button type="submit" disabled={busy} className={secondary}>
            {t.find}
          </button>
        </form>
      )}
      <Said failed={failed} done={shown && !shown.length ? t.nobody : null} />
      {!shown && notLoaded && <LoadFailed error={notLoaded} onRetry={reload} />}
      {shown && (
        <ul className="flex flex-col divide-y divide-foreground/10">
          {shown.map((one) => (
            // Two accounts can have one email.
            <One key={`${one.email} ${one.since}`} account={one} busy={busy} onChange={change} />
          ))}
        </ul>
      )}
      {shown && shown.length >= MOST && <p className={hint}>{t.first50}</p>}
    </Fold>
  );
}

type OneProps = {
  account: Account;
  busy: boolean;
  onChange: (email: string, allowed: boolean) => Promise<void>;
};

function One({ account, busy, onChange }: OneProps) {
  const { name, email, since, phone_access: may, is_admin, has_line } = account;
  const [asking, setAsking] = useState(false);
  /** Once it asked, the button that comes back gets the keyboard. */
  const [asked, setAsked] = useState(false);
  return (
    <li className="flex flex-col gap-1 py-3">
      <p className="text-lg font-semibold wrap-anywhere">{whose(name, email)}</p>
      <p className={hint}>
        {t.since(day(since))}
        {is_admin && ` · ${t.admin}`}
      </p>
      {asking && email ? (
        <AskFirst
          question={(may ? t.askTake : t.askGive)(name)}
          yes={may ? t.take : t.give}
          busy={busy}
          onYes={() => void onChange(email, !may).then(() => setAsking(false))}
          onNo={() => setAsking(false)}
        />
      ) : (
        !is_admin && (
          <div className="flex items-center justify-between gap-3">
            <p className="min-w-0 text-lg">{may ? t.mayUse : has_line ? t.onlyFirst : t.mayNot}</p>
            {email && (
              <button
                type="button"
                autoFocus={asked}
                aria-disabled={busy}
                aria-label={`${may ? t.take : t.give}: ${email}`}
                onClick={() => {
                  if (busy) return;
                  setAsking(true);
                  setAsked(true);
                }}
                className={small}
              >
                {may ? t.take : t.give}
              </button>
            )}
          </div>
        )
      )}
      {!email && !is_admin && <p className={hint}>{t.noEmail}</p>}
    </li>
  );
}
