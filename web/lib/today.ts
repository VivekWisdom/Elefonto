import type { NotKnown } from "@/components/did-you-talk";
import type { Ready } from "@/components/ready-to-talk";
import type { Entry } from "./calendar";
import type { Person } from "./people";
import type { Words } from "./words";

export type Suggestion = {
  person: Person;
  reason: "emergency" | "low" | "asked" | "chatted" | "overdue" | "never";
  better_time: string | null;
  question: string | null;
};
/** What `/api/today` says. */
export type Today = {
  suggestion: Suggestion | null;
  next_up: { name: string; in_days: number } | null;
  /** The user's own, for today. */
  reminders: Entry[];
  /** They accepted an invitation, and haven't talked with the user since. */
  ready: Ready[];
  /** Calls that came to the user's own phone: only they know whether the two talked. */
  did_you_talk: NotKnown[];
  setup: "open" | "paused" | "done";
};

/** Why it is them today. */
export function because({ person, reason, better_time }: Suggestion, { today: t }: Words) {
  if (person.is_practice && reason !== "emergency") return t.practice; // whatever the samples say
  const since = person.days_since ? t.since(person.days_since) : "";
  switch (reason) {
    case "emergency":
      return t.emergency;
    case "low":
      return `${since} ${t.low}`.trim();
    case "asked":
      return t.asked(better_time ?? "");
    case "chatted":
      return `${since} ${t.chatted}`.trim();
    case "overdue":
      return t.since(person.days_since ?? 0);
    case "never":
      return t.never;
  }
}
