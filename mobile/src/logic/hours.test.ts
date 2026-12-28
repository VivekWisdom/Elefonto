import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("no language promises that calls come only at certain hours", () => {
  const words = readFileSync(new URL("../words.ts", import.meta.url), "utf8");
  const lines = [...words.matchAll(/^ {4}hours: "(.*)",$/gm)].map(([, line]) => line);
  assert.equal(lines.length, 11);
  for (const line of lines) assert.doesNotMatch(line, /\p{Number}/u);
});
