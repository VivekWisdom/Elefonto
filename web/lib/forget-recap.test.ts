import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** One note, or the whole recap, that the user deletes. */

const { RecapBody } = await import("../components/recap-body.tsx");
type Recap = import("../components/recap-body.tsx").Recap;

const t = en.recap;
const NOTES: Recap["notes"] = [
  { id: 7, kind: "fact", text: "Moved to Pune." },
  { id: 8, kind: "message", text: "Bring the green shawl." },
];
const RECAP: Recap = {
  state: "ready", mood: "bright", mood_reason: "Moved to Pune.", mood_reason_code: null, notes: NOTES,
  question: "Ask about Pune.", suggested_at: null, trend: [], call_today: false, has_words: false,
};
let sent: string[];
let refuses: boolean;
let forgotten: number;

beforeEach(() => {
  [sent, refuses, forgotten] = [[], false, 0];
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/4", search: "", hash: "", origin: "https://example.test" } },
    fetch: async (path: string, ask?: { method?: string }) => {
      sent.push(`${ask?.method} ${path}`);
      return new Response(null, { status: refuses ? 503 : 204 });
    },
  });
});

const OWN = { personId: 4, callId: "a-call", onForgotten: () => (forgotten += 1) };
const page = (recap = RECAP, more: object = OWN) => screen(RecapBody, { recap, person: "Kamla", past: true, ...more }, en, {});

test("one note goes, and only after a second press", async () => {
  const shown = await page({ ...RECAP, notes: [NOTES[0]] });
  await shown.press(t.forgetNote);
  assert.ok(shown.text().includes(t.forgetNoteWarning) && sent.length === 0);
  await shown.press(t.forgetNote);
  assert.deepEqual([sent, forgotten], [["DELETE /api/people/4/notes/7"], 1]);
});

test("every note can go, also a message and the one that is the reason for the mood", async () => {
  const shown = await page();
  assert.equal(shown.text().split(t.forgetNote).length - 1, 2);
});

test("the whole recap goes, and the safe answer keeps it", async () => {
  const shown = await page();
  await shown.press(t.forgetAll);
  await shown.press(en.keepIt);
  assert.deepEqual(sent, []);
  await shown.press(t.forgetAll);
  assert.ok(shown.text().includes(t.forgetAllWarning));
  await shown.press(t.forgetAll);
  assert.deepEqual([sent, forgotten], [["DELETE /api/people/4/recaps/a-call"], 1]);
});

test("a failure is said, and nothing looks deleted", async () => {
  refuses = true;
  const shown = await page();
  await shown.press(t.forgetAll);
  await shown.press(t.forgetAll);
  assert.ok(shown.text().includes(t.forgetFailed) && shown.text().includes(NOTES[0].text));
  assert.equal(forgotten, 0);
});

test("a made-up recap in the tour, or one right after a call, has nothing to delete", async () => {
  const madeUp = { ...RECAP, notes: NOTES.map(({ kind, text }) => ({ kind, text })) };
  assert.ok(!(await page(madeUp)).text().includes(t.forget));
  assert.ok(!(await page(RECAP, { callId: "a-call" })).text().includes(t.forget));
});
