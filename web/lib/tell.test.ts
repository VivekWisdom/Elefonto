import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { apart, type Card, callPath, chosen, OUTCOMES, PAGES, pathOf, TASKS } from "./tell.ts";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const core = read("../backend/src/elefonto/core/tell.py");

/** The values of a StrEnum. */
const listed = (name: string) =>
  [...core.split(`class ${name}(StrEnum):`)[1].split("\n\n\n")[0].matchAll(/^ {4}[A-Z_]+ = "(\w+)"/gm)]
    .map((found) => found[1]);

test("the tasks, outcomes and pages are the ones the server knows", () => {
  assert.deepEqual([...TASKS], listed("Task"));
  assert.deepEqual([...OUTCOMES], listed("Outcome"));
  assert.deepEqual(Object.keys(PAGES), listed("Page"));
});

test("a call goes to the ordinary page, which decides whether it may ring", () => {
  assert.equal(callPath({ id: 3, name: "Nani", connected: true }), "/talk?person=3");
  assert.equal(callPath({ id: 3, name: "Nani" }), "/ring?person=3");
});

test("a page is always one of ours", () => {
  assert.equal(pathOf("person", { id: 3, name: "Nani" }), "/people/3");
  assert.equal(pathOf("person"), "/people");
  assert.equal(pathOf("calendar", { id: 3, name: "Nani" }), "/calendar");
});

test("whom the user chooses goes on the card and in the form", () => {
  const card: Card = {
    outcome: "who",
    checked: false,
    task: "remind",
    word: "Gita",
    could_be: [{ id: 3, name: "Geeta" }],
    draft: { time: "18:00" },
  };
  const found = chosen(card, { id: 3, name: "Geeta" });
  assert.equal(found.outcome, "card");
  assert.deepEqual(found.draft, { time: "18:00", person_id: 3 });
  assert.equal(found.checked, false); // 112 stays beside it
  assert.equal(found.word, undefined);
});

test("no two buttons look the same", () => {
  type One = { id: number; name: string; is: string; talked: string; speaks: string };
  const one = (id: number, name: string, is = "", talked = "", speaks = ""): One => ({
    id,
    name,
    is,
    talked,
    speaks,
  });
  const beside = (...people: One[]) => [
    ...apart(people, ({ is }) => is, [({ talked }) => talked, ({ speaks }) => speaks]).values(),
  ];
  // The relation is enough.
  assert.deepEqual(beside(one(1, "Asha", "Aunt", "Today"), one(2, "Asha", "Friend", "Today")), [
    "Aunt",
    "Friend",
  ]);
  // The last talk, or the language, or both.
  assert.deepEqual(beside(one(1, "Asha", "", "Today"), one(2, "asha ", "", "Yesterday")), [
    "Today",
    "Yesterday",
  ]);
  assert.deepEqual(
    beside(one(1, "Asha", "Aunt", "Today", "Hindi"), one(2, "Asha", "Aunt", "Today", "Tamil")),
    ["Aunt · Hindi", "Aunt · Tamil"],
  );
  assert.deepEqual(
    beside(
      one(1, "Asha", "", "Today", "Hindi"),
      one(2, "Asha", "", "Today", "Tamil"),
      one(3, "Asha", "", "Yesterday", "Hindi"),
    ),
    ["Today · Hindi", "Today · Tamil", "Yesterday · Hindi"],
  );
  // Nothing does: no button for those two, only for the third.
  assert.deepEqual(
    beside(one(1, "Asha"), one(2, "Asha"), one(3, "Asha", "", "Today"), one(4, "Ravi")),
    [null, null, "Today", ""],
  );
});

