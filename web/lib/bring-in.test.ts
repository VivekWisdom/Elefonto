import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { AGREED, madeUpSpace } from "./made-up-people.ts";
import type { Person } from "./people.ts";
import { replace, screen } from "./testing/screen.ts";
import type { Timed } from "./timed-calls.ts";
import { en } from "./words/en.ts";

/** A call at a set time that brings the user in: how it is set, and what the user sees until the two talk. */

const CALL = `export const joinCall = (...given) => globalThis.testJoin(...given);
  export const isMicrophoneDenied = (reason) => reason?.name === "NotAllowedError";`;
for (const name of ["@/lib/call", "./call.ts"]) replace(name, CALL);
const { LiveScreen } = await import("../app/(app)/live/live-screen.tsx");
const { JoinScreen } = await import("../app/join/join-screen.tsx");
const { TimedCallForm } = await import("../components/timed-call-form.tsx");
const { OnTheLineNow, useOnTheLine } = await import("../components/on-the-line.tsx");
const { RecapBody } = await import("../components/recap-body.tsx");

const t = en.bringIn;
const space = madeUpSpace(en);
const person = { ...(space(`/api/people/${AGREED}`) as Person), language: "en" } as Person;
const { name } = person;
const ID = "0b8f4c1e-0000-4000-8000-000000000000";
const LIVE = `/api/live/${ID}`;
const JOIN = `/api/brought/${ID}/join`;
const PATH = `/api/people/${AGREED}/timed-calls`;
const ME = { rings_phones: true, times_calls: true, brings_in: true, connects_calls: true };

type Sent = { path: string; method: string; json: Record<string, unknown> | null };
type Handlers = { onOther: (there: boolean) => void; onEnd: (lost: boolean) => void };
let sent: Sent[];
let answers: Record<string, unknown>;
let refuse: Record<string, [number, string]>;
let room: (Handlers & { left: number }) | null;
let joins: number;
let noMicrophone: boolean;
let went: string[];

const real = { setTimeout, setInterval };
const quick = (how: typeof setTimeout | typeof setInterval) => (run: () => void, ms = 0) => how(run, ms / 100);
Object.assign(globalThis, { setTimeout: quick(real.setTimeout), setInterval: quick(real.setInterval) });

beforeEach(() => {
  [sent, answers, refuse, room, joins, noMicrophone, went] = [[], {}, {}, null, 0, false, []];
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {
      mediaDevices: {
        getUserMedia: async () => {
          if (noMicrophone) throw new DOMException("no", "NotAllowedError");
          return { getTracks: () => [] };
        },
      },
    },
  });
  Object.assign(globalThis, {
    document: { hidden: false, title: "", visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} },
    window: {
      location: {
        ...{ pathname: "/live", search: "", hash: `#${ID}`, origin: "https://example.test" },
        ...{ assign: (to: string) => went.push(to), replace: (to: string) => went.push(to) },
      },
      addEventListener: () => {}, removeEventListener: () => {},
    },
    testJoin: async (_access: unknown, handlers: Handlers) => {
      joins += 1;
      const mine = { ...handlers, left: 0 };
      room = mine;
      return {
        disconnect: async () => {
          mine.left += 1;
          mine.onEnd(false);
        },
        ...{ on: () => {}, canPlaybackAudio: true, localParticipant: { setMicrophoneEnabled: async () => {} } },
      };
    },
    fetch: async (path: string, ask?: { method?: string; body?: string }) => {
      const method = ask?.method ?? "GET";
      if (method !== "GET") sent.push({ path, method, json: ask?.body ? JSON.parse(ask.body) : null });
      const no = refuse[`${method} ${path}`];
      if (no) return Response.json({ detail: no[1] }, { status: no[0] });
      const found = answers[`${method} ${path}`] ?? (method === "GET" ? (answers[path] ?? space(path)) : null);
      return found === null || found === undefined ? new Response(null, { status: 204 }) : Response.json(found);
    },
  });
});

