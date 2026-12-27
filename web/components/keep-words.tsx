"use client";

import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { Me } from "@/lib/people";
import { ownZone } from "@/lib/times";
import { chip, hint, primary, secondary } from "@/lib/ui";
import { Confirm } from "./confirm";
import { Fold } from "./fold";
import { LoadFailed } from "./load-failed";
import { Loading } from "./loading";
import { useWords } from "./screens";

type Keep = "30_days" | "year" | "until_deleted";
type Choice = { keep: Keep | null; any_saved: boolean };
const PATH = "/api/words";

/** For Settings: closed, and off until they choose how long. */
export function KeepWords() {
  const t = useWords().kept;
  const [opened, setOpened] = useState(false);
  return (
    <Fold title={t.title} onOpen={() => setOpened(true)}>
      <p className={hint}>{t.about}</p>
      {opened && <Load />}
    </Fold>
  );
}

function Load() {
  const { data, failed, reload } = useLoad<Choice>(PATH);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return <Form start={data} onChange={reload} />;
}

function Form({ start, onChange }: { start: Choice; onChange: () => void }) {
  const words = useWords();
  const t = words.kept;
  const [keep, setKeep] = useState(start.keep);
  const [state, setState] = useState<"" | "busy" | "saved" | "failed">("");
  const shorter = start.any_saved && (keep === "30_days" || keep === "year");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setState("busy");
    try {
      await api(PATH, { method: "PUT", json: { keep } });
      setState("saved");
      onChange();
    } catch {
      setState("failed");
    }
  }

  async function deleteAll() {
    try {
      await api(PATH, { method: "DELETE" });
      onChange();
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <form onSubmit={save} className="flex flex-col gap-4">
        <fieldset className="flex flex-wrap gap-3">
          <legend className="sr-only">{t.title}</legend>
          {(
            [
              [null, t.off],
              ["30_days", t.month],
              ["year", t.year],
              ["until_deleted", t.always],
            ] as const
          ).map(([to, name]) => (
            <label key={name} className={chip}>
              <input
                type="radio"
                name="keep"
                className="sr-only"
                checked={keep === to}
                onChange={() => {
                  setKeep(to);
                  setState("");
                }}
              />
              {name}
            </label>
          ))}
        </fieldset>
        {shorter && keep !== start.keep && <p className={hint}>{t.earlier}</p>}
        <button type="submit" disabled={state === "busy"} className={primary}>
          {words.save}
        </button>
        <p role="status" className="text-lg font-semibold empty:hidden">
          {state === "saved" && words.account.saved}
        </p>
        {state === "failed" && (
          <p role="alert" className="text-xl text-danger">
            {words.didntSave}
          </p>
        )}
      </form>
      {start.any_saved && (
        <>
          <a
            href={`${PATH}/file?timezone=${encodeURIComponent(ownZone())}`}
            download
            className={secondary}
          >
            {t.download}
          </a>
          <Confirm
            ask={t.remove}
            warning={t.removeWarning}
            confirm={t.removeYes}
            onConfirm={deleteAll}
          />
        </>
      )}
    </div>
  );
}

/** Whether the message that asks someone for their yes has to say it. While we don't know, it does. */
export function useKeepsWords(): boolean {
  const { data: me } = useLoad<Me>("/api/me");
  const [keeps, setKeeps] = useState(true);
  const can = Boolean(me?.can_keep_words);
  useEffect(() => {
    if (!can) return;
    let active = true;
    api<Choice>(PATH).then(
      (found) => active && setKeeps(found.keep !== null),
      () => null,
    );
    return () => {
      active = false;
    };
  }, [can]);
  return can && keeps;
}
