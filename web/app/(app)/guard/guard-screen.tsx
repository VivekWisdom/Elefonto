"use client";

import { useEffect, useState } from "react";
import { Back } from "@/components/back";
import { above, boxed, Column, Columns, sheet } from "@/components/columns";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { StrangerCalls } from "@/components/stranger-calls";
import { api, useLoad } from "@/lib/api";
import type { GuardPage } from "@/lib/guard";
import { heading, hint, title } from "@/lib/ui";
import { TalkToIt } from "./talk-to-it";
import { TypeToIt } from "./type-to-it";

const REFRESH_MS = 15_000;

/**
 * What the guard did with strangers, who else is told, and a way to try it. Only the owner can try it
 * for now: everyone else here reads what others let them know.
 */
export function GuardScreen() {
  const words = useWords();
  const t = words.guard;
  const { data, failed, reload } = useLoad<GuardPage>("/api/guard");

  useEffect(() => {
    const timer = setInterval(reload, REFRESH_MS);
    return () => clearInterval(timer);
  }, [reload]);

  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <Columns className="wide:gap-y-6">
      <div className={`flex flex-col gap-3 ${above}`}>
        <Back to="/settings">{words.nav.settings}</Back>
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.about}</p>
        <p className={hint}>{t.limits}</p>
      </div>
      <Column>
        {data.may_try && <TypeToIt />}
      </Column>
      <Column>
        <section className={`rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}>
          <h2 className={heading}>{t.calls}</h2>
          {data.calls.length ? (
            <StrangerCalls calls={data.calls} onGone={reload} />
          ) : (
            <p className={hint}>{t.none}</p>
          )}
        </section>
        {(data.may_try || data.family.length > 0) && <WhoIsTold family={data.family} onChange={reload} />}
        {data.may_try && (
          <div className={sheet}>
            <TalkToIt onEnd={reload} />
          </div>
        )}
      </Column>
    </Columns>
  );
}

function WhoIsTold({ family, onChange }: Pick<GuardPage, "family"> & { onChange: () => void }) {
  const words = useWords();
  const t = words.guard;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function tell(id: number, told: boolean) {
    setBusy(true);
    setError(false);
    try {
      await api(`/api/guard/told/${id}`, { method: "PUT", json: { told } });
      onChange();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`flex flex-col gap-2 ${sheet}`}>
      <h2 className={heading}>{t.told}</h2>
      <p className={hint}>{family.length ? t.toldAbout : t.toldNone}</p>
      {family.map(({ person_id, name, told }) => (
        <label key={person_id} className="flex min-h-12 items-center gap-3 text-xl">
          <input
            type="checkbox"
            checked={told}
            disabled={busy}
            onChange={(event) => tell(person_id, event.target.checked)}
            className="size-7 shrink-0 accent-accent"
          />
          <span className="wrap-anywhere">{name}</span>
        </label>
      ))}
      {error && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </section>
  );
}
