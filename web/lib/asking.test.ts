import assert from "node:assert/strict";
import { test } from "node:test";
import { askAgainAfter } from "./asking.ts";

test("a page asks every second while the user may have to do something", () => {
  for (const state of ["opening", "checking_them", "checking_me", "help"] as const) {
    assert.equal(askAgainAfter(state), 1000);
  }
});

test("while nothing can happen it asks less often, but before the AI is done with its opening", () => {
  for (const state of ["waiting", "companion", "wrap_up", "ended"] as const) {
    const pause = askAgainAfter(state);
    assert.ok(pause >= 2000 && pause < 5000);
  }
});
