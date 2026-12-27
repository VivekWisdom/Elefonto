import assert from "node:assert/strict";
import { test } from "node:test";
import { builtFrom } from "./version.ts";

test("the version is a short commit, or else the day", () => {
  const day = new Date("2026-12-27T10:00:00Z");
  assert.equal(builtFrom("18820c7f539b33f6b47e70a7f4a47f993f422e39\n", day), "18820c7");
  for (const wrong of [undefined, "", "fatal: not a git repository", "secret-key", "18820"]) {
    assert.equal(builtFrom(wrong, day), "2026-12-27");
  }
});
