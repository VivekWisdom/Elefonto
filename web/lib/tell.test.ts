import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { apart, type Card, callPath, chosen, OUTCOMES, PAGES, pathOf, saveAt, TASKS } from "./tell.ts";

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
  const posts = [...screen.matchAll(/api(?:<\w+>)?\((`\/api\/tell\?[^`]*`|saveAt\(task, person\)), \{ method: "(\w+)"/g)];
  assert.equal(posts.length, 2); // the recording, and `useSave`
  // The third takes a reminder away, and has a button of its own.
  assert.equal([...screen.matchAll(/method: "/g)].length, 3);
  assert.match(screen, /\/api\/reminders\/\$\{card\.was\?\.id\}`, \{ method: "DELETE" \}/);
  assert.equal([...screen.matchAll(/\bremove\(\)|\{remove\}/g)].length, 2); // itself, and that press
  const saves = [...screen.matchAll(/(\S+ \S+ \S+ \S+) save\(task, \w+\)/g)].map(([found]) => found);
  assert.equal(saves.length, 3); // `Note`, "Not today" beside a name, and "Yes, we talked"
  // `save` itself, and the one of the reminder in one line, which only its own button calls.
  assert.equal([...screen.matchAll(/\bsave\(/g)].length, 5);
  assert.equal([...screen.matchAll(/onClick=\{save\}/g)].length, 1);
  assert.equal([...screen.matchAll(/saveReminder\(/g)].length, 1);
  assert.match(screen, /onClick=\{\(\) => save\(task, person\)\}/);
  assert.match(screen, /onClick=\{\(\) => \(task === "talked" \? save\(task, one\) : pick\(one\)\)\}/);
  assert.match(screen, /onClick=\{\(\) => onPick\(one\)\}/);
  assert.equal([...screen.matchAll(/\b(pick|onPick)\(one\)/g)].length, 2);
  assert.equal(saveAt("talked", { id: 3, name: "Nani" }), "/api/people/3/talked");
  assert.equal(saveAt("not_today", { id: 3, name: "Nani" }), "/api/people/3/not-today");
});

test("asked who, a press does it at once, and one person is still a question", () => {
  const who = screen.slice(screen.indexOf("function Who("), screen.indexOf("function besideName("));
  assert.match(who, /task === "call" && !person\.cannot_ring\) return router\.push\(callPath\(person\)\)/);
  assert.match(who, /if \(task === "not_today"\) return void save\(task, person\)/);
  assert.match(who, /call: \[t\.call\(one\.name\), t\.yesCall\]/);
  assert.match(who, /words\.personForm\.someoneElse/);
  assert.ok(!who.includes("useEffect")); // nothing without a press
});

test("a talk can't be taken back, so a name on a list is confirmed first", () => {
  const pick = screen.slice(screen.indexOf("function pick("), screen.indexOf("const what ="));
  assert.ok(!pick.includes("talked"));
  assert.match(pick, /onShow\(person\);/); // "Did you talk to Ravi?"
  assert.match(screen, /case "talked":[^:]*words\.today\.didYouTalk\(person\.name\)/);
});

test("what was noted names the one it was saved for", () => {
  assert.match(
    screen,
    /await api\(saveAt\(task, person\), \{ method: "POST" \}\); onSaved\(task === "talked" \? t\.notedTalked\(person\.name\) : t\.notedNotToday\(person\.name\)\)/,
  );
  assert.match(read("app/(app)/today-screen.tsx"), /\{noted && \(\s*<p role="status"[^>]*>\s*\{noted\}/);
});

test("someone who can't be called gets the reason, not a question", () => {
  const who = screen.slice(screen.indexOf("function Who("), screen.indexOf("function besideName("));
  const reason = who.indexOf('if (task === "call" && one.cannot_ring) { return page( "cannot"');
  assert.ok(reason > 0 && reason < who.indexOf("t.yesCall"));
});

test("the practice person isn't offered for not today", () => {
  assert.match(screen, /const fits = [^;]*!\(task === "not_today" && one\.is_practice\)/);
  assert.match(screen, /could_be = \(card\.could_be \?\? \[\]\)\.filter\(fits\)/);
  assert.match(screen, /const others = \(one: Person\) => fits\(one\) &&/);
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

test("a name that nothing tells apart opens the list of people, and does nothing", () => {
  const names = screen.slice(screen.indexOf("function Names("), screen.indexOf("function People("));
  assert.match(names, /one\.beside !== null && \( <button/);
  assert.match(names, /\[\.\.\.same\]\.map\(\(name\) => \( <Link key=\{name\} href="\/people"/);
});

test("danger is looked at before any card, and 112 stays when nobody could check", () => {
  const found = screen.slice(screen.indexOf("function Found("));
  assert.ok(found.indexOf('"danger"') > 0);
  assert.ok(found.indexOf('"danger"') < found.indexOf('"who"'));
  assert.ok(found.indexOf('"danger"') < found.indexOf("switch (card.task)"));
  const line = screen.indexOf('{!checked && ( <a href="tel:112"');
  assert.ok(line > 0 && line < screen.indexOf("<Found") && line < screen.indexOf("{listen || record}"));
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
