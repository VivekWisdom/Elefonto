import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import type { Person } from "./people.ts";
import { CONNECTS, messageAboutPhone, messageAsking } from "./to-them.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";

/** The AI rings an ordinary phone only for someone who knew of it when they said yes. */

const space = madeUpSpace(en);
const person = { ...(space(`/api/people/${AGREED}`) as object), language: "en", phone_ending: "1234" } as unknown as {
  id: number; name: string; language: "en"; is_adult: boolean;
};
const RING = `/api/people/${AGREED}/phone-ring`;
type Ring = { on: boolean; asks: boolean; cannot: string | null; state: string | null };
const off: Ring = { on: false, asks: false, cannot: null, state: null };
let ring: Ring | null | "never";
let sent: string[];
let read: string[];
let refused: string | null;
const CAN = { rings_phones: true };

beforeEach(() => {
  [ring, sent, read, refused] = [off, [], [], null];
  Object.assign(globalThis, {
    window: { location: { pathname: "/people", search: "", origin: "https://example.test" } },
    fetch: async (path: string, ask?: { method?: string }) => {
      if (ask?.method === "POST") {
        sent.push(path);
        if (refused) return Response.json({ detail: refused }, { status: 409 });
        return new Response(null, { status: 204 });
      }
      read.push(path);
      if (path.endsWith("/timed-calls")) return Response.json({ on: false, calls: [], words: [], noticed: null });
      if (path !== RING) return Response.json(space(path.split("?")[0]) ?? []);
      if (ring === "never") return new Promise(() => null);
      return ring ? Response.json(ring) : Response.json({}, { status: 503 });
    },
  });
});

const says = (phone: boolean, who = person) =>
  messageAsking(who.language, who.name, who.is_adult, app.name, false, phone);

/** What the user reads to tell them, on their own screens. */
const tellThem = (language: string): string =>
  language === "en" || language === "bn"
    ? { en, bn }[language].aiLine.tell
    : JSON.parse(readFileSync(new URL(`./words/more/${language}.json`, import.meta.url), "utf8"))["aiLine.tell"];

