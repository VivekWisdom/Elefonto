"use client";

import { type ReactNode, useState } from "react";
import { api, useLoad } from "@/lib/api";
import { heading, hint } from "@/lib/ui";
import { useWords } from "./screens";

type Line = {
  shared: boolean;
  on: boolean;
  number: string | null; // the shared one
  calls_a_day: number;
  has_own: boolean;
  only_my_people: boolean;
  turned_away: number;
  own_number?: string | null; // only for whoever has a number of their own beside the shared one
};

/** The user's switches for the numbers that the AI answers. All are off until pressed, except "Only my people". */
export function PhoneLine() {
  const words = useWords();
  const t = words.aiLine;
  const { data: line, reload } = useLoad<Line>("/api/me/line");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!line || !(line.shared || line.has_own)) return null;

  async function change(values: { on: boolean } | { only_my_people: boolean }) {
    setBusy(true);
    setFailed(false);
    try {
      await api("/api/me/line", { method: "PATCH", json: values });
      reload();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.title}</h2>
      {line.own_number && (
        <p className="text-xl font-semibold">
          <InOnePiece text={t.mine(line.own_number)} number={line.own_number} />
        </p>
      )}
      {line.has_own && (
        <Switch
          on={line.only_my_people}
          busy={busy}
          about={t.onlyHint}
          onChange={(on) => change({ only_my_people: on })}
        >
          {t.only}
        </Switch>
      )}
      {line.has_own && line.only_my_people && <p className="text-xl">{t.away(line.turned_away)}</p>}
      {line.shared && (
        <Switch on={line.on} busy={busy} about={t.shareHint} onChange={(on) => change({ on })}>
          {t.share}
        </Switch>
      )}
      {line.shared && line.on && (
        <p className="text-xl">
          {line.number && (
            <span className="block font-semibold">
              <InOnePiece text={t.number(line.number)} number={line.number} />
            </span>
          )}
          {t.limit(line.calls_a_day)}
        </p>
      )}
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </section>
  );
}

/** The sentence, with its number on one line, however narrow the screen. */
function InOnePiece({ text, number }: { text: string; number: string }) {
  const at = text.indexOf(number);
  return (
    <>
      {text.slice(0, at)}
      <span className="whitespace-nowrap">{number}</span>
      {text.slice(at + number.length)}
    </>
  );
}

function Switch(props: {
  on: boolean;
  busy: boolean;
  about: string;
  onChange: (on: boolean) => void;
  children: ReactNode;
}) {
  return (
    <label className="flex items-start gap-4 text-xl">
      <input
        type="checkbox"
        checked={props.on}
        disabled={props.busy}
        onChange={(event) => props.onChange(event.target.checked)}
        className="mt-1 size-6 shrink-0 accent-accent"
      />
      <span className="min-w-0">
        {props.children}
        <span className={`block ${hint}`}>{props.about}</span>
      </span>
    </label>
  );
}
