import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { madeUpMe } from "./made-up-people.ts";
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
  linked_here: true, alerts: true, join: true, only_my_people: false,
};
const second = { ...line, line: "second", shared: true, account: null, missing: ["SHARED_LINE_ON"] };
const overview = {
  ready: true,
  lines: [line, second],
  features: [
    { feature: "chat", state: "on" },
    { feature: "questions", state: "off" },
    { feature: "plan_agent", state: "not_set_up" },
  ],
};
const account = { name: "Tara", email: TARA, since: "2026-12-12T08:00:00Z", phone_access: false, is_admin: false };

beforeEach(() => {
  sent = [];
  refused = {};
  answers = {
    "GET /api/admin": overview,
    "GET /api/admin/accounts": [account, { ...account, name: "Meera", email: MEERA, is_admin: true }],
    "POST /api/admin/accounts": [account],
    "POST /api/admin/line/look": { id: 2, name: "Tara", email: TARA },
    "GET /api/admin/log": [
      { at: "2026-12-27T12:00:00Z", by: MEERA, what: "line:first", about: null, old: null, new: TARA },
    ],
    "GET /api/numbers": [],
    "GET /api/feedback": [],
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
  assert.ok(question.text.includes(t.stays) && question.text.includes(t.joinStays));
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
  assert.deepEqual(sent.find(({ method }) => method === "POST")!.json, { email: TARA });
  await shown.press(t.link);
  await type(shown, "email", TARA);
  await shown.press(t.linkYes("Tara"));
  assert.ok(!sent.some(({ path }) => /@|%40|\?/.test(path)));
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
  const folds = shown.all("summary").map((one) => one.text);
  assert.deepEqual(folds, [t.featuresOff(1), t.accounts, t.going, t.wrote, t.changes]);
  assert.ok(shown.text().indexOf(t.numbers) < shown.text().indexOf(t.accounts));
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
  for (const file of readdirSync(FOLDER)) {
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
  assert.match(settings, /\{me\.sees_numbers && <Page href="\/admin"/);
  assert.equal(madeUpMe(en).sees_numbers, false); // the tour
  const others = JSON.stringify([en, bn]);
  for (const text of [t.open, t.numbers, t.link]) assert.ok(!others.includes(text), text);
});

test("the server too answers others as for an address that doesn't exist", () => {
  const source = readFileSync(new URL("../proxy.ts", import.meta.url), "utf8");
  assert.match(source, /matcher: \["\/admin", "\/numbers"\]/);
  assert.match(source, /status !== 404\) return NextResponse\.next\(\)/);
  assert.match(source, /rewrite\(new URL\("\/no-such-page"/);
});
