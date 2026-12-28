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
    assert.match(readFileSync(path.join(web, `app/(app)/${page}.tsx`), "utf8"), /<Columns/, page);
  }
  const form = readFileSync(path.join(web, "app/(app)/calendar/reminder-form.tsx"), "utf8");
  assert.match(form, /wideForm/);
});

test("in the calendar today stands above the month, and another day beside it", () => {
  const code = readFileSync(path.join(web, "app/(app)/calendar/calendar-screen.tsx"), "utf8");
  const [today, month, other] = ["{wide && onDay(today)}", "<Days ", "{(!wide || day !== today) && onDay(day)}"];
  assert.ok(code.indexOf(today) > 0 && code.indexOf(today) < code.indexOf(month));
  assert.ok(code.indexOf(month) < code.indexOf(other)); // and on a phone below the week
});
