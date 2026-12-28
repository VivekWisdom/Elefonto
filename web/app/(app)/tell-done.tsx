"use client";

import { useEffect, useState } from "react";
import { useWords } from "@/components/screens";
import { type Done, takeBack } from "@/lib/at-once";
import { dayHeading } from "@/lib/calendar";
import { hush, say, type Spoken } from "@/lib/elephant-voice";
import { goOnHere } from "@/lib/focus";
import { clockText } from "@/lib/times";
import { primary, quiet, title } from "@/lib/ui";
import type { Words } from "@/lib/words";

/** Says one line once it is on the screen, and stops when it goes. */
export function Say({ line, person_id, reminder_id }: Spoken) {
  useEffect(() => {
    void say({ line, person_id, reminder_id });
    return hush;
  }, [line, person_id, reminder_id]);
  return null;
}

/** The same, if his own words couldn't be fetched. */
export function inOurWords({ who, reminder }: Done, words: Words) {
  const { tell: t } = words;
  if (!reminder) return t.notedNotToday(who.name);
  const when = [dayHeading(reminder.date, words), clockText(reminder.time, words)];
  return [t.done, ...when, who.name].join(" · ");
}

type Props = { done: Done; onAgain: () => void };

/** What he did by himself, in the words he says, with Undo. */
export function DoneScreen({ done, onAgain }: Props) {
  const words = useWords();
  const t = words.tell;
  const [state, setState] = useState<"done" | "busy" | "failed" | "undone">("done");
  const { reminder } = done;
  const text = done.text ?? inOurWords(done, words);

  async function undo() {
    hush();
    setState("busy");
    try {
      await takeBack(done);
      setState("undone");
    } catch {
      setState("failed");
    }
  }

  return (
    <>
      <Say {...done.spoken} />
      <div className="flex flex-1 flex-col justify-center gap-4">
        <h1
          key={state === "undone" ? "undone" : "done"}
          ref={goOnHere}
          tabIndex={-1}
          className={`${title} wrap-anywhere outline-none`}
        >
          {state === "undone" ? t.undone : text}
        </h1>
        {state !== "undone" && reminder?.note && (
          <p className="text-2xl wrap-anywhere">{reminder.note}</p>
        )}
      </div>
      <div className="flex flex-col gap-3">
        {state === "failed" && (
          <p role="alert" className="text-xl text-danger">
            {words.didntSave}
          </p>
        )}
        {state !== "undone" && (
          <button type="button" disabled={state === "busy"} onClick={undo} className={primary}>
            {t.undo}
          </button>
        )}
        <button type="button" onClick={onAgain} className={quiet}>
          {t.again}
        </button>
      </div>
    </>
  );
}
