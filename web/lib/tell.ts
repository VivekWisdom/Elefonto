import { dayHeading, type Draft } from "./calendar.ts";
import type { Spoken } from "./elephant-voice";
import type { Language } from "./languages";
import type { Person, Refusal } from "./people";
import { clockText } from "./times.ts";
import type { Words } from "./words";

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
  "move",
  "drop",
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

/** What the user said, for the page that is open. Never there if someone may be in danger. */
export type Told = {
  text: string;
  language: Language;
  /** Exactly what would go to the maker of the app, and the proof for it. */
  to_send?: string;
  ticket?: string;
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
  /** It may be done without a press. Only while he answers aloud, and never if danger is possible. */
  at_once?: boolean;
  told?: Told;
  /** For "move" and "drop": the reminder as it is now. */
  was?: Partial<Draft>;
  /** The second thing they asked for, if one sentence had two. */
  then?: Card;
};

/** What stood on the screen when they spoke: something he had just done, or a form that isn't saved. */
export type Before = {
  follows?: "done" | "form";
  reminder_id?: number;
  /** In that form. After six in the evening, "make it seven" is in the evening too. */
  time?: string;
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

/**
 * What he says to a card. `today` is the suggestion. Danger is first, also when nobody could tell.
 * A recap is only shown: `LastTime` says where it is, once there is one.
 */
export function lineFor(card: Card, today: Someone | null): Spoken | null {
  const about = (line: Spoken["line"], one: Someone): Spoken => ({ line, person_id: one.id });
  const call = (one: Someone, line: Spoken["line"]) => about(one.cannot_ring ? "cannot_call" : line, one);
  const { outcome, task, person, draft } = card;

  if (outcome === "danger" || !card.checked) return { line: "danger" };
  if (outcome === "who") {
    const could_be = (card.could_be ?? []).filter((one) => !(task === "not_today" && one.is_practice));
    const [one, ...more] = could_be;
    if (!one) return { line: "who" };
    if (more.length > 0) {
      const same = more.every(({ name }) => name === one.name);
      return same ? about("which", one) : { line: "who" };
    }
    if (task === "call") return call(one, "call");
    return about(task === "talked" || task === "not_today" ? task : "is_it", one);
  }
  if (outcome !== "card") return { line: outcome };
  switch (task) {
    case "remind":
      if (!draft?.person_id) return { line: card.word ? "unknown" : "who" };
      if (!draft.date) return { line: "which_day" };
      return { line: draft.time ? "check" : "what_time" };
    case "call":
      return person ? call(person, "call") : null;
    case "talked":
      return person ? about("talked", person) : null;
    case "not_today":
      return person || today ? about("not_today", (person ?? today) as Someone) : null;
    case "suggest":
      return today && call(today, "suggest");
    case "help":
      return { line: "on_screen" };
    case "move":
      return { line: "check" };
    case "drop":
      return { line: "on_screen" };
    default:
      return null;
  }
}

/** Whom a spoken yes may be about: only a call, to whom his question names. `today` is the suggestion. */
export function askedAbout({ outcome, task, person, checked }: Card, today: Someone | null = null) {
  const one = task === "call" ? person : task === "suggest" ? today : null;
  return outcome === "card" && checked && one && !one.cannot_ring ? one : null;
}
export const mayListen = (card: Card, today: Someone | null = null) => askedAbout(card, today) !== null;

/** "Call Nani?" to someone who isn't certain is the same question, so a yes answers it too. */
export function oneToCall(card: Card): Card {
  const [one, ...more] = card.could_be ?? [];
  const asks = card.outcome === "who" && card.task === "call" && one && more.length === 0;
  return asks && !one.cannot_ring ? chosen(card, one) : card;
}

/** What he answered, in one line, as the heading of his card says it. null where 112 comes first. */
export function hisAnswer(card: Card, today: Someone | null, words: Words): string | null {
  const t = words.tell;
  const { outcome, task, person, draft, word } = card;
  if (outcome === "danger" || !card.checked) return null;
  if (outcome === "unknown") return t.unknown(word ?? "");
  if (outcome === "one_thing") return t.one;
  if (outcome === "not_here") return t.notHere;
  if (outcome === "missed") return t.missed;
  if (outcome === "by_hand") return t.here;

  const about = (one: Someone): string | null =>
    ({
      call: one.cannot_ring ? words.ring.cannotCall(one.name) : t.call(one.name),
      talked: words.today.didYouTalk(one.name),
      not_today: t.notToday(one.name),
      last_time: words.setupReady.see(one.name),
      open: words.setupReady.see(one.name),
      remind: null,
      suggest: null,
      help: null,
      move: null,
      drop: null,
    })[task ?? "help"];
  if (outcome === "who") {
    const could_be = (card.could_be ?? []).filter((one) => !(task === "not_today" && one.is_practice));
    const which = word ? words.family.tellWho(word) : words.family.tellWhoElse;
    return (could_be.length === 1 && task !== "last_time" && task !== "open" && about(could_be[0])) || which;
  }
  const reminder = (heading: string, one: Partial<Draft> | undefined) =>
    [
      heading,
      one?.date && dayHeading(one.date, words),
      one?.time && clockText(one.time, words),
      person?.name,
    ]
      .filter(Boolean)
      .join(" · ");
  switch (task) {
    case "remind":
      return !person && word ? t.unknown(word) : reminder(words.calendar.remind, draft);
    case "move":
      return reminder(words.calendar.remind, draft);
    case "drop":
      return card.was ? reminder(words.calendar.remove, card.was) : t.undone;
    case "suggest":
      return today ? words.today.call(today.name) : words.today.caughtUp;
    case "help":
      return t.you;
    default: {
      const one = person ?? (task === "not_today" ? today : null);
      return one && about(one);
    }
  }
}
