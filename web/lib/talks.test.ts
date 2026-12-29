import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { sound, wait, withSound } from "./testing/sound.ts";
import type { Card } from "./tell.ts";
import { en } from "./words/en.ts";

/** A conversation with the elephant: speaking up while he does, corrections, and two things at once. */

withSound();
const { hush, say } = await import("./elephant-voice.ts");
const { goesOnAfter } = await import("./elephant-open.ts");
const { dayHeading } = await import("./calendar.ts");
const { closeEar, hearSentence } = await import("./hear-yes.ts");
const { isHisOwn, whatToDo } = await import("./at-once.ts");
const { keepHelp } = await import("./late.ts");

type Page = Awaited<ReturnType<typeof screen>>;
type Sent = { key: string; json?: Record<string, unknown> };
const WORDS = [0.002, 0.002, 0.05, 0.05, 0.05, 0.05, 0.05, 0.002];
const nani = { id: 3, name: "Nani" };
const me = { tell_speaks: true, can_tell: true, tell_stays: true, tell_talks: true };
const people = [{ id: 3, name: "Nani", relation: null, is_practice: false, stopped_at: null }];
const six = { person_id: 3, date: "2026-12-30", time: "18:00" };
const seven = { ...six, time: "19:00" };
const card = (text: string, more: Partial<Card>): Card => ({
  outcome: "card",
  checked: true,
  told: { text, language: "en" },
  ...more,
});
const remind = card("Remind me", { task: "remind", person: nani, draft: six, at_once: true });
const move = card("No, make it seven", {
  task: "move",
  person: nani,
  at_once: true,
  was: { id: 7, ...six },
  draft: { id: 7, ...seven },
});
const undo = card("Undo that", { task: "drop", at_once: true });
const calendar = card("Open the calendar", { task: "open", page: "calendar" });

let sent: Sent[] = [];
let asked: string[] = [];
let lines: string[] = [];
let says: Card[] = [];
let fails = "";
let open: Page[] = [];

globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
  const key = `${method} ${path.split("?")[0]}`;
  if (key === "POST /api/tell") {
    asked.push(path.split("?")[1]);
    return Response.json(says.shift() ?? card("Hm", { outcome: "missed" }));
  }
  if (key === "POST /api/tell/speak") {
    lines.push(JSON.parse(body as string).line);
    return new Response("sound");
  }
  if (key === "POST /api/tell/line") return Response.json({ text: "Done. Wednesday, for Nani." });
  if (path.startsWith("/api/reminders")) {
    sent.push({ key, json: body ? JSON.parse(body as string) : undefined });
    if (key === fails) return new Response("{}", { status: 502 });
    return key === "POST /api/reminders" ? Response.json({ id: 7 }) : new Response(null, { status: 204 });
  }
  if (key === "GET /api/people") return Response.json(people);
  return new Response("{}", { status: 404 });
}) as typeof fetch;

beforeEach(() => {
  hush();
  closeEar();
  keepHelp(null);
  Object.assign(sound, { loud: [0.002], runs: true, refused: false, broken: false, opened: 0, plays: 0, cancels: true });
  [sent, asked, lines, says, fails, open] = [[], [], [], [], "", []];
});
afterEach(() => open.forEach((page) => page.leave()));

async function until(page: Page, what: () => boolean, about: string) {
  for (let tries = 0; tries < 150; tries++) {
    await page.settle();
    if (what()) return;
    await wait(10);
  }
  assert.fail(`${about}: ${page.text()}`);
}

async function talking(also: object = {}) {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const closed: unknown[] = [];
  const props = { stays: true, suggestion: null, onClose: (noted?: string) => closed.push(noted), chat: [], onChat: () => {} };
  const page = await screen(TellScreen, props, en, { ...me, ...also });
  open.push(page);
  return Object.assign(page, { closed });
}

const hears = (page: Page) => page.text().includes(en.tell.hears);
const button = (page: Page, text: string) => page.all("button").some((one) => one.text === text);
/** Says the next sentence, once he listens. */
async function speak(page: Page, times: number) {
  await until(page, () => hears(page), `he doesn't listen, ${times}`);
  sound.loud = [...WORDS];
  await until(page, () => asked.length === times, `nothing was sent, ${times}`);
}

