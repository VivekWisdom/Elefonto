import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { sound, wait, withSound } from "./testing/sound.ts";
import type { Card } from "./tell.ts";
import { en } from "./words/en.ts";

/** The elephant who stays open over the pages and listens again, with a made-up server and microphone. */

withSound();
const { hush } = await import("./elephant-voice.ts");
const { closeElephant, goesOnAfter, openElephant } = await import("./elephant-open.ts");
const { closeEar, goOn, hearSentence, SENTENCE } = await import("./hear-yes.ts");
const { keepHelp } = await import("./late.ts");

type Page = Awaited<ReturnType<typeof screen>>;
const WORDS = [0.002, 0.002, 0.05, 0.05, 0.05, 0.002];
const nani = { id: 3, name: "Nani", connection: null, cannot_ring: null, is_practice: false };
const me = { tell_speaks: true, can_tell: true, tell_stays: true };
const told = { text: "Call Nani", language: "en" } as const;
const card = (more: Partial<Card>): Card => ({ outcome: "card", checked: true, told: { ...told }, ...more });
const page_of_nani = card({ task: "open", page: "person", person: { id: 3, name: "Nani" } });
const call = card({ task: "call", person: { id: 3, name: "Nani" } });

let sent: string[] = [];
let lines: string[] = [];
let typed: string[] = [];
/** What the server makes of each sentence, in order. */
let says: (Card | Response | Promise<Response>)[] = [];
let yes: object = { answer: "silent", checked: true };
let open: Page[] = [];

globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
  const key = `${method} ${path.split("?")[0]}`;
  if (key === "POST /api/tell" || key === "POST /api/tell/typed") {
    sent.push(path);
    if (typeof body === "string") typed.push(JSON.parse(body).said);
    const next = says.shift() ?? card({ outcome: "missed" });
    return next instanceof Response || next instanceof Promise ? next : Response.json(next);
  }
  if (key === "POST /api/tell/yes") return Response.json(yes);
  if (key === "POST /api/tell/speak") {
    lines.push(JSON.parse(body as string).line);
    return new Response("sound");
  }
  if (key === "POST /api/people/3/not-today") return Response.json({ already: false });
  if (key === "POST /api/reminders") return Response.json({ id: 9 });
  if (key === "DELETE /api/reminders/9") return new Response(null, { status: 204 });
  if (key === "GET /api/today") return Response.json({ suggestion: null, reminders: [], ready: [] });
  return new Response("{}", { status: 404 });
}) as typeof fetch;

beforeEach(() => {
  hush();
  closeEar();
  keepHelp(null);
  Object.assign(sound, { loud: [0.002], runs: true, refused: false, broken: false, opened: 0 });
  [sent, lines, typed, says, yes, open] = [[], [], [], [], { answer: "silent", checked: true }, []];
});
afterEach(() => open.forEach((page) => page.leave()));

const speak = () => (sound.loud = [...WORDS]);

async function until(page: Page, what: () => boolean, about: string) {
  for (let tries = 0; tries < 150; tries++) {
    await page.settle();
    if (what()) return;
    await wait(10);
  }
  assert.fail(`${about}: ${page.text()}`);
}

async function staying(suggested = true, more: object = {}) {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const closed: unknown[] = [];
  const page = await screen(
    TellScreen,
    {
      stays: true,
      suggestion: suggested ? { person: nani, why: "It has been a week." } : null,
      onClose: (noted?: string) => closed.push(noted),
      chat: [],
      onChat: () => {},
      ...more,
    },
    en,
    me,
  );
  open.push(page);
  return Object.assign(page, { closed });
}

const hears = (page: Page) => page.text().includes(en.tell.hears);
const has112 = (page: Page) => page.all("a").some(({ props }) => props.href === "tel:112");
const button = (page: Page, text: string) => page.all("button").some((one) => one.text === text);

// --- one sentence

test("a sentence may have a pause in it, and ends after a longer one or in good time for the server", () => {
  const said = [...Array(5).fill(0.002), ...Array(10).fill(0.05)];
  assert.equal(goOn([...said, ...Array(10).fill(0.002)], SENTENCE), "on");
  assert.equal(goOn([...said, ...Array(14).fill(0.002)], SENTENCE), "send");
  assert.equal(goOn(Array(79).fill(0.002), SENTENCE), "on");
  assert.equal(goOn(Array(80).fill(0.002), SENTENCE), "drop");
  assert.equal(goOn([0.002, ...Array(269).fill(0.05)], SENTENCE), "send");
  assert.ok(SENTENCE.longest * 100 < 30_000); // what the server takes
});

