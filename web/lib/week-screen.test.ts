import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import type { Person } from "./people.ts";
import { screen } from "./testing/screen.ts";
import {
  type Circle,
  MOST_BUSY,
  type Plan,
  problemInCircle,
  questions,
  someoneIsSkipped,
} from "./week.ts";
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
const club: Circle = { id: 5, kind: "club", name: "Team", about: "", callers: [], everyone: false, people: [1], busy: [] };
const people = [{ id: 1, name: "Nani", is_adult: true, consent_at: "2026-12-01" }] as Person[];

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

const bad = [{ days: [0], from: "20:00", to: "18:00" }];
const yes = { id: 1, name: "Nani", is_adult: true, consent_at: "2026-12-01" } as Person;
const home = { ...club, id: 7, kind: "family", name: "Home", everyone: true, people: [] } as Circle;

test("a time to put right is named beside Save, with the place where it is", async () => {
  const { CircleForm } = await import("../app/(app)/calendar/week/circle-form.tsx");
  const callers = [{ key: "c1", person_id: 1, name: "Nani", free: bad }];
  const page = await screen(CircleForm, { circle: { ...club, callers }, part: "people", people, onDone: () => null }, en);
  await page.submit();
  const foot = page.all("div").find(({ props }) => "data-foot" in props);
  assert.equal(foot?.text, en.times.wrongOrder + en.save);

  const where = (circle: Partial<Circle>) => problemInCircle({ ...club, ...circle }, en)?.where;
  assert.equal(where({ busy: [{ ...bad[0], to: "20:00" }], callers }), "busy");
  assert.equal(where({ callers }), "callers");
  assert.equal(where({}), undefined);
});

test("someone without a yes is skipped. Under 18 or after a stop, nobody is in a group at all", () => {
  const skipped = (other: Partial<Person>, circle = home) => someoneIsSkipped(circle, [yes, { ...yes, id: 2, ...other }]);
  assert.equal(skipped({}), false);
  assert.equal(skipped({ consent_at: null }), true);
  assert.equal(skipped({ is_adult: false }), false);
  assert.equal(skipped({ consent_at: null, stopped: true }), false);
  assert.equal(skipped({ consent_at: null, is_practice: true }), false);
  assert.equal(skipped({ consent_at: null }, club), false); // not in this one
});

test("a plan without calls, or one that skips someone, says who a plan is for", async () => {
  const { CirclePlan } = await import("../app/(app)/calendar/week/circle-plan.tsx");
  const says = async (shown: object, skips: boolean) => {
    answering({ in_use: shown, draft: null, can_say: false });
    const page = await screen(CirclePlan, { circle: club, people, skips, onEdit: () => null }, en);
    return page.text().includes(en.family.whoCounts);
  };
  assert.equal(await says(plan, false), false);
  assert.equal(await says(plan, true), true);
  assert.equal(await says({ ...plan, lines: [] }, false), true);
});

test("once a new group is saved or left, its address no longer opens an empty form", async () => {
  const { WeekScreen } = await import("../app/(app)/calendar/week/week-screen.tsx");
  globalThis.fetch = (async (path: string, { method = "GET" }: RequestInit = {}) => {
    if (method === "POST") return Response.json({ ...home, id: 8 }, { status: 201 });
    if (path.endsWith("/plan")) return Response.json({ in_use: null, draft: null, can_say: false });
    return Response.json(path === "/api/people" ? [yes] : [home]);
  }) as typeof fetch;
  const saved = await screen(WeekScreen, { open: "new" }, en);
  await saved.submit();
  assert.deepEqual(saved.went, ["/calendar/week?group=8"]);
  const left = await screen(WeekScreen, { open: "new" }, en);
  await left.press(en.cancel);
  assert.deepEqual(left.went, ["/calendar/week"]);
});

test("a group whose week can't be fetched says so", async () => {
  const { Groups } = await import("../app/(app)/people/groups.tsx");
  globalThis.fetch = (async (path: string) =>
    path.endsWith("/plan") ? new Response("", { status: 503 }) : Response.json([home])) as typeof fetch;
  const page = await screen(Groups, {}, en);
  assert.ok(page.text().includes(en.loadFailed));
});

test("a group is filled with ticks from the user's own people, and no name is typed", async () => {
  const { WeekScreen } = await import("../app/(app)/calendar/week/week-screen.tsx");
  const others = [yes, { ...yes, id: 2, name: "Didi", consent_at: null }, { ...yes, id: 3, name: "Asha", is_adult: false }, { ...yes, id: 4, name: "Ravi", stopped: true }];
  const sent: { people: number[] }[] = [];
  globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
    if (method === "POST") {
      sent.push(JSON.parse(String(body)));
      return Response.json({ ...home, id: 8 }, { status: 201 });
    }
    return Response.json(path === "/api/people" ? others : []);
  }) as typeof fetch;
  const page = await screen(WeekScreen, { open: "new" }, en);
  // Someone who hasn't said yes is there and says so. Under 18, or after a stop, nobody is.
  assert.match(page.text(), /Nani/);
  assert.ok(page.text().includes(en.people.notAsked));
  assert.doesNotMatch(page.text(), /Asha|Ravi/);
  await page.submit();
  assert.deepEqual(sent.map((one) => one.people.toSorted()), [[1, 2]]); // a new family starts with everyone
});

test("the page of a group shows who is in it, and planning is no main button", async () => {
  const { WeekScreen } = await import("../app/(app)/calendar/week/week-screen.tsx");
  const { primary } = await import("./ui.ts");
  const group = { ...home, about: "Sunday people", everyone: false, people: [1] };
  globalThis.fetch = (async (path: string) =>
    Response.json(
      path === "/api/people"
        ? [yes, { ...yes, id: 2, name: "Didi" }]
        : path.endsWith("/plan")
          ? { in_use: null, draft: null, can_say: false }
          : [group],
    )) as typeof fetch;
  const page = await screen(WeekScreen, { open: 7 }, en);
  assert.match(page.text(), /Sunday people/);
  assert.match(page.text(), /Nani/);
  assert.doesNotMatch(page.text(), /Didi/);
  assert.ok(!page.all("button").some(({ props }) => props.className === primary));
  await page.press(en.circles.editPeople);
  assert.match(page.text(), /Didi/); // now with a tick to add
});
