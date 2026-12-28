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

test("only the pages with tabs get wider, also in the tour: never a call or the setup", () => {
  const wide = files.filter((file) => /\sdata-wide[\s>=]/.test(readFileSync(path.join(web, file), "utf8")));
  assert.deepEqual(wide, [
    path.join("app", "(app)", "layout.tsx"),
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
    "admin/admin-screen",
  ]) {
    const code = readFileSync(path.join(web, `app/(app)/${page}.tsx`), "utf8");
    assert.match(code, /<Columns/, page);
    // Each starts with its title. On Today that is the greeting.
    assert.match(code, page === "today-screen" ? /<Hello/ : /<h1 className=\{`?(\$\{)?title/, page);
  }
  const form = readFileSync(path.join(web, "app/(app)/calendar/reminder-form.tsx"), "utf8");
  assert.match(form, /page \? wideForm : ""/);
  // In the elephant's narrow box the same form would be cut off.
  const box = readFileSync(path.join(web, "app/(app)/tell-screen.tsx"), "utf8");
  assert.doesNotMatch(box, /<ReminderForm\s+page/);
});

test("in the calendar the days stand first, then their people and the suggestions", () => {
  const code = readFileSync(path.join(web, "app/(app)/calendar/calendar-screen.tsx"), "utf8");
  const [month, over, people, suggested] = ["<Days", "<OverMonth", "{onDay(shown)}", "<Suggested"].map((part) => code.indexOf(part));
  assert.ok(month > 0 && month < over && over < people && people < suggested);
  // A pressed day lies over the month only where there is room for it.
  assert.match(code, /if \(!month\) return;\n\s+if \(canLieOver\(\)\) setOver/);
  assert.match(code, /month = wide && whole;\n  const shown = month \? today : day;/);
});

test("nothing may lie above an incoming call or 112", () => {
  for (const file of ["incoming-call", "late-help"]) {
    const code = readFileSync(path.join(web, `components/${file}.tsx`), "utf8");
    assert.match(code, /ON_TOP\}|ON_TOP\)\}/, file);
    assert.match(code, /closeOver\(\)/, file);
  }
});
