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
  id: string; part: string; title: string; what: string; since: string; needs?: string[]; missing?: string;
  waits_for?: string; start?: string; steps: string[]; good: string[]; covers?: string[];
  thorough?: { do: string; then: string }[]; left?: { turn: number; do: string; then: string }[];
};
const FEATURES: Entry[] = JSON.parse(read(FILE).replaceAll("{app}", app.name));
const folders = (path: string) =>
  readdirSync(new URL(`../${path}`, import.meta.url), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
const covered = FEATURES.flatMap(({ covers = [] }) => covers);

/** The screens that hold most of what people can do. */
const SCREENS = [
  "today-screen", "people/people-screen", "people/[id]/person-screen", "people/new/new-person",
  "calendar/calendar-screen", "calendar/week/week-screen", "settings/settings-screen", "admin/admin-screen",
];
/** What only holds or shows something there, and types: nothing that somebody could try by itself. */
const PLUMBING = [
  "Avatar", "Back", "Chevron", "Column", "Columns", "Confirm", "Fold", "Foot", "Link", "LoadFailed", "Loading",
  "Opens", "Page", "OnePerson", "Calendar", "Detail", "Draft", "Editing", "Heard", "Me", "Overview", "Person", "Today",
];

test("every section of the main screens has an entry too, so that nothing hides inside a page", () => {
  const sections = SCREENS.flatMap((name) =>
    [...read(`app/(app)/${name}.tsx`).matchAll(/<([A-Z][A-Za-z]+)[\s/>]/g)].map(([, tag]) => tag!),
  );
  assert.ok(new Set(sections).size > 50, "the sections are read from the screens");
  const missing = sections.filter((name) => !PLUMBING.includes(name) && !covered.includes(name));
  assert.deepEqual([...new Set(missing)], []);
  const gone = [...covered.filter((name) => /^[A-Z]/.test(name)), ...PLUMBING].filter((name) => !sections.includes(name));
  assert.deepEqual(gone, []);
});

test("every page and every switch has steps to try it: a new one needs an entry in features.json", () => {
  const pages = [...folders("app").filter((name) => name !== "(app)"), ...folders("app/(app)")];
  const python = read("../backend/src/elefonto/switches.py");
  const switches = [...python.matchAll(/^ {4}[A-Z_]+ = "([a-z_]+)"$/gm)].map(([, name]) => name!);
  assert.ok(switches.length > 15, "the switches are read from switches.py");
  const known = covered.filter((name) => !/^[A-Z]/.test(name));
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
  for (const { id, steps, good, thorough = [], left = [] } of FEATURES)
    for (const [, label] of [...steps, ...good, ...[...thorough, ...left].flatMap((check) => [check.do, check.then])].join("\n").matchAll(/\[(.*?)\]/g))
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
  id: "x", part: "calls", title: "X", what: "It does X.", since: "2026-12-30", pr: null, on: true, waits_for: null, missing: null,
  switched_off: [], bring: null, careful: null, start: null, steps: ["Press [Go]"], good: ["It goes."], thorough: [], left: [], ...more,
});
const chat = one({ id: "chat", part: "messages", title: "A chat", start: "/people", pr: 7, careful: "Mind this.", bring: "Two phones", switched_off: ["chat"] });
const ring = one({ id: "ring", title: "A ring", since: "2026-12-29", on: false, waits_for: "outside", missing: "A number.", start: "/ring" });
const guard = one({ id: "guard", part: "safety", title: "A guard", on: false, waits_for: "setting", missing: "GUARD=1." });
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

test("the list has every feature, sorted by part of the app, and marks what is off", async () => {
  const t = await texts();
  await open();
  const list = shown.all("nav")[0]!.text;
  const places = [t.before, t.parts.calls, "A ring", t.off, t.parts.messages, "A chat", t.somethingOff, t.parts.safety, "A guard"].map((each) => list.indexOf(each));
  assert.ok(places.every((at, n) => at >= 0 && (n === 0 || at > places[n - 1]!)), String(places));
  assert.ok(!list.includes(t.parts.week), "a part without features has no heading");
  assert.deepEqual(shown.all("a").map(({ props }) => props.href).slice(1, 5), ["#before", "#ring", "#chat", "#guard"]);
});

test("before one is chosen the page says what came last, and what is off and why, sorted by what it waits for", async () => {
  const [t, { dayOf }] = [await texts(), await import("../app/(app)/admin/texts.ts")];
  await open();
  assert.ok(beside().includes(`${t.latest(dayOf("2026-12-30"))}A chatA guard`), beside());
  for (const each of [...t.ruleLines, "A number.", "GUARD=1.", "abc"]) assert.ok(beside().includes(each), each);
  assert.ok(beside().indexOf(t.waits.setting) < beside().lastIndexOf("A guard"));
  assert.ok(beside().lastIndexOf("A guard") < beside().indexOf(t.waits.outside));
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

test("one with a thorough test shows it below the quick one, each thing to do with what has to happen", async () => {
  const t = await texts();
  const checks = [{ do: "Press [Go] twice.", then: "It goes once." }, { do: "Pull the plug.", then: "It says so." }];
  Object.assign(globalThis, { fetch: async () => Response.json({ features: [one({ thorough: checks }), chat] }) });
  await open("x");
  const places = [t.good, t.thorough, "Press Go twice.", t.then, "It goes once.", "Pull the plug.", "It says so."].map((each) => beside().indexOf(each));
  assert.ok(places.every((at, n) => at >= 0 && (n === 0 || at > places[n - 1]!)), String(places));
  // Without one there is no empty heading.
  window.location.hash = "#chat";
  window.dispatchEvent(new Event("hashchange"));
  await shown.settle();
  assert.ok(beside().includes("A chat") && !beside().includes(t.thorough));
});

test("what is still to try stands first, in its order across the features, and is marked in the list", async () => {
  const t = await texts();
  const features = [
    one({ id: "b", title: "B thing", left: [{ turn: 3, do: "Say stop.", then: "It stops." }, { turn: 1, do: "Press [Go].", then: "It rings." }] }),
    one({ id: "c", title: "C thing", left: [{ turn: 2, do: "Decline.", then: "It says so." }] }),
    one({ id: "d", title: "D thing", on: false, waits_for: "setting", missing: "D=1.", left: [{ turn: 4, do: "Not yet.", then: "Nothing." }] }),
    chat,
  ];
  Object.assign(globalThis, { fetch: async () => Response.json({ features }) });
  await open();
  const places = [t.left, "B thing", "Press Go.", "It rings.", "C thing", "Decline.", "B thingSay stop.", t.rules].map((each) => beside().indexOf(each));
  assert.ok(places.every((at, n) => at >= 0 && (n === 0 || at > places[n - 1]!)), String(places));
  assert.ok(!beside().includes("Not yet."), "what is off can't be tried");
  const list = shown.all("nav")[0]!.text;
  assert.ok(list.includes(`B thing${t.leftMark}`) && list.includes(`C thing${t.leftMark}`) && !list.includes(`D thing${t.leftMark}`), list);
  assert.ok(!list.includes(`A chat${t.leftMark}`));
  assert.ok(list.startsWith(`${t.before}${t.leftCount(3)}`), list);
  // On the page of the feature too, in the same order.
  window.location.hash = "#b";
  window.dispatchEvent(new Event("hashchange"));
  await shown.settle();
  assert.ok(beside().indexOf(t.left) >= 0 && beside().indexOf("Press Go.") < beside().indexOf("Say stop."));
  assert.ok(!beside().includes("Decline.") && !beside().includes("B thingPress"), "its name isn't said again");
});

test("with nothing left to try there is no such heading", async () => {
  const t = await texts();
  await open();
  assert.ok(!beside().includes(t.left) && !shown.all("nav")[0]!.text.includes(t.leftMark));
});

test("an address that names no feature shows what comes first", async () => {
  const t = await texts();
  await open("nothing");
  assert.ok(beside().includes(t.offWhy));
});
