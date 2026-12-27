import type { Person } from "./people";
import type { Words } from "./words";

/** For someone under 18: nothing that looks back on being a child. */
const YOUNG = ["stuck", "eaten", "again", "quote", "tomorrow"] as const;

type Someone = Pick<Person, "id" | "relation" | "is_adult">;

/** Written by a model from the user's recaps, and checked. Only the user may see it. */
export type OwnQuestion = { id: number; question: string };

/** Where the user is with the question for this call. `step` counts the presses on "Another
 * question". `fixed` means that they began before there was one from a recap: one that comes late
 * never takes the place of what they were looking at. */
export type Asked = { step: number; guess: string; fixed?: boolean };

/** They typed a guess, asked for another or began the call. */
export function moved(asked: Asked, own: OwnQuestion | null, to: Partial<Asked> = {}): Asked {
  return { ...asked, fixed: asked.fixed || !own, ...to };
}

/** The question to show: the one from a recap first, and then the fixed ones. `own` is set only while
 * it is that one's turn. */
export function questionNow(
  { step, fixed }: Asked,
  ready: OwnQuestion | null,
  person: Someone,
  day: string,
  words: Words,
): { question: string; own: OwnQuestion | null } {
  const own = fixed ? null : ready;
  if (own && step === 0) return { question: own.question, own };
  return { question: questionFor(person, day, own ? step - 1 : step, words), own: null };
}

/**
 * One light question from a fixed list. No model writes or picks it. It changes each day, and
 * `step` gives the next one. `day` is a date such as 2026-12-27.
 */
export function questionFor(person: Someone, day: string, step: number, words: Words): string {
  const { family, friends } = words.question;
  const list = !person.is_adult
    ? YOUNG.map((key) => friends[key])
    : Object.values(person.relation === "friend" ? friends : family);
  const days = Math.floor(Date.parse(day) / 86_400_000);
  return list[(days + person.id + step) % list.length];
}
