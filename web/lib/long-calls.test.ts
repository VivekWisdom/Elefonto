import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { minutesNow, type Mine, saysOnPhone, type Told, works } from "./long-calls.ts";
import { ALL_LANGUAGES } from "./languages.ts";
import { screen } from "./testing/screen.ts";
import { loadWords, wordsIn } from "./words/index.ts";
import { en } from "./words/en.ts";

/** The switch for the alert about long calls, and what the family sees. */

const t = en.longCalls;
const PATH = "/api/long-calls";
const CALL = "0b8f4c1e-0000-4000-8000-000000000000";

type Phone = { there: boolean; on: boolean; calls: boolean; whatsapp: boolean; notices: boolean };
let answers: Record<string, unknown> = {};
let asked: [method: string, path: string, body: unknown][] = [];
/** The phone app's side, or null in a normal browser. */
let phone: Phone | null = null;
/** Whether the native part starts when it is told to. */
let starts = true;
let sent: { type: string; ask?: string; key?: string; says?: Record<string, string> }[] = [];

function say() {
  window.dispatchEvent(new CustomEvent("phone-app", { detail: { type: "long-calls", ...phone } }));
}

beforeEach(() => {
  [answers, asked, sent, phone, starts] = [{}, [], [], null, true];
  Object.assign(globalThis, {
    window: Object.assign(new EventTarget(), {
      location: { hash: `#${CALL}`, pathname: "/long-call", search: "" },
    }),
    document: Object.assign(new EventTarget(), { visibilityState: "visible" }),
    ReactNativeWebView: undefined,
    fetch: async (path: string, { method = "GET", body }: { method?: string; body?: string } = {}) => {
      asked.push([method, path, body && JSON.parse(body)]);
      const found = answers[`${method} ${path}`];
      if (found === undefined) return new Response(JSON.stringify({ detail: "no" }), { status: 404 });
      return found === null ? new Response(null, { status: 204 }) : Response.json(found);
    },
  });
});

function inApp(state: Partial<Phone> = {}) {
  phone = { there: true, on: false, calls: false, whatsapp: false, notices: true, ...state };
  Object.assign(globalThis, {
    ReactNativeWebView: {
      postMessage: (text: string) => {
        const message = JSON.parse(text);
        sent.push(message);
        if (message.type === "watch-calls") phone!.on = starts;
        if (message.ask === "stop") phone!.on = false;
        queueMicrotask(say);
      },
    },
  });
}

let page: Awaited<ReturnType<typeof screen>>;
afterEach(() => page?.leave());

const mine = (more: Partial<Mine> = {}): Mine => ({
  on: false,
  paused: false,
  people: [
    { id: 1, name: "Meera", told: false },
    { id: 2, name: "Ravi", told: false },
  ],
  alerts: [],
  ...more,
});
const told = mine({ on: true, people: [{ id: 1, name: "Meera", told: true }] });

async function open(component: "LongCallsScreen" | "LongCallScreen" | "LongCallsNow", me: object = {}) {
  const found =
    component === "LongCallsNow"
      ? await import("../components/long-calls-now.tsx")
      : component === "LongCallScreen"
        ? await import("../app/(app)/long-call/long-call-screen.tsx")
        : await import("../app/(app)/long-calls/long-calls-screen.tsx");
  page = await screen((found as Record<string, unknown>)[component], {}, en, me);
  return page;
}

function tick(at: number) {
  const box = page.all("input")[at];
  (box.props.onChange as (event: object) => void)({ target: { checked: !box.props.checked } });
  return page.settle();
}

test("what is seen and what isn't is said before anything can be switched on", async () => {
  answers[`GET ${PATH}`] = mine();
  inApp();
  await open("LongCallsScreen");
  const said = page.text();
  const at = [t.why, t.learn, t.never, t.yours, t.misses, t.switchOn].map((text) => said.indexOf(text));
  assert.ok(at.every((one, i) => one >= 0 && (i === 0 || one > at[i - 1])), String(at));
  // Android isn't asked for anything before that.
  assert.deepEqual(sent.map(({ ask }) => ask), ["look"]);
  assert.ok(!said.includes(t.callsHow));
});

