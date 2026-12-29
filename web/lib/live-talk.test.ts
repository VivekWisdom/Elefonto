import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { withSound } from "./testing/sound.ts";
import type { Happened } from "./live-talk.ts";
import { en } from "./words/en.ts";

/** The live talk on the screen, with a test in the place of the room. */

withSound();
const { after, afterClosing, NOTHING, wasChecked } = await import("./live-talk.ts");
const { whileRinging } = await import("./elephant-voice.ts");
const { keepHelp } = await import("./late.ts");

type Page = Awaited<ReturnType<typeof screen>>;
type Handlers = {
  onHappened: (what: Happened) => void;
  onWords: (who: "me" | "him", text: string) => void;
  onEnd: () => void;
};
const nani = { id: 3, name: "Nani" };
const saved = (n = 1): Happened => ({
  type: "did",
  n,
  what: "saved",
  person: nani,
  undo: true,
  reminder: { date: "2030-01-06", time: "18:00", note: null, repeat: null },
});

let room: Handlers | null = null;
let pressed: string[] = [];
let answers = true;
let left = 0;
let begins: () => Promise<void> = async () => {};
let ended: string[] = [];
let open: Page | null = null;

(globalThis as Record<string, unknown>).testLive = async (handlers: Handlers) => {
  await begins();
  room = handlers;
  return {
    press: async (what: string) => (pressed.push(what), answers),
    leave: () => (left += 1),
  };
};

beforeEach(() => {
  [room, pressed, answers, left, ended] = [null, [], true, 0, []];
  begins = async () => {};
  keepHelp(null);
  whileRinging(false);
});
afterEach(() => open?.leave());

async function settle(page: Page) {
  for (let turn = 0; turn < 5; turn++) {
    await new Promise((done) => setTimeout(done, 5));
    await page.settle();
  }
}

async function talking() {
  const { LiveElephant } = await import("../components/live-elephant.tsx");
  const props = { onClose: () => ended.push("closed"), onFailed: () => ended.push("failed") };
  open = await screen(LiveElephant, props, en);
  await settle(open);
  return open;
}

async function happens(page: Page, ...what: Happened[]) {
  what.forEach((one) => room!.onHappened(one));
  await settle(page);
}
const buttons = (page: Page) => page.all("button").map(({ text }) => text);

test("it says that the microphone is on once he hears, and not before", async () => {
  const page = await talking();
  assert.ok(page.text().includes(en.oneMoment) && !page.text().includes(en.tell.hears));
  await happens(page, { type: "ready" });
  assert.ok(page.text().includes(en.tell.hears));
});

test("what he did stands there with Undo, and is crossed off once it is taken back", async () => {
  const page = await talking();
  let told = 0;
  window.dispatchEvent = () => Boolean((told += 1));
  await happens(page, saved());
  assert.match(page.text(), /Done · .*6 PM · Nani|Done · .*6:00.*Nani/);
  await page.press(en.tell.undo);
  assert.deepEqual(pressed, ["undo:1"]);
  assert.ok(!page.text().includes(en.tell.undone)); // not before he says so
  await happens(page, { type: "undone", n: 1 });
  assert.ok(page.text().includes(en.tell.undone) && !buttons(page).includes(en.tell.undo));
  assert.equal(told, 2); // the page behind him looks again, both times
});

test("a press that led to nothing says so", async () => {
  const page = await talking();
  answers = false;
  await happens(page, saved());
  await page.press(en.tell.undo);
  await settle(page);
  assert.ok(page.text().includes(en.didntSave));
});

test("a call has a button for the yes, and only then the page of the call opens", async () => {
  const page = await talking();
  await happens(page, { type: "ask", what: "call", person: nani });
  assert.deepEqual([buttons(page), page.went], [[en.tell.yesCall], []]);
  await page.press(en.tell.yesCall);
  assert.deepEqual([pressed, page.went], [["yes"], []]);
  await happens(page, { type: "asked" }, { type: "go", to: "call", person: { ...nani, connected: true } });
  assert.deepEqual([page.went, ended], [["/talk?person=3"], ["closed"]]);
});

