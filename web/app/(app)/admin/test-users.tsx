"use client";

import { type FormEvent, useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { ApiError, api, useLoad } from "@/lib/api";
import { field, hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { dayOf, t } from "./texts";

type TestUser = { id: number; name: string; ends_on: string; over: boolean };
type Found = {
  /** False before the database has the table. */
  ready: boolean;
  /** The name that all judges share. */
  judges: { name: string; ends_on: string } | null;
  test_users: TestUser[];
};

const LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"; // none that look alike

/** Four groups of five. Only a suggestion: the owner may type another. */
function suggestion() {
  const picked = crypto.getRandomValues(new Uint32Array(20));
  return [...picked].map((one, at) => (at && at % 5 === 0 ? "-" : "") + LETTERS[one % LETTERS.length]).join("");
}

const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

/** Names and passwords for people who try the app. They sign in where the judges do. */
export function TestUsers({ onChange }: { onChange: () => void }) {
  const { data, failed, reload } = useLoad<Found>("/api/admin/test-users");
  const [asking, setAsking] = useState<TestUser | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  if (!data.ready) return <p className={hint}>{t.noTestTable}</p>;
  const changed = () => {
    reload();
    onChange();
  };

  async function remove(one: TestUser) {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/admin/test-users/${one.id}`, { method: "DELETE" });
    } catch {
      setError(t.failed);
    } finally {
      setAsking(null);
      setBusy(false);
      changed();
    }
  }

  if (asking) {
    return (
      <AskFirst
        question={t.askRemove(asking.name)}
        yes={t.removeIt}
        busy={busy}
        onYes={() => void remove(asking)}
        onNo={() => setAsking(null)}
      >
        <p className="text-lg">{t.whatRemoves}</p>
      </AskFirst>
    );
  }
  return (
    <>
      <Form onChange={changed} />
      <Said failed={error} />
      {(data.judges || data.test_users.length > 0) && (
        <ul className="flex flex-col divide-y divide-foreground/10">
          {data.judges && (
            <li className="py-3">
              <p className="text-xl font-semibold wrap-anywhere">{data.judges.name}</p>
              <p className={hint}>{t.until(dayOf(data.judges.ends_on))}</p>
              <p className={hint}>{t.judgesName}</p>
            </li>
          )}
          {data.test_users.map((one) => (
            <li key={one.id} className="flex items-center justify-between gap-4 py-3">
              <div className="min-w-0">
                <p className="text-xl font-semibold wrap-anywhere">{one.name}</p>
                <p className={hint}>{(one.over ? t.wasOver : t.until)(dayOf(one.ends_on))}</p>
              </div>
              <button type="button" onClick={() => setAsking(one)} aria-label={t.removeName(one.name)} className={`${secondary} min-h-12! w-auto! shrink-0 px-4! text-lg`}>
                {t.remove}
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Form({ onChange }: { onChange: () => void }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState(suggestion);
  const [last, setLast] = useState(() => inDays(7));
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<{ name: string; password: string } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    setMade(null);
    const wanted = { name: name.trim().toLowerCase(), password: password.trim(), ends_on: last };
    try {
      await api("/api/admin/test-users", { method: "POST", json: wanted });
      setMade(wanted);
      setName("");
      setPassword(suggestion());
      onChange();
    } catch (reason) {
      const why = reason instanceof ApiError ? reason : null;
      setFailed(why?.detail === "taken" ? t.nameTaken : why?.detail === "too_many" ? t.tooManyTests : why?.status === 422 ? t.notRight : t.failed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className="text-lg">{t.whatTests}</p>
      {made && (
        <div role="status" className="flex flex-col gap-1 rounded-2xl border-2 border-accent px-5 py-4 text-lg select-text">
          <p className="font-semibold">{t.sendThem}</p>
          <p className="wrap-anywhere">{`${window.location.origin}/judges`}</p>
          <p className="wrap-anywhere">{t.theirName(made.name)}</p>
          <p className="wrap-anywhere">{t.theirPassword(made.password)}</p>
          <p className={hint}>{t.shownOnce}</p>
        </div>
      )}
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Typed name={t.testName} value={name} onChange={setName} />
        <Typed name={t.testPassword} value={password} onChange={setPassword} />
        <Typed name={t.testUntil} type="date" value={last} onChange={setLast} />
        <button type="submit" disabled={busy} className={secondary}>
          {t.addTest}
        </button>
      </form>
      <Said failed={failed} />
    </>
  );
}

type TypedProps = { name: string; type?: "text" | "date"; value: string; onChange: (value: string) => void };

function Typed({ name, type = "text", value, onChange }: TypedProps) {
  return (
    <label className="flex flex-col gap-2">
      <span className={label}>{name}</span>
      <input
        type={type}
        required
        maxLength={type === "text" ? 100 : undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        className={field}
      />
    </label>
  );
}