test("they choose who is told, and the phone gets its key and its words", async () => {
  answers[`GET ${PATH}`] = mine();
  answers[`PUT ${PATH}`] = { key: "a-key" };
  inApp();
  await open("LongCallsScreen");
  assert.equal(page.all("button").find(({ text }) => text === t.switchOn)?.props.disabled, true);
  await tick(1);
  answers[`GET ${PATH}`] = told;
  await page.submit();
  assert.deepEqual(asked.find(([method]) => method === "PUT"), ["PUT", PATH, { people: [2] }]);
  assert.deepEqual(sent.find(({ type }) => type === "watch-calls"), {
    type: "watch-calls",
    key: "a-key",
    says: saysOnPhone(en),
  });
  // Now each of Android's questions stands there, with what it means.
  for (const text of [t.waits, t.callsHow, t.whatsappHow, t.blocked]) assert.ok(page.text().includes(text));
  await page.press(`${t.allow}: ${t.whatsapp}`);
  assert.equal(sent.at(-1)?.ask, "whatsapp");
});

test("if the phone doesn't start, it isn't on at our server either", async () => {
  answers[`GET ${PATH}`] = mine();
  answers[`PUT ${PATH}`] = { key: "a-key" };
  answers[`DELETE ${PATH}`] = null;
  inApp();
  starts = false;
  await open("LongCallsScreen");
  await tick(0);
  await page.submit();
  await new Promise((done) => setTimeout(done, 5200));
  await page.settle();
  assert.ok(asked.some(([method]) => method === "DELETE"));
  assert.ok(page.text().includes(en.didntSave));
});

test("in a browser it can only be looked at and ended", async () => {
  answers[`GET ${PATH}`] = mine();
  await open("LongCallsScreen");
  assert.ok(page.text().includes(t.onlyPhone));
  assert.ok(!page.all("button").some(({ text }) => text === t.switchOn));
  page.leave();
  answers[`GET ${PATH}`] = told;
  answers[`DELETE ${PATH}`] = null;
  await open("LongCallsScreen");
  assert.ok(page.text().includes(t.isOn) && !page.text().includes(t.callsHow));
  answers[`GET ${PATH}`] = mine();
  await page.press(t.switchOff);
  assert.ok(asked.some(([method, path]) => method === "DELETE" && path === PATH));
  assert.ok(!page.text().includes(t.isOn));
});

test("it never says that it is on while nothing can go out", async () => {
  answers[`GET ${PATH}`] = told;
  for (const [state, says] of [
    [{ on: true, calls: true }, t.isOn],
    [{ on: true, whatsapp: true }, t.isOn],
    [{ on: true }, t.waits],
    [{ on: true, calls: true, notices: false }, t.waits],
  ] as const) {
    inApp(state);
    await open("LongCallsScreen");
    const status = page.all("p").find(({ props, text }) => props.role === "status" && text);
    assert.equal(status?.text, says, JSON.stringify(state));
    page.leave();
  }
  // This phone knows nothing of it, or nobody chosen is connected any more.
  for (const [state, found] of [
    [{ on: false }, told],
    [{ on: true, calls: true }, mine({ on: true })],
  ] as const) {
    inApp(state);
    answers[`GET ${PATH}`] = found;
    await open("LongCallsScreen");
    assert.ok(!page.text().includes(t.isOn));
    assert.ok(page.all("button").some(({ text }) => text === t.switchOn));
    page.leave();
  }
});

test("switching off stops this phone, even when our server doesn't answer", async () => {
  answers[`GET ${PATH}`] = told;
  inApp({ on: true, calls: true });
  await open("LongCallsScreen");
  await page.press(t.switchOff);
  assert.equal(sent.at(-1)?.ask, "stop");
  assert.equal(phone?.on, false);
});

const alert = { id: CALL, at: "2026-12-28T10:00:00Z", minutes: 32, twice: false, told: ["Meera"] };

test("an alert that goes on stands first, with one button to say that they are fine", async () => {
  answers[`GET ${PATH}`] = { ...told, alerts: [{ ...alert, state: "on" }] };
  answers[`POST ${PATH}/${CALL}/fine`] = null;
  inApp({ on: true, calls: true });
  await open("LongCallsScreen");
  const said = page.text();
  assert.ok(said.indexOf(t.alert("Meera")) < said.indexOf(t.why));
  answers[`GET ${PATH}`] = { ...told, alerts: [{ ...alert, state: "fine" }] };
  await page.press(t.fine);
  assert.ok(page.text().includes(t.saidFine));
  assert.ok(!page.all("button").some(({ text }) => text === t.fine));
  // One from before doesn't say that they are on a call.
  answers[`GET ${PATH}`] = { ...told, alerts: [{ ...alert, state: "over" }] };
  inApp({ on: true, calls: true });
  page.leave();
  await open("LongCallsScreen");
  assert.ok(page.text().includes(t.toldOf("Meera")) && !page.text().includes(t.alert("Meera")));
});