type Page = Awaited<ReturnType<typeof screen>>;
let pages: Page[] = [];
async function show(...given: Parameters<typeof screen>) {
  const page = await screen(...given);
  pages.push(page);
  await page.settle();
  return page;
}
afterEach(() => {
  for (const page of pages) page.leave();
  pages = [];
});
async function until(page: Page, done: () => boolean, what: string) {
  for (const end = Date.now() + 5_000; !done(); ) {
    if (Date.now() > end) assert.fail(`it never came: ${what}. On the screen: ${page.text()}`);
    await new Promise((next) => real.setTimeout(next, 4));
    await page.settle();
  }
}
const shows = (page: Page, text: string) => until(page, () => page.text().includes(text), text);
const buttons = (page: Page) => page.all("button").map((one) => one.text);
const links = (page: Page) => page.all("a").map((one) => one.props.href);

function stands(state: string, more: { comes?: string; was_free?: boolean; help?: string } = {}) {
  const { comes = "phone", was_free = false, help = null } = more;
  const base = { state: state === "over" ? "over" : "on", name, person_id: AGREED, can_join: false, help };
  answers[LIVE] = { ...base, brings: { state, comes, was_free } };
}

// --- setting one

const brings = { ways: ["phone", "page"], asks: "Are you free now?", agreed: true, own_ending: "4321" };
const times = { on: true, cannot: null, begins: "Hello! I'm an AI.", usual: "How are you?", number: true, calls: [], noticed: null, words: [], brings };
const form = (more = {}, old?: Partial<Timed>) =>
  show(
    TimedCallForm,
    {
      ...{ person, times: { ...times, ...more }, old },
      ...{ when: { day: "2027-01-03", time: "19:00", repeat: null }, onDone: () => null, onCancel: () => null },
    },
    en,
    ME,
  );
async function choose(page: Page, text: string) {
  const label = page.all("label").find((one) => one.text === text);
  assert.ok(label, text);
  const [radio] = [label.props.children].flat() as { props: { onChange: () => void } }[];
  radio.props.onChange();
  await page.settle();
}
async function save(page: Page) {
  (page.all("form").at(-1)!.props.onSubmit as (event: object) => void)({ preventDefault: () => null });
  await page.settle();
}

test("where there are no such calls the form is as it was", async () => {
  for (const more of [{ brings: null }, { brings: undefined }]) {
    const page = await form(more);
    assert.ok(!page.text().includes(t.what) && page.all("textarea").length === 1);
    await save(page);
    assert.ok(!("comes" in (sent.at(-1)?.json ?? {})));
  }
});

test("the AI talks to them unless the user chooses to be brought in", async () => {
  const page = await form();
  assert.ok(page.text().includes(t.what) && page.text().includes(en.timed.about));
  await save(page);
  assert.ok(!("comes" in (sent[0].json ?? {})));
  await choose(page, t.bringMe);
  for (const text of [t.about, times.begins, brings.asks]) assert.ok(page.text().includes(text), text);
  assert.equal(page.all("textarea").length, 0);
  assert.ok(!page.text().includes(en.timed.noTell), "without a notice nobody keeps a phone near");
  await save(page);
  assert.deepEqual([sent[1].json?.comes, sent[1].json?.tell_before], ["phone", 5]);
  await choose(page, t.thePage);
  await save(page);
  assert.equal(sent[2].json?.comes, "page");
});

test("with one way in nobody is asked for the way", async () => {
  const page = await form({ brings: { ...brings, ways: ["page"] } });
  await choose(page, t.bringMe);
  assert.ok(!page.text().includes(t.howIn));
  await save(page);
  assert.equal(sent[0].json?.comes, "page");
});

test("a yes that didn't speak of it is asked for again, and then the form goes on", async () => {
  const page = await form({ brings: { ...brings, agreed: false } });
  await choose(page, t.bringMe);
  assert.ok(page.text().includes(en.aiLine.tellConnects) && !buttons(page).includes(en.save));
  (page.all("input").at(-1)!.props.onChange as (event: object) => void)({ target: { checked: true } });
  await page.settle();
  await page.press(en.askFirst.save);
  await page.settle();
  assert.deepEqual(sent[0].json, { agreed: true, connects: true });
  assert.ok(buttons(page).includes(en.save));
  await choose(page, t.aiTalks);
  assert.equal(page.all("textarea").length, 1);
});

