import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import type { Person } from "./people.ts";
import { screen } from "./testing/screen.ts";
import { type Circle, MOST_BUSY, type Plan, questions } from "./week.ts";
import { en } from "./words/en.ts";

const OWN = "How is the tulsi you planted?";
const line = { person_id: 1, name: "Nani", caller: "you", caller_name: "Meera", ask: "song" };
const plan = {
  id: "a1",
  starts: "2026-12-28",
  ends: "2027-01-03",
  changes: [],
  not_everywhere: [],
  left_out: [],
  lines: [
    { ...line, date: "2026-12-28", time: null, time_there: null },
    { ...line, date: "2026-12-31", time: null, time_there: null, ask: "film" },
  ],
} as unknown as Plan;
const club = { id: 5, kind: "club", name: "Team", free: [], callers: [], people: [1], busy: [] } as Circle;
const people = [{ id: 1, name: "Nani" }] as Person[];

type Asked = { path: string; method: string; json: unknown };
const real = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = real;
});

/** Our API, with one draft and a question made from a recap. */
function answering(plans: object) {
  const asked: Asked[] = [];
  globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
    asked.push({ path, method, json: body ? JSON.parse(String(body)) : undefined });
    if (path.endsWith("/use")) return Response.json({ day: "2026-12-28", yours: 2, others: 0 });
    if (path.includes("/ask")) return Response.json({ id: 9, question: OWN });
    return Response.json(plans);
  }) as typeof fetch;
  return asked;
}

async function week() {
  const { CirclePlan } = await import("../app/(app)/calendar/week/circle-plan.tsx");
  return screen(CirclePlan, { circle: club, people, onEdit: () => null }, en);
}

test("the user sees their own question, and Use this plan sends only fixed ones", async () => {
  const asked = answering({ in_use: null, draft: plan, can_say: false });
  const page = await week();
  assert.match(page.text(), /tulsi/); // so there was one that could have been sent
  assert.ok(page.text().includes(en.question.byAi));
  await page.press(en.family.usePlan);
  const sent = asked.filter(({ method }) => method !== "GET");
  assert.deepEqual(sent, [
    { path: "/api/circles/5/plan/use", method: "POST", json: { id: "a1", asks: questions(en) } },
  ]);
  assert.doesNotMatch(JSON.stringify(sent), /tulsi/);
  assert.deepEqual(page.went, ["/calendar?day=2026-12-28&yours=2&others=0"]);
});

test("the text that is sent to others has only fixed ones", async () => {
  answering({ in_use: plan, draft: null, can_say: false });
  const page = await week();
  assert.match(page.text(), /tulsi/);
  const copied: string[] = [];
  const clipboard = { writeText: async (text: string) => void copied.push(text) };
  Object.defineProperty(navigator, "clipboard", { value: clipboard, configurable: true });
  await page.press(en.askFirst.copyMessage);
  assert.equal(copied.length, 1);
  assert.ok(copied[0].includes(en.question.family.song));
  assert.doesNotMatch(copied[0], /tulsi/);
});

test("looking at the plan never starts making questions", async () => {
  const asked = answering({ in_use: plan, draft: null, can_say: false });
  await week();
  const about = asked.filter(({ path }) => path.includes("/ask"));
  assert.deepEqual(about, [
    { path: "/api/people/1/ask?just_look=true", method: "GET", json: undefined },
  ]);
});

test("a club can't get an eleventh time", async () => {
  const { CircleForm } = await import("../app/(app)/calendar/week/circle-form.tsx");
  const time = { days: [0], from: "18:00", to: "20:00" };
  const add = en.timesEditor.addAnotherUsual;
  for (const [count, buttons] of [[MOST_BUSY - 1, 1], [MOST_BUSY, 0]]) {
    const circle = { ...club, busy: Array(count).fill(time) };
    const page = await screen(CircleForm, { circle, people, onDone: () => null }, en);
    const box = page.all("div").find(({ props }) => props["data-busy"] !== undefined);
    assert.equal(page.all("button").filter(({ text }) => text === add).length, 1);
    // The button is the editor's own, so the box around it takes it off the page.
    assert.equal(/\[&>button\]:hidden/.test(String(box?.props.className)), buttons === 0);
  }
});

test("a plan shows the one button that matters, and the rest after a press", async () => {
  answering({ in_use: plan, draft: null, can_say: false });
  const page = await week();
  const buttons = () => page.all("button").map(({ text }) => text);
  assert.deepEqual(buttons(), [en.askFirst.copyMessage, en.family.change]);
  await page.press(en.family.change);
  for (const one of [en.family.makePlan, en.family.editCircle]) assert.ok(buttons().includes(one));
});

test("without a plan, a group can be planned or changed", async () => {
  answering({ in_use: null, draft: null, can_say: false });
  const page = await week();
  const buttons = page.all("button").map(({ text }) => text);
  assert.deepEqual(buttons, [en.family.makePlan, en.family.editCircle]);
});
