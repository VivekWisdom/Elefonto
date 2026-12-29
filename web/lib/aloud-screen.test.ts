import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import type { Done } from "./at-once.ts";
import { screen } from "./testing/screen.ts";
import { sound, wait, withSound } from "./testing/sound.ts";
import type { Card } from "./tell.ts";
import { en } from "./words/en.ts";

/** The screens where the elephant answers aloud, with a made-up server, microphone and loudspeaker. */

withSound();
// Only now, so that they get the hooks of `testing/screen.ts` too.
const { doIt, keepLate, whatToDo } = await import("./at-once.ts");
const { hush } = await import("./elephant-voice.ts");
const { hearYes } = await import("./hear-yes.ts");
const { keepHelp, lateHelp } = await import("./late.ts");

type Asked = { path: string; method: string; json?: { line?: string } };
let asked: Asked[] = [];
let answers: Record<string, () => Response | Promise<Response>> = {};
const WORDS = [0.002, 0.002, 0.05, 0.05, 0.05, 0.002];

globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
  const json = typeof body === "string" ? JSON.parse(body) : undefined;
  asked.push({ path, method, json });
  const key = `${method} ${path.split("?")[0]}`;
  if (answers[key]) return answers[key]();
  if (path === "/api/tell/speak") return new Response("sound");
  return new Response("{}", { status: 404 });
}) as typeof fetch;

beforeEach(() => {
  hush();
  keepLate(null);
  keepHelp(null);
  Object.assign(sound, { loud: [...WORDS], runs: true, refused: false, broken: false, opened: 0 });
  asked = [];
  answers = {};
});

const sent = (path: string) => asked.filter((one) => one.path.startsWith(path));
const spoken = () => sent("/api/tell/speak").map((one) => one.json?.line);
const failing: [string, () => Response | Promise<Response>][] = [
  ["502", () => new Response("{}", { status: 502 })],
  ["429", () => new Response("{}", { status: 429 })],
  ["no network", () => Promise.reject(new TypeError("offline"))],
];

// --- listening for a yes

test("once somebody has spoken, every failure means that nobody has checked for danger", async () => {
  for (const [name, answer] of failing) {
    Object.assign(sound, { loud: [...WORDS] });
    answers["POST /api/tell/yes"] = answer;
    assert.deepEqual(await hearYes(3, () => {}), { answer: "unclear", checked: false }, name);
  }
  assert.equal(sent("/api/tell/yes").length, 3);
  Object.assign(sound, { loud: [...WORDS], broken: true }); // the clip can't even be sent
  assert.deepEqual(await hearYes(3, () => {}), { answer: "unclear", checked: false });
  assert.equal(sound.open, 0); // and the microphone is off
});

test("a server that never answers counts as not checked too", async () => {
  answers["POST /api/tell/yes"] = () => new Promise(() => {});
  assert.deepEqual(await hearYes(3, () => {}), { answer: "unclear", checked: false });
});

test("nothing is sent when the microphone is refused or nobody speaks", async () => {
  Object.assign(sound, { refused: true });
  await assert.rejects(hearYes(3, () => {}));
  Object.assign(sound, { refused: false, loud: [0.002] });
  assert.equal(await hearYes(3, () => {}), null);
  assert.deepEqual(asked, []);
  assert.equal(sound.open, 0);
});

test("where the browser can't tell how loud it is, the microphone isn't asked for", async () => {
  Object.assign(sound, { runs: false });
  const steps: string[] = [];
  assert.equal(await hearYes(3, (step) => steps.push(step)), null);
  assert.deepEqual([sound.opened, asked.length, steps.length], [0, 0, 0]);
});

test("a call that rings meanwhile takes the yes away, and never the danger", async () => {
  const interrupted = (answer: string) => () => {
    hush();
    return Response.json({ answer, checked: true });
  };
  answers["POST /api/tell/yes"] = interrupted("yes");
  assert.equal(await hearYes(3, () => {}), null);
  Object.assign(sound, { loud: [...WORDS] });
  answers["POST /api/tell/yes"] = interrupted("danger");
  assert.equal((await hearYes(3, () => {}))?.answer, "danger");
});

// --- the screen

const nani = { id: 3, name: "Nani", connection: null, cannot_ring: null, is_practice: false };
const ravi = { ...nani, id: 4, name: "Ravi" };
const why = "It has been a week.";
const me = { tell_speaks: true, can_tell: true };
const call: Card = { outcome: "card", checked: true, task: "call", person: { id: 3, name: "Nani" } };

