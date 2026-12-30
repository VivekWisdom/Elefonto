import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpSpace } from "./made-up-people.ts";
import type { Person } from "./people.ts";
import { screen } from "./testing/screen.ts";
import { messageAsking, REMEMBERS } from "./to-them.ts";
import { en } from "./words/en.ts";

/** What the AI remembers for longer: the user's page, the message before it, and the way to have it forgotten. */

const { Remembers } = await import("../app/(app)/people/[id]/remembers.tsx");
const { AskFirst } = await import("../components/ask-first.tsx");
const { ForgetMe } = await import("../app/call/forget-me.tsx");

const t = en.remembers;
const space = madeUpSpace(en);
const person = {
  ...(space(`/api/people/${AGREED}`) as Person),
  language: "en",
  connection: "none",
  consent_at: "2026-12-01T10:00:00Z",
} as Person;
const PATH = `/api/people/${AGREED}/remembers`;
const CALL = "/api/calls/made-up/remembers";
const ME = { lasts_memory: true };
const LINE = { id: "one", text: "Kavita lives in Pune.", is_plan: false, by_user: false, heard_at: "2026-12-20T10:00:00Z" };
type Sent = { path: string; method: string; json: unknown; proof?: string };
let sent: Sent[];
let answers: Record<string, unknown>;
let refuse: string[];
let kept: Map<string, string>;

beforeEach(() => {
  [sent, answers, refuse, kept] = [[], { [PATH]: { on: true, told: true, lines: [LINE] } }, [], new Map()];
  Object.assign(globalThis, {
    window: { location: { pathname: "/people", search: "", hash: "#made-up", origin: "https://example.test" } },
    localStorage: { getItem: (key: string) => kept.get(key) ?? null, setItem: (key: string, value: string) => kept.set(key, value) },
    fetch: async (path: string, ask?: { method?: string; body?: string; headers?: Record<string, string> }) => {
      const method = ask?.method ?? "GET";
      if (method !== "GET") {
        sent.push({ path, method, json: ask?.body ? JSON.parse(ask.body) : null });
        if (refuse.includes(path)) return Response.json({}, { status: 503 });
        if (path.endsWith("/forget")) {
          answers[CALL] = { remembers: false, refused: true };
          return Response.json({ proof: "mine" });
        }
        return new Response(null, { status: 204 });
      }
      if (path in answers) return Response.json(answers[path]);
      if (path === CALL) return Response.json({}, { status: 404 });
      return Response.json(space(path.split("?")[0]) ?? []);
    },
  });
});

const page = (me: unknown = ME, who = person) => screen(Remembers, { person: who }, en, me);
type Page = Awaited<ReturnType<typeof page>>;
async function tick(shown: Page) {
  (shown.all("input")[0].props.onChange as (event: object) => void)({ target: { checked: true } });
  await shown.settle();
}

test("every line is there, can be put right, and can be forgotten", async () => {
  const shown = await page();
  assert.ok(shown.text().includes(t.title) && shown.text().includes(LINE.text));
  await shown.press(t.correct);
  assert.equal(shown.all("input")[0].props.value, LINE.text);
  (shown.all("input")[0].props.onChange as (event: object) => void)({ target: { value: "Kavita lives in Delhi." } });
  await shown.settle();
  (shown.all("form")[0].props.onSubmit as (event: object) => void)({ preventDefault: () => null });
  await shown.settle();
  await shown.press(t.forget);
  assert.deepEqual(sent, [
    { path: `${PATH}/one`, method: "PUT", json: { text: "Kavita lives in Delhi." } },
    { path: `${PATH}/one`, method: "DELETE", json: null },
  ]);
});

test("all of it goes only after a second press", async () => {
  const shown = await page();
  await shown.press(t.forgetAll);
  assert.ok(shown.text().includes(t.forgetWarning));
  assert.equal(sent.length, 0);
  await shown.press(t.forgetAll);
  assert.deepEqual(sent, [{ path: PATH, method: "DELETE", json: null }]);
});

test("a failure is said", async () => {
  refuse = [`${PATH}/one`];
  const shown = await page();
  await shown.press(t.forget);
  assert.ok(shown.text().includes(en.didntSave));
});