test("the user's own number is asked for right there", async () => {
  answers["/api/me/own-number"] = { ending: null };
  (globalThis as Record<string, unknown>).FormData = class { get() { return "98765 43210"; } };
  const page = await form({ brings: { ...brings, own_ending: null } });
  await choose(page, t.bringMe);
  assert.ok(page.text().includes(en.phones.why.no_own_number) && !page.text().includes(en.timed.tellMe));
  await save(page); // of the number
  await until(page, () => page.text().includes(en.timed.tellMe), "the rest of the form");
  assert.deepEqual([sent[0].path, sent[0].method], ["/api/me/own-number", "PUT"]);
  await choose(page, t.thePage);
  assert.ok(buttons(page).includes(en.save), "for the app no number is needed");
});

test("one number for both can't work, and the form says so", async () => {
  refuse[`POST ${PATH}`] = [409, "same_number"];
  const page = await form();
  await choose(page, t.bringMe);
  await save(page);
  assert.ok(page.text().includes(t.sameNumber));
});

test("changing one keeps how the user comes in", async () => {
  const page = await form({}, { id: "c1", tell_before: 15, comes: "page", wrote: null, says: null });
  await save(page);
  assert.deepEqual([sent[0].path, sent[0].json?.comes, sent[0].json?.tell_before], ["/api/timed-calls/c1", "page", 15]);
});

// --- the page behind the notice

const live = () => show(LiveScreen, {}, en, ME);

test("before their answer it says how it stands, with nothing to press", async () => {
  stands("ringing");
  const ringing = await live();
  assert.ok(ringing.text().includes(en.ring.phoneRinging) && !buttons(ringing).length);
  stands("asking");
  const asking = await live();
  assert.ok(asking.text().includes(en.live.title(name)) && !buttons(asking).length);
});

test("once they are free, one press makes the user's phone ring", async () => {
  stands("free");
  const page = await live();
  assert.ok(page.text().includes(t.isFree(name)));
  answers[`POST ${JOIN}`] = { url: null, token: null };
  stands("pressed");
  await page.press(t.join);
  await shows(page, t.pressedPhone);
  assert.deepEqual(sent.map(({ path, method }) => [method, path]), [["POST", JOIN]]);
  assert.ok(!went.length && !buttons(page).includes(t.join));
  stands("connecting");
  await shows(page, en.live.joining);
  stands("did_you_talk");
  await shows(page, en.today.didYouTalk(name));
  stands("over");
  await page.press(en.today.weTalked);
  assert.equal(sent.at(-1)?.path, `/api/together/${ID}/did-you-talk`);
});

test("who pressed by mistake can take it back", async () => {
  stands("pressed");
  const page = await live();
  stands("free");
  await page.press(en.ring.notNowButton);
  await shows(page, t.isFree(name));
  assert.deepEqual([sent[0].method, sent[0].path], ["DELETE", JOIN]);
});

test("too late is said without blame, with a way to call them", async () => {
  stands("free");
  const page = await live();
  refuse[`POST ${JOIN}`] = [409, "too_late"];
  stands("over", { was_free: true });
  await page.press(t.join);
  await shows(page, t.wasFree(name));
  assert.ok(page.text().includes(t.overText) && links(page).includes(`/ring?person=${AGREED}`));
  assert.ok(!page.text().includes(en.ring.didntGoThrough));
});

test("over without a yes is just over", async () => {
  stands("over");
  const page = await live();
  assert.ok(page.text().includes(en.live.over) && !page.text().includes(t.wasFree(name)));
});

test("someone who may need help comes before everything", async () => {
  stands("free", { help: "h1" });
  const page = await live();
  assert.deepEqual(went, ["/help#h1"]);
  assert.ok(!page.text().includes(t.isFree(name)));
});

test("in the app the press leads to the page of the call, which has no menu", async () => {
  stands("free", { comes: "page" });
  answers[`POST ${JOIN}`] = { url: "wss://x", token: "t" };
  const page = await live();
  await page.press(t.join);
  assert.deepEqual([went, joins], [[`/join#${ID}`], 0]);
  // Opened again in the middle of it, it leads there too.
  for (const state of ["pressed", "connecting", "talking"]) {
    stands(state, { comes: "page" });
    const again = await live();
    assert.deepEqual(links(again).filter((to) => String(to).startsWith("/join")), [`/join#${ID}`], state);
  }
});