/** What the user says, up to the answer. */
async function tell(page: Awaited<ReturnType<typeof screen>>, card: Card | (() => Promise<Response>)) {
  answers["POST /api/tell"] = typeof card === "function" ? card : () => Response.json(card);
  await page.press(en.moment.say);
  await page.press(en.record.stop);
  await wait(30);
  await page.settle();
}

async function telling(suggested: object | null = nani) {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const closed: unknown[] = [];
  const props = {
    suggestion: suggested && { person: suggested, why },
    onClose: (noted?: string) => closed.push(noted),
    chat: [],
    onChat: () => {},
  };
  return Object.assign(await screen(TellScreen, props, en, me), { props, closed });
}

/** Until he has asked, listened and got an answer. */
async function heard(page: { settle: () => Promise<void> }) {
  await wait(300);
  await page.settle();
  await wait(60);
  await page.settle();
}

type Page = Awaited<ReturnType<typeof screen>>;
const status = (page: Page) =>
  page.all("p").filter(({ props }) => props.role === "status");
const has112 = (page: Page) =>
  page.all("a").some(({ props }) => props.href === "tel:112");

test("an answer that nobody could check shows 112, says it, and calls nobody", async () => {
  const silent = () => Response.json({ answer: "silent", checked: false }); // as the server says it
  for (const [name, answer] of [...failing, ["silent", silent] as const]) {
    Object.assign(sound, { loud: [...WORDS] });
    asked = [];
    answers["POST /api/tell/yes"] = answer;
    const page = await telling();
    await tell(page, call);
    assert.equal(has112(page), false, name);
    await heard(page);
    assert.equal(has112(page), true, name);
    assert.deepEqual(spoken(), ["call", "danger"], name);
    assert.deepEqual(page.went, [], name);
    assert.equal(status(page)[0].text, en.tell.noYes, name);
    page.leave();
  }
});

test("when nothing was sent, only the button is left", async () => {
  for (const change of [{ refused: true }, { loud: [0.002] }, { runs: false }]) {
    const page = await telling();
    await tell(page, async () => {
      Object.assign(sound, change); // from here on
      return Response.json(call);
    });
    await heard(page);
    await wait(150);
    await page.settle();
    assert.equal(has112(page), false);
    assert.equal(status(page)[0].text, "");
    assert.equal(sent("/api/tell/yes").length, 0);
    Object.assign(sound, { refused: false, runs: true, loud: [...WORDS] });
    page.leave();
  }
});

test("an answer that wasn't understood is said on the screen, in a place that was there before", async () => {
  answers["POST /api/tell/yes"] = () => Response.json({ answer: "unclear", checked: true });
  let speak: (sound: Response) => void = () => {};
  answers["POST /api/tell/speak"] = () => new Promise((resolve) => (speak = resolve));
  const page = await telling();
  await tell(page, call);
  const [place] = status(page);
  assert.equal(place.text, ""); // a screen reader says only what changes in it
  assert.doesNotMatch(String(place.props.className), /hidden/);
  delete answers["POST /api/tell/speak"];
  speak(new Response("sound"));
  await heard(page);
  assert.equal(status(page)[0].text, en.tell.noYes);
  assert.equal(has112(page), false);
  assert.deepEqual(spoken(), ["call", "no_yes"]);
  // It is about that call, and goes with the next thing they say.
  await page.press(en.tell.again);
  await tell(page, call);
  assert.notEqual(status(page)[0].text, en.tell.noYes);
  page.leave();
});

