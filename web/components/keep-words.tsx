"use client";

import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { Me } from "@/lib/people";
import { ownZone } from "@/lib/times";
import { WRITTEN_DOWN } from "@/lib/to-them";
import { chip, heading, hint, primary, secondary } from "@/lib/ui";
import { Confirm } from "./confirm";
import { effectOn, type Keep } from "@/lib/keep-words";
import { Fold } from "./fold";
import { LoadFailed } from "./load-failed";
import { Loading } from "./loading";
import { useWords } from "./screens";

type Choice = { keep: Keep | null; any_saved: boolean; endless: boolean };
const PATH = "/api/words";

/** For Settings: closed. A new account has 30 days, see `words-kept.tsx`. */
export function KeepWords({ paused }: { paused?: boolean }) {
  const t = useWords().kept;
  const [opened, setOpened] = useState(false);
  if (paused) return <WhilePaused />;
  return (
    <Fold title={t.title} onOpen={() => setOpened(true)}>
      <p className={hint}>{t.about}</p>
      {opened && <Load />}
    </Fold>
  );
}

/** Switched off for everyone: only for who chose it before, or still has something to delete. */
function WhilePaused() {
  const t = useWords().kept;
  const { data, failed, reload } = useLoad<Choice>(PATH);
  if (data ? data.keep === null && !data.any_saved : !failed) return null;
  // Said on the line that opens it, so that it never looks as if it still worked.
  const title = (
    <>
      {t.title}
      <span className="block text-lg font-normal text-muted">{t.paused}</span>
    </>
  );
  return (
    <Fold title={title}>
      {data && <Form start={data} onChange={reload} paused />}
      {!data && failed && <LoadFailed error={failed} onRetry={reload} />}
    </Fold>
  );
}

function Load() {
  const { data, failed, reload } = useLoad<Choice>(PATH);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return <Form start={data} onChange={reload} />;
}

type FormProps = { start: Choice; onChange: () => void; paused?: boolean };

function Form({ start, onChange, paused }: FormProps) {
  const words = useWords();
  const t = words.kept;
  const [keep, setKeep] = useState(start.keep);
  const [state, setState] = useState<"" | "busy" | "saved" | "failed">("");
  const effect = effectOn(start, keep);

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
      {/* Nobody can begin while it is paused, but whoever chose it can end it or make it shorter. */}
      {(!paused || start.keep !== null) && (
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
          {effect && !(paused && effect !== "shorter") && <p className={hint}>{effect === "shorter" ? t.earlier : t.onlyNew}</p>}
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
      )}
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
            button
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

/** What the AI wrote down when they were on the line themselves, wherever it is. Whose app has it
 * isn't said. Nothing shows when there is nothing. */
export function AboutMe() {
  const words = useWords();
  const t = words.kept;
  const path = `${PATH}/about-me`;
  const { data } = useLoad<{ any: boolean }>(path);
  const [state, setState] = useState<"" | "deleted" | "failed">("");

  async function remove() {
    try {
      await api(path, { method: "DELETE" });
      setState("deleted");
    } catch {
      setState("failed");
    }
  }

  if (!data?.any) return null;
  return (
    <section className="flex flex-col gap-3">
      <h2 className={heading}>{t.mine}</h2>
      {state !== "deleted" && (
        <Confirm
          button
          ask={t.remove}
          warning={t.mineWarning}
          confirm={t.removeYes}
          onConfirm={remove}
        />
      )}
      <p role="status" className="text-lg font-semibold empty:hidden">
        {state === "deleted" && WRITTEN_DOWN[words.language].removed}
      </p>
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </section>
  );
}

/**
 * What setup and the guide say about the words of chats. False: none are kept, so the plain sentence
 * is true. While it is paused, that is so only for someone who never chose it and has none.
 */
export function useMayHaveWords(me: Me | null): boolean {
  const paused = Boolean(me?.can_keep_words && isPaused(me));
  const [has, setHas] = useState(true);
  useEffect(() => {
    if (!paused) return;
    let active = true;
    api<Choice>(PATH).then(
      ({ keep, any_saved }) => active && setHas(keep !== null || any_saved),
      () => null,
    );
    return () => {
      active = false;
    };
  }, [paused]);
  return Boolean(me?.can_keep_words) && (!paused || has);
}

const isPaused = (me: Me) => Boolean(me.paused?.includes("words"));

/**
 * Whether the message that asks someone for their yes has to say it. While we don't know, it does. Not
 * while it is paused: nothing is written down then, and the AI says so itself once it is again.
 */
export function useKeepsWords(): boolean {
  const { data: me } = useLoad<Me>("/api/me");
  const [keeps, setKeeps] = useState(true);
  const can = Boolean(me?.can_keep_words && !isPaused(me));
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
