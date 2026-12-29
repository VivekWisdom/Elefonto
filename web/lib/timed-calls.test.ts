import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import type { Person } from "./people.ts";
import { ringsOn, type Timed, whyNone, whyNotSet } from "./timed-calls.ts";
import { messageAboutPhone, messageAsking } from "./to-them.ts";
import { en } from "./words/en.ts";

/** Calls that the AI makes by itself: their yes comes first, and the user reads every word before. */

const space = madeUpSpace(en);
const person = { ...(space(`/api/people/${AGREED}`) as Person), language: "en" } as Person;
const PATH = `/api/people/${AGREED}/timed-calls`;
const ME = { rings_phones: true, times_calls: true };
const call: Timed = {
  id: "c1", person_id: AGREED, date: "2027-01-03", time: "19:00", repeat: "weekly", tell_before: 5,
  next_at: "2027-01-03T13:30:00Z", phone_ending: "1234", wrote: null, says: "How are you?", result: null, result_at: null,
};
const none = { on: true, cannot: null, begins: "Hello! I'm an AI.", usual: "How are you?", calls: [], noticed: null, words: [] };
let times: object;
let sent: { path: string; method: string; json: Record<string, unknown> | null }[];
let answers: Record<string, [number, object]>;

beforeEach(() => {
  [times, sent, answers] = [none, [], {}];
  Object.assign(globalThis, {
    window: { location: { pathname: "/people", search: "", origin: "https://example.test" } },
    FormData: class { get() { return "98765 43210"; } },
    fetch: async (path: string, ask?: { method?: string; body?: string }) => {
      if (ask?.method && ask.method !== "GET") {
        sent.push({ path, method: ask.method, json: ask.body ? JSON.parse(ask.body) : null });
        const [status, body] = answers[path] ?? [204, null];
        return new Response(body ? JSON.stringify(body) : null, { status });
      }
      if (path === PATH) return Response.json(times);
      return Response.json(space(path.split("?")[0]) ?? { asks: true });
    },
  });
});

const form = async (more = {}) => {
  const { TimedCallForm } = await import("../components/timed-call-form.tsx");
  const when = { day: "2027-01-03", time: "19:00", repeat: null };
  return screen(TimedCallForm, { person, times: none, when, onDone: () => null, onCancel: () => null, ...more }, en, ME);
};
type Page = Awaited<ReturnType<typeof form>>;
async function type(shown: Page, text: string) {
  (shown.all("textarea")[0].props.onChange as (event: object) => void)({ target: { value: text } });
  await shown.settle();
}
async function save(shown: Page) {
  (shown.all("form")[0].props.onSubmit as (event: object) => void)({ preventDefault: () => null, currentTarget: {} });
  await shown.settle();
}

test("with nothing typed it asks the usual question, and says so", async () => {
  const shown = await form();
  assert.ok(shown.text().includes(en.timed.usual("How are you?")));
  await save(shown);
  const [{ path, method, json }] = sent;
  assert.deepEqual([path, method], [PATH, "POST"]);
  assert.ok(json && !("says" in json) && json.tell_before === 5 && json.phone === "98765 43210");
});

test("what was typed is set only once the user has read what will be said", async () => {
  const shown = await form();
  await type(shown, "Did the parcel come?");
  await save(shown);
  assert.equal(sent.length, 0);
  assert.ok(shown.text().includes(en.timed.approve));
  answers[`${PATH}/write`] = [200, { says: "Rohan asks if the parcel came.", back: "रोहन ने पूछा", approval: "seal" }];
  await shown.press(en.timed.better);
  await shown.settle();
  for (const text of [none.begins, "Rohan asks if the parcel came.", "रोहन ने पूछा", en.timed.check]) {
    assert.ok(shown.text().includes(text), text);
  }
  await save(shown);
  const json = sent.at(-1)?.json;
  assert.deepEqual([json?.wrote, json?.says, json?.approval], ["Did the parcel come?", "Rohan asks if the parcel came.", "seal"]);
  // One more letter, and it has to be read again.
  await type(shown, "Did the parcels come?");
  assert.ok(!shown.text().includes("Rohan asks"));
  const before = sent.length;
  await save(shown);
  assert.equal(sent.length, before);
});

test("a refused text says why", async () => {
  const shown = await form();
  await type(shown, "Send me money");
  answers[`${PATH}/write`] = [422, { detail: "money" }];
  await shown.press(en.timed.own);
  await shown.settle();
  assert.ok(shown.text().includes(en.timed.money));
});