test("somebody who wasn't told of it is asked first, with a message of its own", async () => {
  answers[PATH] = { on: true, told: false, lines: [] };
  const shown = await page();
  assert.ok(shown.text().includes(REMEMBERS.en.ask(person.name)));
  await tick(shown);
  await shown.press(en.askFirst.save);
  assert.deepEqual(sent, [{ path: `${PATH}/yes`, method: "POST", json: { agreed: true } }]);
  // Before a yes to calls, that message asks for both.
  assert.equal((await page(ME, { ...person, consent_at: null } as Person)).text(), "");
});

test("paused, what is there can still be read and deleted, and nobody is asked", async () => {
  const paused = { lasts_memory: true, paused: ["lasting_memory"] };
  answers[PATH] = { on: false, told: false, lines: [LINE] };
  const shown = await page(paused);
  assert.ok(shown.text().includes(t.paused) && shown.text().includes(LINE.text) && shown.text().includes(t.forget));
  assert.ok(!shown.text().includes(t.askThem));
  answers[PATH] = { on: false, told: true, lines: [] };
  assert.equal((await page(paused)).text(), "");
});

test("the message for a first yes says it only where it is so, and saves that yes too", async () => {
  const ask = (me: unknown) => screen(AskFirst, { person, onDone: () => null }, en, me);
  const without = await ask({ lasts_memory: false });
  assert.ok(!without.text().includes(REMEMBERS.en.asking) && !without.text().includes(t.tell));
  const shown = await ask(ME);
  assert.ok(shown.text().includes(REMEMBERS.en.asking) && shown.text().includes(t.tell));
  await tick(shown);
  await shown.press(en.askFirst.save);
  assert.deepEqual(sent.map(({ path }) => path), [`/api/people/${AGREED}/consent`, `${PATH}/yes`]);
});

test("a failed second yes doesn't undo the first", async () => {
  refuse = [`${PATH}/yes`];
  let done = 0;
  const shown = await screen(AskFirst, { person, onDone: () => done++ }, en, ME);
  await tick(shown);
  await shown.press(en.askFirst.save);
  assert.equal(done, 1);
});

test("each language says that it remembers and how to delete it, in few words, and never to a minor", () => {
  for (const language of ALL_LANGUAGES) {
    const says = (adult: boolean, remembers: boolean) =>
      messageAsking(language, "Mammi", adult, app.name, false, false, false, false, remembers);
    assert.ok(says(true, true).includes(REMEMBERS[language].asking), language);
    assert.ok(!says(true, false).includes(REMEMBERS[language].asking), language);
    assert.equal(says(false, true), says(false, false));
    assert.ok(REMEMBERS[language].asking.length <= 130, `${language}: ${REMEMBERS[language].asking.length}`);
    assert.ok(REMEMBERS[language].ask("Mammi").includes("Mammi"));
  }
  const all = ALL_LANGUAGES.flatMap((each) => [REMEMBERS[each].asking, REMEMBERS[each].remove, REMEMBERS[each].removed]);
  assert.equal(new Set(all).size, all.length);
});

test("they can have it forgotten on the page of a call, after a second press, and allow it again", async () => {
  const words = REMEMBERS.en;
  assert.equal((await screen(ForgetMe, { language: "en" }, en)).text(), ""); // where nothing lasts
  answers[CALL] = { remembers: true, refused: false };
  const shown = await screen(ForgetMe, { language: "en" }, en);
  await shown.press(words.remove);
  assert.equal(sent.length, 0);
  await shown.press(words.removeYes);
  assert.equal(sent[0].path, `${CALL}/forget`);
  assert.ok(shown.text().includes(words.removed) && !shown.text().includes(words.remove));
  assert.equal(kept.get("memory-refused"), "mine");
  answers[CALL] = { remembers: true, refused: false };
  await shown.press(words.again);
  assert.deepEqual(sent[1], { path: `${CALL}/allow`, method: "POST", json: { proof: "mine" } });
  assert.ok(shown.text().includes(words.remove));
});