test("where nobody speaks nothing is sent, and the microphone is off again", async () => {
  assert.equal(await hearSentence(() => {}, () => false), "silent");
  assert.deepEqual([sent.length, sound.open], [0, 0]);
});

test("where the browser can't tell how loud it is, the microphone isn't asked for", async () => {
  sound.runs = false;
  assert.equal(await hearSentence(() => {}, () => false), "deaf");
  assert.equal(sound.opened, 0);
});

test("a ring, or going away, ends the listening at once", async () => {
  assert.equal(await hearSentence(hush, () => false), "hushed");
  let gone = false;
  assert.equal(await hearSentence(() => (gone = true), () => gone), "hushed");
  assert.equal(sound.open, 0);
});

// --- one after the other

test("he listens by himself, and again after each answer, until nobody says anything", async () => {
  says = [page_of_nani, card({ task: "open", page: "calendar" })];
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => page.went.length === 1, "her page doesn't open");
  await until(page, () => hears(page), "he doesn't go on");
  speak();
  await until(page, () => page.went.length === 2, "the calendar doesn't open");
  assert.deepEqual(page.went, ["/people/3", "/calendar"]);
  assert.deepEqual(page.closed, []); // he stays
  await until(page, () => button(page, en.moment.say), "he never stops");
  assert.deepEqual([sent.length, sound.open], [2, 0]);
});

test("what can be undone is done, with Undo, and he goes on listening", async () => {
  says = [card({ task: "not_today", at_once: true })];
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => button(page, en.tell.undo), "there is no Undo");
  await until(page, () => hears(page), "he doesn't go on");
  assert.ok(button(page, en.tell.undo));
  assert.deepEqual(lines, ["put_aside"]);
});

test("he goes on only where nothing waits for a press, and never beside 112", () => {
  const goes = [
    page_of_nani,
    card({ task: "last_time" }),
    card({ task: "suggest" }),
    card({ task: "help" }),
    ...(["missed", "unknown", "one_thing", "not_here", "by_hand"] as const).map((outcome) => card({ outcome })),
  ];
  const waits = [
    call,
    card({ task: "remind" }),
    card({ task: "talked" }),
    card({ task: "not_today" }),
    card({ outcome: "who", task: "call" }),
    card({ outcome: "danger" }),
    ...goes.map((one) => ({ ...one, checked: false })),
  ];
  assert.ok(goes.every((one) => goesOnAfter(one)));
  assert.ok(!waits.some((one) => goesOnAfter(one)));
});

test("a call is only asked about, and without a yes nobody is called", async () => {
  says = [call];
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => page.text().includes(en.tell.call("Nani")), "he doesn't ask");
  await until(page, () => page.text().includes(en.tell.listening), "he doesn't wait for a yes");
  await wait(400);
  await page.settle();
  assert.deepEqual([page.went, sent.length, sound.open], [[], 1, 0]);
});

test("instead of a yes they may say the next thing", async () => {
  says = [call, page_of_nani];
  yes = { answer: "unclear", checked: true };
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => page.text().includes(en.tell.listening), "he doesn't wait for a yes");
  speak();
  await until(page, () => page.went.length > 0, "it was lost");
  assert.deepEqual(page.went, ["/people/3"]); // and not the call
});

test("after two sentences that led to nothing he waits for a press", async () => {
  const page = await staying();
  for (const time of [1, 2]) {
    await until(page, () => hears(page), `he doesn't listen, ${time}`);
    speak();
    await until(page, () => sent.length === time, `nothing was sent, ${time}`);
  }
  await until(page, () => button(page, en.moment.say), "he goes on for ever");
  speak();
  await wait(100);
  assert.deepEqual([sent.length, sound.open], [2, 0]);
});

// --- danger

test("danger shows 112, and the microphone stays off", async () => {
  says = [{ outcome: "danger", checked: true }];
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => has112(page), "there is no 112");
  const opened = sound.opened;
  await wait(150);
  await page.settle();
  assert.ok(has112(page) && !hears(page));
  assert.deepEqual([sound.opened, sound.open], [opened, 0]);
});

