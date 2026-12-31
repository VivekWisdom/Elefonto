import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";
import { loadWords, wordsIn } from "./words/index.ts";

/** Reporting a text of another account: what is said before, and what goes out. */

const CHAT = `/api/people/${AGREED}/chat`;
const REPORT = `${CHAT}/texts/a/report`;
const t = en.report;

let sent: { method: string; path: string; json: unknown }[] = [];
let status = 204;
let removed = 0;
const theirs = { kind: "text", id: "a", at: "2026-12-12T10:00:00Z", text: "Pay me now", mine: false };
const mine = { ...theirs, id: "b", text: "No", mine: true };
let entries: object[] = [];

beforeEach(() => {
  [sent, status, removed, entries] = [[], 204, 0, [theirs, mine]];
  const quiet = { addEventListener: () => {}, removeEventListener: () => {} };
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/1", search: "", origin: "https://example.test" } },
    document: { visibilityState: "visible", ...quiet },
    IntersectionObserver: class {
      observe() {}
      disconnect() {}
    },
    setInterval: () => 0,
    clearInterval: () => {},
    fetch: async (path: string, { method = "GET", body }: RequestInit = {}) => {
      sent.push({ method, path, json: body ? JSON.parse(String(body)) : null });
      if (path === REPORT) {
        return status === 204 ? new Response(null, { status }) : Response.json({ detail: "no" }, { status });
      }
      return Response.json({ entries, more: false, has_texts: true, writing: "on" });
    },
  });
});

const chat = async (me: object = {}, over: object = {}) => {
  const { ChatBelow } = await import("../components/chat.tsx");
  const person = { ...(madeUpSpace(en)(`/api/people/${AGREED}`) as object), connection: "on", cannot_ring: null, ...over };
  const props = { on: true, person, version: "", onRemoved: () => (removed += 1) };
  return screen(ChatBelow, props, en, { ...madeUpMe(en), can_report: true, ...me });
};
type Shown = Awaited<ReturnType<typeof chat>>;
const boxes = (shown: Shown, kind: string) => shown.all("input").filter((one) => one.props.type === kind);
/** Each box is in a label of its own, so the two lists have the same order. */
async function tick(shown: Shown, name: string) {
  const at = shown.all("label").findIndex((one) => one.text.includes(name));
  assert.ok(at >= 0, name);
  (shown.all("input")[at].props.onChange as (event: object) => void)({ target: { checked: true } });
  await shown.settle();
}
const reports = () => sent.filter((one) => one.path === REPORT);

test("only a text that the other one wrote can be reported, and only where the app has reports", async () => {
  const shown = await chat();
  assert.equal(shown.all("button").filter((one) => one.text === t.ask).length, 1);
  const fold = shown.all("details").find((one) => one.text.includes(t.ask))!;
  assert.ok(fold);
  assert.ok(!(await chat({ can_report: false })).all("button").some((one) => one.text === t.ask));
});

test("what the maker sees and 112 stand there before anything is sent, and the text stays at first", async () => {
  const shown = await chat();
  await shown.press(t.ask);
  const all = shown.text();
  assert.ok(all.includes(t.seen));
  assert.ok(shown.all("a").some((one) => one.props.href === "tel:112"));
  assert.ok(boxes(shown, "checkbox").every((one) => one.props.checked === false));
  assert.ok(boxes(shown, "radio").every((one) => one.props.checked === false));
  assert.equal(boxes(shown, "radio").length, 4);
  // The browser itself asks for a reason.
  assert.ok(boxes(shown, "radio").every((one) => one.props.required));
  assert.deepEqual(reports(), []);
});

test("without a tick only the reason goes out", async () => {
  const shown = await chat();
  await shown.press(t.ask);
  await tick(shown, t.threat);
  await shown.submit();
  assert.deepEqual(reports().map((one) => one.json), [{ reason: "threat", with_text: false, end: false }]);
  assert.ok(shown.text().includes(en.about.thanks));
  assert.ok(!shown.all("button").some((one) => one.text === t.send));
  assert.equal(removed, 0);
});

test("the text goes along, and the connection ends, only with their own ticks", async () => {
  const shown = await chat();
  await shown.press(t.ask);
  await tick(shown, t.fraud);
  await tick(shown, t.withText);
  await tick(shown, en.account.end);
  await shown.submit();
  assert.deepEqual(reports()[0].json, { reason: "fraud", with_text: true, end: true });
  assert.equal(removed, 1); // the page reads the person again
});

test("without a connection there is none to end, and a text that can't be opened isn't sent along", async () => {
  entries = [{ ...theirs, text: "", broken: true }];
  const shown = await chat({}, { connection: "ended" });
  await shown.press(t.ask);
  assert.equal(boxes(shown, "checkbox").length, 0);
});

test("what didn't go through is said, and can be sent again", async () => {
  const shown = await chat();
  await shown.press(t.ask);
  await tick(shown, t.other);
  status = 503;
  await shown.submit();
  assert.ok(!shown.text().includes(en.about.thanks));
  assert.ok(shown.all("p").some((one) => one.props.role === "alert" && one.text));
  status = 204;
  await shown.submit();
  assert.ok(shown.text().includes(en.about.thanks));
});

test("it can be left without sending anything", async () => {
  const shown = await chat();
  await shown.press(t.ask);
  await shown.press(en.cancel);
  assert.ok(!shown.text().includes(t.seen));
  assert.deepEqual(reports(), []);
});

test("every language says that the text goes only with the tick, and names 112", async () => {
  for (const language of ALL_LANGUAGES) {
    await loadWords(language);
    const { report } = wordsIn(language)!;
    assert.match(report.help, /\[112\]/, language);
    assert.ok(report.seen.length > 80, language);
  }
});

test("/privacy and /terms say what a report is", () => {
  const page = (name: string) => readFileSync(new URL(`../app/${name}/page.tsx`, import.meta.url), "utf8");
  assert.match(page("privacy"), /If you report a text/);
  assert.match(page("terms"), /report/i);
});
