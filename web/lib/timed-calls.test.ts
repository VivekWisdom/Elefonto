import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import type { Person } from "./people.ts";
import { dateText } from "./times.ts";
import { rangOn, ringsOn, soon, type Timed, whyNone, whyNotSet } from "./timed-calls.ts";
import { messageAboutPhone, messageAsking } from "./to-them.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";
import { fromFlat } from "./words/flat.ts";
import { localeOf } from "./words/index.ts";

/** Calls that the AI makes by itself: their yes comes first, and the user reads every word before. */

const space = madeUpSpace(en);
const person = { ...(space(`/api/people/${AGREED}`) as Person), language: "en", phone_ending: "1234" } as Person;
const PATH = `/api/people/${AGREED}/timed-calls`;
const ME = { rings_phones: true, times_calls: true };
const call: Timed = {
  id: "c1", person_id: AGREED, name: "Kamla", date: "2027-01-03", time: "19:00", repeat: "weekly", tell_before: 5,
  next_at: "2027-01-03T13:30:00Z", phone_ending: "1234", wrote: null, says: "How are you?", result: null, result_at: null,
};
const none = { on: true, cannot: null, begins: "Hello! I'm an AI.", usual: "How are you?", number: true, calls: [], noticed: null, words: [] };
const RING = `/api/people/${AGREED}/phone-ring`;
const ready = { on: true, asks: true, cannot: null, state: null, number: true };
let times: object;
let ring: object;
let ahead: Timed[];
let sent: { path: string; method: string; json: Record<string, unknown> | null }[];
let answers: Record<string, [number, object]>;

beforeEach(() => {
  [times, ring, ahead, sent, answers] = [none, ready, [], [], {}];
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
      if (path === RING) return Response.json(ring);
      if (path === "/api/timed-calls") return Response.json(ahead);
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
  assert.ok(json && !("says" in json) && json.tell_before === 5 && !("phone" in json));
  assert.ok(!shown.all("input").some((one) => one.props.type === "tel")); // typed once, elsewhere
});

test("a day without room is said plainly, with one that has room", async () => {
  answers[PATH] = [409, { detail: { why: "day_full", free: "2027-01-04" } }];
  const shown = await form();
  await save(shown);
  assert.ok(shown.text().includes("Monday, 4 January"));
  assert.ok(!shown.text().includes(en.didntSave));
  const file = (language: string) => JSON.parse(readFileSync(new URL(`./words/more/${language}.json`, import.meta.url), "utf8"));
  const rest = ALL_LANGUAGES.filter((language) => language !== "en" && language !== "bn");
  for (const words of [en, bn, ...rest.map((language) => fromFlat(file(language), language, localeOf(language)))]) {
    const [free, none] = ["2027-01-04", null].map((day) => whyNotSet({ why: "day_full", free: day }, words));
    assert.ok(free?.includes(dateText("2027-01-04", words)) && none && !none.includes("{0}") && none !== free);
  }
});

test("what was typed is set only once the user has read what will be said", async () => {
  const shown = await form();
  await type(shown, "Did the parcel come?");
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
  await save(shown);
  assert.deepEqual([sent.at(-1)?.path, sent.at(-1)?.json?.better], [`${PATH}/write`, false]);
  assert.ok(shown.text().includes(en.timed.check));
});

test("Save checks the words by itself, and sets them at once only if they are heard just as typed", async () => {
  const shown = await form();
  await type(shown, "Did the parcel come?");
  answers[`${PATH}/write`] = [200, { says: "Did the parcel come?", back: null, approval: "seal" }];
  await save(shown);
  assert.deepEqual(sent.map(({ path }) => path), [`${PATH}/write`, PATH]);
  assert.deepEqual([sent[0].json?.better, sent[1].json?.approval], [false, "seal"]);
  // Checked too long ago: the next press checks again, and nobody has to find a button for it.
  answers[PATH] = [409, { detail: "approve_again" }];
  await save(shown);
  assert.ok(shown.text().includes(en.timed.approve));
  sent = [];
  await save(shown);
  assert.equal(sent[0].path, `${PATH}/write`);
});

