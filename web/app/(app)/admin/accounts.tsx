"use client";

import { type FormEvent, useState } from "react";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { useWide } from "@/components/wide";
import { api, ApiError, useLoad } from "@/lib/api";
import { chip, field, hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { small } from "./features";
import { rupees } from "./money";
import { OneAccount } from "./one-account";
import { day, dayOf, t, whose } from "./texts";

type Account = {
  id: number;
  name: string;
  email: string | null;
  since: string;
  phone_access: boolean;
  is_admin: boolean;
  /** They can read and delete, and reach nobody. */
  deactivated: boolean;
  /** The first number answers for them. */
  has_line: boolean;
  /** A day, never a time. */
  last_used_on: string | null;
  rupees: number | null;
  /** They reached the amount that each account may cost in a day. */
  spent_today: boolean;
};
/** `total` is null before costs are measured. Then there is one page, and nothing to sort by. */
type Found = { total: number | null; accounts: Account[] };
type Sort = keyof typeof t.sorts;

const PATH = "/api/admin/accounts";
const MOST = 50; // `SHOWN` in the API

/** Who has an account, a page at a time. */
export function Accounts({ canSearch, shut, onChange }: { canSearch: boolean; shut?: boolean; onChange: () => void }) {
  const wide = useWide();
  const [sort, setSort] = useState<Sort>("newest");
  const [page, setPage] = useState(0);
  const { data: every, failed: notLoaded, reload } = useLoad<Found>(`${PATH}?sort=${sort}&page=${page}`);
  const [typed, setTyped] = useState("");
  /** What was looked for, and who was found. */
  const [found, setFound] = useState<{ email: string; page: number; of: Found } | null>(null);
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

  async function look(email: string, page: number) {
    // In the body, so that no email ends up in an address.
    const of = await api<Found>(PATH, { method: "POST", json: { email, page } });
    setFound({ email, page, of });
  }

  function search(event: FormEvent) {
    event.preventDefault();
    const email = typed.trim();
    void run(async () => (email ? look(email, 0) : setFound(null)));
  }

  const change = (path: string, json: object) =>
    run(async () => {
      await api(path, { method: "PUT", json });
      onChange();
      reload();
      if (found) await look(found.email, found.page);
    });

  const shown = found?.of ?? every;
  const at = found?.page ?? page;
  const pages = Math.ceil((shown?.total ?? 0) / MOST);
  const turn = (to: number) => (found ? void run(() => look(found.email, to)) : setPage(to));
  return (
    <Fold title={t.accounts} open={wide && !shut}>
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
      <Said failed={failed} done={shown && !shown.accounts.length ? t.nobody : null} />
      {!found && every && every.total !== null && (
        <fieldset className="flex flex-wrap gap-2">
          <legend className={`${label} pb-2`}>{t.sortBy}</legend>
          {(Object.keys(t.sorts) as Sort[]).map((one) => (
            <label key={one} className={chip}>
              <input
                type="radio"
                name="sort"
                checked={one === sort}
                onChange={() => {
                  setSort(one);
                  setPage(0);
                }}
                className="absolute inset-0 cursor-pointer opacity-0"
              />
              {t.sorts[one]}
            </label>
          ))}
        </fieldset>
      )}
      {!shown && notLoaded && <LoadFailed error={notLoaded} onRetry={reload} />}
      {shown && (
        <div>
          {shown.accounts.map((one) => (
            <One key={one.id} account={one} busy={busy} onChange={change} />
          ))}
        </div>
      )}
      {shown && shown.total === null && shown.accounts.length >= MOST && (
        <p className={hint}>{t.first50}</p>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-between gap-3">
          <button type="button" disabled={busy || at === 0} onClick={() => turn(at - 1)} className={small}>
            {t.before}
          </button>
          <p role="status" className={hint}>
            {t.page(at + 1, pages)}
          </p>
          <button
            type="button"
            disabled={busy || at + 1 >= pages}
            onClick={() => turn(at + 1)}
            className={small}
          >
            {t.next}
          </button>
        </div>
      )}
    </Fold>
  );
}

type OneProps = {
  account: Account;
  busy: boolean;
  onChange: (path: string, json: object) => Promise<void>;
};

/** One line, and what they use once it is opened. */
function One({ account, busy, onChange }: OneProps) {
  const [open, setOpen] = useState(false);
  const { name, email, since, is_admin, last_used_on, rupees: spent } = account;
  const about = [
    t.since(day(since)),
    is_admin && t.admin,
    account.deactivated && t.isDeactivated,
    last_used_on && t.lastActive(dayOf(last_used_on)),
    spent !== null && t.costs28(rupees(spent)),
    account.spent_today && t.spentToday,
  ];
  return (
    <Fold
      onOpen={() => setOpen(true)}
      title={
        <>
          <span className="block text-lg wrap-anywhere">{whose(name, email)}</span>
          <span className={`${hint} block font-sans font-normal`}>{about.filter(Boolean).join(" · ")}</span>
        </>
      }
    >
      <Access account={account} busy={busy} onChange={onChange} />
      <Active account={account} busy={busy} onChange={onChange} />
      {open && <OneAccount id={account.id} />}
    </Fold>
  );
}

function Access({ account, busy, onChange }: OneProps) {
  const { name, email, phone_access: may, is_admin, has_line } = account;
  const [asking, setAsking] = useState(false);
  /** Once it asked, the button that comes back gets the keyboard. */
  const [asked, setAsked] = useState(false);
  if (is_admin) return null;
  if (asking && email) {
    return (
      <AskFirst
        question={(may ? t.askTake : t.askGive)(name)}
        yes={may ? t.take : t.give}
        busy={busy}
        onYes={() => void onChange("/api/access", { email, allowed: !may }).then(() => setAsking(false))}
        onNo={() => setAsking(false)}
      />
    );
  }
  return (
    <>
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
      {!email && <p className={hint}>{t.noEmail}</p>}
    </>
  );
}

/** Whether they can reach anyone. For somebody who harasses others: it deletes nothing. */
export function Active({
  account,
  busy,
  onChange,
}: Omit<OneProps, "account"> & {
  account: Pick<Account, "id" | "name" | "email" | "deactivated" | "is_admin">;
}) {
  const { id, name, email, deactivated: off, is_admin } = account;
  const [asking, setAsking] = useState(false);
  const [asked, setAsked] = useState(false);
  if (is_admin) return null;
  const to = off ? t.activate : t.deactivate;
  if (asking) {
    return (
      <AskFirst
        question={(off ? t.askActivate : t.askDeactivate)(name)}
        yes={to}
        busy={busy}
        onYes={() =>
          void onChange(`${PATH}/${id}/deactivated`, { deactivated: !off }).then(() => setAsking(false))
        }
        onNo={() => setAsking(false)}
      >
        <p className={hint}>{off ? t.whatActivates : t.whatDeactivates}</p>
      </AskFirst>
    );
  }
  return (
    <div className="flex items-center justify-between gap-3">
      <p className={`min-w-0 text-lg ${off ? "text-danger" : ""}`}>{off ? t.isDeactivated : t.isActive}</p>
      <button
        type="button"
        autoFocus={asked}
        aria-disabled={busy}
        aria-label={`${to}: ${email ?? name}`}
        onClick={() => {
          if (busy) return;
          setAsking(true);
          setAsked(true);
        }}
        className={small}
      >
        {to}
      </button>
    </div>
  );
}
