import type { Person } from "./people.ts";
import type { Usual } from "./times.ts";
import { clockText, dateText, NO_TIMES, problemWith } from "./times.ts";
import type { Words } from "./words";

/** `person_id` is null for a name that was typed before callers came from People. It can only stay or
 * go. */
export type Caller = { key?: string; person_id: number | null; name: string; free: Usual };
export type Kind = "family" | "friends" | "club";
export type Circle = {
  id: number;
  kind: Kind;
  name: string;
  /** In the user's own words, only for them. */
  about: string;
  callers: Caller[];
  /** A family saved before it had a list of its own. Then `people` is empty. */
  everyone: boolean;
  people: number[];
  /** Only for a club: its training and match times, on the user's clock. No calls then. */
  busy: Usual;
};
export type Part = "morning" | "afternoon" | "evening";
/** No time, on these days or until one. Or a person would like a part of the day, or a caller
 * hands calls `to` another one. "you" is the user. As in core/week.py. */
export type Change = {
  until?: string | null;
  days?: string[];
  person_id?: number | null;
  caller?: string | null;
  part?: Part | null;
  to?: string | null;
};
export type Line = {
  person_id: number;
  name: string;
  caller: string;
  caller_name: string;
  /** Which question from the fixed list. */
  ask: string;
  date: string;
  time: string | null;
  time_there: string | null;
};
export type Plan = {
  id: string;
  starts: string;
  ends: string;
  changes: Change[];
  /** Which of the changes couldn't be followed for every call. */
  not_everywhere: number[];
  lines: Line[];
  left_out: string[];
};
/** What came of a change in the user's own words: a draft, or a question to put to them. */
export type Answered = {
  outcome: "plan" | "who" | "day" | "cannot" | "missed";
  word: string | null;
  could_be: string[];
};
/** What the calendar holds once a plan is used. `day` is the first one with a call. */
export type Used = { day: string | null; yours: number; others: number };
export const YOU = "you";
/** As in core/week.py. */
export const MOST_CALLERS = 5;
/** Besides the user: together they fit into one family call. An older circle may have more. */
export const MOST_PEOPLE = 11;
export const MOST_BUSY = 10;
/** As in api/circles.py. */
export const LONGEST_ABOUT = 120;

export function kindName(kind: Kind, words: Words) {
  return kind === "club" ? words.circles.club : words.family[kind];
}

/** What to put right in a club's times, or null. One may go on past midnight. */
export function problemWithBusy(busy: Usual, { times: t }: Words) {
  if (busy.some(({ days }) => !days.length)) return t.noDays;
  if (busy.some(({ from, to }) => !from || !to)) return t.noClock;
  return busy.some(({ from, to }) => from === to) ? t.wrongOrder : null;
}

/** The first time to put right in a circle, and whose it is, so that the form can show it. */
export function problemInCircle(
  { busy, callers }: Pick<Circle, "busy" | "callers">,
  words: Words,
) {
  const inFree = (usual: Usual) => problemWith({ ...NO_TIMES, usual }, words);
  const found = [
    { where: "busy", text: problemWithBusy(busy, words) },
    { where: "callers", text: inFree(callers.flatMap((one) => one.free)) },
  ] as const;
  for (const { where, text } of found) if (text) return { where, text };
  return null;
}

/** Who can be put in a group. A yes to calls isn't needed for that, only to be in a plan. */
export function mayBeInOne({ is_adult, is_practice, stopped }: Person) {
  return is_adult && !is_practice && !stopped;
}

/** The ones a plan can call. */
export function mayBePlanned(one: Person) {
  return mayBeInOne(one) && !one.may_have_stopped && Boolean(one.consent_at);
}

export function peopleIn({ everyone, people: chosen }: Circle, people: Person[]) {
  return people.filter((one) => mayBeInOne(one) && (everyone || chosen.includes(one.id)));
}

/** Whether a plan passes over someone in it, who hasn't said yes to calls. */
export function someoneIsSkipped(circle: Circle, people: Person[]) {
  return !peopleIn(circle, people).every(mayBePlanned);
}

/** Everybody a change can be about: who calls, and who is called. Someone who does both is there
 * twice, and `name` then says which of the two it is. */
export function everyoneIn(circle: Circle, people: Person[], words: Words) {
  const { callsTo, callsFrom } = words.circles;
  const called = peopleIn(circle, people).filter(mayBePlanned);
  const calls = (id: number) => circle.callers.some(({ person_id }) => person_id === id);
  const isCalled = (id: number | null) => called.some((one) => one.id === id);
  return [
    { key: YOU, name: words.family.you, plain: words.family.you },
    ...circle.callers.map(({ key = "", person_id, name }) => ({
      key,
      name: isCalled(person_id) ? callsFrom(name) : name,
      plain: name,
    })),
    ...called.map(({ id, name }) => ({
      key: `p${id}`,
      name: calls(id) ? callsTo(name) : name,
      plain: name,
    })),
  ];
}

/** The user's first call to each person: only there a question made from a recap may show. By the
 * number of the line. */
export function ownCalls({ lines }: Plan) {
  const mine = new Map<number, number>();
  lines.forEach(({ caller, person_id }, at) => {
    if (caller === YOU && !mine.has(person_id)) mine.set(person_id, at);
  });
  return new Set(mine.values());
}

/** Every question of the fixed list, by its name. No name is in both lists: a test checks it. */
export function questions({ question: t }: Words): Record<string, string> {
  return { ...t.family, ...t.friends };
}

/** Whom a change is about, in a list with both callers and people. */
export function keyOf({ caller, person_id }: Change) {
  return caller ?? `p${person_id}`;
}

/** What was understood, in one line. */
export function changeText(change: Change, name: (key: string) => string, plan: Plan, words: Words) {
  const t = words.family;
  const { until, part, to } = change;
  const who = name(keyOf(change));
  const days = change.days?.length ? change.days.map((day) => dateText(day, words)).join("; ") : null;
  if (!part && !to) {
    return days ? t.noTimeOn(who, days) : t.awayUntil(who, dateText(until ?? plan.ends, words));
  }
  const wishes = { morning: t.wishMorning, afternoon: t.wishAfternoon, evening: t.wishEvening };
  const what = part
    ? wishes[part](who)
    : change.caller === YOU
      ? t.youHandOver(name(to ?? ""))
      : to === YOU
        ? t.handsToYou(who)
        : t.handsOver(who, name(to ?? ""));
  const whole = !until || until >= plan.ends;
  return `${what} (${days ?? (whole ? t.thisWeek : t.until(dateText(until, words)))})`;
}

/** "Monday, 28 December, 6 PM (4:30 PM where Mammi is)", or only the day. */
export function whenOf(
  { date, time, time_there, name }: Pick<Line, "date" | "time" | "time_there" | "name">,
  words: Words,
) {
  const day = dateText(date, words);
  if (!time) return day;
  const there = time_there && ` (${words.family.there(clockText(time_there, words), name)})`;
  return `${day}, ${clockText(time, words)}${there || ""}`;
}

/** The plan as the user sends it. Nobody in it is "you" there, so the user's name is used. It knows
 * only the fixed questions, by their names: one made from a recap can't get in. */
export function planText(plan: Plan, words: Words) {
  const t = words.family;
  const asks = questions(words);
  const calls = plan.lines.map((line) =>
    [
      whenOf(line, words),
      t.theyCall(line.caller_name, line.name),
      !line.time && t.askTime,
      asks[line.ask] && t.ask(asks[line.ask]),
    ]
      .filter(Boolean)
      .join("\n"),
  );
  return [t.weekTitle, ...calls].join("\n\n");
}
