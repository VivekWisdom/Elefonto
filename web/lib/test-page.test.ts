import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { FEATURES, isOn, isShown, newestFirst } from "../app/testing/features.ts";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const folders = (path: string) =>
  readdirSync(new URL(`../${path}`, import.meta.url), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
const covered = FEATURES.flatMap(({ covers = [] }) => covers);

/** Pages without steps of their own, each with the reason. */
const WITHOUT = [
  "app", // where our Android app is paired. The installed app opens only the live site
  "testing", // this page
];

test("every page and every switch has steps to try it: a new one needs an entry in features.ts", () => {
  const pages = [...folders("app").filter((name) => name !== "(app)"), ...folders("app/(app)")];
  const python = read("../backend/src/elefonto/switches.py");
  const switches = [...python.matchAll(/^ {4}[A-Z_]+ = "([a-z_]+)"$/gm)].map(([, name]) => name!);
  assert.ok(switches.length > 15, "the switches are read from switches.py");
  const known = [...covered, ...WITHOUT];
  assert.deepEqual([...pages, ...switches].filter((name) => !known.includes(name)), []);
  // And none that is gone.
  const there = [...pages, ...switches, "people/family", ""];
  assert.deepEqual(known.filter((name) => !there.includes(name)), []);
});

test("each label in the steps still stands in the app", () => {
  const words = [
    "lib/words/en.ts",
    "lib/family/words/en.ts",
    "lib/to-them.ts",
    "app/(app)/admin/texts.ts",
    "app/judges/texts.ts",
    "components/footer.tsx",
  ]
    .map(read)
    .join("\n")
    .replaceAll("${app.name}", app.name);
  for (const { id, steps, good } of FEATURES)
    for (const [, label] of [...steps, ...good].join("\n").matchAll(/\[(.*?)\]/g))
      assert.ok(words.includes(label!), `${id}: “${label}” isn’t on any screen`);
});

test("each entry is whole, and what is off says what is missing", () => {
  assert.equal(new Set(FEATURES.map(({ id }) => id)).size, FEATURES.length);
  const settings = read("../.env.example");
  for (const { id, since, needs = [], steps, good } of FEATURES) {
    assert.match(id, /^[a-z-]+$/);
    assert.match(since, /^2\d{3}-\d\d-\d\d$/, id);
    assert.ok(steps.length > 0 && good.length > 0, id);
    for (const name of needs) assert.match(settings, new RegExp(`^${name}=`, "m"), `${id}: ${name}`);
  }
  const days = newestFirst(FEATURES).map(({ since }) => since);
  assert.deepEqual(days, [...days].sort().reverse());
});

test("a feature is on only with all that it needs", () => {
  const feature = { id: "x", title: "", since: "", steps: [], good: [], needs: ["ONE", "TWO"] };
  assert.equal(isOn(feature, { ONE: "1", TWO: "some secret" }), true);
  for (const two of [undefined, "", " ", "0"]) assert.equal(isOn(feature, { ONE: "1", TWO: two }), false);
  assert.equal(isOn({ ...feature, needs: undefined }, {}), true);
});

test("the live site doesn't have the page, and nothing private stands on it", () => {
  assert.equal(isShown({ VERCEL_ENV: "production" }), false);
  assert.equal(isShown({ VERCEL_ENV: "preview" }), true);
  assert.match(read("app/testing/page.tsx"), /if \(!isShown\(process\.env\)\) notFound\(\);/);
  assert.match(read("app/testing/page.tsx"), /robots: \{ index: false \}/);
  assert.doesNotMatch(JSON.stringify(FEATURES), /\d{6,}|@|https?:/);
});
