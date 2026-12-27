import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { type Card, callPath, chosen, OUTCOMES, PAGES, pathOf, saveAt, TASKS } from "./tell.ts";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const core = read("../backend/src/elefonto/core/tell.py");
const screen = read("app/(app)/tell-screen.tsx").replace(/\s+/g, " ");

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

test("only a press saves, and only by the ordinary routes", () => {
  const posts = [...screen.matchAll(/api(?:<\w+>)?\((\w+), \{ method: "(\w+)"/g)];
  assert.equal(posts.length, 2); // the recording, and `useSave`
  const saves = [...screen.matchAll(/save\((?!path: )/g)];
  assert.equal(saves.length, 2); // `Note`, and a name when it asks who
  assert.match(screen, /onClick=\{\(\) => save\(path\)\}/);
  const picks = [...screen.matchAll(/(\S+ \S+ \S+) pick\(one\)/g)];
  assert.equal(picks.length, 2);
  assert.equal([...screen.matchAll(/onClick=\{\(\) => pick\(one\)\}/g)].length, 2);
  assert.equal(saveAt("talked", { id: 3, name: "Nani" }), "/api/people/3/talked");
  assert.equal(saveAt("not_today", { id: 3, name: "Nani" }), "/api/people/3/not-today");
});

test("asked who, a press does it at once, and one person is still a question", () => {
  const who = screen.slice(screen.indexOf("function Who("), screen.indexOf("function Everyone("));
  assert.match(who, /task === "call" && !person\.cannot_ring\) return router\.push\(callPath\(person\)\)/);
  assert.match(who, /return void save\(saveAt\(task, person\)\)/);
  assert.match(who, /call: \[t\.call\(one\.name\), t\.yesCall\]/);
  assert.match(who, /words\.personForm\.someoneElse/);
  assert.ok(!who.includes("useEffect")); // nothing without a press
});

test("danger is looked at before any card, and 112 stays when nobody could check", () => {
  const found = screen.slice(screen.indexOf("function Found("));
  assert.ok(found.indexOf('"danger"') > 0);
  assert.ok(found.indexOf('"danger"') < found.indexOf('"who"'));
  assert.ok(found.indexOf('"danger"') < found.indexOf("switch (card.task)"));
  const line = screen.indexOf('{!checked && ( <a href="tel:112"');
  assert.ok(line > 0 && line < screen.indexOf("<Found") && line < screen.indexOf("<Record"));
});

test("the button is there only when the server listens", () => {
  assert.match(read("components/hello.tsx"), /me\.can_tell \? onTell : undefined/);
});

test("the tour finds the button", () => {
  assert.match(read("components/hello.tsx"), /data-tour="tell"/);
});

test("a microphone allowed after they left the page is switched off at once", () => {
  for (const [path, next] of [
    ["components/record.tsx", "setLeft(seconds)"],
    ["app/message/message-screen.tsx", 'setAnswer("speaking")'],
  ]) {
    const code = read(path);
    const started = code.indexOf("await startRecording()");
    const left = code.indexOf("if (!here.current) return current.cancel();");
    assert.ok(started > 0 && left > started && left < code.indexOf(next), path);
  }
});
