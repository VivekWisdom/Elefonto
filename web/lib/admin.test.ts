import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { madeUpMe } from "./made-up-people.ts";
import { OUTCOMES, TASKS } from "./tell.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";
import { bn } from "./words/bn.ts";

/** The owner's page: what one press may do, what goes where, and what others see. All made up. */

const FOLDER = new URL("../app/(app)/admin/", import.meta.url);
const [MEERA, TARA] = ["meera@example.test", "tara@example.test"];

type Sent = { path: string; method: string; json: unknown };
let sent: Sent[] = [];
let answers: Record<string, unknown> = {};
let refused: Record<string, [number, string]> = {};

const line = {
  line: "first", shared: false, missing: [], account: { name: "Meera", email: MEERA }, gone: false,
  yours: true, linked_here: true, alerts: true, reaches: true, join: true, join_elsewhere: false,
  only_my_people: false,
};
const second = { ...line, line: "second", shared: true, account: null, missing: ["SHARED_LINE_ON"] };
const overview = {
  ready: true,
  lines: [line, second],
  first_space: false,
  features: [
    { feature: "chat", state: "on" },
    { feature: "questions", state: "off" },
    { feature: "plan_agent", state: "not_set_up" },
  ],
};
const account = { id: 2, last_used_on: "2026-12-20", rupees: 12.5, spent_today: false, name: "Tara", email: TARA, since: "2026-12-12T08:00:00Z", phone_access: false, is_admin: false, deactivated: false, has_line: false };
const tara = { id: 2, name: "Tara", email: TARA, reaches: true, join: true };

const days = Array.from({ length: 28 }, (_, n) => ({ day: `2026-12-${String(n + 1).padStart(2, "0")}`, rupees: n }));
const spent = {
  since: "2026-12-05", today: 27, month: 1234.5, lately: 378, days,
  services: [
    { name: "chat", rupees: 300, requests: 12, used: [{ unit: "tokens_in", amount: 1_200_000 }] },
    { name: "prism", rupees: 0.004, requests: 1, used: [{ unit: "tokens_in", amount: 1000 }] },
    { name: "latest_speech", rupees: null, requests: 2, used: [{ unit: "characters", amount: 40 }] },
    { name: "livekit", rupees: null, requests: 3, used: [{ unit: "minutes", amount: 9.5 }] },
  ],
  features: [{ name: "recap", rupees: 378, requests: 18, used: [] }],
};
const numbers = {
  accounts: 5000, new_week: 12, active_today: 80, active_7: 310, active_28: 900, calls_today: 44,
  rupees_today: 27, rupees_month: 1234.5, rupees_a_day: null as number | null, open_feedback: 3, faults_today: 0,
};
const budget = {
  ready: true, everyone: null as number | null, each: null as number | null, used: 27,
  not_counted: ["latest_speech", "voice_copy", "plan_agent", "livekit"],
};
const health = {
  database_ms: 42, faults: { call: 2 }, cleaned_at: "2026-12-28T03:00:00Z", clean_up_late: false,
  settings: [{ group: "more", settings: [{ name: "CHAT", there: true }, { name: "TELL", there: false }] }],
};
const thought = {
  id: 7, wrote: "Bigger letters", version: "a1b2c3d", language: "ta", created_at: "2026-12-28T08:00:00Z",
  name: "Tara", email: TARA, done: false, reply: null, replied_at: null, was_read: false,
};
const old = { ...thought, id: 3, wrote: "Older", name: null, email: null, done: true, reply: "Thanks", was_read: true };
const thoughts = [thought, old];
const replies = [
  { id: 9, wrote: "Two", language: "en", reply: "Yes, soon", replied_at: "2026-12-28T09:00:00Z", was_read: false },
  { id: 8, wrote: "One", language: "hi", reply: "Done", replied_at: "2026-12-20T09:00:00Z", was_read: true },
];
const costs = {
  ...spent, ready: true, prices_of: "2026-12-28", nobodys: 12,
  most: [{ id: 2, name: "Tara", email: TARA, rupees: 300 }],
};
const elephant = {
  counts: {
    since: "2026-12-07",
    all: { understood: 7, who: 2, silent: 1, pressed: 6, wrong: 1 },
    days: [{ day: "2026-12-28", told: 10, understood: 7 }],
    languages: { ta: { understood: 6, wrong: 1 }, other: { understood: 1, who: 2, silent: 1 } },
    tasks: { call: { understood: 7 }, other: { who: 2 }, none: { silent: 1 } },
  },
  sentences: [{ id: "a1", day: "2026-12-27", said: "Call … now", language: "en", outcome: "missed", task: null }],
};
beforeEach(() => {
  sent = [];
  refused = {};
  answers = {
    "GET /api/admin": overview,
    "GET /api/admin/accounts?sort=newest&page=0": {
      total: 2,
      accounts: [account, { ...account, id: 1, name: "Meera", email: MEERA, is_admin: true }],
    },
    "POST /api/admin/accounts": { total: 1, accounts: [account] },
    "GET /api/admin/accounts/2": { ...account, calls_month: 7, limits_reached: ["letter"], costs: spent },
    "POST /api/admin/line/look": tara,
    "GET /api/admin/log": [
      { at: "2026-12-27T12:00:00Z", by: MEERA, what: "line:first", about: null, old: null, new: TARA },
    ],
    "GET /api/numbers": [],
    "GET /api/admin/costs": costs,
    "GET /api/admin/overview": { numbers },
    "GET /api/admin/health": health,
    "GET /api/admin/budget": budget,
    "GET /api/admin/test-users": { ready: true, judges: { name: "made-up judges", ends_on: "2027-01-05" }, test_users: [{ id: 3, name: "asha", ends_on: "2027-01-05", over: false }] },
    "GET /api/feedback": { ready: true, written: thoughts },
    "GET /api/feedback/replies": replies,
    "GET /api/elephant": elephant,
  };
  Object.assign(globalThis, {
    window: { location: { pathname: "/admin", search: "", origin: "https://example.test" } },
    fetch: async (path: string, { method = "GET", body }: RequestInit = {}) => {
      sent.push({ path, method, json: body ? JSON.parse(String(body)) : undefined });
      const key = `${method} ${path}`;
      if (refused[key]) return Response.json({ detail: refused[key][1] }, { status: refused[key][0] });
      return key in answers ? Response.json(answers[key]) : new Response(null, { status: 204 });
    },
  });
});

