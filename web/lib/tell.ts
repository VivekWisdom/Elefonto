import type { Draft } from "./calendar";
import type { Person, Refusal } from "./people";

/** The same as in core/tell.py. A test compares them. */
export const TASKS = [
  "call",
  "remind",
  "suggest",
  "last_time",
  "talked",
  "not_today",
  "open",
  "help",
] as const;
export const OUTCOMES = [
  "danger",
  "card",
  "who",
  "unknown",
  "by_hand",
  "not_here",
  "one_thing",
  "missed",
] as const;

/** Where each page on the list is. A person's page has their number instead. */
export const PAGES = {
  today: "/",
  calendar: "/calendar",
  week: "/calendar/week",
  people: "/people",
  person: "/people",
  settings: "/settings",
  voice: "/voice",
  guide: "/guide",
} as const;
export type PageName = keyof typeof PAGES;

export type Someone = {
  id: number;
  name: string;
  /** Only where the user chooses between people. */
  relation?: string;
  is_practice?: boolean;
  /** Only for a call: they have an account too, and are rung directly. */
  connected?: boolean;
  cannot_ring?: Refusal;
};

/** What was understood. Nothing has been done yet. */
export type Card = {
  outcome: (typeof OUTCOMES)[number];
  /** False if nobody could tell whether someone is in danger. Then 112 stands beside the card. */
  checked: boolean;
  task?: (typeof TASKS)[number];
  person?: Someone;
  could_be?: Someone[];
  word?: string;
  page?: PageName;
  draft?: Partial<Draft>;
  said?: string;
};

export function pathOf(page: PageName, person?: Someone) {
  return page === "person" && person ? `/people/${person.id}` : PAGES[page];
}

/** The ordinary way to call them. Those pages decide whether it may ring. */
export function callPath({ id, connected }: Someone) {
  return `/${connected ? "talk" : "ring"}?person=${id}`;
}

/** The same card, once the user has said who is meant. */
export function chosen(card: Card, person: Someone): Card {
  const draft = card.draft && { ...card.draft, person_id: person.id };
  return { ...card, outcome: "card", person, draft, could_be: undefined, word: undefined };
}

/** Where "we talked" and "not today" are saved: the routes of the ordinary buttons. */
export const SAVED_AT = { talked: "talked", not_today: "not-today" } as const;
export const saveAt = (task: keyof typeof SAVED_AT, { id }: Someone) =>
  `/api/people/${id}/${SAVED_AT[task]}`;

/** Today's suggestion, as the cards know people. */
export function asSomeone({ id, name, connection, cannot_ring }: Person): Someone {
  return { id, name, connected: connection === "on", cannot_ring: cannot_ring ?? undefined };
}
