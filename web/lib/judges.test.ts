import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { t } from "../app/judges/texts.ts";
import { inOrder, onScreen } from "./order.ts";
import type { Person } from "./people.ts";
import { en } from "./words/en.ts";

const one = (more: Partial<Person>) => ({ is_practice: false, is_sample: false, consent_at: null, days_since: 3, ...more }) as Person;

test("made-up people don't take the practice person's place, and aren't shown as someone to ask", () => {
  const [practice, nani, real] = [one({ id: 1, is_practice: true }), one({ id: 2, is_sample: true }), one({ id: 3 })];
  assert.equal(onScreen([practice, nani]).length, 2);
  assert.deepEqual(inOrder([practice, nani, real]).map(({ id }) => id), [3, 2, 1]);
});

test("no secret stands in the page, and the browser may remember the password", () => {
  const page = readFileSync("app/judges/judges-screen.tsx", "utf8");
  assert.match(page, /type="password"/);
  assert.match(page, /autoComplete="current-password"/);
  assert.doesNotMatch(page, /process\.env/);
});

test("the route uses the buttons' own words", () => {
  const text = t.steps("Mammi").map((step) => step.text).join(" ");
  assert.ok(text.includes(`“${en.ring.openTheirSide}”`));
  assert.ok(t.close.includes(`“${en.keep.close}”`));
});