test("another page opens behind him, and he stays", async () => {
  const page = await talking();
  await happens(page, { type: "go", to: "person", person: nani }, { type: "go", to: "calendar", person: null });
  assert.deepEqual([page.went, ended], [["/people/3", "/calendar"], []]);
});

test("danger, and words that nobody could check, bring 112 above every page", async () => {
  const { LateHelp } = await import("../components/late-help.tsx");
  const page = await talking();
  const help = await screen(LateHelp, {}, en);
  await happens(page, { type: "unchecked" });
  await help.settle();
  assert.ok(help.text().includes(en.tell.inDanger));
  await happens(page, { type: "danger" }, { type: "unchecked" }, { type: "bye" });
  await help.settle();
  assert.ok(help.text().includes(en.help.call112)); // also after he has gone
  help.leave();
});

test("danger that is found only after he was closed still brings 112", async () => {
  const { LateHelp } = await import("../components/late-help.tsx");
  const page = await talking();
  const help = await screen(LateHelp, {}, en);
  page.leave();
  open = null;
  assert.equal(left, 1);
  room!.onHappened({ type: "danger" });
  await help.settle();
  assert.ok(help.text().includes(en.help.call112));
  help.leave();
});

test("without an answer after closing, words that nobody read count as not checked", () => {
  assert.ok(afterClosing("danger", false).danger);
  assert.deepEqual(afterClosing("ok", true), { danger: false, checked: true });
  assert.deepEqual(afterClosing("unchecked", false), { danger: false, checked: false });
  assert.deepEqual(afterClosing(null, true), { danger: false, checked: false });
  assert.deepEqual(afterClosing(null, false), { danger: false, checked: true }); // nothing was said
  assert.ok(wasChecked(saved()) && !wasChecked({ type: "ready" }));
});

test("closing him frees the microphone at once, and the room stays only for the check", () => {
  const source = readFileSync(new URL("./live-elephant.ts", import.meta.url), "utf8");
  const leave = source.slice(source.indexOf("const leave ="), source.indexOf("try {\n    await room.connect"));
  const order = ["element.remove()", "track?.stop()", 'ask("close")', "lateHelp(", "room.disconnect()"];
  const places = order.map((one) => leave.indexOf(one));
  assert.ok(places.every((at, n) => at > (places[n - 1] ?? -1)), String(places));
});

test("he ends when a call rings, and with the page", async () => {
  const page = await talking();
  whileRinging(true);
  await settle(page);
  assert.deepEqual(ended, ["closed"]);
  page.leave();
  open = null;
  assert.equal(left, 1);
});

test("without a room he takes one sentence at a time, but not without a microphone", async () => {
  begins = async () => Promise.reject(new Error("busy"));
  await talking();
  assert.deepEqual(ended, ["failed"]);
  open!.leave();
  ended = [];
  begins = async () => Promise.reject(new DOMException("no", "NotAllowedError"));
  const page = await talking();
  assert.ok(page.text().includes(en.record.allowMicrophone) && !ended.length);
});

test("only what fits over the page stays", () => {
  const now = [1, 2, 3, 4].reduce((shown, n) => after(shown, saved(n)), NOTHING);
  assert.deepEqual(now.done.map(({ n }) => n), [4, 3, 2]); // the newest is never cut off
});

test("a change takes the place of what it changed", () => {
  const now = [1, 2].reduce((shown, n) => after(shown, { ...saved(n), id: 7 } as Happened), NOTHING);
  assert.deepEqual(now.done.map(({ n }) => n), [2]);
});

test("the names in the room are those of the server, and the tour has no live talk", () => {
  const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
  const rooms = read("../../backend/src/elefonto/rooms.py");
  assert.match(rooms, /ELEPHANT_TOPIC = "elephant"/);
  assert.match(read("./live-elephant.ts"), /const TOPIC = "elephant"/);
  const worker = read("../../backend/src/elefonto/worker/elephant.py");
  assert.match(worker, /register_rpc_method\("press"/);
  assert.match(read("./made-up-people.ts"), /tell_live: false/);
});