test("a sentence that nobody could check shows 112: refused, failed or unreadable", async () => {
  const refused = () => Response.json({ detail: { code: "limit" } }, { status: 429 });
  for (const [name, answer] of [
    ["the daily limit", refused()],
    ["a failure", new Response("{}", { status: 502 })],
    ["unreadable", null],
  ] as const) {
    says = answer ? [answer] : [];
    sound.broken = !answer;
    const page = await staying();
    await until(page, () => hears(page), `${name}: he doesn't listen`);
    speak();
    await until(page, () => has112(page), `${name}: there is no 112`);
    await page.settle();
    assert.ok(!hears(page), name);
    // The daily limit is told too, and not lost with the listening.
    if (name === "the daily limit") {
      assert.ok(page.all("p").some(({ props, text }) => props.role === "alert" && text), name);
    }
    page.leave();
  }
});

test("closed while a sentence is being checked, 112 still comes", async () => {
  const { LateHelp } = await import("../components/late-help.tsx");
  let answer: (it: Response) => void = () => {};
  says = [new Promise<Response>((resolve) => (answer = resolve))];
  const page = await staying();
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => sent.length === 1, "nothing was sent");
  page.leave();
  answer(Response.json({ outcome: "danger", checked: true }));
  await wait(20);
  const other = await screen(LateHelp, {}, en, me);
  open.push(other);
  assert.ok(has112(other));
});

// --- where he is

test("the button is there only when the server says so, and opens and closes him", async () => {
  const { ElephantButton } = await import("../components/elephant-button.tsx");
  const { ElephantPanel } = await import("../components/elephant-panel.tsx");
  const off = await screen(ElephantButton, {}, en, { ...me, tell_stays: false });
  assert.equal(off.all("button").length, 0);
  openElephant();
  const hidden = await screen(ElephantPanel, {}, en, { ...me, tell_stays: false });
  assert.equal(hidden.all("section").length, 0);
  hidden.leave();

  const panel = await screen(ElephantPanel, {}, en, me);
  open.push(panel);
  assert.equal(panel.all("section").length, 0);
  openElephant();
  await panel.settle();
  assert.equal(panel.all("section").length, 1);
  await panel.press(en.tell.close);
  assert.equal(panel.all("section").length, 0);
  openElephant();
  await panel.settle();
  panel.leave(); // to a page without tabs, as a call
  const back = await screen(ElephantPanel, {}, en, me);
  open.push(back);
  assert.equal(back.all("section").length, 0);
  closeElephant();
});

test("he opens on the pages with tabs only: the tour shows his button and never opens him", () => {
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  assert.match(read("app/(app)/layout.tsx"), /<ElephantPanel \/>/);
  assert.doesNotMatch(read("app/layout.tsx"), /ElephantPanel/);
  assert.match(read("lib/made-up-people.ts"), /tell_stays: true/);
  assert.doesNotMatch(read("app/tour/tour-screen.tsx"), /ElephantPanel|openElephant/);
});