test("not today is for whoever was suggested when they spoke", async () => {
  answers["POST /api/people/3/not-today"] = () => Response.json({ already: false });
  answers["POST /api/tell/line"] = () => Response.json({ text: "Done. Not Nani today." });
  const page = await telling();
  Object.assign(page.props, { suggestion: { person: ravi, why } }); // Today was loaded again
  await page.sized(1);
  await tell(page, { outcome: "card", checked: true, task: "not_today", at_once: true });
  assert.equal(sent("/api/people/3/not-today").length, 1);
  assert.equal(sent("/api/people/4").length, 0);
  assert.match(page.text(), /Not Nani today/);
  page.leave();

  // The same when it waits for a press.
  const again = await telling();
  Object.assign(again.props, { suggestion: { person: ravi, why } });
  await again.sized(1);
  await tell(again, { outcome: "card", checked: true, task: "not_today" });
  assert.ok(again.text().includes(en.tell.notToday("Nani")));
  assert.deepEqual(asked.at(-1)?.json, { line: "not_today", person_id: 3 });

  // Asked who to call, they see Ravi, and then "not today" is about Ravi.
  await again.press(en.tell.again);
  await tell(again, { outcome: "card", checked: true, task: "suggest" });
  assert.ok(again.text().includes(en.today.call("Ravi")));
  await again.press(en.tell.again);
  await tell(again, { outcome: "card", checked: true, task: "not_today" });
  assert.ok(again.text().includes(en.tell.notToday("Ravi")));
  again.leave();
});

test("the practice person isn't put aside by itself: this is what the server answers", async () => {
  const path = new URL("../../backend/tests/practice_answer.json", import.meta.url);
  const card = JSON.parse(readFileSync(path, "utf8")) as Card; // `test_aloud.py` compares it
  assert.equal(card.person?.is_practice, undefined); // so the browser couldn't know
  assert.equal(whatToDo(card, null), null);
  const page = await telling();
  await tell(page, card);
  assert.equal(sent("/api/people").length, 0);
  page.leave();
});

test("without a name, the practice person who is suggested stays where they are", async () => {
  const page = await telling({ ...nani, is_practice: true });
  await tell(page, { outcome: "card", checked: true, task: "not_today", at_once: true });
  assert.equal(sent("/api/people").length, 0);
  assert.equal(page.closed.length, 1);
  page.leave();
});

// --- they left while it was saving

test("Undo is there on Today, also when they had left while it was saving", async () => {
  let saved: (answer: Response) => void = () => {};
  answers["POST /api/people/3/not-today"] = () => new Promise((resolve) => (saved = resolve));
  answers["DELETE /api/people/3/not-today"] = () => new Response(null, { status: 204 });
  answers["POST /api/tell/line"] = () => Response.json({ text: "Done. Not Nani today." });
  const page = await telling();
  await tell(page, { outcome: "card", checked: true, task: "not_today", at_once: true });
  page.leave();
  saved(Response.json({ already: false }));
  await wait(30);

  const { LateDone } = await import("../app/(app)/tell-done.tsx");
  let loads = 0;
  const props = { onChange: () => (loads += 1), onUndone: () => {} };
  const back = await screen(LateDone, props, en, me);
  assert.match(back.text(), /Done\. Not Nani today\./);
  assert.equal(loads, 1); // Today still suggests her until it is loaded again
  assert.deepEqual(spoken(), []); // not aloud: they are somewhere else by now

  const tour = await screen(LateDone, props, en, { tell_speaks: false });
  assert.equal(tour.text(), ""); // the tour belongs to someone made up
});

test("taken back on Today, it says so there, and it isn't back at the next visit", async (test) => {
  const suggestion = { person: { ...ravi, last_talked_at: null }, reason: "never" };
  answers["GET /api/today"] = () =>
    // "paused": without the offers that stand there once the setup is done
    Response.json({ setup: "paused", suggestion, next_up: null, reminders: [], ready: [] });
  const { TodayScreen } = await import("../app/(app)/today-screen.tsx");
  const text = "Done. Not Nani today.";
  async function visit() {
    const page = await screen(TodayScreen, {}, en, me);
    test.after(page.leave); // it asks again every half minute
    return page;
  }
  keepLate({ spoken: { line: "put_aside", person_id: 3 }, undo: "/api/people/3/not-today", text, who: { id: 3, name: "Nani" }, reminder: null });

  answers["DELETE /api/people/3/not-today"] = () => new Response("{}", { status: 503 });
  const today = await visit();
  await today.press(en.tell.undo);
  assert.ok(today.text().includes(text) && today.text().includes(en.didntSave)); // still there to try again
  answers["DELETE /api/people/3/not-today"] = () => new Response(null, { status: 204 });
  const loads = sent("/api/today").length;
  await today.press(en.tell.undo);
  assert.ok(today.text().includes(en.tell.undone));
  assert.ok(!today.text().includes(text));
  assert.equal(sent("/api/today").length, loads + 1);
  today.leave();
  const next = await visit();
  assert.ok(!next.text().includes(text) && !next.text().includes(en.tell.undone));
  assert.ok(next.all("button").every((one) => one.text !== en.tell.undo));
});

