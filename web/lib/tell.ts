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
  /** What stands beside the name on their button. null when nothing tells them from someone else. */
  beside?: string | null;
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

/**
 * What to write beside each name, so that no two buttons look the same: the ordinary text, and for
 * those who still look alike the first of `more` that tells them apart, or all of it. null for
 * whoever looks like someone else even then.
 */
export function apart<One extends { id: number; name: string }>(
  people: One[],
  beside: (one: One) => string,
  more: ((one: One) => string)[],
): Map<number, string | null> {
  const join = (texts: string[]) => texts.filter(Boolean).join(" · ");
  const look = (one: One, text: string) => `${one.name.trim().toLowerCase()}\n${text}`;
  const found = new Map<number, string | null>();
  for (const one of people) {
    const alike = people.filter((other) => look(other, beside(other)) === look(one, beside(one)));
    const ways = [[], ...more.map((each) => [each]), more].map(
      (way) => (who: One) => join([beside(who), ...way.map((each) => each(who))]),
    );
    const best = ways.find((way) => new Set(alike.map(way)).size === alike.length);
    const text = (best ?? ways[ways.length - 1])(one);
    const same = !best && alike.filter((other) => ways[ways.length - 1](other) === text).length > 1;
    found.set(one.id, same ? null : text);
  }
  return found;
}

/** Today's suggestion, as the cards know people. */
export function asSomeone({ id, name, connection, cannot_ring }: Person): Someone {
  return { id, name, connected: connection === "on", cannot_ring: cannot_ring ?? undefined };
}
