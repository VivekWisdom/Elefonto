import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const setup = read("app/setup/setup-screen.tsx");
const ring = read("app/ring/ring-screen.tsx");

test("a practice call marks its step as done, however the user leaves", () => {
  assert.match(ring, /practised = inSetup && ended && wasACall\(status\.outcome\); useEffect\(.*?step: "ready"/);
  assert.match(setup, /practised = moved === "practice" && me\.setup_step === "ready"/);
});

test("the last step has no way back, and finishing leaves none", () => {
  assert.match(setup, /\{at > 0 && !last \? \(/);
  assert.match(setup, /if \(to === "done"\) router\.replace\("\/"\)/);
});

test("a practice call always has a way out, but never over someone who may need help", () => {
  assert.match(ring, /status\.state === "waiting" \|\| \(person\.is_practice && !talking && !asking && status\.state !== "help"\)/);
  assert.match(ring, /\{mayLeave && /);
});
