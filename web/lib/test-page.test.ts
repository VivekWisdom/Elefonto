import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** The owner's list of features with their test steps: whether it fits the app, and its page. */

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const FILE = "../backend/src/elefonto/features.json";
type Entry = {
  id: string; title: string; what: string; since: string; needs?: string[]; missing?: string;
  waits_for?: string; start?: string; steps: string[]; good: string[]; covers?: string[];
};
const FEATURES: Entry[] = JSON.parse(read(FILE).replaceAll("{app}", app.name));
const folders = (path: string) =>
  readdirSync(new URL(`../${path}`, import.meta.url), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
const covered = FEATURES.flatMap(({ covers = [] }) => covers);

/** Pages without steps of their own, each with the reason. */
const WITHOUT = [
  "app", // where our Android app is paired. The installed app opens only the live site
];

test("every page and every switch has steps to try it: a new one needs an entry in features.json", () => {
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

test("each entry names settings that exist, and nothing private stands in the file", () => {
  const settings = read("../.env.example");
  for (const { id, since, needs = [] } of FEATURES) {
    assert.match(id, /^[a-z-]+$/);
    assert.match(since, /^2\d{3}-\d\d-\d\d$/, id);
    for (const name of needs) assert.match(settings, new RegExp(`^${name}=`, "m"), `${id}: ${name}`);
  }
  assert.doesNotMatch(read(FILE), /\d{6,}|@|https?:/);
});

test("the steps come only from the API, which asks who it is: the page itself has none", () => {
  const folder = "app/(app)/admin/features/";
  for (const file of readdirSync(new URL(`../${folder}`, import.meta.url))) {
    const source = read(folder + file);
    assert.doesNotMatch(source, /features\.json/, file);
    for (const { title } of FEATURES) assert.ok(!source.includes(title), title);
  }
});

const one = (more: object) => ({
  id: "x", title: "X", what: "It does X.", since: "2026-12-30", pr: null, on: true, waits_for: null, missing: null,
  switched_off: [], bring: null, careful: null, start: null, steps: ["Press [Go]"], good: ["It goes."], ...more,
});
const chat = one({ id: "chat", title: "A chat", start: "/people", pr: 7, careful: "Mind this.", bring: "Two phones", switched_off: ["chat"] });
const ring = one({ id: "ring", title: "A ring", on: false, waits_for: "outside", missing: "A number.", start: "/ring" });
const guard = one({ id: "guard", title: "A guard", on: false, waits_for: "setting", missing: "GUARD=1." });
let status = 200;
let shown: Awaited<ReturnType<typeof screen>>;
afterEach(() => shown?.leave());
beforeEach(() => {
  status = 200;
  Object.assign(globalThis, {
    window: Object.assign(new EventTarget(), { location: { hash: "", pathname: "/admin/features", search: "" }, scrollTo: () => null }),
    fetch: async () => Response.json(status === 200 ? { features: [chat, ring, guard] } : { detail: "Not Found" }, { status }),
  });
});

async function open(hash = "") {
  window.location.hash = hash && `#${hash}`;
  const { FeaturesScreen } = await import("../app/(app)/admin/features/features-screen.tsx");
  shown = await screen(FeaturesScreen, { version: "abc" }, en);
  return shown;
}
const texts = async () => (await import("../app/(app)/admin/texts.ts")).testing;
const beside = () => shown.all("article")[0]!.text;

test("for anyone but the owner there is no such page", async () => {
  status = 404;
  await assert.rejects(open(), /not found/);
});

test("the list has every feature with what it does, those that are on first", async () => {
  const t = await texts();
  await open();
  const list = shown.all("nav")[0]!.text;
  const places = [t.before, t.ready(1), "A chat", t.off(2), "A ring", "A guard"].map((each) => list.indexOf(each));
  assert.ok(places.every((at, n) => at >= 0 && (n === 0 || at > places[n - 1]!)), String(places));
  assert.ok(list.includes("It does X."));
  assert.deepEqual(shown.all("a").map(({ props }) => props.href).slice(1), ["#before", "#chat", "#ring", "#guard"]);
});

test("before one is chosen the page says what is off and why, sorted by what it waits for", async () => {
  const t = await texts();
  await open();
  for (const each of [...t.ruleLines, "A number.", "GUARD=1.", "abc"]) assert.ok(beside().includes(each), each);
  assert.ok(beside().indexOf(t.waits.setting) < beside().indexOf("A guard"));
  assert.ok(beside().indexOf("A guard") < beside().indexOf(t.waits.outside));
  assert.ok(!beside().includes(t.waits.app)); // nothing waits for that here
});

test("a chosen one shows how to test it, and where to begin", async () => {
  const [t, { FEATURES: names }] = [await texts(), await import("../app/(app)/admin/texts.ts")];
  await open("chat");
  for (const each of ["It does X.", "Mind this.", "Two phones", "Press Go", "It goes.", names.chat.name]) assert.ok(beside().includes(each), each);
  const links = shown.all("a").map(({ props }) => props.href);
  assert.ok(links.includes("/people") && links.includes(`${app.code}/pull/7`));
  assert.equal(shown.focused(), "h2");
  // Another one, as after a press on its line.
  window.location.hash = "#ring";
  window.dispatchEvent(new Event("hashchange"));
  await shown.settle();
  assert.ok(beside().includes("A ring") && beside().includes(t.missing) && !beside().includes("A chat"));
  // What is off has nowhere to begin.
  assert.ok(!shown.all("a").some(({ props }) => props.href === "/ring"));
});

test("an address that names no feature shows what comes first", async () => {
  const t = await texts();
  await open("nothing");
  assert.ok(beside().includes(t.offWhy));
});