const seen: Told = { id: CALL, person_id: 7, name: "Amma", minutes: 32, state: "on" };

test("the family sees how long, one button to call, and what to say first", async () => {
  answers[`GET ${PATH}/told/${CALL}`] = seen;
  await open("LongCallScreen");
  for (const text of [t.onOne("Amma"), t.lasted(32), t.known, t.say]) assert.ok(page.text().includes(text), text);
  const links = page.all("a").map(({ props }) => props.href);
  assert.deepEqual(links, ["/talk?person=7", "tel:1930", "tel:112"]);
  assert.match(String(page.all("a")[0].props.className), /bg-accent/);
});

test("once it is over, unclear or fine, the page says that and no more", async () => {
  for (const [state, says, not] of [
    ["over", t.over("Amma"), t.known],
    ["fine", t.isFine("Amma"), t.known],
    ["unknown", t.unknown, t.known],
  ] as const) {
    answers[`GET ${PATH}/told/${CALL}`] = { ...seen, state };
    await open("LongCallScreen");
    assert.ok(page.text().includes(says) && !page.text().includes(not), state);
    assert.equal(page.all("a")[0].props.href, "/talk?person=7");
    page.leave();
  }
  answers = {};
  await open("LongCallScreen");
  assert.ok(page.text().includes(t.gone));
});

test("it counts on by itself only while the call is known to go on", () => {
  const later = 5.5 * 60_000;
  assert.equal(minutesNow(seen, 0, later), 37);
  assert.equal(minutesNow({ ...seen, state: "unknown" }, 0, later), 32);
  assert.equal(minutesNow({ ...seen, state: "over" }, 0, later), 32);
  assert.equal(minutesNow(seen, 10, 0), 32);
});

test("Today shows it to the family, and asks for nothing while it is off", async () => {
  answers[`GET ${PATH}/told`] = [seen];
  await open("LongCallsNow", { can_watch_calls: true });
  assert.deepEqual(page.all("a").map(({ props }) => props.href), [`/long-call#${CALL}`]);
  page.leave();
  asked = [];
  await open("LongCallsNow", { can_watch_calls: false });
  assert.deepEqual([page.all("a").length, asked.length], [0, 0]);
});

test("nothing goes out without notices, or while no kind of call is watched", () => {
  const all = { there: true, notices: true, calls: true, whatsapp: true };
  assert.ok(works(all) && works({ ...all, calls: false }) && works({ ...all, whatsapp: false }));
  assert.ok(!works({ ...all, notices: false }) && !works({ ...all, calls: false, whatsapp: false }));
});

test("in every language the notice has a place for the names, and nobody is called a scammer", async () => {
  for (const language of ALL_LANGUAGES) {
    await loadWords(language);
    const words = wordsIn(language)!;
    const says = saysOnPhone(words);
    assert.equal(says.alert.split("{0}").length, 2, language);
    // As the phone app takes them: `readStart` in mobile/src/logic/long-calls.ts.
    for (const text of Object.values(says)) assert.ok(text.trim() && text.length <= 300, language);
    const all = Object.values(words.longCalls).map(String).join(" ");
    assert.doesNotMatch(all, /scam|fraud|cheat|स्कैम|ठग|धोखेबाज़|ধোঁকা|মোসাদ|ஏமாற்று|మోస|ವಂಚ|തട്ടിപ്പ|फसव|છેતર|ਠੱਗ|ଠକ/i, language);
  }
});

test("while the service has it switched off, the page says so and offers no switching on", async () => {
  inApp();
  answers[`GET ${PATH}`] = mine({ paused: true });
  await open("LongCallsScreen");
  assert.ok(page.text().includes(t.paused));
  assert.ok(!page.all("button").some((one) => one.text === t.switchOn));
  page.leave();
  // Someone who had it on isn't told that it works, and can still switch it off.
  inApp({ on: true, calls: true });
  answers[`GET ${PATH}`] = { ...told, paused: true };
  await open("LongCallsScreen");
  assert.ok(page.text().includes(t.paused) && !page.text().includes(t.isOn));
  assert.ok(page.all("button").some((one) => one.text === t.switchOff));
});