test("a refused text says why", async () => {
  const shown = await form();
  await type(shown, "Send me money");
  answers[`${PATH}/write`] = [422, { detail: "money" }];
  await save(shown);
  assert.equal(sent.length, 1); // nothing was set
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
  const { AiCalls } = await import("../app/(app)/people/[id]/ai-calls.tsx");
  const shown = await screen(AiCalls, { person: who, onChange: () => null }, en, me);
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

test("now or at a set time is one place, and neither asks for a number that is kept", async () => {
  const shown = await section();
  const radios = shown.all("input");
  assert.equal(radios.length, 2);
  assert.ok(shown.text().includes(en.aiLine.now) && shown.text().includes(en.aiLine.later));
  await shown.press(en.aiLine.ringNow);
  assert.deepEqual([sent[0].path, sent[0].json], [RING, { confirmed: false }]);
  (radios[1].props.onChange as () => void)();
  await shown.settle();
  assert.ok(shown.text().includes(en.timed.says) && !shown.text().includes(en.aiLine.ringNow));
  assert.ok(!shown.all("input").some((one) => one.props.type === "tel"));
});

test("without a kept number it is asked for once, for both", async () => {
  ring = { ...ready, number: false };
  times = { ...none, number: false };
  const shown = await section();
  assert.equal(shown.all("input").filter((one) => one.props.type === "tel").length, 1);
  assert.ok(shown.text().includes(en.aiLine.ringKept) && !shown.text().includes(en.aiLine.ringNow));
  assert.ok(!shown.text().includes(en.line.ending("1234"))); // only a scramble of it is there
  await save(shown);
  assert.deepEqual([sent[0].path, sent[0].json], [`/api/people/${AGREED}`, { phone: "98765 43210" }]);
});

test("they ring the user and the AI rings them: one place, and one number", async () => {
  const shown = await section({ ...ME, has_line: true });
  const text = shown.text();
  for (const each of [en.aiLine.calls, en.line.ending("1234"), en.line.title, en.aiLine.ringTitle]) {
    assert.equal(text.split(each).length, 2, each);
  }
  // Nobody's phone may be rung for this user: then only what the number is for without that.
  [ring, times] = [{ ...ready, on: false }, { ...none, on: false }];
  const only = (await section({ has_line: true })).text();
  assert.ok(only.includes(en.line.about) && !only.includes(en.aiLine.ringTitle));
});

test("in the calendar a call by the AI is marked as one, before and after", async () => {
  const over = { ...call, next_at: null, result: "connected", result_at: "2027-01-03T13:35:00Z" } as Timed;
  assert.deepEqual([rangOn(over, "2027-01-03"), rangOn(over, "2027-01-04")], [true, false]);
  assert.equal(rangOn({ ...over, result: "skipped" }, "2027-01-03"), false);
  const { AiCard } = await import("../app/(app)/calendar/cards.tsx");
  const ahead = (await screen(AiCard, { call, name: "Kamla" }, en, ME)).text();
  assert.ok(ahead.includes(en.timed.rings) && ahead.includes("7 PM"));
  const gone = (await screen(AiCard, { call: over, name: "Kamla", over: true }, en, ME)).text();
  assert.ok(gone.includes(en.timed.rings) && gone.includes(en.timed.connected));
});

test("once today's call was made, only a time can still be set", async () => {
  ring = { ...ready, state: "connected" };
  const shown = await section();
  assert.ok(shown.text().includes(en.aiLine.connected) && !shown.text().includes(en.aiLine.ringNow));
  await shown.press(en.timed.set);
  await shown.settle();
  assert.ok(shown.text().includes(en.timed.says));
});

test("Today shows the calls of the next three days, and one press skips one", async () => {
  const inDays = (days: number) => ({ ...call, id: `d${days}`, next_at: new Date(Date.now() + days * 86_400_000).toISOString() });
  ahead = [inDays(0), inDays(3), inDays(5), { ...call, id: "over", next_at: null }];
  assert.deepEqual(soon(ahead).map(({ id }) => id), ["d0", "d3"]);
  const { AiCallsSoon } = await import("../components/ai-calls-soon.tsx");
  const shown = await screen(AiCallsSoon, {}, en, ME);
  await shown.settle();
  assert.equal(shown.all("li").length, 2);
  assert.ok(shown.text().includes("Kamla"));
  await shown.press(en.timed.skip);
  assert.equal(sent[0].path, "/api/timed-calls/d0/skip");
  const off = await screen(AiCallsSoon, {}, en, { times_calls: false });
  assert.equal(off.text(), "");
});

test("where it is off nothing shows, but what was kept can still be deleted", async () => {
  times = { ...none, on: false };
  ring = { on: false, asks: false, cannot: null, state: null, number: false };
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
