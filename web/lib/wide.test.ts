import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const web = path.join(import.meta.dirname, "..");
const files = ["app", "components"].flatMap((folder) =>
  readdirSync(path.join(web, folder), { recursive: true, encoding: "utf8" })
    .filter((file) => file.endsWith(".tsx"))
    .map((file) => path.join(folder, file)),
);

test("only the pages with tabs and the setup get wider, also in the tour: never a call", () => {
  const wide = files.filter((file) => /\sdata-wide[\s>=]/.test(readFileSync(path.join(web, file), "utf8")));
  assert.deepEqual(wide, [
    path.join("app", "(app)", "layout.tsx"),
    path.join("app", "setup", "page.tsx"),
    path.join("app", "tour", "tour-screen.tsx"),
  ]);
});

test("each of these pages uses the width: none stands there as narrow as on a phone", () => {
  for (const page of [
    "today-screen",
    "calendar/calendar-screen",
    "calendar/week/week-screen",
    "people/people-screen",
    "people/new/new-person",
    "people/[id]/person-screen",
    "settings/settings-screen",
    "voice/voice-screen",
    "long-calls/long-calls-screen",
    "admin/admin-screen",
  ]) {
    const code = readFileSync(path.join(web, `app/(app)/${page}.tsx`), "utf8");
    assert.match(code, /<Columns/, page);
    // Each starts with its title. On Today that is the greeting.
    assert.match(code, page === "today-screen" ? /<Hello/ : /<h1 className=\{`?(\$\{)?title/, page);
  }
  const form = readFileSync(path.join(web, "app/(app)/calendar/reminder-form.tsx"), "utf8");
  assert.match(form, /page \? wideForm : ""/);
});

test("in the calendar the days stand first, then their people and the suggestions", () => {
  const code = readFileSync(path.join(web, "app/(app)/calendar/calendar-screen.tsx"), "utf8");
  const [days, people, suggested] = ["<Days", "{dayHeading(day", "<Suggested"].map((part) => code.indexOf(part));
  assert.ok(days > 0 && days < people && people < suggested);
});

test("on a computer the setup has its step beside how far they are, and a phone sees neither twice", () => {
  const code = readFileSync(path.join(web, "app/setup/setup-screen.tsx"), "utf8");
  assert.match(code, /className="hidden [^"]*wide:sticky[^"]*wide:h-dvh/);
  assert.match(code, /ref=\{top\} tabIndex=\{-1\} className="[^"]*wide:sr-only"/);
});
