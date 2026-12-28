"use client";

import { useEffect, useState } from "react";
import { useMe, useWords } from "@/components/screens";
import { type Done, takeBack, useLate } from "@/lib/at-once";
import { dayHeading } from "@/lib/calendar";
import { hush, say, type Spoken } from "@/lib/elephant-voice";
import { goOnHere } from "@/lib/focus";
import { clockText } from "@/lib/times";
import { primary, quiet, secondary, title } from "@/lib/ui";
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
function inOurWords({ who, reminder }: Done, words: Words) {
  const { tell: t } = words;
  if (!reminder) return t.notedNotToday(who.name);
  const when = [dayHeading(reminder.date, words), clockText(reminder.time, words)];
  return [t.done, ...when, who.name].join(" · ");
}

function useUndo(done: Done) {
  const [state, setState] = useState<"done" | "busy" | "failed" | "undone">("done");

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
  return { state, undo };
}

type UndoProps = ReturnType<typeof useUndo> & { done: Done; look: string };

function UndoButton({ done, state, undo, look }: UndoProps) {
  const words = useWords();
  return (
    <>
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      {state !== "undone" && done.undo && (
        <button type="button" disabled={state === "busy"} onClick={undo} className={look}>
          {words.tell.undo}
        </button>
      )}
    </>
  );
}

type LateProps = { onChange: () => void };

/**
 * On Today: what was saved while they were already leaving. It isn't said aloud, so it stays there,
 * with Undo, until something else is pressed. `onChange` when Today may look different now.
 */
export function LateDone({ onChange }: LateProps) {
  const late = useLate();
  const speaks = useMe()?.tell_speaks; // not on the tour, which belongs to someone else
  if (!speaks) return null;
  return (
    <div role="status" className={late ? "" : "sr-only"}>
      {late && <Late key={late.undo} done={late} onChange={onChange} />}
    </div>
  );
}

function Late({ done, onChange }: LateProps & { done: Done }) {
  const words = useWords();
  const { state, undo } = useUndo(done);
  const undone = state === "undone";
  useEffect(() => onChange(), [undone, onChange]);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xl wrap-anywhere">
        {undone ? words.tell.undone : (done.text ?? inOurWords(done, words))}
      </p>
      <UndoButton done={done} state={state} undo={undo} look={secondary} />
    </div>
  );
}

type Props = { done: Done; onAgain: () => void };

/** What he did by himself, in the words he says, with Undo. */
export function DoneScreen({ done, onAgain }: Props) {
  const words = useWords();
  const t = words.tell;
  const { state, undo } = useUndo(done);
  const { reminder } = done;
  const text = done.text ?? inOurWords(done, words);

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
        <UndoButton done={done} state={state} undo={undo} look={primary} />
        <button type="button" onClick={onAgain} className={quiet}>
          {t.again}
        </button>
      </div>
    </>
  );
}