test("where a verb would show it, the user is asked once whether a man or a woman speaks", async () => {
  const shown = await form();
  await type(shown, "I land on Sunday");
  answers[`${PATH}/write`] = [422, { detail: "who_speaks" }];
  await shown.press(en.timed.better);
  await shown.settle();
  assert.ok(shown.text().includes(en.speaks.title) && !shown.text().includes(en.timed.not_written));
  answers[`${PATH}/write`] = [200, { says: "Rohan lands on Sunday.", back: null, approval: "seal" }];
  await shown.press(en.speaks.man);
  await shown.settle();
  assert.deepEqual(sent.slice(-2).map(({ path }) => path), ["/api/me", `${PATH}/write`]);
  assert.deepEqual(sent.at(-2)?.json, { speaks_as: "man" });
  assert.ok(shown.text().includes("Rohan lands on Sunday."));
});

test("without their yes to this there is only the message that asks for it", async () => {
  times = { ...none, cannot: "not_told" };
  const { NewTimedCall } = await import("../components/timed-call-new.tsx");
  const when = { day: "", time: "", repeat: null };
  const shown = await screen(NewTimedCall, { person, when, onDone: () => null, onCancel: () => null }, en, ME);
  await shown.settle();
  const says = messageAsking("en", person.name, true, app.name, false, true, true);
  assert.ok(shown.text().includes(says) && shown.text().includes(en.timed.tell) && !shown.all("textarea").length);
  (shown.all("input")[0].props.onChange as (event: object) => void)({ target: { checked: true } });
  await shown.settle();
  await shown.press(en.askFirst.save);
  assert.equal(sent.at(-1)?.path, `${PATH}/yes`);
});

test("the message says all of it in every language: by itself, written down, read by an AI, how they are", () => {
  for (const language of ALL_LANGUAGES) {
    const [press, both] = [false, true].map((timed) => messageAsking(language, "Mammi", true, app.name, false, true, timed));
    const account = messageAboutPhone(language, "Mammi", app.name, true);
    let from = 0;
    while (press[from] === both[from]) from++;
    const more = both.slice(from, from + both.length - press.length);
    assert.match(more, /AI/, language);
    assert.ok(more.length > 120 && more.length <= 330, `${language}: ${more.length}`);
    assert.ok(account.includes(more.trim().slice(5, -5)), language);
    // Nobody under 18 is rung, so they are asked for nothing new.
    const minor = [false, true].map((timed) => messageAsking(language, "Mammi", false, app.name, false, timed, timed));
    assert.equal(minor[0], minor[1]);
  }
});

const section = async (me: unknown = ME, who: object = person) => {
  const { TimedCalls } = await import("../app/(app)/people/[id]/timed-calls.tsx");
  const shown = await screen(TimedCalls, { person: who }, en, me);
  await shown.settle();
  return shown;
};

test("the next call can be skipped in one press, or made by the user", async () => {
  times = { ...none, calls: [call] };
  const shown = await section();
  await shown.press(en.timed.skip);
  assert.equal(sent[0].path, "/api/timed-calls/c1/skip");
  await shown.settle();
  await shown.press(en.timed.myself);
  assert.equal(sent[1].path, "/api/timed-calls/c1/skip");
});

test("where it is off nothing shows, but what was kept can still be deleted", async () => {
  times = { ...none, on: false };
  assert.equal((await section()).text(), "");
  assert.equal((await section(ME, { ...person, is_practice: true })).text(), "");
  times = { ...none, on: false, words: [{ call_id: "x", made_at: "2027-01-03T13:30:00Z" }] };
  const shown = await section();
  assert.ok(shown.text().includes(en.timed.forget) && !shown.text().includes(en.timed.set));
});

test("the hours that someone chose are never the reason we give", () => {
  assert.equal(whyNone("outside_hours", en), null);
  assert.equal(whyNotSet("outside_hours", en), null);
  assert.equal(whyNotSet("constructor", en), null);
  assert.doesNotMatch(en.timed.not_rung, /hour|sleep|silent/i);
});

test("it shows on the days it rings", () => {
  const zone = "Asia/Kolkata";
  const on = (repeat: Timed["repeat"], day: string) => ringsOn({ ...call, repeat }, day, zone);
  assert.deepEqual([on(null, "2027-01-03"), on(null, "2027-01-10")], [true, false]);
  assert.deepEqual([on("weekly", "2027-01-10"), on("weekly", "2027-01-11"), on("weekly", "2026-12-27")], [true, false, false]);
  assert.ok(on("daily", "2027-01-04"));
  assert.equal(ringsOn({ ...call, next_at: null }, "2027-01-03", zone), false);
});