test("he has one button on every page, and Today has no second one", async () => {
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  const pages = globSync("{app,components}/**/*.tsx", { cwd: new URL("..", import.meta.url).pathname });
  assert.deepEqual(pages.filter((path) => /<ElephantButton/.test(read(path))), ["components/nav.tsx"]);
  assert.deepEqual(
    pages.filter((path) => /openElephant/.test(read(path))),
    ["components/elephant-button.tsx"],
  );
  assert.match(read("app/(app)/today-screen.tsx"), /stays\s*\? undefined/);
  assert.match(read("components/hello.tsx"), /!me\.tell_stays && \(\s*<LogoMark/);
  // On a phone he opens on top of the tabs, so he goes in there.
  assert.match(read("app/(app)/layout.tsx"), /<Nav>\s*<ElephantPanel \/>\s*<\/Nav>/);
});

test("the line that the microphone is on is one short line on every screen", () => {
  const code = readFileSync(new URL("../app/(app)/tell-listen.tsx", import.meta.url), "utf8");
  assert.match(code, /state === "on" \? t\.hears/);
  assert.doesNotMatch(code, /wide:|max-lg:/);
});

test("the line that the microphone is on stands above a recap, which may be long", () => {
  const code = readFileSync(new URL("../app/(app)/tell-screen.tsx", import.meta.url), "utf8");
  const recap = code.slice(code.indexOf("function LastTime("));
  assert.ok(recap.indexOf("{listen}") > 0 && recap.indexOf("{listen}") < recap.indexOf("<RecapBody"));
  // Two neighbours with one key: React would leave the old one on the page.
  assert.match(code, /<Ask key=\{`ask-/);
});

test("112 and a sentence that may be sent get more room on a phone", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  assert.match(css, /\.elephant-panel:has\(\[href="tel:112"\], #may-send\) \{\s*max-height: calc\(100dvh - 5rem\)/);
});

// --- typing, for whoever can't speak just now

async function write(page: Page, text: string) {
  const [box] = page.all("input");
  (box.props.onChange as (event: object) => void)({ target: { value: text } });
  await page.settle();
  await page.submit();
}

test("whoever types isn't listened to, he says nothing aloud, and nothing is done without a press", async () => {
  says = [call, card({ task: "not_today", person: { id: 3, name: "Nani" }, at_once: true })];
  const page = await staying(true, { types: true });
  assert.ok(!hears(page));
  await write(page, "  Call Nani ");
  await until(page, () => page.text().includes(en.tell.call("Nani")), "there is no card");
  assert.equal(page.all("input").length, 1); // the next sentence can be typed at once
  await write(page, "Not Nani today");
  await until(page, () => typed.length === 2, "the second isn't sent");
  await wait(100);
  await page.settle();
  assert.deepEqual(typed, ["Call Nani", "Not Nani today"]);
  assert.ok(sent.every((path) => path.startsWith("/api/tell/typed?timezone=")));
  assert.deepEqual([sound.opened, lines, page.went, page.closed], [0, [], [], []]);
});

test("what is typed may be a call for help, and one that nobody could check shows 112 too", async () => {
  const refused = Response.json({ detail: { code: "limit" } }, { status: 429 });
  for (const [answer, box] of [
    [{ outcome: "danger", checked: true } as Card, 0],
    [card({ outcome: "missed", checked: false }), 1],
    [new Response("{}", { status: 502 }), 1],
    [refused, 1],
  ] as const) {
    says = [answer];
    const page = await staying(true, { types: true });
    await write(page, "Nani fell");
    await until(page, () => has112(page), "there is no 112");
    assert.equal(page.all("input").length, box);
    assert.deepEqual([sound.opened, lines], [0, []]);
    // What they typed is still there, to send it again.
    if (box) assert.equal(page.all("input")[0].props.value, "Nani fell");
  }
});

test("one press goes from speaking to typing, and one back", async () => {
  const chosen: boolean[] = [];
  const onTypes = (types: boolean) => chosen.push(types);
  const named = (page: Page, name: string) =>
    page.all("button").find((one) => one.props["aria-label"] === name)!.props.onClick as () => void;
  const speaking = await staying(true, { onTypes });
  await until(speaking, () => hears(speaking), "he doesn't listen");
  named(speaking, en.tell.type)();
  speaking.leave();
  named(await staying(true, { types: true, onTypes }), en.tell.speak)();
  assert.deepEqual(chosen, [true, false]);
  await wait(50);
  assert.deepEqual([sent, sound.open], [[], 0]);
});

test("he did something by himself, then they type: Undo stays and is pressed in silence", async () => {
  const reminder = { person_id: 3, date: "2026-12-30", time: "18:00", note: "", repeat: null };
  const props = { stays: true, suggestion: null, onClose: () => {}, chat: [], onChat: () => {}, types: false };
  says = [card({ task: "remind", person: { id: 3, name: "Nani" }, draft: reminder, at_once: true } as Partial<Card>)];
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const page = await screen(TellScreen, props, en, me);
  open.push(page);
  await until(page, () => hears(page), "he doesn't listen");
  speak();
  await until(page, () => button(page, en.tell.undo), "nothing is done");
  props.types = true;
  await page.sized(0); // drawn again
  lines = [];
  says = [card({ outcome: "missed" })];
  await write(page, "Undo that");
  await until(page, () => page.text().includes(en.tell.missed), "he says nothing");
  assert.ok(button(page, en.tell.undo));
  await page.press(en.tell.undo);
  await until(page, () => page.text().includes(en.tell.undone), "it isn't undone");
  await wait(80);
  assert.deepEqual(lines, []);
});