test("Today has it, and it goes with the next thing that is pressed", () => {
  const source = readFileSync(new URL("../app/(app)/today-screen.tsx", import.meta.url), "utf8");
  assert.match(source, /<LateDone\b/);
  assert.equal([...source.matchAll(/keepLate\(null\)/g)].length, 2);
});

test("an older server that answers with nothing has put them aside all the same", async () => {
  answers["POST /api/people/3/not-today"] = () => new Response(null, { status: 204 });
  answers["POST /api/tell/line"] = () => Response.json({ text: "Done. Not Nani today." });
  const page = await telling();
  await tell(page, { outcome: "card", checked: true, task: "not_today", at_once: true });
  assert.match(page.text(), /Done\. Not Nani today\./);
  assert.ok(!page.text().includes(en.didntSave));
  assert.ok(page.all("button").some((one) => one.text === en.tell.undo));
  page.leave();
});

test("Undo never brings back more than was there before", async () => {
  answers["POST /api/tell/line"] = () => Response.json({ text: "Done. Not Nani today." });
  const card: Card = { outcome: "card", checked: true, task: "not_today", at_once: true };
  const undo = async (already: boolean) => {
    answers["POST /api/people/3/not-today"] = () => Response.json({ already });
    const done: Done = await doIt(whatToDo(card, { id: 3, name: "Nani" })!);
    const { DoneScreen } = await import("../app/(app)/tell-done.tsx");
    const page = await screen(DoneScreen, { done, onAgain: () => {} }, en, me);
    assert.match(page.text(), /Not Nani today/);
    return page.all("button").map(({ text }) => text);
  };
  assert.deepEqual(await undo(false), [en.tell.undo, en.tell.again]);
  assert.deepEqual(await undo(true), [en.tell.again]); // an earlier press had put her aside
});

// --- "That's wrong" while he listens for a yes

const told = { text: "Call Nani", language: "en" as const, to_send: "Call …", ticket: "t1" };
const asksToCall: Card = { ...call, told };
const LONG = [0.002, 0.002, ...Array(60).fill(0.05)]; // somebody is still speaking

async function until(page: Page, text: string) {
  for (let tries = 0; tries < 200; tries += 1) {
    if (status(page).some((one) => one.text === text)) return;
    await wait(2);
    await page.settle();
  }
  assert.fail(`never: ${text}`);
}

/** He has asked "Call Nani?" and listens, with `loud` in the room. */
async function listening(loud: number[]) {
  const page = await telling();
  await tell(page, async () => {
    Object.assign(sound, { loud: [...loud] });
    return Response.json(asksToCall);
  });
  await until(page, en.tell.listening);
  return page;
}

test("after That's wrong a spoken yes calls nobody, and danger still shows 112", async () => {
  for (const when of ["while he listens", "while it is checked"]) {
    for (const [name, answer, says] of heardLate) {
      let let_go: () => void = () => {};
      answers["POST /api/tell/yes"] = () =>
        new Promise((resolve) => (let_go = () => resolve(answer())));
      asked = [];
      const about = `${name}, ${when}`;
      const page = await listening(when === "while he listens" ? LONG : WORDS);
      if (when === "while he listens") await wait(30); // some words were said by now
      else await until(page, en.oneMoment);
      await page.press(en.tell.wrong);
      assert.ok(page.text().includes(en.tell.maySend), about);
      assert.ok(status(page).every(({ text }) => text === ""), about); // he no longer listens
      await wait(150);
      assert.equal(sent("/api/tell/yes").length, 1, about); // it may have been a call for help
      let_go();
      await wait(30);
      await page.settle();
      assert.deepEqual(page.went, [], about);
      assert.equal(has112(page), says !== null, about);
      assert.equal(page.text().includes(en.tell.maySend), says === null, about);
      assert.ok(!spoken().includes("no_yes"), about);
      assert.equal(sound.open, 0, about);
      page.leave();
    }
  }
});

test("That's wrong ends the listening at once when nobody has said anything", async () => {
  const page = await listening([0.002]);
  await page.press(en.tell.wrong);
  await wait(15); // three steps, where he would listen for fifty
  assert.equal(sound.open, 0);
  Object.assign(sound, { loud: [...WORDS] }); // a yes to the new question
  await wait(200);
  await page.settle();
  assert.equal(sent("/api/tell/yes").length, 0);
  assert.deepEqual(page.went, []);
  page.leave();
});