// --- speaking up while he does

test("somebody who speaks up ends his line, and the sentence is heard", async () => {
  sound.plays = 5000;
  const line = say({ line: "saved", reminder_id: 7 });
  await wait(20);
  sound.loud = [0.01, 0.01, 0.05, 0.05, 0.05, 0.05, 0.002];
  const heard = await hearSentence(() => {}, () => false, true);
  assert.ok(typeof heard === "object" && heard.over && heard.said);
  assert.equal(await line, false); // it wasn't played to its end
  assert.equal(sound.open, 0);
});

test("a cough, or what is left of his own voice, doesn't", async () => {
  sound.plays = 250;
  const line = say({ line: "saved", reminder_id: 7 });
  await wait(20);
  sound.loud = [0.05, 0.05, 0.02, 0.02, 0.05, 0.02, 0.002];
  assert.equal(await hearSentence(() => {}, () => false, true), "silent");
  assert.equal(await line, true);
});

test("where the browser doesn't take his voice out, he waits until he has finished", async () => {
  sound.plays = 5000;
  sound.cancels = false;
  void say({ line: "saved", reminder_id: 7 });
  await wait(20);
  sound.loud = [0.05];
  assert.equal(await hearSentence(() => {}, () => false, true), "hushed");
  assert.equal(sound.open, 0);
});

test("his own words, heard over him, are no sentence of theirs", () => {
  const his = "Done. I'll remind you to call Nani on Wednesday at six.";
  assert.ok(isHisOwn("remind you to call Nani on Wednesday", his));
  assert.ok(!isHisOwn("No, make it seven", his));
  assert.ok(!isHisOwn("", his) && !isHisOwn("Call Nani", null));
  assert.ok(isHisOwn("बुधवार को नानी", "हो गया। बुधवार को नानी को फ़ोन करने की याद दिला दूँगा।"));
});

// --- about the one before

test("a correction changes the same reminder, and Undo brings the old time back", async () => {
  says = [remind, move, undo];
  const page = await talking();
  await speak(page, 1);
  await until(page, () => button(page, en.tell.undo), "there is no Undo");
  await speak(page, 2);
  await until(page, () => sent.length === 2, "nothing was changed");
  assert.match(asked[1], /&follows=done&reminder_id=7$/);
  assert.equal(sent[1].key, "PUT /api/reminders/7");
  assert.deepEqual([sent[1].json?.time, sent[1].json?.date], ["19:00", "2026-12-30"]);
  await speak(page, 3);
  await until(page, () => sent.length === 3, "it wasn't taken back");
  assert.equal(sent[2].key, "PUT /api/reminders/7");
  assert.equal(sent[2].json?.time, "18:00");
  await until(page, () => page.text().includes(en.tell.undone), "it isn't said");
  assert.ok(!button(page, en.tell.undo));
  assert.ok(!page.text().includes("No, make it seven"));
  await until(page, () => lines.length === 3, "he says nothing");
  assert.deepEqual(lines, ["saved", "saved", "taken_back"]);
});

test("if it can't be taken back, that is said, and it can be tried again", async () => {
  says = [remind, undo];
  fails = "DELETE /api/reminders/7";
  const page = await talking();
  await speak(page, 1);
  await until(page, () => button(page, en.tell.undo), "there is no Undo");
  await speak(page, 2);
  await until(page, () => page.text().includes(en.didntSave), "nobody learns of it");
  assert.ok(button(page, en.tell.undo));
});

test("after a press on Undo there is nothing left to take back by voice", async () => {
  says = [remind, card("Hm", { outcome: "missed" })];
  const page = await talking();
  await speak(page, 1);
  await until(page, () => button(page, en.tell.undo), "there is no Undo");
  await page.press(en.tell.undo);
  await until(page, () => page.text().includes(en.tell.undone), "it wasn't undone");
  await speak(page, 2);
  assert.doesNotMatch(asked[1], /follows/);
});

