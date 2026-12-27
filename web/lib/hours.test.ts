import assert from "node:assert/strict";
import { test } from "node:test";
import { DAYS, type Hours, hoursLines, type Span } from "./hours.ts";
import { en } from "./words/en.ts";

const usual = { from: "09:00", to: "20:00" };
const week = (other: { [day: string]: Span | null } = {}) =>
  ({ ...Object.fromEntries(DAYS.map((day) => [day, usual])), ...other }) as Hours;

test("the same hours every day are one line", () => {
  assert.deepEqual(hoursLines(week(), en), [{ days: "Every day", hours: "9 AM to 8 PM" }]);
});

test("days with other hours, and days without calls, get their own line", () => {
  const late = { from: "11:00", to: "21:30" };
  const lines = hoursLines(week({ sat: late, sun: null }), en);
  assert.deepEqual(lines, [
    { days: "Monday to Friday", hours: "9 AM to 8 PM" },
    { days: "Sat", hours: "11 AM to 9:30 PM" },
    { days: "Sun", hours: en.account.noCalls },
  ]);
});

test("a day whose time is half typed is left out", () => {
  const lines = hoursLines(week({ sun: { from: "", to: "20:00" } }), en);
  assert.deepEqual(lines.map(({ days }) => days), ["Mon, Tue, Wed, Thu, Fri, Sat"]);
});
