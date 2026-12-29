import type { Words } from "./words/index.ts";

/** The guard that answers strangers. All of it as in `api/guard.py` and `core/guard.py`. */
export type Outcome = keyof Words["guard"]["outcome"];
export type Sign = keyof Words["guard"]["sign"];
export type Why = keyof Words["guard"]["why"];
export type State = "waiting" | "asking" | "message" | "ringing" | "connected" | "ended";

export type StrangerCall = {
  id: string;
  created_at: string;
  language: string;
  /** Whose phone it was, as the user calls them. Null: their own. */
  name: string | null;
  outcome: Outcome;
  signs: Sign[];
  worrying: boolean;
  unchecked: boolean;
  /** In the caller's own words. */
  message: string | null;
};

export type GuardPage = {
  may_try: boolean;
  calls: StrangerCall[];
  family: { person_id: number; name: string; told: boolean }[];
};

/** A message on the phone line. Null: it was looked at, and nothing was found. */
export type Caution = "fraud" | "unchecked" | null;

export type Typed = {
  /** The call until now, sealed. The next turn needs it. */
  call: string;
  state: State;
  says: { line: string; text: string }[];
  why: Why | null;
  /** All that it has noticed until now. */
  signs: Sign[];
  outcome: Outcome | null;
  worrying: boolean;
  unchecked: boolean;
  message: string | null;
  checked_in: number | null;
};

export type Going = {
  state: State;
  outcome: Outcome | null;
  /** One of the user's own phones rings right now. */
  rings: boolean;
  steps: { why: Why | null; state: State; lines: string[]; signs: Sign[] }[];
  worrying: boolean;
  message: string | null;
};

/** What was noticed for the first time in this step. */
export function newSigns(before: readonly Sign[], now: readonly Sign[]) {
  return now.filter((sign) => !before.includes(sign));
}

const LATELY_MS = 2 * 24 * 60 * 60_000;

/**
 * What Today shows: what somebody has to know, of the last two days. Danger first. A call that was only
 * put through, or a wrong number, stands on the guard's own page alone.
 */
export function forToday(calls: readonly StrangerCall[], now: number) {
  const told: Outcome[] = ["emergency", "turned_away", "message", "dont_call"];
  return calls
    .filter((call) => now - Date.parse(call.created_at) < LATELY_MS)
    .filter((call) => call.worrying || told.includes(call.outcome))
    .sort((a, b) => Number(b.outcome === "emergency") - Number(a.outcome === "emergency"));
}