const texts = () => import("../app/(app)/admin/texts.ts");
const page = async (words: unknown = en) => {
  const { AdminScreen } = await import("../app/(app)/admin/admin-screen.tsx");
  return screen(AdminScreen, {}, words);
};
type Page = Awaited<ReturnType<typeof page>>;
const changes = () => sent.filter(({ method }) => method === "PUT");
/** As a press on the line of a fold. */
async function open(shown: Page, title: string) {
  const fold = shown.all("details").find((one) => one.text.startsWith(title))!;
  (fold.props.onToggle as (event: object) => void)({ currentTarget: { open: true } });
  await shown.settle();
}
/** The two buttons of the question that is open now. */
const asked = (shown: Page) => shown.all("div").find((one) => one.props.role === "group");

async function type(shown: Page, kind: string, value: string) {
  const field = shown.all("input").find((one) => one.props.type === kind)!;
  (field.props.onChange as (event: object) => void)({ target: { value } });
  await shown.sized(0); // drawn again with it, as in a browser
  await shown.submit();
}

test("a number is linked only after the email and a question with the name, the safe button first", async () => {
  const { t } = await texts();
  const shown = await page();
  await shown.press(t.link);
  await type(shown, "email", TARA);
  assert.deepEqual(changes(), []);
  assert.deepEqual(sent.at(-1), { path: "/api/admin/line/look", method: "POST", json: { email: TARA } });
  const question = asked(shown)!;
  assert.ok(question.text.startsWith(t.linkTo("Tara", TARA)));
  assert.ok(question.text.includes(t.stays) && !question.text.includes(t.noJoin));
  assert.ok(question.text.includes(t.defaultName) && t.defaultName.includes("at Sarvam"));
  assert.ok(!question.text.includes(t.unheard("Tara")));
  assert.ok(question.text.indexOf(t.keep) < question.text.indexOf(t.linkYes("Tara")));
  await shown.press(t.keep);
  assert.equal(asked(shown), undefined);
  assert.deepEqual(changes(), []);

  await shown.press(t.link);
  await type(shown, "email", TARA);
  await shown.press(t.linkYes("Tara"));
  assert.deepEqual(changes(), [
    { path: "/api/admin/line", method: "PUT", json: { email: TARA, id: 2 } },
  ]);
  assert.ok(shown.text().includes(t.linked("Tara")));
  assert.ok(shown.text().includes("a new deployment makes all servers forget that account"));
});

test("an email that nobody has is said, and asks nothing", async () => {
  const { t } = await texts();
  refused["POST /api/admin/line/look"] = [404, "unknown"];
  const shown = await page();
  await shown.press(t.link);
  await type(shown, "email", TARA);
  assert.ok(shown.text().includes(t.unknown));
  assert.equal(asked(shown), undefined);
});

test("switching a feature off asks once more, and switching it on doesn't", async () => {
  const { FEATURES, t } = await texts();
  const shown = await page();
  assert.ok(shown.text().includes(t.featuresOff(1)));
  await shown.press(t.switchOff);
  assert.deepEqual(changes(), []);
  const question = asked(shown)!;
  assert.ok(question.text.startsWith(t.askOff(FEATURES.chat.name)));
  assert.ok(question.text.includes(FEATURES.chat.stops));
  assert.ok(question.text.indexOf(t.keep) < question.text.lastIndexOf(t.switchOff));
  await shown.press(t.keep);
  assert.deepEqual(changes(), []);
  await shown.press(t.switchOff);
  await shown.press(t.switchOff);
  await shown.press(t.switchOn);
  assert.deepEqual(changes().map(({ json }) => json), [
    { feature: "chat", on: false },
    { feature: "questions", on: true },
  ]);
});

test("what the server doesn't have is named with its setting, and has no switch", async () => {
  const { FEATURES, t } = await texts();
  const shown = await page();
  assert.ok(shown.text().includes(t.elsewhere));
  assert.ok(shown.text().includes(FEATURES.plan_agent.needs));
  const labels = shown.all("button").map((one) => String(one.props["aria-label"] ?? ""));
  assert.ok(!labels.some((one) => one.includes(FEATURES.plan_agent.name)));
});

test("a number whose account is gone is an alert, in no fold", async () => {
  const { t } = await texts();
  answers["GET /api/admin"] = { ...overview, lines: [{ ...line, account: null, gone: true }] };
  const shown = await page();
  const alert = shown.all("p").find((one) => one.props.role === "alert")!;
  assert.equal(alert.text, t.gone);
  assert.ok(!shown.all("details").some((one) => one.text.includes(t.gone)));
  assert.ok(!shown.text().includes(t.alerts(true)));
});

test("a number that isn't fully set up says what is missing, and can't be linked", async () => {
  const { t } = await texts();
  answers["GET /api/admin"] = { ...overview, lines: [{ ...second, shared: false, line: "first" }] };
  const shown = await page();
  assert.ok(shown.text().includes(t.missing(["SHARED_LINE_ON"])));
  assert.ok(!shown.all("button").some((one) => one.text === t.link));
});

test("access to the phone line asks once more, and an admin has no such switch", async () => {
  const { t } = await texts();
  const shown = await page();
  await shown.press(t.give);
  assert.deepEqual(changes(), []);
  assert.ok(asked(shown)!.text.startsWith(t.askGive("Tara")));
  await shown.press(t.give);
  assert.deepEqual(changes(), [
    { path: "/api/access", method: "PUT", json: { email: TARA, allowed: true } },
  ]);
  const labels = shown.all("button").map((one) => String(one.props["aria-label"] ?? ""));
  assert.ok(!labels.some((one) => one.includes(MEERA)));
});

test("an email is never in an address", async () => {
  const { t } = await texts();
  const shown = await page();
  await type(shown, "text", TARA);
  assert.deepEqual(sent.find(({ method }) => method === "POST")!.json, { email: TARA, page: 0 });
  await shown.press(t.link);
  await type(shown, "email", TARA);
  await shown.press(t.linkYes("Tara"));
  assert.ok(!sent.some(({ path }) => /@|%40|\?(?!sort=newest&page=0$)/.test(path)));
  assert.ok(!shown.all("a").some((one) => String(one.props.href).includes("@")));
});

test("before the database is ready nothing can be pressed, and the page says why", async () => {
  const { t } = await texts();
  answers["GET /api/admin"] = { ...overview, ready: false };
  const shown = await page();
  assert.ok(shown.text().includes(t.notReady));
  const names = shown.all("button").map((one) => one.text);
  for (const each of [t.link, t.switchOn, t.switchOff, t.find]) assert.ok(!names.includes(each), each);
});

