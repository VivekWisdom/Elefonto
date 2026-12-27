import assert from "node:assert/strict";
import { test } from "node:test";
import { en } from "../components/landing/page-words/en.ts";
import { apply, at, draw, HELLO, LIFT, LINK, placeIn, SCENES, showing, string, TOGETHER } from "./story-motion.ts";

const { days, week: { lines: WEEK } } = en;
const steps = Array.from({ length: (SCENES - 1) * 50 + 1 }, (_, i) => i / 50);
const numbers = (text: unknown) => String(text).match(/-?[\d.]+/g)!.map(Number);
/** How far down the string is in its middle, where he holds it. */
const middle = (path: string) => numbers(path)[7];

test("every scene has its words, six days and then three moments of the Sunday", () => {
  assert.equal(WEEK.length, SCENES);
  assert.equal(days.length, LINK + 1);
  assert.deepEqual([HELLO, TOGETHER], [LINK + 1, SCENES - 1]);
});

test("the elephant is only there on Sunday, and gone once the string is tight", () => {
  for (const p of steps) {
    const { stage, elephant } = draw(p);
    const drop = Number(stage.style["--drop"]);
    const [behind] = numbers(elephant.style.transform); // in hundredths of his own height
    const lowered = behind + (1 - drop) * 105; // as `.elephant` in globals.css adds to it
    if (p <= LINK) assert.equal(lowered, 105, `at ${p}`);
    if (drop < 0.02) assert.ok(lowered > 100, `at ${p}`);
    if (drop < 1) assert.equal(at(LIFT, p), 1, `the string tightens only from his grip, at ${p}`);
  }
  assert.equal(draw(TOGETHER).stage.style["--drop"], 0.01);
});

test("nothing but his grip lifts the string", () => {
  assert.equal(middle(string(0)), 96);
  assert.equal(middle(string(1)), 78);
  for (const lift of [0.1, 0.4, 0.7]) assert.equal(middle(string(lift)), 96, `${lift}`);
  assert.ok(middle(string(0.9)) < 96);
});

test("two lines never show at once, and each shows fully in its own scene", () => {
  for (const p of steps) {
    assert.ok(WEEK.filter((_, scene) => showing(scene, p) > 0).length <= 1, `at ${p}`);
  }
  WEEK.forEach((_, scene) => assert.equal(showing(scene, scene), 1));
});

test("on the way from one line to the next, there is hardly a moment with neither", () => {
  for (const p of steps) {
    const clearest = Math.max(...WEEK.map((_, scene) => showing(scene, p)));
    if (Math.abs((p % 1) - 0.5) > 0.05) assert.ok(clearest >= 0.5, `at ${p}`);
  }
});

test("the writing can be read on the sky at every step, and best where a scene stands still", () => {
  const light = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((from) => {
      const c = parseInt(hex.slice(from, from + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  for (const p of steps) {
    const { style } = draw(p).stage;
    const [low, high] = [light(style["--sky"]), light(style["--foreground"])].sort((a, b) => a - b);
    const still = Math.abs(p - Math.round(p)) <= 0.28;
    // 3 is enough for large writing. Our two inks can't give more than 3.88 on a sky halfway between.
    assert.ok((high + 0.05) / (low + 0.05) >= (still ? 4.5 : 3.8), `at ${p}`);
  }
});

test("the moon never crosses the names of the days, which end a quarter of the way down", () => {
  for (const p of steps) {
    const { top, opacity } = draw(p).moon.style;
    if (opacity > 0) assert.ok(parseFloat(top) >= 30, `at ${p}`);
  }
  assert.deepEqual([1, 2, 3].map((p) => draw(p).moon.style.opacity), [1, 1, 0]);
});

test("a picture has no broken numbers, and is put on the parts it names", () => {
  for (const p of [-1, ...steps, 20]) assert.doesNotMatch(JSON.stringify(draw(p)), /NaN|null|undefined/);
  const set: string[] = [];
  const part = (name: string) => ({
    dataset: { part: name },
    setAttribute: (key: string, value: string) => set.push(`${name} ${key} ${value}`),
    style: { setProperty: (key: string, value: string) => set.push(`${name} ${key} ${value}`) },
  });
  const root = { ...part("stage"), querySelectorAll: () => [part("bags"), part("sun")] };
  apply(root as unknown as HTMLElement, draw(4));
  assert.ok(set.includes("bags opacity 1") && set.includes("sun top 62%") && set.includes("stage --drop 1"));
});

test("scrolling turns the days, and a page that was just left draws nothing", () => {
  const screen = 800;
  const height = screen * (1 + (SCENES - 1) * 0.5 + 0.25);
  assert.equal(placeIn({ top: 0, height }, screen, 0.5), 0);
  assert.equal(placeIn({ top: 300, height }, screen, 0.5), 0); // not there yet
  assert.equal(placeIn({ top: -400, height }, screen, 0.5), 1);
  assert.equal(placeIn({ top: screen - height, height }, screen, 0.5), SCENES - 1);
  // Next hides that page while a frame is still on its way. It once broke with "reading 'slice'".
  assert.throws(() => draw(NaN), TypeError);
  assert.equal(placeIn({ top: 0, height: 0 }, 0, 0.5), null);
});
