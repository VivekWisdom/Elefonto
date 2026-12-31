import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import type { Person } from "./people.ts";
import { replace, screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** A call by link is found again after a reload or in another tab, and the page says while it is in front. */

const CALL = `export const joinCall = (...given) => globalThis.testJoin(...given);
  export const isMicrophoneDenied = (reason) => reason?.name === "NotAllowedError";
  export const talkWithoutAi = async () => {};`;
for (const name of ["@/lib/call", "./call.ts"]) replace(name, CALL);
const { RingScreen } = await import("../app/ring/ring-screen.tsx");
const { LiveScreen } = await import("../app/(app)/live/live-screen.tsx");

const space = madeUpSpace(en);
const person = { ...(space(`/api/people/${AGREED}`) as Person), language: "en", suits_now: true } as Person;
const { id, name } = person;
const CALL_ID = "0b8f4c1e-0000-4000-8000-000000000000";
const AT = `/api/calls/${CALL_ID}`;
const ME = { ...madeUpMe(en), rings_phones: false, tells_free: true };

type Handlers = { onEnd: (lost: boolean) => void };
let answers: Record<string, unknown>;
let refuse: Record<string, number>;
let sent: [string, string, string | undefined][];
let went: string[];
let place: { hash: string; search: string };
let room: Handlers | null;
let noMicrophone: boolean;
let inFront: boolean;

const real = { setTimeout, setInterval };
const quick = (how: typeof setTimeout | typeof setInterval) => (run: () => void, ms = 0) => how(run, ms / 100);
Object.assign(globalThis, { setTimeout: quick(real.setTimeout), setInterval: quick(real.setInterval) });

beforeEach(() => {
  [refuse, sent, went, room, noMicrophone, inFront] = [{}, [], [], null, false, true];
  answers = { "/api/people": [person], "/api/me": ME };
  place = { hash: "", search: `?person=${id}` };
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
  const nothing = { addEventListener: () => {}, removeEventListener: () => {} };
  Object.assign(globalThis, {
    document: { title: "", ...nothing, get visibilityState() { return inFront ? "visible" : "hidden"; }, hasFocus: () => inFront },
    sessionStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    window: {
      ...nothing,
      scrollTo: () => {},
      history: {
        replaceState: (_: unknown, __: string, to: string) => {
          place.hash = to.includes("#") ? to.slice(to.indexOf("#")) : "";
        },
      },
      get location() {
        const { hash, search } = place;
        const href = `https://example.test/ring${search}${hash}`;
        return { pathname: "/ring", href, hash, search, replace: (to: string) => went.push(to) };
      },
    },
    testJoin: async (_access: unknown, handlers: Handlers) => {
      room = handlers;
      return { disconnect: async () => handlers.onEnd(false) };
    },
    fetch: async (path: string, ask?: { method?: string; headers?: HeadersInit }) => {
      const method = ask?.method ?? "GET";
      const key = new Headers(ask?.headers).get("X-Host-Key") ?? undefined;
      sent.push([method, path, key]);
      const no = refuse[`${method} ${path}`];
      if (no) return Response.json({ detail: "no" }, { status: no });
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
const times = (method: string, path: string) => sent.filter(([how, to]) => how === method && to === path).length;
const ring = (more: object = {}) =>
  show(RingScreen, { personId: String(id), inSetup: false, byLink: true, way: "recorded", ...more }, en, ME, "/ring");

/** How the call stands, for whoever asks with its key or as its owner. */
function stands(state: string, outcome: string | null = null, more: object = {}) {
  const status = { state, outcome, ...more };
  answers[AT] = status;
  answers[`${AT}/mine`] = { id: CALL_ID, host_key: "k", person: name, person_id: id, language: "en", status };
}

test("the address keeps the call, and never its key", async () => {
  answers["POST /api/calls"] = { id: CALL_ID, host_key: "k3y", person: name, language: "en", rings: false };
  stands("waiting");
  const page = await ring();
  await page.press(en.ring.makeLink);
  assert.equal(place.hash, `#${CALL_ID}`);
  assert.ok(!sent.some(([, path]) => path.includes("k3y")));
});

test("after a reload the call goes on, and the user can still join", async () => {
  place.hash = `#${CALL_ID}`;
  stands("companion");
  const page = await ring();
  await shows(page, en.ring.withAi(name));
  answers[`POST ${AT}/join`] = { url: "wss://example.test", token: "t" };
  await page.press(en.ring.join);
  await until(page, () => room !== null, "the room");
  assert.deepEqual(sent.find(([how, to]) => how === "POST" && to === `${AT}/join`)?.[2], "k");
  await until(page, () => buttons(page).includes(en.ring.leave), "the button to leave");
});

test("the page behind the notice knows nobody but the call, also for someone who is rung in the app", async () => {
  place = { hash: `#${CALL_ID}`, search: "" };
  answers["/api/people"] = [{ ...person, connection: "on" }];
  stands("checking_me", null, { seconds_left: 20 });
  const page = await ring({ personId: null, byLink: false });
  await shows(page, en.ring.free(name));
  assert.ok(buttons(page).includes(en.ring.join) && buttons(page).includes(en.ring.notNowButton));
  assert.deepEqual(page.went, []);
});

test("without the microphone nobody is told that the user is coming", async () => {
  place.hash = `#${CALL_ID}`;
  stands("checking_me", null, { seconds_left: 20 });
  const page = await ring();
  await shows(page, en.ring.free(name));
  noMicrophone = true;
  await page.press(en.ring.join);
  await shows(page, en.ring.allowMicrophone);
  assert.equal(times("POST", `${AT}/join`), 0);
});

test("someone else's call, or one that is gone, says so and leads on", async () => {
  place = { hash: `#${CALL_ID}`, search: "" };
  refuse[`GET ${AT}/mine`] = 404;
  const page = await ring({ personId: null, byLink: false });
  await shows(page, en.ring.ended);
  assert.ok(!buttons(page).includes(en.ring.join));
});

test("without the network it can be tried again", async () => {
  place.hash = `#${CALL_ID}`;
  refuse[`GET ${AT}/mine`] = 503;
  const page = await ring();
  await shows(page, en.tryAgain);
  refuse = {};
  stands("companion");
  await page.press(en.tryAgain);
  await shows(page, en.ring.withAi(name));
});

test("while the two talk in another tab, this one says so, and has nothing that would do nothing", async () => {
  place.hash = `#${CALL_ID}`;
  stands("connected", "connected");
  const page = await ring();
  await shows(page, en.ring.talking(name));
  assert.ok(!buttons(page).includes(en.ring.leave));
  assert.ok(page.text().includes(en.ring.backToToday));
  stands("ended", "connected");
  await shows(page, en.ring.youTalked(name));
});

test("the page says that it is in front only while it is, and only when a notice would come", async () => {
  place.hash = `#${CALL_ID}`;
  stands("opening");
  inFront = false;
  const page = await ring();
  await shows(page, en.ring.answered(name));
  await until(page, () => times("GET", AT) > 5, "some seconds");
  assert.equal(times("POST", `${AT}/watching`), 0);
  inFront = true;
  await until(page, () => times("POST", `${AT}/watching`) > 1, "the page is in front");
  assert.equal(sent.find(([, to]) => to === `${AT}/watching`)?.[2], "k");
  page.leave();
  sent = [];
  answers["/api/me"] = { ...ME, tells_free: false };
  const other = await ring();
  await until(other, () => times("GET", AT) > 5, "some seconds");
  assert.equal(times("POST", `${AT}/watching`), 0);
});

// --- /live, which every installed app can open

const LIVE = `/api/live/${CALL_ID}`;
const behind = (more: object) => {
  place = { hash: `#${CALL_ID}`, search: "" };
  answers[LIVE] = { state: "on", name, person_id: id, can_join: false, help: null, brings: null, by_link: true, was_free: false, ...more };
  return show(LiveScreen, {}, en, ME, "/live");
};

test("the notice leads to the page of the call, which has no menu that would end it", async () => {
  const page = await behind({});
  await until(page, () => went.length > 0, "the page of the call");
  assert.deepEqual(went, [`/ring#${CALL_ID}`]);
  assert.ok(!page.text().includes(en.live.title(name)), "that is about the phone line");
});

test("too late: whether they were free, and a way to call them", async () => {
  const free = await behind({ state: "over", was_free: true });
  assert.ok(free.text().includes(en.bringIn.wasFree(name)));
  assert.ok(free.all("a").some((one) => String(one.props.href).includes(`person=${id}`)));
  const over = await behind({ state: "over" });
  assert.ok(over.text().includes(en.ring.ended) && !over.text().includes(en.live.over));
  assert.deepEqual(went, []);
});

test("someone who may need help comes before all that", async () => {
  await behind({ help: CALL_ID });
  assert.deepEqual(went, [`/help#${CALL_ID}`]);
});
