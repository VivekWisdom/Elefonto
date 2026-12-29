import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { forgetClosed, hasClosed, rememberClosed } from "./closed-space.ts";

const kept = new Map<string, string>();
Object.assign(globalThis, {
  localStorage: {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  },
});

test("a closed space is offered until it ends", () => {
  assert.equal(hasClosed(), false);
  rememberClosed("2027-01-02T10:00:00+00:00");
  assert.equal(hasClosed(Date.parse("2027-01-02T09:59:00Z")), true);
  assert.equal(hasClosed(Date.parse("2027-01-02T10:01:00Z")), false);
  forgetClosed();
  assert.equal(hasClosed(0), false);
});

test("whoever comes next to this browser can still start a space of their own", () => {
  const button = readFileSync("components/try-it.tsx", "utf8");
  assert.match(button, /\/api\/visit\/again/);
  assert.match(button, /t\.welcome\.again[\s\S]*t\.welcome\.fresh/);
});

test("closing says that anyone at this browser can open it again", () => {
  const settings = readFileSync("components/keep-space.tsx", "utf8");
  assert.match(settings, /\{t\.closeWhat\}[\s\S]*\{t\.close\}/);
});
