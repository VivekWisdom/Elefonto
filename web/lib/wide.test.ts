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
    "long-call/long-call-screen",
    "live/live-screen",
    "people/family/start-family-call",
    "admin/admin-screen",
  ]) {
    const code = readFileSync(path.join(web, `app/(app)/${page}.tsx`), "utf8");
    assert.match(code, /<Columns/, page);
    // Each starts with its title. On Today that is the greeting.
    assert.match(code, page === "today-screen" ? /<Hello/ : /<h1 [^>]*className=\{`?(\$\{)?title/, page);
  }
  const form = readFileSync(path.join(web, "app/(app)/calendar/reminder-form.tsx"), "utf8");
  assert.match(form, /page \? wideForm : ""/);
});

test("a page without the menu is one wide sheet on a computer, never as narrow as on a phone", () => {
  const alone = readFileSync(path.join(web, "components/alone.tsx"), "utf8");
  assert.match(alone, /lg:\S*max-w-5xl/);
  for (const file of files) {
    const code = readFileSync(path.join(web, file), "utf8");
    // The frame of a page: a `main` that is narrow has to say how wide it gets.
    for (const [frame] of code.matchAll(/<main\b[^>]*max-w-md[^>]*>/g))
      assert.match(frame, /(lg|md|wide):max-w-/, file);
  }
  for (const page of ["ring/ring-screen", "phone/page", "join/page", "talk/page", "call/call-screen", "connect/page", "message/message-screen", "help/help-screen", "app/app-screen", "family/at-the-door", "family/no-way-in"])
    assert.match(readFileSync(path.join(web, `app/${page}.tsx`), "utf8"), /<main[^>]*\$\{alone\}/, page);
});

test("every page without the menu says whose it is, but for one where someone may need help", () => {
  const without = files.filter((file) => {
    const code = readFileSync(path.join(web, file), "utf8");
    return /\$\{alone\}/.test(code) && !/<Named\b/.test(code);
  });
  // The invite has the logo in its own column, and in a call that the user starts it stands in `Now`.
  assert.deepEqual(without.sort(), ["app/connect/page.tsx", "app/help/help-screen.tsx", "app/join/page.tsx", "app/phone/page.tsx", "app/talk/page.tsx"]);
  const read = (file: string) => readFileSync(path.join(web, file), "utf8");
  assert.match(read("app/connect/connect-screen.tsx"), /<Wordmark/);
  assert.match(read("app/talk/line.tsx"), /\{!help && <Named/);
  assert.match(read("app/talk/talk-screen.tsx"), /<Now help what=\{callNow112\}/);
  assert.equal(read("app/phone/phone-call.tsx").match(/<Now\b/g)?.length, 4);
  assert.equal(read("app/phone/phone-call.tsx").match(/help=\{needHelp\.length/g)?.length, 3); // before a call nobody does
  assert.match(read("app/phone/no-phone.tsx"), /<Named/);
  assert.match(read("app/ring/ring-screen.tsx"), /\{!urgent && <Named/);
  assert.match(read("app/call/call-screen.tsx"), /\{!emergency && <Named/);
  assert.match(read("app/message/message-screen.tsx"), /\{!emergency && !unchecked && <Named/);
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
