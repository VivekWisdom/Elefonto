import assert from "node:assert/strict";
import { test } from "node:test";
import { moved, questionFor, questionNow } from "./questions.ts";
import { en } from "./words/en.ts";

const nani = { id: 3, relation: "grandmother", is_adult: true };
const all = (person: Parameters<typeof questionFor>[0]) =>
  new Set(Array.from({ length: 16 }, (_, step) => questionFor(person, "2026-12-27", step, en)));

test("family and friends have their own questions", () => {
  assert.deepEqual(all(nani), new Set(Object.values(en.question.family)));
  assert.deepEqual(all({ ...nani, relation: "friend" }), new Set(Object.values(en.question.friends)));
});

test("a child is not asked about their childhood", () => {
  const asked = [...all({ id: 3, relation: "daughter", is_adult: false })];
  assert.equal(asked.length, 5);
  assert.doesNotMatch(asked.join(" "), /child|when you were|school/);
});

test("it stays the same all day and changes the next", () => {
  const on = (day: string) => questionFor(nani, day, 0, en);
  assert.equal(on("2026-12-27"), on("2026-12-27"));
  assert.notEqual(on("2026-12-27"), on("2026-12-28"));
});

test("no question touches health, money or someone who has died", () => {
  const questions = [...Object.values(en.question.family), ...Object.values(en.question.friends)];
  assert.equal(questions.length, 16);
  assert.doesNotMatch(
    questions.join(" "),
    /health|\bill\b|sick|doctor|medicine|pain|money|salary|earn|loan|cost|died|death|miss\b|late /i,
  );
});

const day = "2026-12-27";
const own = { id: 7, question: "How is the tulsi you planted?" };
const now = (asked: Parameters<typeof moved>[0], ready: typeof own | null) =>
  questionNow(asked, ready, nani, day, en);
const start = { step: 0, guess: "" };

test("the one from a recap comes first, and then every fixed one", () => {
  assert.deepEqual(now(start, own), { question: own.question, own });
  let asked = start;
  const next = [];
  for (let press = 0; press < 8; press++) {
    asked = moved(asked, own, { step: asked.step + 1 });
    assert.equal(now(asked, own).own, null);
    next.push(now(asked, own).question);
  }
  assert.equal(next[0], questionFor(nani, day, 0, en));
  assert.deepEqual(new Set(next), new Set(Object.values(en.question.family)));
});

test("without one, the fixed question is there as before", () => {
  assert.deepEqual(now(start, null), { question: questionFor(nani, day, 0, en), own: null });
  assert.equal(now({ ...start, step: 3 }, null).question, questionFor(nani, day, 3, en));
});

test("one that comes late doesn't take the place of what the user began with", () => {
  assert.equal(now(start, own).question, own.question); // nothing had been touched
  for (const asked of [
    moved(start, null, { guess: "Lag Ja Gale" }),
    moved(start, null, { step: 1 }),
    moved(start, null), // the call has begun
  ]) {
    assert.deepEqual(now(asked, own), now(asked, null));
  }
  // A guess about the one from a recap keeps that one.
  assert.equal(now(moved(start, own, { guess: "Green" }), own).question, own.question);
});
