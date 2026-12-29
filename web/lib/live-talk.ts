import type { PageName, Someone } from "./tell.ts";

/** What a live talk with the elephant looks like on the screen. Pure, so that it is easy to test. */

type Saved = { date: string; time: string | null; note: string | null; repeat: string | null };
export type Did = {
  n: number;
  what: "saved" | "moved" | "deleted" | "put_aside" | "talked";
  person: { id: number; name: string };
  undo: boolean;
  reminder: Saved | null;
  /** The reminder's own number, so that a change takes the place of what it changed. */
  id?: number | null;
};
export type Asks = { what: string; person: { id: number; name: string } };

/** What the worker sends (`hands.py`, `worker/elephant.py`). */
export type Happened =
  | { type: "ready" | "asked" | "failed" | "danger" | "unchecked" | "bye" | "broken" }
  /** While they speak over him he is lower, before there are words to stop for. */
  | { type: "low" | "loud" }
  | ({ type: "ask" } & Asks)
  | ({ type: "did" } & Did)
  | { type: "undone"; n: number }
  | { type: "go"; to: PageName | "call"; person: Someone | null };

/** After these, everything said until then was looked through for danger. */
const CHECKED = new Set<Happened["type"]>(["ask", "asked", "did", "undone", "go", "failed", "bye", "danger", "unchecked"]);
export const wasChecked = ({ type }: Happened) => CHECKED.has(type);

/**
 * He was closed, and the server was asked about their last words. Without an answer they count as not
 * checked, if there were any.
 */
export const afterClosing = (answer: string | null, waits: boolean) => ({
  danger: answer === "danger",
  checked: answer === "ok" || (answer !== "unchecked" && !waits),
});

export type Shown = {
  listens: boolean;
  /** Newest first, or it would be cut off, and never more than the few that fit over the page. */
  done: (Did & { undone?: boolean })[];
  asks: Asks | null;
  failed: boolean;
};

export const NOTHING: Shown = { listens: false, done: [], asks: null, failed: false };
const FIT = 3;

export function after(now: Shown, what: Happened): Shown {
  switch (what.type) {
    case "ready":
      return { ...now, listens: true };
    case "ask":
      return { ...now, asks: what, failed: false };
    case "asked":
      return { ...now, asks: null };
    case "did":
      return {
        ...now,
        done: [what, ...now.done.filter(({ id }) => !what.id || id !== what.id)].slice(0, FIT),
        asks: null,
        failed: false,
      };
    case "undone":
      return {
        ...now,
        done: now.done.map((one) => (one.n === what.n ? { ...one, undone: true } : one)),
      };
    case "failed":
      return { ...now, failed: true };
    default:
      return now;
  }
}