test("without that switch nothing is sent about the one before", async () => {
  says = [remind];
  const page = await talking({ tell_talks: false });
  await speak(page, 1);
  await until(page, () => button(page, en.tell.undo), "there is no Undo");
  await speak(page, 2);
  assert.ok(asked.every((one) => !one.includes("follows")));
});

test("what the server isn't certain of waits for a press", () => {
  assert.equal(whatToDo({ ...move, at_once: undefined }, null), null);
  assert.equal(whatToDo({ ...move, checked: false }, null), null);
  assert.equal(whatToDo({ ...move, was: undefined }, null), null);
  assert.equal(whatToDo({ ...undo, was: { id: 7, ...six } }, null), null);
});

// --- a form that is open

test("a time alone fills in the open reminder, and only Save saves it", async () => {
  const time = card("At seven", { task: "move", draft: { time: "19:00" } });
  says = [card("Remind me", { task: "remind", person: nani, draft: { person_id: 3, date: six.date } }), time];
  const page = await talking();
  await speak(page, 1);
  await speak(page, 2);
  assert.match(asked[1], /&follows=form$/);
  const line = () => page.all("h1").map(({ text }) => text).join();
  await until(page, () => line().includes("7 PM"), "it isn't filled in");
  assert.equal(line(), `Nani · ${dayHeading(six.date, en)} · 7 PM`);
  assert.equal(sent.length, 0);
  await speak(page, 3);
  assert.match(asked[2], /&follows=form&shown_at=19%3A00$/);
  await page.press(en.save);
  await until(page, () => sent.length === 1, "it isn't saved");
  assert.equal(sent[0].key, "POST /api/reminders");
  const { person_id, date, time: at } = { ...sent[0].json };
  assert.deepEqual([person_id, date, at], [3, six.date, "19:00"]);
});

test("he listens beside an open reminder only in a conversation, and never beside 112", () => {
  const form = card("Remind me", { task: "remind" });
  assert.ok(goesOnAfter(form, true) && !goesOnAfter(form));
  assert.ok(!goesOnAfter({ ...form, checked: false }, true));
  assert.ok(!goesOnAfter(card("Call", { task: "call", person: nani }), true));
  assert.ok(!goesOnAfter(card("Undo", { task: "drop", was: { id: 7 } }), true));
});

test("what wasn't understood beside an open reminder is said, and the reminder stays", async () => {
  says = [card("Remind me", { task: "remind", person: nani, draft: { person_id: 3, date: six.date } })];
  const page = await talking();
  await speak(page, 1);
  await speak(page, 2);
  await until(page, () => lines.includes("missed"), "he says nothing");
  assert.ok(button(page, en.save), "the reminder is gone");
  await page.press(en.calendar.change);
  await until(page, () => page.all("input").some(({ props }) => props.value === six.date), "there is no form");
});

// --- two things

test("the second comes after the first, which keeps its Undo", async () => {
  says = [{ ...remind, then: { ...calendar, told: undefined } }];
  const page = await talking();
  await speak(page, 1);
  await until(page, () => page.went.length === 1, "the second never came");
  assert.deepEqual(page.went, ["/calendar"]);
  assert.equal(sent.length, 1);
  assert.ok(button(page, en.tell.undo));
  await page.press(en.tell.undo);
  await until(page, () => sent.length === 2, "it wasn't undone");
  assert.equal(sent[1].key, "DELETE /api/reminders/7");
});

test("danger in the sentence drops both", async () => {
  says = [{ outcome: "danger", checked: true, then: calendar }];
  const page = await talking();
  await speak(page, 1);
  await until(page, () => page.all("a").some(({ props }) => props.href === "tel:112"), "there is no 112");
  await wait(200);
  await page.settle();
  assert.deepEqual([page.went, sent.length, hears(page)], [[], 0, false]);
});

test("the tour has no conversation", () => {
  const made = readFileSync(new URL("./made-up-people.ts", import.meta.url), "utf8");
  assert.match(made, /tell_talks: false/);
});
