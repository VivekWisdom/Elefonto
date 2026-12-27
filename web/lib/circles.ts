import { dayNames } from "./times.ts";
import type { Line, Plan } from "./week.ts";
import { YOU } from "./week.ts";
import type { Words } from "./words";

/** One call of the week, short enough for one line. The day only: the plan itself has the time. */
export type Turn = { key: string; day: string; text: string };

function turn({ person_id, date, caller, caller_name, name }: Line, words: Words): Turn {
  const t = words.family;
  return {
    key: `${person_id} ${date}`,
    day: dayNames(words)[(new Date(date).getUTCDay() + 6) % 7],
    text: caller === YOU ? t.youCall(name) : t.theyCall(caller_name, name),
  };
}

/**
 * What a group's card says about its week: the calls of the plan in use, or one line without any. A
 * draft doesn't count, because nothing changes before "Use this plan".
 */
export function thisWeek(plan: Plan | null, words: Words): Turn[] | string {
  if (!plan) return words.circles.noPlan;
  return plan.lines.length ? plan.lines.map((line) => turn(line, words)) : words.family.noCalls;
}

export const WEEK = "/calendar/week";
/** Where a card goes: the week of that group alone. */
export const weekOfGroup = (id: number) => `${WEEK}?group=${id}`;
export const NEW_GROUP = `${WEEK}?group=new`;
