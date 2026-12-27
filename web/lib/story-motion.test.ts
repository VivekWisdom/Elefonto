import assert from "node:assert/strict";
import { test } from "node:test";
import { DAYS, WEEK } from "../components/landing/words.ts";
import { apply, at, draw, HELLO, INK, LIFT, LINK, SCENES, showing, SKY, string, TOGETHER } from "./story-motion.ts";

const steps = Array.from({ length: (SCENES - 1) * 50 + 1 }, (_, i) => i / 50);
const numbers = (text: unknown) => String(text).match(/-?[\d.]+/g)!.map(Number);
/** How far down the string is in its middle, where he holds it. */
const middle = (path: string) => numbers(path)[7];

test("every scene has its words, six days and then three moments of the Sunday", () => {
  assert.equal(WEEK.length, SCENES);
  assert.equal(DAYS.length, LINK + 1);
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

test("every line can be read on its sky", () => {
  const light = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((from) => {
      const c = parseInt(hex.slice(from, from + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  SKY.forEach((sky, scene) => {
    const [low, high] = [light(sky), light(INK[scene])].sort((a, b) => a - b);
    assert.ok((high + 0.05) / (low + 0.05) >= 4.5, WEEK[scene][0]);
  });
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
