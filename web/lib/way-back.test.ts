import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");

test("the way back is a button that can be seen, on every page inside another", () => {
  assert.match(read("lib/ui.ts"), /export const back = `[^`]*min-h-12[^`]*border-2/);
  for (const [page, to] of [
    ["app/(app)/voice/voice-screen.tsx", "/settings"],
    ["app/(app)/long-calls/long-calls-screen.tsx", "/settings"],
    ["app/(app)/admin/admin-screen.tsx", "/settings"],
    ["app/(app)/people/[id]/person-screen.tsx", "/people"],
    ["app/(app)/people/new/new-person.tsx", "/people"],
    ["app/(app)/calendar/week/week-screen.tsx", "/people"],
    ["app/guide/guide-screen.tsx", "/settings"],
    ["app/privacy/page.tsx", "/"],
    ["app/terms/page.tsx", "/"],
  ]) {
    assert.ok(read(page).includes(`<Back to="${to}">`), page);
  }
});

test("deleting everything is in Settings only, says what goes, and takes two presses", () => {
  const box = read("components/delete-everything.tsx");
  assert.ok(read("app/(app)/settings/settings-screen.tsx").includes("<DeleteEverything />"));
  assert.doesNotMatch(read("app/(app)/voice/voice-screen.tsx"), /forgetMe/);
  // Someone whom people reach on the AI's number is told before any press, and nobody else.
  const line = "{me?.has_line && <p className=\"text-lg font-semibold\">{t.forgetMeLine}</p>}";
  assert.ok(box.includes(line) && box.indexOf(line) < box.indexOf("{asking ? ("));
  // The warning is there before any press, and after the first one the safe button comes first.
  assert.ok(box.indexOf("{t.forgetMeWarning}") < box.indexOf("{asking ? ("));
  assert.match(box, /setAsking\(false\)\}> \{words\.keepIt\}.*void forget\(\)/);
  assert.match(box, /onClick=\{\(\) => setAsking\(true\)\}> \{t\.forgetMeConfirm\}/);
});

test("a phone number in Settings stays on one line", () => {
  const box = read("components/phone-line.tsx");
  assert.ok(read("components/in-one-piece.tsx").includes('<span className="whitespace-nowrap">{number}</span>'));
  assert.ok(read("components/missed-calls.tsx").includes("<InOnePiece text={words.aiLine.number(data.number)} number={data.number} />"));
  for (const [sentence, number] of [
    ["mine", "own_number"],
    ["number", "number"],
  ]) {
    const whole = `text={t.${sentence}(line.${number})} number={line.${number}} />`;
    assert.ok(box.includes(`<InOnePiece ${whole}`), sentence);
    assert.equal(box.split(`t.${sentence}(`).length, 2, sentence); // and nowhere else
  }
});

test("nobody's hours are limited until they choose some", () => {
  const form = read("components/own-hours.tsx");
  assert.match(form, /useState\(start\.hours\);/);
  assert.match(form, /name: t\.anyTime, to: null/);
  assert.match(form, /json: \{ hours, timezone: ownZone\(\) \}/);
});
