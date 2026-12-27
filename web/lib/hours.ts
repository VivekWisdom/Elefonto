import { daysText, fromTo } from "./times.ts";
import type { Words } from "./words";

export const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export type Span = { from: string; to: string };
export type Hours = Record<(typeof DAYS)[number], Span | null>;

/** The week in as few lines as it takes: days with the same hours share one. */
export function hoursLines(hours: Hours, words: Words): { days: string; hours: string }[] {
  const groups = new Map<string, number[]>();
  DAYS.forEach((day, at) => {
    const span = hours[day];
    // A time that is being typed is empty for a moment, and has nothing to show yet.
    if (span && !(span.from && span.to)) return;
    const text = span ? fromTo(span, words) : words.account.noCalls;
    groups.set(text, [...(groups.get(text) ?? []), at]);
  });
  return [...groups].map(([text, days]) => ({ days: daysText(days, words), hours: text }));
}