test("the second message only adds that an AI may ring, who gets a summary and who records it", () => {
  const seen = new Set<string>();
  // The call itself no longer says that there is a summary, so this has to.
  const summary = /summary|सार|সারাংশ|சுருக்கம்|సారాంశం|ಸಾರಾಂಶ|ചുരുക്കം|સાર|ਸਾਰ|ସାରାଂଶ/;
  for (const language of ALL_LANGUAGES) {
    const [links, both] = [false, true].map((phone) => messageAsking(language, "Mammi", true, app.name, false, phone));
    assert.equal(messageAsking(language, "Mammi", true, app.name), links);
    assert.doesNotMatch(links, /Sarvam/, language);
    let from = 0;
    while (links[from] === both[from]) from++;
    const more = both.length - links.length;
    assert.equal(both.slice(0, from) + both.slice(from + more), links, language);
    assert.match(both.slice(from - 1, from + more + 1), /AI[^]*Sarvam/, language);
    assert.match(both.slice(from, from + more), summary, language);
    assert.match(tellThem(language), new RegExp(`${summary.source}[^]*Sarvam|Sarvam[^]*${summary.source}`), language);
    assert.ok(more <= 190, `${language}: ${more}`);
    seen.add(both.slice(from, from + more));
    // Nobody under 18 is rung this way, so they are asked for nothing new.
    const minor = [false, true].map((phone) => messageAsking(language, "Mammi", false, app.name, false, phone));
    assert.equal(minor[0], minor[1]);
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

const ask = async (props = {}, me: unknown = CAN) => {
  const { AskFirst } = await import("../components/ask-first.tsx");
  return screen(AskFirst, { person, onDone: () => null, ...props }, en, me);
};
type Page = Awaited<ReturnType<typeof ask>>;
async function agree(shown: Page) {
  (shown.all("input")[0].props.onChange as (event: object) => void)({ target: { checked: true } });
  await shown.settle();
  await shown.press(en.askFirst.save);
}

test("whoever can't have a phone rung sends the message as it was, for the yes as it was", async () => {
  for (const each of [off, null]) { // also when the server doesn't say
    ring = each;
    const shown = await ask();
    assert.ok(shown.text().includes(says(false)) && !shown.text().includes("Sarvam"));
    await agree(shown);
    assert.equal(sent.pop(), `/api/people/${AGREED}/consent`);
  }
});

test("whoever can sends the other one, and only that yes counts for their phone", async () => {
  ring = { ...off, on: true, asks: true, cannot: "no_consent" };
  const shown = await ask();
  assert.ok(shown.text().includes(says(true)) && shown.text().includes(en.aiLine.tell));
  await agree(shown);
  assert.deepEqual(sent, [`${RING}/yes`]);
});

test("until the server has answered no message can be copied and no yes saved", async () => {
  ring = "never";
  const shown = await ask();
  assert.ok(!shown.text().includes(says(false)) && !shown.text().includes(says(true)));
  const save = shown.all("button").find((one) => one.text === en.askFirst.save);
  assert.equal(shown.all("button").length, 1);
  assert.equal(save?.props.disabled, true);
});

test("while the AI rings no phones for the user, nothing is asked about it", async () => {
  ring = "never"; // if it were asked, nothing would show
  for (const me of [{ rings_phones: false }, null]) { // also when the server doesn't say whose space it is
    const shown = await ask({}, me);
    assert.ok(shown.text().includes(says(false)));
    await agree(shown);
    assert.equal(sent.pop(), `/api/people/${AGREED}/consent`);
  }
  assert.ok(!read.includes(RING));
  // And as long as nobody knows, no message is there that could be the wrong one.
  const early = await ask({}, "not known yet");
  assert.ok(!early.text().includes(says(false)) && !read.includes(RING));
  assert.equal(early.all("button").find((one) => one.text === en.askFirst.save)?.props.disabled, true);
});

test("an answer from before an edit is never used", async () => {
  ring = { ...off, on: true, asks: true };
  const { AskFirst } = await import("../components/ask-first.tsx");
  const { useState } = (await import("react")) as unknown as { useState: (first: boolean) => [boolean, (to: boolean) => void] };
  // The same question stays on the page while the person turns out to be under 18.
  function Page() {
    const [adult, setAdult] = useState(true);
    const edit = { type: "button", props: { onClick: () => setAdult(false), children: "edit" } };
    return [edit, { type: AskFirst, props: { person: { ...person, is_adult: adult }, onDone: () => null } }];
  }
  const shown = await screen(Page, {}, en, CAN);
  assert.ok(shown.text().includes(says(true)));
  await shown.press("edit");
  assert.ok(shown.text().includes(says(false, { ...person, is_adult: false })) && !shown.text().includes("Sarvam"));
  await agree(shown);
  assert.deepEqual(sent, [`/api/people/${AGREED}/consent`]);
  // Another language can change the server's answer, so there everything starts again.
  const page = readFileSync(new URL("../app/(app)/people/[id]/person-screen.tsx", import.meta.url), "utf8");
  assert.match(page, /const who = `\$\{person\.language\} \$\{person\.is_adult\}`;/);
  assert.equal(page.match(/<AskFirst\s/g)?.length, page.match(/<AskFirst\s+key=\{who\}/g)?.length);
  assert.match(page, /<AiCalls\s+key=\{`\$\{who\} [^`]*\$\{person\.connection\}/);
});

test("a yes after a stop we heard was to calls, and says nothing about their phone", async () => {
  ring = { ...off, on: true, asks: true };
  await agree(await ask({ again: true }));
  assert.deepEqual(sent, [`/api/people/${AGREED}/consent`]);
});

const fold = async (now: Partial<Ring>, me: unknown = CAN, who: object = person) => {
  const { AiCalls } = await import("../app/(app)/people/[id]/ai-calls.tsx");
  ring = { ...off, on: true, asks: true, number: true, ...now } as Ring;
  const shown = await screen(AiCalls, { person: who, onChange: () => null }, en, me);
  await shown.settle();
  return shown;
};

test("before they know of it, the page asks for that yes instead of a number", async () => {
  const shown = await fold({ cannot: "not_told" });
  assert.ok(shown.text().includes(en.aiLine.not_told) && shown.text().includes(says(true)));
  assert.ok(!shown.text().includes(en.askFirst.adult) && !shown.text().includes(en.aiLine.ringNow));
  await agree(shown);
  assert.deepEqual(sent, [`${RING}/yes`]);
});

test("after a call that nobody could check it asks to ask them, and never says they said stop", async () => {
  for (const state of [null, "unknown", "connected"]) {
    sent = [];
    const shown = await fold({ cannot: "not_checked", state });
    assert.ok(shown.text().includes(en.aiLine.not_checked) && !shown.text().includes(en.aiLine.ringNow));
    assert.doesNotMatch(shown.text(), /stop/i);
    assert.equal(shown.all("details")[0].props.open, true);
    await agree(shown);
    assert.deepEqual(sent, [`${RING}/yes`]);
  }
});

test("a try that was today is shown before anything is asked, and a ready person gets the form", async () => {
  const tried = await fold({ cannot: "not_told", state: "busy" });
  assert.ok(tried.text().includes(en.aiLine.busy) && !tried.text().includes(en.aiLine.not_told));
  assert.ok((await fold({})).text().includes(en.aiLine.ringNow));
  assert.equal((await fold({ cannot: "stopped" })).text(), "");
  read = [];
  assert.equal((await fold({}, { rings_phones: false })).text(), ""); // and that isn't even asked
  assert.ok(!read.includes(RING));
});

test("before their yes it says why they can't be rung this way, instead of hiding it", async () => {
  const noYes = await fold({ cannot: "no_consent" });
  assert.ok(noYes.text().includes(en.whyNot.no_consent) && !noYes.text().includes(en.aiLine.ringNow));
});

test("someone with an account is asked only about their ordinary phone", async () => {
  const theirs = { ...person, connection: "on" } as unknown as Person;
  const shown = await fold({ cannot: "not_told", asks: false }, CAN, theirs);
  assert.ok(shown.text().includes(messageAboutPhone("en", person.name, app.name)) && !shown.text().includes(says(true)));
  assert.ok(shown.text().includes(en.aiLine.tellAccount)); // also for whoever never opens the message
  assert.ok(!(await fold({ cannot: "not_told" })).text().includes(en.aiLine.tellAccount));
  await agree(shown);
  assert.deepEqual(sent, [`${RING}/yes`]);
});

test("that message says what the longer one says of such calls, and that a stop ends the connection", () => {
  const seen = new Set<string>();
  for (const language of ALL_LANGUAGES) {
    const text = messageAboutPhone(language, "Mammi", app.name);
    const [links, both] = [false, true].map((phone) => messageAsking(language, "Mammi", true, app.name, false, phone));
    let from = 0;
    while (links[from] === both[from]) from++;
    const more = both.slice(from, from + both.length - links.length).trim();
    assert.ok(text.includes(more), language);
    assert.match(text, /Mammi[^]*AI[^]*Sarvam[^]*AI/, language);
    assert.ok(text.length < both.length, language);
    seen.add(text);
  }
  assert.equal(seen.size, ALL_LANGUAGES.length);
});

test("that their phone is silent now shows only after a press", async () => {
  const shown = await fold({});
  assert.ok(!shown.text().includes(en.account.silent(person.name)));
  refused = "silent";
  await shown.press(en.aiLine.ringNow);
  await shown.settle();
  assert.deepEqual(sent, [RING]);
  assert.ok(shown.text().includes(en.account.silent(person.name)));
});

test("if no minutes are left, a press says so", async () => {
  [ring, refused] = [{ on: true, asks: true, cannot: null, state: null, number: true } as Ring, "no_minutes"];
  const { RingNow } = await import("../app/(app)/people/[id]/ring-now.tsx");
  const page = await screen(RingNow, { person, onDone: () => {} }, en, CAN);
  await page.press(en.aiLine.ringNow);
  assert.ok(page.text().includes(en.phones.why.no_minutes));
  refused = "too_many_calls";
  await page.press(en.aiLine.ringNow);
  page.leave();
  assert.ok(page.text().includes(en.limits.busy));
});

test("where an AI connects the two, the message says so and the yes is saved with that", async () => {
  const { AskFirst } = await import("../components/ask-first.tsx");
  const asked: object[] = [];
  const plain = globalThis.fetch;
  globalThis.fetch = (async (path: string, ask?: { method?: string; body?: string }) => {
    if (ask?.method === "POST") asked.push(JSON.parse(ask.body ?? "{}"));
    return plain(path, ask);
  }) as typeof fetch;
  for (const connects_calls of [true, false]) {
    const shown = await screen(AskFirst, { person, forPhone: true, onDone: () => {} }, en, { ...CAN, connects_calls });
    assert.equal(shown.text().includes(CONNECTS.en), connects_calls);
    assert.equal(shown.text().includes(en.aiLine.tellConnects), connects_calls);
    (shown.all("input")[0].props.onChange as (event: object) => void)({ target: { checked: true } });
    await shown.settle();
    await shown.press(en.askFirst.save);
    shown.leave();
    assert.deepEqual(asked.at(-1), { agreed: true, connects: connects_calls });
  }
});
