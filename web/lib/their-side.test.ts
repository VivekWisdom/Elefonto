import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { ALL_LANGUAGES } from "./languages.ts";
import { madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { mayAnswer, openFromApp, readHash } from "./their-side.ts";
import { APP_PAGE, CALL_PAGE } from "./to-them.ts";
import { en } from "./words/en.ts";

const { CallScreen } = (await import("../app/call/call-screen.tsx")) as { CallScreen: unknown };
const { RingScreen } = (await import("../app/ring/ring-screen.tsx")) as { RingScreen: unknown };

const later = globalThis.setTimeout;
const before = {
  fetch: globalThis.fetch,
  window: globalThis.window,
  document: globalThis.document,
  setTimeout: later,
};
/** Every request, as "METHOD path body". */
let asked: string[] = [];
let opened: string[] = [];
let answers: Record<string, () => Response> = {};
let place = { hash: "", pathname: "/call", search: "?in=hi&practice=1", href: "https://example.test/ring" };

const wait = (ms = 30) => new Promise((done) => later(done, ms));
/** The page draws again as things come in, as in a browser. */
async function goesOn(page: { settle: () => Promise<void> }, ms: number) {
  for (const end = Date.now() + ms; Date.now() < end; ) {
    await wait(10);
    await page.settle();
  }
}

beforeEach(() => {
  asked = [];
  opened = [];
  answers = {};
  const history = { replaceState: (_: unknown, __: string, to: string) => (place.hash = to.split("#")[1] ? `#${to.split("#")[1]}` : "") };
  Object.assign(globalThis, {
    document: { title: "", documentElement: {} },
    window: {
      get location() {
        return place;
      },
      history,
      scrollTo: () => null,
      open: (url: string) => opened.push(url),
    },
    // Seconds are hundredths here, so that nobody waits for a test.
    setTimeout: (run: () => void, ms = 0) => later(run, ms / 100),
    fetch: async (path: string, init: RequestInit = {}) => {
      const method = init.method ?? "GET";
      asked.push(`${method} ${path} ${init.body ?? ""}`.trim());
      const found = answers[`${method} ${path}`];
      return found ? found() : Response.json(null, { status: 404 });
    },
  });
});
afterEach(() => void Object.assign(globalThis, before));

const at = (hash: string) => (place = { ...place, hash });
const no = () => Response.json({ detail: "practice_only" }, { status: 403 });
const fine = () => new Response(null, { status: 204 });

test("the ticket stands behind the call, and is taken out of the address before anyone can copy it", async () => {
  assert.deepEqual(readHash("#abc"), { id: "abc", ticket: null });
  assert.deepEqual(readHash("#abc.t-1"), { id: "abc", ticket: "t-1" });
  at("#one.t-1");
  answers["POST /api/calls/one/side"] = fine;
  const both = [mayAnswer(), mayAnswer()]; // React starts an effect twice
  assert.equal(place.hash, "#one");
  assert.deepEqual(await Promise.all(both), [true, true]);
  assert.deepEqual(asked, ['POST /api/calls/one/side {"ticket":"t-1"}']);
});

test("without an answer from the server the page goes on, and answering asks it again", async () => {
  at("#two");
  assert.equal(await mayAnswer(), true);
});

test("the phone app's page asks for a ticket at the press, and shows no address that could be copied", async () => {
  answers["POST /api/calls/abc/ticket"] = () => Response.json({ ticket: "t-2" });
  assert.equal(await openFromApp({ id: "abc", host_key: "k" }, "https://example.test/call?practice=1#abc"), true);
  assert.deepEqual(opened, ["https://example.test/call?practice=1#abc.t-2"]);
  assert.equal(await openFromApp({ id: "none", host_key: "k" }, "x"), false);
  assert.equal(opened.length, 1);
  const ring = readFileSync(new URL("../app/ring/ring-screen.tsx", import.meta.url), "utf8");
  assert.ok(!ring.includes("clipboard") && !ring.includes("copyLink"));
});

test("whoever gets the link of a practice call sees a kind sentence and a way to try it, and no button to talk", async () => {
  at("#three");
  answers["POST /api/calls/three/side"] = no;
  const page = await screen(CallScreen, { language: "hi", practice: true }, en);
  await goesOn(page, 30);
  const t = CALL_PAGE.hi;
  assert.ok(page.text().includes(t.notYours) && page.text().includes(t.notYoursText));
  assert.ok(!page.text().includes(t.ready) && !page.text().includes(t.aiWillTalk));
  assert.ok(!page.all("button").some((one) => [t.talk, t.talkAgain].includes(one.text)));
  assert.ok(page.all("a").some((one) => one.props.href === "/try"));
});

test("someone real is asked nothing first", async () => {
  at("#four");
  const page = await screen(CallScreen, { language: "hi", practice: false }, en);
  assert.ok(page.all("button").some((one) => one.text === CALL_PAGE.hi.talk));
  assert.ok(!asked.some((one) => one.includes("/side")));
});

/** Their page after a press on "Talk", when the server answers like this. */
async function pressed(language: "hi" | "ta" | "en", status: number, practice = false) {
  at("#five");
  answers["POST /api/calls/five/answer"] = () => Response.json({ detail: "x" }, { status });
  const page = await screen(CallScreen, { language, practice }, en);
  if (practice) await goesOn(page, 30);
  await page.press(CALL_PAGE[language].talk);
  await goesOn(page, 30);
  const again = page.all("button").some((one) => [CALL_PAGE[language].talk, CALL_PAGE[language].talkAgain].includes(one.text));
  return { page, again };
}

test("a link that is over says so, and offers no way to try it again", async () => {
  for (const language of ["hi", "ta", "en"] as const) {
    // 422 is an address of which a part was lost on the way.
    for (const status of [404, 422]) {
      const { page, again } = await pressed(language, status);
      const [title] = page.all("h1");
      assert.equal(title.text, APP_PAGE[language].expired);
      assert.ok(!again && !page.text().includes(CALL_PAGE[language].failed), language);
    }
  }
});

test("any other failure can still be tried again", async () => {
  for (const status of [500, 503]) {
    const { page, again } = await pressed("en", status);
    assert.ok(again && page.text().includes(CALL_PAGE.en.failed));
  }
});

test("after a practice call whose link is over there is still the recorded one", async () => {
  answers["POST /api/calls/five/side"] = fine;
  const { page, again } = await pressed("hi", 404, true);
  assert.ok(!again && page.all("a").some((one) => String(one.props.href).startsWith("/try")));
});

test("the sentence is there in every language", () => {
  const seen = ALL_LANGUAGES.map((language) => CALL_PAGE[language].notYoursText);
  assert.equal(new Set(seen).size, ALL_LANGUAGES.length);
  const titles = ALL_LANGUAGES.map((language) => CALL_PAGE[language].notYours);
  assert.equal(new Set(titles).size, ALL_LANGUAGES.length);
});

// --- the live Mammi, when nobody is there to play her

async function ringsMammi(status: () => object) {
  const [one] = madeUpSpace(en)("/api/people") as object[];
  const mum = { ...one, id: 7, is_practice: true, name: "Mammi", cannot_ring: null, suits_now: null, connection: "none" };
  const me = { ...madeUpMe(en), mammi_can_answer: true };
  answers["GET /api/people"] = () => Response.json([mum]);
  answers["GET /api/me"] = () => Response.json(me);
  answers["POST /api/calls"] = () =>
    Response.json({ id: "abc", host_key: "k", person: "Mammi", language: "hi", rings: false });
  answers["GET /api/calls/abc"] = () => Response.json(status());
  answers["DELETE /api/calls/abc"] = fine;
  const page = await screen(RingScreen, { personId: null, inSetup: false, byLink: false, way: "live" }, en, me, "/ring");
  await page.press(en.ring.ring);
  return page;
}

for (const [why, status] of [
  ["no worker is there", { state: "waiting" }],
  ["an older worker rings as if a person were to answer", { state: "opening" }],
  ["she can't get her lines", { state: "waiting", acted: true }],
  ["the worker has no key", { state: "ended", outcome: "failed", acted: true }],
] as const) {
  test(`when ${why}, the recorded Mammi takes over within seconds`, async () => {
    const page = await ringsMammi(() => status);
    await goesOn(page, 450);
    assert.ok(page.text().includes(en.practice.away("Mammi")), page.text());
    assert.ok(asked.includes("DELETE /api/calls/abc"));
    page.leave();
  });
}

test("a Mammi who picks up stays, also when the call breaks later", async () => {
  let now: object = { state: "waiting", acted: true };
  const page = await ringsMammi(() => now);
  await goesOn(page, 200); // longer than the page waits for a worker to be there at all
  now = { state: "opening", acted: true };
  await goesOn(page, 250);
  now = { state: "ended", outcome: "failed", acted: true };
  await goesOn(page, 100);
  assert.ok(!page.text().includes(en.practice.away("Mammi")));
  assert.ok(page.text().includes(en.ring.broke));
  assert.ok(!asked.some((one) => one.startsWith("DELETE")));
  page.leave();
});
