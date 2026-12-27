import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const STEPS = [...read("lib/people.ts").match(/STEPS = \[([^\]]*)\]/)![1].matchAll(/"(\w+)"/g)].map((one) => one[1]);
const setup = read("app/setup/setup-screen.tsx");
const ring = read("app/ring/ring-screen.tsx");

test("setup begins with the recorded call, and is no longer than before", () => {
  assert.equal(STEPS[0], "how");
  assert.ok(STEPS.length <= 9);
  assert.match(read("app/setup/how.tsx"), /return \( <PracticeCall /);
  assert.doesNotMatch(read("app/setup/short-steps.tsx"), /PracticeCall/); // not a second time
});

test("the steps are those of the API, and someone halfway in an older space loses none", () => {
  const known = [...read("../backend/src/elefonto/core/setup.py").matchAll(/[A-Z]+ = "(\w+)"/g)].map((one) => one[1]);
  assert.deepEqual(known.filter((one) => one !== "practice" && one !== "done"), STEPS);
  // They had done everything else before their call, so they go on after it.
  assert.match(setup, /return saved === "practice" \? "ready" : saved;/);
});

test("a practice call marks its step as done, however the user leaves", () => {
  assert.match(ring, /practised = inSetup && ended && wasACall\(status\.outcome\); useEffect\(.*?step: "kept"/);
  assert.match(setup, /useEffect\(\(\) => \(\) => setMoved\(null\), \[\]\);/);
});

test("the last step has no way back, and finishing leaves none", () => {
  assert.match(setup, /\{at > 0 && !last \? \(/);
  assert.match(setup, /if \(to === "done"\) router\.replace\("\/"\)/);
});

test("a practice call always has a way out, but never over someone who may need help", () => {
  assert.match(ring, /status\.state === "waiting" \|\| \(person\.is_practice && !talking && !asking && status\.state !== "help"\)/);
  assert.match(ring, /\{mayLeave && /);
});
