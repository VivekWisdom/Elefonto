import assert from "node:assert/strict";
import { test } from "node:test";
import { thisWeek } from "./circles.ts";
import type { Plan } from "./week.ts";
import { en } from "./words/en.ts";

const line = { person_id: 1, name: "Nani", caller: "you", caller_name: "Meera", ask: "song", time: "18:00", time_there: null };
const plan = (lines: object[]) => ({ lines }) as unknown as Plan;

test("a group's card has each call of the week in one line", () => {
  const lines = [
    { ...line, date: "2026-12-28" },
    { ...line, date: "2027-01-01", caller: "c1", caller_name: "Rohan" },
  ];
  assert.deepEqual(thisWeek(plan(lines), en), [
    { key: "1 2026-12-28", day: "Mon", text: "You call Nani" },
    { key: "1 2027-01-01", day: "Fri", text: "Rohan calls Nani" },
  ]);
});

test("without a plan in use it says so, and a week without calls is no missing plan", () => {
  assert.equal(thisWeek(null, en), en.circles.noPlan);
  assert.equal(thisWeek(plan([]), en), en.family.noCalls);
});
