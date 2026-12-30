import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { hosting, hostOf, keepHosting } from "./family/kept.ts";
import type { Person } from "./people.ts";
import { screen } from "./testing/screen.ts";
import { type Circle, MOST_PEOPLE } from "./week.ts";
import { en } from "./words/en.ts";

const t = en.familyCall;
const circle: Circle = { id: 5, kind: "family", name: "Home", about: "", callers: [], everyone: false, people: [1], busy: [] };
const some = (count: number) =>
  Array.from({ length: count }, (_, n) => ({ id: n + 1, name: `Friend ${n + 1}`, is_adult: true, consent_at: "2026-12-01" }) as Person);
const ends_at = new Date(Date.now() + 3_600_000).toISOString();
const call = { id: "c1", code: "abc", host_key: "k3y", ends_at };
const ravi = { identity: "p1", name: "Ravi", language: "ta", host: false };

type Asked = { path: string; method: string; json: unknown; key: string | null };
let asked: Asked[] = [];
let kept = new Map<string, string>();
const real = globalThis.fetch;
const open: { leave: () => void }[] = []; // an open call is looked at again and again
const before = Object.getOwnPropertyDescriptor(globalThis, "localStorage");

beforeEach(() => {
  const quiet = { addEventListener: () => null, removeEventListener: () => null };
  Object.assign(globalThis, {
    document: { visibilityState: "visible", ...quiet },
    window: { location: { href: "https://example.test/calendar/week", pathname: "/calendar/week" }, ...quiet },
  });
  [asked, kept] = [[], new Map()];
  const store = {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  };
  Object.defineProperty(globalThis, "localStorage", { value: store, configurable: true });
});
afterEach(() => {
  for (const one of open.splice(0)) one.leave();
  globalThis.fetch = real;
  if (before) Object.defineProperty(globalThis, "localStorage", before);
});

/** Our API. `found` is the call that the circle has already. */
function answering(found: object | null, answers: Record<string, () => Response> = {}) {
  globalThis.fetch = (async (path: string, { method = "GET", body, headers }: RequestInit = {}) => {
    const key = new Headers(headers).get("X-Host-Key");
    asked.push({ path, method, json: body ? JSON.parse(String(body)) : undefined, key });
    const own = answers[`${method} ${path}`];
    if (own) return own();
    if (path === "/api/family/circles/5") return Response.json(found);
    if (method === "DELETE") {
      found = null;
      return new Response(null, { status: 204 });
    }
    if (path === "/api/family") return Response.json(call, { status: 201 });
    return Response.json({ ends_at, state: "open", code: call.code, people: [ravi] });
  }) as typeof fetch;
}

const edits: string[] = [];
async function page(people = some(1), me: object = { can_family_call: true, language: "ta" }, one = circle) {
  const { CircleCall } = await import("../app/(app)/calendar/week/circle-call.tsx");
  const shown = await screen(CircleCall, { circle: one, people, onEdit: () => edits.push("people") }, en, me);
  open.push(shown);
  return shown;
}

test("while there are no family calls the circle's page says nothing of them and asks nothing", async () => {
  answering(call);
  const shown = await page(some(1), { can_family_call: false, language: "en" });
  assert.equal(shown.text(), "");
  assert.deepEqual(asked, []);
});

test("one press and a language make the link of this circle", async () => {
  answering(null);
  const shown = await page();
  assert.ok(shown.text().includes(t.title) && !shown.text().includes(t.make));
  await shown.press(t.title);
  assert.ok(shown.text().includes(t.nobodyRung));
  await shown.submit();
  const made = asked.find(({ method }) => method === "POST");
  assert.deepEqual(made?.json, { language: "ta", circle_id: 5 });
  assert.ok(shown.text().includes(t.open));
  assert.equal(hostOf("abc")?.circle_id, 5);
  assert.equal(hosting(), null, "it isn't the call without a circle");
});

test("a browser that knew nothing of the open call shows it, and who is in it", async () => {
  answering(call);
  const shown = await page();
  assert.ok(shown.text().includes(t.open) && shown.text().includes("Ravi"));
  const looked = asked.find(({ path }) => path === "/api/family/c1");
  assert.equal(looked?.key, "k3y");
  assert.ok(asked.every(({ path }) => !path.includes("k3y") && !path.includes("abc")));
  assert.equal(hostOf("abc")?.host_key, "k3y", "so that the page of the call knows its host");
  assert.equal(hostOf("abc")?.language, undefined, "nobody said here what they speak");
});

test("ending it asks once more, and then a new one can begin", async () => {
  answering(call);
  const shown = await page();
  await shown.press(t.end);
  assert.ok(shown.text().includes(t.endAsk));
  assert.ok(!asked.some(({ method }) => method === "DELETE"));
  await shown.press(t.endYes);
  assert.equal(asked.find(({ method }) => method === "DELETE")?.key, "k3y");
  assert.ok(!shown.text().includes(t.open) && shown.text().includes(t.title));
  assert.equal(hostOf("abc"), null);
});

test("ending the call of a circle leaves another one alone", async () => {
  keepHosting({ ...call, id: "other", code: "other", language: "hi" });
  answering(call);
  const shown = await page();
  await shown.press(t.end);
  await shown.press(t.endYes);
  assert.equal(hosting()?.id, "other");
});

test("a circle that is too large for a call leads to choosing who is in it", async () => {
  answering(null);
  const people = some(MOST_PEOPLE + 1);
  const shown = await page(people, undefined, { ...circle, people: people.map(({ id }) => id) });
  await shown.press(t.title);
  assert.ok(shown.text().includes(en.circles.tooMany) && !shown.text().includes(t.make));
  await shown.press(en.circles.editPeople);
  assert.deepEqual(edits, ["people"]);
});

test("if it isn't known whether one is open, the button still leads to it", async () => {
  answering(null, { "GET /api/family/circles/5": () => new Response(null, { status: 500 }) });
  const shown = await page();
  assert.ok(shown.text().includes(t.title));
  await shown.press(t.title);
  await shown.submit();
  assert.ok(shown.text().includes(t.open), "a second start gives the call that is there");
});

async function form(people: Person[], one?: Circle, part?: "people" | "rest") {
  const { CircleForm } = await import("../app/(app)/calendar/week/circle-form.tsx");
  return screen(CircleForm, { circle: one, part, people, onDone: () => null }, en, null);
}
const ticked = (shown: Awaited<ReturnType<typeof form>>) =>
  shown.all("input").filter(({ props }) => props.type === "checkbox" && props.checked).length;

test("a new family starts with everyone, but with nobody ticked if that is too many", async () => {
  answering(null);
  assert.ok(ticked(await form(some(MOST_PEOPLE))) >= MOST_PEOPLE);
  assert.equal(ticked(await form(some(MOST_PEOPLE + 1))), 0);
});

test("a larger circle from before asks who stays before anything in it is saved", async () => {
  answering(null);
  const people = some(MOST_PEOPLE + 1);
  const shown = await form(people, { ...circle, everyone: true, people: [] }, "rest");
  assert.ok(shown.text().includes(en.circles.who));
  await shown.submit();
  assert.ok(shown.text().includes(en.circles.tooMany));
  assert.ok(!asked.some(({ method }) => method === "PUT"));
});