test("That's wrong while he still asks stops him, and he never listens", async () => {
  let speak: (sound: Response) => void = () => {};
  answers["POST /api/tell/speak"] = () => new Promise((resolve) => (speak = resolve));
  answers["POST /api/tell/yes"] = () => Response.json({ answer: "yes", checked: true });
  const page = await telling();
  await tell(page, asksToCall);
  const opened = sound.opened;
  await page.press(en.tell.wrong);
  speak(new Response("sound"));
  await heard(page);
  assert.equal(sound.opened, opened);
  assert.deepEqual([sent("/api/tell/yes").length, page.went], [0, []]);
  // The next sentence is a new one: he asks and listens again.
  delete answers["POST /api/tell/speak"];
  await page.press(en.tell.again);
  Object.assign(sound, { loud: [...WORDS] });
  await tell(page, asksToCall);
  await heard(page);
  assert.equal(sent("/api/tell/yes").length, 1);
  assert.equal(page.went.length, 1);
  page.leave();
});

// --- they had gone on to something else before anyone had checked for danger

type Late = [name: string, answer: () => Response | Promise<Response>, says: string | null];
const heardLate: Late[] = [
  ["danger", () => Response.json({ answer: "danger", checked: true }), en.tell.danger],
  ["not checked", () => Response.json({ answer: "silent", checked: false }), en.tell.inDanger],
  ...failing.map(([name, answer]): Late => [name, answer, en.tell.inDanger]),
  ["yes", () => Response.json({ answer: "yes", checked: true }), null],
  ["unclear", () => Response.json({ answer: "unclear", checked: true }), null],
];

async function above() {
  const { LateHelp } = await import("../components/late-help.tsx");
  return screen(LateHelp, {}, en, me);
}

async function shows(says: string | null, name: string) {
  const top = await above();
  assert.equal(has112(top), says !== null, name);
  assert.equal(says === null ? top.text() : top.text().includes(says), says === null ? "" : true, name);
  if (says === null) return;
  await top.press(en.tell.close);
  assert.equal(top.text(), "", name); // and only then
}

for (const goes of ["says something else", "leaves the page"]) {
  test(`112 still shows when the user ${goes} while the yes is being checked`, async () => {
    for (const [name, answer, says] of heardLate) {
      Object.assign(sound, { loud: [...WORDS] });
      asked = [];
      let let_go: () => void = () => {};
      answers["POST /api/tell/yes"] = () =>
        new Promise((resolve) => (let_go = () => resolve(answer())));
      const page = await telling();
      await tell(page, call);
      await heard(page);
      assert.equal(sent("/api/tell/yes").length, 1, name);
      if (goes === "leaves the page") page.leave();
      else await page.press(en.tell.again);
      let_go();
      await wait(30);
      await shows(says, name);
      assert.deepEqual(page.went, [], name);
      page.leave();
    }
  });
}

test("the same for the first sentence, also while he is silent", async () => {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const cases: Late[] = [
    ["danger", () => Response.json({ outcome: "danger", checked: true }), en.tell.danger],
    ["not checked", () => Response.json({ ...call, checked: false }), en.tell.inDanger],
    ...failing.map(([name, answer]): Late => [name, answer, en.tell.inDanger]),
    ["a call", () => Response.json(call), null],
  ];
  for (const tell_speaks of [true, false]) {
    for (const [name, answer, says] of cases) {
      let let_go: () => void = () => {};
      const page = await screen(TellScreen, { suggestion: null, onClose: () => {}, chat: [], onChat: () => {} }, en, { ...me, tell_speaks });
      await tell(page, () => new Promise((resolve) => (let_go = () => resolve(answer()))));
      page.leave();
      let_go();
      await wait(30);
      await shows(says, `${name}, ${tell_speaks}`);
    }
  }
});

test("danger isn't replaced by not knowing, and 112 stands above every page", async () => {
  lateHelp(true, true);
  lateHelp(false, false);
  await shows(en.tell.danger, "danger first");
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  assert.match(read("app/layout.tsx"), /<body[^>]*>\s*<LateHelp \/>\s*\{children\}/);
  assert.match(read("components/late-help.tsx"), /sticky top-0/);
});