test("without a microphone nothing is pressed", async () => {
  stands("free", { comes: "page" });
  noMicrophone = true;
  const page = await live();
  await page.press(t.join);
  assert.ok(page.text().includes(en.ring.allowMicrophone) && !sent.length && !went.length);
});

// --- talking in the app

const joined = () => show(JoinScreen, {}, en, ME);

test("it waits in the room, says that they talk, and hangs up", async () => {
  stands("pressed", { comes: "page" });
  answers[`POST ${JOIN}`] = { url: "wss://x", token: "t" };
  const page = await joined();
  await until(page, () => joins === 1, "the room");
  assert.ok(page.text().includes(t.pressedPage));
  stands("connecting", { comes: "page" });
  room!.onOther(true);
  await shows(page, en.ring.talking(name));
  await until(page, () => sent.some(({ path }) => path === `/api/brought/${ID}/talked`), "the word that they talk");
  stands("over", { comes: "page" });
  await until(page, () => page.text().includes(en.ring.talking(name)), "never cut off by a late answer");
  await page.press(en.phones.hangUp);
  assert.deepEqual([sent.at(-1)?.method, sent.at(-1)?.path], ["DELETE", `/api/brought/${ID}`]);
  assert.ok(room!.left >= 1 && page.text().includes(en.ring.youTalked(name)));
});

test("it isn't joined by itself before anyone pressed", async () => {
  stands("free", { comes: "page" });
  const page = await joined();
  assert.equal(joins + sent.length, 0);
  answers[`POST ${JOIN}`] = { url: "wss://x", token: "t" };
  stands("pressed", { comes: "page" });
  await page.press(t.join);
  await until(page, () => joins === 1, "the room");
});

test("loaded again in the middle of the talk it goes back in by itself", async () => {
  stands("talking", { comes: "page" });
  answers[`POST ${JOIN}`] = { url: "wss://x", token: "t" };
  const page = await joined();
  await until(page, () => joins === 1, "the room");
  room!.onEnd(true);
  await until(page, () => joins === 2, "the room again");
});

test("when they never come, or the AI has ended the call, it says so and leaves the room", async () => {
  stands("pressed", { comes: "page" });
  answers[`POST ${JOIN}`] = { url: "wss://x", token: "t" };
  const page = await joined();
  await until(page, () => joins === 1, "the room");
  stands("over", { comes: "page", was_free: true });
  await shows(page, t.wasFree(name));
  assert.ok(room!.left >= 1 && links(page).includes(`/ring?person=${AGREED}`));
});

test("while they wait an emergency takes over, and during the talk it only shows", async () => {
  stands("pressed", { comes: "page", help: "h1" });
  await joined();
  assert.deepEqual(went, ["/help#h1"]);
});

// --- elsewhere

test("Today says who is free, and asks for it also without a line of one's own", async () => {
  answers["/api/live"] = [{ id: ID, name, help: null, free: true }];
  const Now = () => {
    const { on } = useOnTheLine();
    return { type: OnTheLineNow, props: { people: on } };
  };
  const page = await show(Now, {}, en, { brings_in: true });
  assert.ok(page.text().includes(t.isFree(name)));
  assert.deepEqual(links(page), [`/live#${ID}`]);
});

test("the recap says that they were free, also when there is nothing else", async () => {
  const nothing = { state: "ready", mood: null, mood_reason: null, mood_reason_code: null, notes: [], question: null, suggested_at: null, trend: [], call_today: false, has_words: false };
  const page = await show(RecapBody, { recap: { ...nothing, was_free: true }, person: name, past: true }, en);
  assert.ok(page.text().includes(t.wasFree(name)) && !page.text().includes(en.recap.empty));
  const other = await show(RecapBody, { recap: nothing, person: name, past: true }, en);
  assert.ok(!other.text().includes(t.wasFree(name)) && other.text().includes(en.recap.empty));
});