test("the numbers come first, the rest is folded, and the log is last", async () => {
  const { t } = await texts();
  const shown = await page();
  // Without the accounts, which are folds in a fold.
  const folds = shown.all("summary").map((one) => one.text).filter((one) => !one.includes("@"));
  assert.deepEqual(folds, [t.reports(0), t.accounts, t.costs, t.dailyLimit, t.testUsers, t.going, t.wrote, t.featuresOff(1), t.health, t.changes]);
  assert.ok(shown.text().indexOf(t.numbers) < shown.text().indexOf(t.search));
  assert.ok(shown.all("details").at(-1)!.text.includes(`${t.deleted} → ${TARA}`));
});

test("after a change the log is read again", async () => {
  const { t } = await texts();
  const shown = await page();
  const read = () => sent.filter(({ path }) => path === "/api/admin/log").length;
  const before = read();
  await shown.press(t.switchOn);
  assert.ok(read() > before);
});

test("it is in English in every language, with its texts beside it", async () => {
  assert.equal((await page(bn)).text(), (await page(en)).text());
  for (const file of readdirSync(FOLDER, { recursive: true, encoding: "utf8" })) {
    if (!/\.tsx?$/.test(file)) continue; // a folder
    const source = readFileSync(new URL(file, FOLDER), "utf8");
    assert.doesNotMatch(source, /useWords/, file);
    // No small underlined links, and every request through `api`.
    assert.doesNotMatch(source, /\bquiet\b|underline|\bfetch\(/, file);
  }
});

test("for anyone else there is no such page, and Settings doesn't speak of it", async () => {
  const { t } = await texts();
  refused["GET /api/admin"] = [404, "Not Found"];
  await assert.rejects(page(), /not found/);
  const settings = readFileSync(new URL("../settings/settings-screen.tsx", FOLDER), "utf8");
  assert.equal(settings.split("/admin\"").length, 2);
  const { adminLink } = await import("../app/(app)/admin/link.ts");
  assert.match(settings, /\{me\.sees_numbers && <Page href="\/admin"/);
  assert.equal(madeUpMe(en).sees_numbers, false); // the tour
  const others = JSON.stringify([en, bn]);
  for (const text of [adminLink.about, t.numbers, t.link]) assert.ok(!others.includes(text), text);
});

/** Every file that comes along with this one, without what is only fetched later. */
function broughtBy(file: URL, seen = new Map<string, string>()) {
  if (seen.has(file.href)) return seen;
  const source = readFileSync(file, "utf8");
  seen.set(file.href, source);
  for (const [, type, name] of source.matchAll(/^(?:import|export) (type )?[^;]*?from "([^"]+)"/gm)) {
    if (type || !/^[@.]/.test(name)) continue;
    const base = name.startsWith("@/") ? new URL(`../${name.slice(2)}`, import.meta.url) : new URL(name, file);
    const found = ["", ".ts", ".tsx", "/index.ts"].map((end) => new URL(base.href + end));
    const there = found.find((one) => existsSync(one) && statSync(one).isFile());
    if (there && /\.tsx?$/.test(there.pathname)) broughtBy(there, seen);
  }
  return seen;
}

test("nobody else loads the texts of the page, or the names of the server's settings", async () => {
  const { FEATURES, t } = await texts();
  const files = broughtBy(new URL("../settings/settings-screen.tsx", FOLDER));
  assert.ok(files.size > 20);
  const all = [...files.values()].join("\n");
  assert.ok(![...files.keys()].some((one) => one.endsWith("/admin/texts.ts")));
  for (const { needs } of Object.values(FEATURES)) {
    for (const [name] of needs.matchAll(/[A-Z]+(_[A-Z]+)*/g)) {
      if (name.includes("_")) assert.ok(!all.includes(name), name);
    }
  }
  for (const text of [t.notReady, t.stays, t.noJoin]) assert.ok(!all.includes(text), text);
  // The page itself has them, so this looks in the right place.
  assert.ok([...broughtBy(new URL("admin-screen.tsx", FOLDER)).keys()].some((one) => one.endsWith("/admin/texts.ts")));
});

test("an account that no alert can reach is said before linking and on the card, and never “on”", async () => {
  const { t } = await texts();
  answers["POST /api/admin/line/look"] = { ...tara, reaches: false, join: false };
  answers["GET /api/admin"] = { ...overview, lines: [{ ...line, reaches: false }] };
  const shown = await page();
  assert.ok(shown.text().includes(t.unheard("Meera")));
  assert.ok(!shown.text().includes(t.alerts(true)));
  await shown.press(t.link);
  await type(shown, "email", TARA);
  assert.ok(asked(shown)!.text.includes(t.unheard("Tara")));
  assert.ok(asked(shown)!.text.includes(t.noJoin));
  answers["GET /api/admin"] = overview;
  assert.ok((await page()).text().includes(t.alerts(true)));
});

test("when Join rings another account's phone the card says why it is off", async () => {
  const { t } = await texts();
  const linked = { ...line, yours: false, join: false, join_elsewhere: true };
  answers["GET /api/admin"] = { ...overview, lines: [linked] };
  const shown = await page();
  assert.ok(shown.text().includes(t.noJoin) && !shown.text().includes(t.join(false)));
  // And it isn't called theirs.
  const names = shown.all("h3").map((one) => one.text);
  assert.ok(names.includes(t.first) && !names.includes(t.own));
});

test("the number can go back to the first space, which has no email", async () => {
  const { t } = await texts();
  const shown = await page();
  await shown.press(t.link);
  assert.ok(!shown.all("button").some((one) => one.text === t.firstSpace));
  answers["GET /api/admin"] = { ...overview, first_space: true };
  answers["POST /api/admin/line/look"] = { ...tara, name: "Baa", email: null };
  const other = await page();
  await other.press(t.link);
  await other.press(t.firstSpace);
  assert.ok(asked(other)!.text.startsWith(t.linkTo("Baa", null)));
  await other.press(t.linkYes("Baa"));
  assert.deepEqual(changes().at(-1)!.json, { first_space: true, id: 2 });
});

test("there is a way out of the email form, and the keyboard goes back to its button", async () => {
  const { t } = await texts();
  const shown = await page();
  const button = () => shown.all("button").find((one) => one.text === t.link);
  assert.equal(button()!.props.autoFocus, false);
  await shown.press(t.link);
  await shown.press(t.keep);
  assert.equal(shown.all("form").some((one) => one.text.includes(t.email)), false);
  assert.equal(button()!.props.autoFocus, true);
  assert.deepEqual(sent.filter(({ method }) => method !== "GET"), []);
});

test("after a switch the keyboard is on its button again", async () => {
  const { FEATURES, t } = await texts();
  const shown = await page();
  const button = (name: string) =>
    shown.all("button").find((one) => String(one.props["aria-label"] ?? "").endsWith(name))!;
  assert.equal(button(FEATURES.chat.name).props.autoFocus, false);
  await shown.press(t.switchOff);
  await shown.press(t.switchOff);
  assert.equal(button(FEATURES.chat.name).props.autoFocus, true);
  for (const name of [FEATURES.chat.name, FEATURES.questions.name]) {
    assert.ok(!("disabled" in button(name).props)); // or the browser takes the keyboard away
  }
  await shown.press(t.give);
  await shown.press(t.give);
  assert.equal(button(TARA).props.autoFocus, true);
});

test("“Only my people” is no switch", async () => {
  const { FEATURES } = await texts();
  assert.ok(!("only_my_people" in FEATURES));
});

test("whoever has the number never reads that they may not use the phone line", async () => {
  const { t } = await texts();
  answers["GET /api/admin/accounts?sort=newest&page=0"] = { total: 1, accounts: [{ ...account, has_line: true }] };
  const shown = await page();
  assert.ok(shown.text().includes(t.onlyFirst) && !shown.text().includes(t.mayNot));
});

test("two accounts with one email are both shown, and can't be given access", async () => {
  const { t } = await texts();
  const two = { ...account, id: 3, name: "Tara two", since: "2026-12-20T08:00:00Z" };
  answers["GET /api/admin/accounts?sort=newest&page=0"] = { total: 2, accounts: [account, two] };
  refused["PUT /api/access"] = [409, "two"];
  const shown = await page();
  assert.ok(shown.text().includes("Tara two"));
  await shown.press(t.give);
  await shown.press(t.give);
  assert.ok(shown.text().includes(t.two));
});

test("it says so when the list stops at 50", async () => {
  const { t } = await texts();
  const many = (count: number) =>
    Array.from({ length: count }, (_, n) => ({ ...account, id: n, email: `p${n}@example.test` }));
  for (const [count, says] of [[49, false], [50, true]] as const) {
    answers["GET /api/admin/accounts?sort=newest&page=0"] = { total: null, accounts: many(count) };
    assert.equal((await page()).text().includes(t.first50), says);
  }
  const api = readFileSync(new URL("../../backend/src/elefonto/stores/admin.py", import.meta.url), "utf8");
  assert.match(api, /^SHOWN = 50$/m);
});

test("the log says for how long it is kept, and which change didn't go through", async () => {
  const { t } = await texts();
  const at = "2026-12-27T12:00:00Z";
  const one = { at, by: MEERA, what: "line:first", about: null, old: MEERA, new: TARA };
  answers["GET /api/admin/log"] = [{ ...one, what: "failed:line:first" }, one];
  const shown = await page();
  const text = `${t.first}: ${MEERA} → ${TARA}`;
  assert.ok(shown.text().includes(t.keptFor));
  assert.equal(shown.all("p").filter((each) => each.text === t.didntGo(text)).length, 1);
  assert.equal(shown.all("p").filter((each) => each.text === text).length, 1);
});

test("/privacy says what the maker sees of every account, and what the log keeps", () => {
  const page = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8").replace(/\s+/g, " ");
  assert.match(page, /sees a list of all accounts, with the name, the email address, the day each was made, and whether it may use the phone line/);
  assert.doesNotMatch(page, /sees only theirs/);
  assert.match(page, /the last day it was used, never a time, how many calls it started this month, and which daily limits it reached/);
  assert.match(page, /The maker reads it with your name and email address, and can answer it/);
  assert.match(page, /What you wrote before the page told you so is shown to them without/);
  assert.match(page, /The maker of this app sees these amounts for each account, with its name and email address, and what they cost/);
  assert.match(page, /They’re deleted after 13 months.*stay in the sums without saying whose they were/);
  assert.match(page, /for the maker of this app, or for one other account that the maker has linked it to/);
  assert.match(page, /the internal numbers of the accounts it was about, never a name or an email address\. That line is deleted after a year/);
  const folder = new URL("../../supabase/migrations/", import.meta.url);
  const file = readdirSync(folder).find((one) => one.endsWith("_admin.sql"))!;
  assert.match(readFileSync(new URL(file, folder), "utf8"), /at < now\(\) - interval '1 year'/);
});

// --- costs

test("costs are read once somebody opens them, and are called an estimate", async () => {
  const { t } = await texts();
  const shown = await page();
  assert.ok(!sent.some(({ path }) => path === "/api/admin/costs"));
  await open(shown, t.costs);
  const text = shown.text();
  assert.ok(text.includes(t.estimate("28 December 2026")) && text.includes(t.measured("5 December 2026")));
  assert.match(t.estimate(""), /estimate in rupees, before GST.*Sarvam’s bill is what counts/);
  for (const amount of ["₹27.00", "₹1,234.50", "₹378.00", t.lessThan]) assert.ok(text.includes(amount), amount);
  assert.ok(text.indexOf(t.byService) < text.indexOf(t.byFeature));
  assert.ok(text.indexOf(t.byFeature) < text.indexOf(t.mostCostly));
  assert.ok(text.includes(t.nobodys) && text.includes("1.2M tokens in · 12 requests"));
});

test("what has no price says so, with its amount, and LiveKit has only minutes", async () => {
  const { t } = await texts();
  const shown = await page();
  await open(shown, t.costs);
  const row = (name: string) => shown.all("li").find((one) => one.text.startsWith(name))!.text;
  assert.equal(row(t.services.latest_speech), `${t.services.latest_speech}${t.noPrice}40 characters · 2 requests`);
  assert.ok(row(t.services.livekit).includes(t.onlyMinutes) && row(t.services.livekit).includes("9.5 minutes"));
  assert.equal(t.services.latest_speech, "Sarvam’s latest TTS model");
});

test("each day can be read without pointing, and the one pointed at is named", async () => {
  const { t } = await texts();
  const shown = await page();
  await open(shown, t.costs);
  const rows = shown.all("details").find((one) => one.text.startsWith(t.inNumbers))!;
  assert.equal(rows.text.split("₹").length - 1, 28);
  const chart = shown.all("div").find((one) => one.props.role === "img")!;
  assert.equal(chart.props["aria-label"], t.chart("₹27.00"));
  const point = (clientX: number) =>
    (chart.props.onPointerMove as (event: object) => void)({
      clientX,
      currentTarget: { getBoundingClientRect: () => ({ left: 10, width: 280 }) },
    });
  const named = () => shown.all("p").find((one) => /^\d+ December 2026: ₹/.test(one.text))!.text;
  assert.equal(named(), "28 December 2026: ₹27.00");
  for (const [x, says] of [[35, "3 December 2026: ₹2.00"], [0, "1 December 2026: ₹0.00"], [999, "28 December 2026: ₹27.00"]] as const) {
    point(x);
    await shown.settle();
    assert.equal(named(), says);
  }
});

test("before the migration costs say what is missing, and nothing used is no empty chart", async () => {
  const { t } = await texts();
  answers["GET /api/admin/costs"] = { ...costs, ready: false, since: null };
  const before = await page();
  await open(before, t.costs);
  assert.ok(before.text().includes(t.notMeasured) && !before.text().includes(t.byService));
  answers["GET /api/admin/costs"] = { ...costs, since: null, services: [], features: [], most: [] };
  const empty = await page();
  await open(empty, t.costs);
  assert.ok(empty.text().includes(t.nothingUsed));
  assert.ok(!empty.all("div").some((one) => one.props.role === "img"));
});

test("everything that the API can name has a text", async () => {
  const { t } = await texts();
  const source = readFileSync(new URL("../../backend/src/elefonto/core/prices.py", import.meta.url), "utf8");
  const named = (kind: string) =>
    [...source.split(`class ${kind}(StrEnum):`)[1].split("\n\n\n")[0].matchAll(/^    [A-Z_]+ = "(\w+)"/gm)].map(([, name]) => name);
  assert.deepEqual(Object.keys(t.services).sort(), named("Service").sort());
  assert.deepEqual(Object.keys(t.uses).sort(), named("Feature").sort());
  assert.deepEqual([...Object.keys(t.units), "seconds"].sort(), named("Unit").sort());
});

// --- the daily limit

const limited = async (now = budget) => {
  const { t } = await texts();
  answers["GET /api/admin/budget"] = now;
  const shown = await page();
  assert.ok(!sent.some(({ path }) => path === "/api/admin/budget")); // not before it is opened
  await open(shown, t.dailyLimit);
  const fold = () => shown.all("details").find((one) => one.text.startsWith(t.dailyLimit))!;
  const fill = async (everyone: string, each: string) => {
    for (const [at, value] of [everyone, each].entries()) {
      const field = shown.all("input").filter((one) => one.props.inputMode === "numeric")[at];
      (field.props.onChange as (event: object) => void)({ target: { value } });
      await shown.settle();
    }
    const form = shown.all("form").find((one) => one.text.includes(t.forEveryone))!;
    (form.props.onSubmit as (event: object) => void)({ preventDefault: () => null });
    await shown.settle();
  };
  return { t, shown, fold, fill };
};

test("two amounts are saved together, and an empty one is no limit", async () => {
  const { t, shown, fold, fill } = await limited();
  assert.ok(fold().text.includes(t.usedToday("₹27.00")) && fold().text.includes(t.noneIfEmpty));
  await fill(" ₹1,500 ", "");
  await fill("1500", "20");
  assert.deepEqual(changes(), [
    { path: "/api/admin/budget", method: "PUT", json: { everyone: 1500, each: null } },
    { path: "/api/admin/budget", method: "PUT", json: { everyone: 1500, each: 20 } },
  ]);
  assert.ok(fold().text.includes(t.saved));
  assert.ok(sent.filter(({ path }) => path === "/api/admin/log").length > 1);
  assert.ok(!shown.all("p").some((one) => one.props.role === "alert"));
});

test("what is no amount is never sent", async () => {
  const { t, fold, fill } = await limited();
  for (const wrong of ["0", "-5", "1.5", "1e3", "ten", "1000001"]) {
    for (const [everyone, each] of [[wrong, ""], ["", wrong]]) {
      await fill(everyone, each);
      assert.ok(fold().text.includes(t.wholeRupees), wrong);
    }
  }
  assert.deepEqual(changes(), []);
});

test("an amount that is used up already asks once more, the safe button first", async () => {
  const { t, shown, fill } = await limited();
  await fill("20", "5");
  assert.deepEqual(changes(), []);
  const question = asked(shown)!;
  assert.ok(question.text.startsWith(t.askLimit("₹20", "₹27.00")) && question.text.includes(t.stopsNow));
  assert.ok(question.text.indexOf(t.keep) < question.text.indexOf(t.setIt));
  await shown.press(t.keep);
  assert.deepEqual(changes(), []);
  await fill("20", "5");
  await shown.press(t.setIt);
  assert.deepEqual(changes().map(({ json }) => json), [{ everyone: 20, each: 5 }]);
});

test("the page says that a limit is an estimate, what it leaves out, and what goes on", async () => {
  const { t, fold } = await limited();
  const text = fold().text;
  assert.ok(text.includes("our own estimate, without Sarvam’s latest TTS model, copying voices, the week plan’s agent, and LiveKit, which have no price here"));
  assert.match(text, /known only after use, so a limit is always passed by a little/);
  assert.ok(text.indexOf(t.forEach) < text.indexOf(t.visitorsToo));
  assert.match(t.visitorsToo, /Visitors have no amount of their own and count only in the one for everyone/);
  assert.match(t.whatStops, /until midnight in India/);
  assert.match(t.whatGoesOn, /calls that have begun, 112 and alerts, calls between two accounts, texts, your own number, and your account/);
  assert.match(t.uncounted(""), /our own estimate\. /);
  // Whatever the API may name there has a text.
  const source = readFileSync(new URL("../../backend/src/elefonto/core/prices.py", import.meta.url), "utf8");
  assert.match(source, /def without_price/);
  assert.ok(Object.keys(t.unpriced).every((one) => one in t.services));
});

test("before its migration no amount can be typed, and a failure is said", async () => {
  const before = await limited({ ...budget, ready: false });
  assert.ok(before.fold().text.includes(before.t.noTable));
  assert.ok(!before.shown.all("input").some((one) => one.props.inputMode === "numeric"));
  sent = [];
  refused["PUT /api/admin/budget"] = [503, "x"];
  const { t, fold, fill } = await limited();
  await fill("500", "");
  assert.ok(fold().text.includes(t.failed) && !fold().text.includes(t.saved));
});

test("how much of today's amount is used stands above everything else", async () => {
  const { t } = await texts();
  assert.ok(!(await page()).text().includes("used today"));
  for (const [most, percent] of [[500, 5], [33, 81], [27, 100], [20, 135]]) {
    answers["GET /api/admin/overview"] = { numbers: { ...numbers, rupees_a_day: most } };
    const text = (await page()).text();
    const says = `₹27.00 of ₹${most} used today (${percent}%)`;
    assert.ok(text.includes(says) && text.indexOf(says) < text.indexOf(t.newWeek), says);
    assert.equal(text.includes(t.limitReached), percent >= 100);
  }
});

test("the list names who reached their amount, and the log says which amount was changed", async () => {
  const { t } = await texts();
  answers["GET /api/admin/accounts?sort=newest&page=0"] = {
    total: 2, accounts: [{ ...account, spent_today: true }, { ...account, id: 3, name: "Kiran" }],
  };
  const at = { at: "2026-12-28T12:00:00Z", by: MEERA, about: null };
  answers["GET /api/admin/log"] = [
    { ...at, what: "budget:everyone", old: "no limit", new: "500" },
    { ...at, what: "budget:each", old: "20", new: "no limit" },
  ];
  const shown = await page();
  assert.equal(shown.text().split(t.spentToday).length, 2);
  assert.ok(shown.text().includes(`${t.forEveryone}: no limit → ₹500`));
  assert.ok(shown.text().includes(`${t.forEach}: ₹20 → no limit`));
});

// --- accounts

test("an account is deactivated only after a question, an admin never, and activated again", async () => {
  const { t, changed } = await texts();
  const shown = await page();
  const labels = shown.all("button").map((one) => String(one.props["aria-label"] ?? ""));
  assert.ok(labels.includes(`${t.deactivate}: ${TARA}`) && !labels.includes(`${t.deactivate}: ${MEERA}`));
  await shown.press(t.deactivate);
  assert.deepEqual(changes(), []);
  assert.ok(asked(shown)!.text.startsWith(t.askDeactivate("Tara")) && asked(shown)!.text.includes(t.whatDeactivates));
  await shown.press(t.deactivate);
  assert.deepEqual(changes(), [
    { path: "/api/admin/accounts/2/deactivated", method: "PUT", json: { deactivated: true } },
  ]);

  const list = "GET /api/admin/accounts?sort=newest&page=0";
  answers[list] = { total: 1, accounts: [{ ...account, deactivated: true }] };
  const again = await page();
  assert.ok(again.text().includes(t.isDeactivated));
  await again.press(t.activate);
  assert.ok(asked(again)!.text.startsWith(t.askActivate("Tara")));
  await again.press(t.activate);
  assert.deepEqual(changes().at(-1)!.json, { deactivated: false });

  const line = { at: "2026-12-31T12:00:00Z", by: MEERA, what: "deactivated", about: TARA, old: "no", new: "yes" };
  assert.equal(changed(line), `Deactivated ${TARA}`);
  assert.equal(changed({ ...line, old: "yes", new: "no" }), `Activated ${TARA} again`);
  assert.equal(changed({ ...line, what: "failed:deactivated" }), t.didntGo(`Deactivated ${TARA}`));
});

const side = (id: number, name: string, email: string) => ({ id, name, email, deactivated: false });
const reported = {
  id: 5, by: side(2, "Tara", TARA), about: side(4, "Ravi", "ravi@example.test"), reason: "fraud",
  at: "2026-12-31T08:00:00Z", done: false, text: "Pay me now" as string | null, broken: false,
};
const withReports = async (...reports: object[]) => {
  answers["GET /api/admin"] = { ...overview, open_reports: 1 };
  answers["GET /api/admin/reports"] = { ready: true, reports };
  const { t } = await texts();
  const shown = await page();
  assert.ok(!sent.some(({ path }) => path === "/api/admin/reports")); // not before it is opened
  await open(shown, t.reports(1));
  return { t, shown };
};

test("a report shows both accounts, why and when, and the text only if it was sent along", async () => {
  const old = { ...reported, id: 4, done: true, text: null };
  const locked = { ...reported, id: 3, text: null, broken: true };
  const { t, shown } = await withReports(reported, { ...reported, id: 6, text: null }, locked, old);
  const rows = shown.all("li").filter((one) => one.text.includes("Ravi (ravi@example.test)"));
  assert.equal(rows.length, 4);
  assert.ok(rows.every((one) => one.text.includes(`Tara (${TARA})`) && one.text.includes(t.reasons.fraud)));
  assert.ok(rows[0].text.includes("Pay me now") && !rows[0].text.includes(t.noText));
  assert.ok(rows[1].text.includes(t.noText));
  assert.ok(rows[2].text.includes(t.brokenText) && !rows[2].text.includes(t.noText));
  assert.ok(rows[3].text.includes(t.done) && !rows[3].text.includes(t.closeReport) && !rows[3].text.includes(t.noText));
});

test("a report is closed after a question, because its text goes, and then is out of the count", async () => {
  const { t, shown } = await withReports(reported);
  await shown.press(t.closeReport);
  assert.deepEqual(changes(), []);
  assert.ok(asked(shown)!.text.includes(t.closingDeletes));
  const before = sent.filter(({ path }) => path === "/api/admin").length;
  await shown.press(t.closeReport);
  assert.deepEqual(changes(), [{ path: "/api/admin/reports/5", method: "PUT", json: { done: true } }]);
  assert.ok(sent.filter(({ path }) => path === "/api/admin").length > before);
  const { changed } = await texts();
  const line = { at: "2026-12-31T12:00:00Z", by: MEERA, what: "report:5", about: null, old: "open", new: "done" };
  assert.equal(changed(line), "Report 5: done");
});

test("whoever was reported can be deactivated right there, after a question", async () => {
  const { t, shown } = await withReports(reported);
  const button = shown.all("button").find((one) => one.props["aria-label"] === `${t.deactivate}: ravi@example.test`)!;
  (button.props.onClick as () => void)();
  await shown.settle();
  assert.deepEqual(changes(), []);
  await shown.press(t.deactivate);
  assert.deepEqual(changes()[0], { path: "/api/admin/accounts/4/deactivated", method: "PUT", json: { deactivated: true } });
});

test("without a report the page says so, and before the migration what is missing", async () => {
  const { t, shown } = await withReports();
  assert.ok(shown.text().includes(t.nobodyReported));
  answers["GET /api/admin/reports"] = { ready: false, reports: [] };
  const again = await page();
  await open(again, t.reports(1));
  assert.ok(again.text().includes(t.reportsNotReady));
});

test("accounts can be sorted and turned over, and a search is turned over too", async () => {
  const { t } = await texts();
  const all = { total: 5000, accounts: [account] };
  Object.assign(answers, {
    "GET /api/admin/accounts?sort=newest&page=0": all,
    "GET /api/admin/accounts?sort=newest&page=1": { ...all, accounts: [{ ...account, id: 9, name: "Kiran" }] },
    "GET /api/admin/accounts?sort=cost&page=0": all,
    "POST /api/admin/accounts": { total: 51, accounts: [account] },
  });
  const shown = await page();
  assert.ok(shown.text().includes(t.page(1, 100)));
  const button = (text: string) => shown.all("button").find((one) => one.text === text)!;
  assert.equal(button(t.before).props.disabled, true);
  await shown.press(t.next);
  assert.ok(shown.text().includes("Kiran") && shown.text().includes(t.page(2, 100)));
  const chosen = () => shown.all("input").filter((one) => one.props.type === "radio");
  (chosen()[2].props.onChange as () => void)();
  await shown.settle();
  assert.equal(sent.at(-1)!.path, "/api/admin/accounts?sort=cost&page=0"); // from the start again
  await type(shown, "text", "tara");
  assert.equal(chosen().length, 0);
  await shown.press(t.next);
  assert.deepEqual(sent.at(-1)!.json, { email: "tara", page: 1 });
});

test("an account is read once it is opened, and shows its last day, calls, limits and costs", async () => {
  const { t } = await texts();
  const shown = await page();
  assert.ok(!sent.some(({ path }) => path === "/api/admin/accounts/2"));
  await open(shown, "Tara");
  const fold = shown.all("details").find((one) => one.text.startsWith("Tara"))!.text;
  for (const part of [
    t.lastActive("20 December 2026"), t.costs28("₹12.50"), `${t.callsMonth}7`,
    t.reached([t.limits.letter]), t.byService, "₹300.00",
  ]) assert.ok(fold.includes(part), part);
  assert.ok(!sent.some(({ path }) => path === "/api/admin/accounts/1"));
});

test("before costs are measured the accounts are as they were", async () => {
  const { t } = await texts();
  const old = { ...account, last_used_on: null, rupees: null };
  answers["GET /api/admin/accounts?sort=newest&page=0"] = {
    total: null,
    accounts: Array.from({ length: 50 }, (_, id) => ({ ...old, id })),
  };
  refused["GET /api/admin/accounts/0"] = [409, "not_ready"];
  const shown = await page();
  assert.ok(shown.text().includes(t.first50));
  assert.ok(!shown.all("input").some((one) => one.props.type === "radio"));
  await open(shown, "Tara");
  const fold = shown.all("details").find((one) => one.text.startsWith("Tara"))!.text;
  assert.ok(fold.includes(t.notMeasured) && !fold.includes("₹"));
});

test("every daily limit has a name", async () => {
  const { t } = await texts();
  const source = readFileSync(new URL("../../backend/src/elefonto/core/limits.py", import.meta.url), "utf8");
  const kinds = source.split("class Kind(StrEnum):")[1].split("\n\n\n")[0];
  const names = [...kinds.matchAll(/^    [A-Z_]+ = "(\w+)"/gm)].map(([, name]) => name);
  assert.deepEqual(Object.keys(t.limits).sort(), names.sort());
});

test("whatever limit is reached, the user reads which one", () => {
  const source = readFileSync(new URL("../../backend/src/elefonto/core/limits.py", import.meta.url), "utf8");
  const reasons = source.split("class TooMany(StrEnum):")[1].split("\n\n\n")[0];
  const codes = [...reasons.matchAll(/^    [A-Z_]+ = "(\w+)"/gm)].map(([, code]) => code);
  assert.deepEqual(Object.keys(en.limits).sort(), codes.sort());
  assert.match(en.limits.day_limit, /ring people you’re connected with/);
  assert.doesNotMatch(en.limits.day_limit, /rupee|money|cost|₹/);
});

test("the first numbers stand above everything that can be pressed", async () => {
  const { t } = await texts();
  const shown = await page();
  const figures = shown.all("dl")[0].text;
  for (const [name, value] of [
    [t.inAll, "5,000"], [t.newWeek, "12"], [t.active28, "900"], [t.costMonth, "₹1,234.50"], [t.faultsToday, "0"],
  ]) assert.ok(figures.includes(name + value), name);
  assert.ok(shown.text().indexOf(t.newWeek) < shown.text().indexOf(t.numbers));
  answers["GET /api/admin/overview"] = { numbers: null };
  const before = await page();
  assert.ok(before.text().includes(t.notMeasured) && !before.text().includes(t.newWeek));
});

test("health says how the database is, when the clean-up ran, and which settings are there", async () => {
  const { t } = await texts();
  const shown = await page();
  assert.ok(!sent.some(({ path }) => path === "/api/admin/health"));
  await open(shown, t.health);
  const fold = () => shown.all("details").find((one) => one.text.startsWith(t.health))!.text;
  assert.ok(fold().includes(t.fast(42)) && fold().includes("28 December 2026"));
  assert.ok(fold().includes(en.numbers.faults.call) && !fold().includes(t.late));
  assert.ok(fold().includes(t.onServer(1, 2)) && fold().includes("CHATYes") && fold().includes("TELLNo"));
  answers["GET /api/admin/health"] = { ...health, database_ms: null, faults: null, clean_up_late: true };
  const other = await page();
  await open(other, t.health);
  assert.ok(other.text().includes(t.late) && other.text().includes(t.noAnswer));
});

// --- feedback

const answered = () => sent.filter(({ path, method }) => method === "PUT" && path.startsWith("/api/admin/feedback"));

test("feedback shows who wrote it only if they were told, and can be closed and answered", async () => {
  const { t } = await texts();
  const shown = await page();
  const rows = shown.all("li").filter((one) => /^(Bigger|Older)/.test(one.text));
  assert.ok(rows[0].text.includes(`Tara (${TARA})`));
  assert.ok(!rows[1].text.includes("Tara") && !rows[1].text.includes("null"));
  assert.ok(rows[1].text.includes(t.answerRead + "Thanks") && rows[1].text.includes(t.done));
  await shown.press(t.markDone);
  assert.deepEqual(answered(), [{ path: "/api/admin/feedback/7", method: "PUT", json: { done: true } }]);
  await shown.press(t.answer);
  assert.ok(shown.text().includes(t.whereTheyRead));
  const field = shown.all("textarea")[0];
  (field.props.onChange as (event: object) => void)({ target: { value: "They are bigger now" } });
  await shown.settle();
  const form = shown.all("form").find((one) => one.text.includes(t.yourAnswer))!;
  const before = sent.filter(({ path }) => path === "/api/admin/overview").length;
  (form.props.onSubmit as (event: object) => void)({ preventDefault: () => null });
  await shown.settle();
  assert.deepEqual(answered().at(-1)!.json, { done: true, reply: "They are bigger now" });
  assert.equal(shown.all("textarea").length, 0);
  // The numbers above count the open ones.
  assert.ok(sent.filter(({ path }) => path === "/api/admin/overview").length > before);
});

test("before the database can hold an answer there is no button for one", async () => {
  const { t } = await texts();
  const { id, wrote, version, language, created_at } = thought;
  answers["GET /api/feedback"] = { ready: false, written: [{ id, wrote, version, language, created_at }] };
  const shown = await page();
  assert.ok(shown.text().includes("Bigger letters"));
  for (const each of [t.answer, t.markDone]) {
    assert.ok(!shown.all("button").some((one) => one.text === each), each);
  }
});

const about = async (words: unknown = en) => {
  const { About } = await import("../components/about.tsx");
  return screen(About, {}, words);
};

test("an answer is marked in Settings until it is opened, and only what was shown counts as read", async () => {
  const shown = await about();
  const title = () => shown.all("summary")[0].text;
  assert.equal(title(), en.about.title + en.about.newAnswer);
  assert.ok(!sent.some(({ method }) => method === "POST"));
  await open(shown, en.about.title);
  assert.deepEqual(sent.filter(({ method }) => method === "POST"), [
    { path: "/api/feedback/replies/read", method: "POST", json: { up_to: "2026-12-28T09:00:00Z" } },
  ]);
  assert.equal(title(), en.about.title);
  assert.ok(shown.text().includes("Yes, soon") && shown.text().includes("Two"));
  await open(shown, en.about.title);
  assert.equal(sent.filter(({ method }) => method === "POST").length, 1);
});

test("without an answer Settings is as it was, and says who reads it before anything is sent", async () => {
  answers["GET /api/feedback/replies"] = [];
  for (const words of [en, bn]) {
    const shown = await about(words);
    assert.equal(shown.all("summary")[0].text, words.about.title);
    assert.ok(shown.text().includes(words.about.hint) && !shown.text().includes(words.about.answer));
  }
  assert.match(en.about.hint, /with your name and email address/);
  assert.match(bn.about.hint, /নাম আর ইমেল সহ/);
  for (const [file, says] of Object.entries({
    gu: "નામ અને ઇમેઇલ સાથે", hi: "नाम और ईमेल के साथ", kn: "ಹೆಸರು ಮತ್ತು ಇಮೇಲ್", ml: "പേരും ഇമെയിലും",
    mr: "नाव आणि ईमेलसह", od: "ନାଁ ଓ ଇମେଲ ସହ", pa: "ਨਾਂ ਅਤੇ ਈਮੇਲ ਨਾਲ", ta: "பெயர், ஈமெயிலோட", te: "పేరు, ఈమెయిల్‌తో",
  })) {
    const words = JSON.parse(readFileSync(new URL(`./words/more/${file}.json`, import.meta.url), "utf8"));
    assert.ok(words["about.hint"].includes(says), file);
  }
});

// --- the elephant

test("everything that the bench and the counts can name has a text", async () => {
  const { elephant: t } = await texts();
  const read = (path: string) => readFileSync(new URL(`../../backend/src/elefonto/${path}`, import.meta.url), "utf8");
  const named = (source: string, kind: string) =>
    [...source.split(`class ${kind}(StrEnum):`)[1].split(/\n\n\n|\n\n@/)[0].matchAll(/^    [A-Z_]+ = "(\w+)"/gm)].map(([, name]) => name);
  const why = read("core/why.py");
  assert.deepEqual(Object.keys(t.whyNot).sort(), named(why, "WhyNot").sort());
  assert.deepEqual(Object.keys(t.patterns).sort(), named(why, "Pattern").sort());
  assert.deepEqual(Object.keys(t.what).sort(), named(read("core/elephant.py"), "What").sort());
  assert.deepEqual(Object.keys(t.outcomes).sort(), [...OUTCOMES].sort());
  assert.deepEqual(Object.keys(t.tasks).sort(), [...TASKS, "none"].sort());
});

test("a test user is removed only after a question, and a new one's password is shown once", async () => {
  const { t } = await texts();
  const shown = await page();
  await open(shown, t.testUsers);
  assert.ok(shown.text().includes("made-up judges") && shown.text().includes(t.judgesName));
  await shown.press(t.remove);
  assert.ok(asked(shown)!.text.startsWith(t.askRemove("asha")));
  assert.equal(sent.filter(({ method }) => method === "DELETE").length, 0);
  await shown.press(t.removeIt);
  assert.deepEqual(sent.filter(({ method }) => method === "DELETE").map(({ path }) => path), ["/api/admin/test-users/3"]);

  const typed = shown.all("input").find((one) => one.props.type === "text" && one.props.maxLength === 100)!;
  (typed.props.onChange as (event: object) => void)({ target: { value: " Bela " } });
  await shown.sized(0);
  const form = shown.all("form").find((one) => one.text.includes(t.addTest))!;
  (form.props.onSubmit as (event: object) => void)({ preventDefault: () => null });
  await shown.settle();
  const made = sent.find(({ method, path }) => method === "POST" && path === "/api/admin/test-users")!;
  const { name, password } = made.json as { name: string; password: string };
  assert.equal(name, "bela");
  assert.ok(password.length >= 16);
  assert.ok(shown.text().includes(t.theirPassword(password)) && shown.text().includes(t.shownOnce));
});
