import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { afterEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { withSound } from "./testing/sound.ts";
import { en } from "./words/en.ts";

/** There is one elephant: the live talk. When it can't begin, nothing else takes its place. */

withSound();
const { closeElephant, openElephant } = await import("./elephant-open.ts");
const me = { tell_speaks: true, can_tell: true, tell_stays: true, tell_live: true };

let begun = 0;
let works = true;
let refusal: unknown = new Error("no room");
(globalThis as Record<string, unknown>).testLive = async () => {
  begun += 1;
  if (!works) throw refusal;
  return { press: async () => true, leave: () => {} };
};

type Page = Awaited<ReturnType<typeof screen>>;
let open: Page | null = null;
async function opened(as: object) {
  [begun, works] = [0, true];
  const { ElephantPanel } = await import("../components/elephant-panel.tsx");
  open = await screen(ElephantPanel, {}, en, as as never);
  return open;
}
async function settle(page: Page) {
  for (let turn = 0; turn < 5; turn++) {
    await new Promise((done) => setTimeout(done, 5));
    await page.settle();
  }
}
afterEach(() => {
  closeElephant();
  open?.leave();
});

test("a press opens the live talk, and another closes it", async () => {
  const page = await opened(me);
  openElephant();
  await settle(page);
  assert.equal(begun, 1);
  assert.ok(page.text().includes(en.oneMoment));
  closeElephant();
  await settle(page);
  assert.equal(page.text(), "");
});

test("if no talk can begin he says so, and Try again begins a live one", async () => {
  const page = await opened(me);
  works = false;
  openElephant();
  await settle(page);
  assert.ok(page.text().includes(en.ring.didntGoThrough));
  works = true;
  await page.press(en.tryAgain);
  await settle(page);
  assert.equal(begun, 2);
  assert.ok(page.text().includes(en.oneMoment));
});

test("at the daily limit he says that, and not only that it failed", async () => {
  const { ApiError } = await import("./api.ts");
  const page = await opened(me);
  [works, refusal] = [false, new ApiError(429, "visitor_limit")];
  openElephant();
  await settle(page);
  assert.ok(page.text().includes(en.limits.visitor_limit));
  refusal = new Error("no room");
});

test("without the live talk he doesn't open at all", async () => {
  const page = await opened({ ...me, tell_live: false });
  openElephant();
  await settle(page);
  assert.deepEqual([begun, page.text()], [0, ""]);
});

test("no screen sends a recorded sentence to the server any more", () => {
  const web = new URL("..", import.meta.url);
  for (const path of globSync("{app,components}/**/*.tsx", { cwd: web })) {
    const code = readFileSync(new URL(path, web), "utf8");
    assert.doesNotMatch(code, /tell-screen|TellScreen|\/api\/tell[?"`]/, path);
  }
});
