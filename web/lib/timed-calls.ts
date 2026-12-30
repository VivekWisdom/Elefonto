import type { Repeat } from "./calendar.ts";
import { clockText, dateIn, dateText, dayAndMonth, laterDate, ownZone } from "./times.ts";
import type { Words } from "./words";

export type Before = 5 | 15 | 30 | 60;
export const BEFORE: Before[] = [5, 15, 30, 60];
export const LONGEST = 200; // as in core/timed_calls.py

const DAYS_AHEAD = 3; // after today

export type Result =
  | "ringing"
  | "connected"
  | "no_answer"
  | "busy"
  | "failed"
  | "talked"
  | "skipped"
  | "late"
  | "not_rung";

/** A call that the AI makes by itself. The day and time are on the user's own clock. */
export type Timed = {
  id: string;
  person_id: number;
  name: string;
  date: string;
  time: string;
  repeat: Repeat | null;
  tell_before: Before | null;
  /** Null: over. */
  next_at: string | null;
  phone_ending: string | null;
  /** What the user typed, and what is said. Nothing typed: the usual question. */
  wrote: string | null;
  says: string | null;
  result: Result | null;
  result_at: string | null;
  /** How the user comes in, if they are free. Null: the AI talks to them. */
  comes?: Comes | null;
};

/** The user's own phone rings, or they talk in the app. */
export type Comes = "phone" | "page";

/** For a call that brings the user in. */
export type Brings = {
  ways: Comes[];
  /** What they are asked after the fixed first words. */
  asks: string;
  /** They said yes to being connected by the AI. */
  agreed: boolean;
  /** Of the user's own number, for the first of the two ways. */
  own_ending: string | null;
};

export type PersonTimes = {
  on: boolean;
  /** Why none can be set now. */
  cannot: string | null;
  /** What is always said first, and what is asked when the user types nothing. */
  begins: string;
  usual: string;
  /** Their number is kept, so nobody is asked for it. */
  number: boolean;
  calls: Timed[];
  noticed: { lines: string[]; made_at: string } | null;
  words: { call_id: string; made_at: string }[];
  /** Null: there are no such calls here. */
  brings?: Brings | null;
};

/** What `/write` gives back: checked, and not set yet. */
export type Written = { says: string; back: string | null; approval: string };

/** "Sunday, 3 January, 7 PM", where the user is. */
export function momentText(iso: string, words: Words, zone = ownZone()) {
  const at = new Date(iso);
  const clock = at.toLocaleTimeString("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit" });
  const day = dateIn(zone, at) === dateIn(zone) ? words.times.today : dayAndMonth(at, words, zone, true);
  const text = `${day}, ${clockText(clock, words)}`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Whether it rings on that day: the next time, and what repeats after it. */
export function ringsOn({ next_at, repeat }: Timed, day: string, zone = ownZone()) {
  if (!next_at) return false;
  const next = dateIn(zone, new Date(next_at));
  if (day <= next || !repeat) return day === next;
  return repeat === "daily" || (Date.parse(day) - Date.parse(next)) % (7 * 86_400_000) === 0;
}

/** Whether it was due on that day. One that repeats keeps only its last time. */
export function rangOn({ result, result_at }: Timed, day: string, zone = ownZone()) {
  return Boolean(result && result !== "skipped" && result_at) && dateIn(zone, new Date(result_at as string)) === day;
}

/** Those of the next days, for Today. The soonest first, as they come. */
export function soon(calls: Timed[], zone = ownZone()) {
  const last = laterDate(dateIn(zone), DAYS_AHEAD);
  return calls.filter((call) => call.next_at && dateIn(zone, new Date(call.next_at)) <= last);
}

/** What went wrong, in the user's words. The hours that someone chose are never the reason we give. */
export function whyNotSet(detail: unknown, words: Words): string | null {
  const [t, line] = [words.timed, words.aiLine];
  const known: Record<string, string> = {
    ...{ harm: t.harm, money: t.money, advice: t.advice, as_the_user: t.as_the_user },
    ...{ changed: t.changed, not_written: t.not_written, not_checked: t.not_checked },
    who_speaks: t.not_written, // they have just said it, so they aren't asked again
    ...{ too_soon: t.too_soon, too_far: t.too_far, too_late: t.too_late, approve_again: t.approve },
    ...{ other_number: line.other_number, other_country: line.other_country },
    ...{ not_told: line.not_told, no_own_number: words.phones.why.no_own_number, same_number: words.bringIn.sameNumber },
  };
  const { why, free } = Object(detail) as { why?: unknown; free?: string | null };
  if (why === "day_full") return free ? t.day_full(dateText(free, words)) : t.no_free_day;
  return typeof detail === "string" && Object.hasOwn(known, detail) ? known[detail] : null;
}

/** Why nothing can be set for them now. "not_checked" means another thing here than above. */
export function whyNone(cannot: string | null, words: Words): string | null {
  if (cannot === null) return null;
  const { aiLine, whyNot } = words;
  const reasons: Record<string, string> = {
    ...{ not_told: aiLine.not_told, no_number: aiLine.no_number },
    ...{ adults_only: aiLine.adults_only, not_checked: aiLine.not_checked, ...whyNot },
  };
  return Object.hasOwn(reasons, cannot) ? reasons[cannot] : null;
}
