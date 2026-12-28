import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const kept = new Map<string, string>();
Object.assign(globalThis, {
  sessionStorage: {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  },
});
/** As if the page was loaded afresh. */
const load = (time: number) => import(`./farewell.ts?${time}`) as Promise<typeof import("./farewell.ts")>;

test("the front page says once that everything was deleted", async () => {
  (await load(1)).sayGoodbye("Everything was deleted.");
  const page = await load(2);
  assert.equal(page.goodbye(), "Everything was deleted.");
  assert.equal(page.goodbye(), "Everything was deleted."); // it stays while the page is open
  assert.equal((await load(3)).goodbye(), null);
});

test("someone who deleted everything lands on the front page, not on a page that needs a space", () => {
  const button = readFileSync("components/delete-everything.tsx", "utf8");
  const deleted = button.slice(button.indexOf('method: "DELETE"'));
  assert.match(deleted, /sayGoodbye\(t\.forgotten\)[\s\S]*window\.location\.replace\("\/"\)/);
  assert.ok(!button.includes("location.reload"));
  assert.ok(readFileSync("components/landing/landing.tsx", "utf8").includes("<Farewell />"));
});
