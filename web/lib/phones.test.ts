import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import type { Me, Person } from "./people.ts";
import type { MoneyLine, Ways } from "./phones.ts";
import { replace, screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** Calls to ordinary phones: one press is one ring, whoever may need nothing of it sees nothing of it, and
 * the page always says how it stands. */

// The room is made up. `room` below is the other side of it.
const CALL = `export const joinCall = (...given) => globalThis.testJoin(...given);
  export const isMicrophoneDenied = (reason) => reason?.name === "NotAllowedError";
  export const talkWithoutAi = async () => {};`;
for (const name of ["@/lib/call", "./call.ts"]) replace(name, CALL);
const phones = await import("./phones.ts");
const { PhoneScreen } = (await import("../app/phone/phone-screen.tsx")) as { PhoneScreen: unknown };
const { RingScreen } = (await import("../app/ring/ring-screen.tsx")) as { RingScreen: unknown };

const t = en.phones;
const space = madeUpSpace(en);
const plain = madeUpMe(en);
const person = { ...(space(`/api/people/${AGREED}`) as Person), phone_ending: "0001" };
const { id, name } = person;
const ALL: Me = { ...plain, calls_phones: true, takes_missed_calls: true, phone_money: true, rings_phones: true };
const best: Ways = { way: "agent", cannot: null, others: [], minutes_left: null, own_phone: false };

type Sent = { path: string; method: string; json: unknown };
let sent: Sent[];
let read: string[];
let answers: Record<string, unknown>;
let refuse: Record<string, [number, string] | "no answer">;
let kept: Map<string, string>;
type Handlers = { onOther: (there: boolean) => void; onEnd: (lost: boolean) => void };
let room: (Handlers & { left: number; muted: boolean; joins: number }) | null;
let noMicrophone = false;
let noWayBack = false;
let later = 0; // added to the clock

const real = { setTimeout, setInterval, now: Date.now };
// Everything that waits for seconds waits for hundredths of them.
const quick = (how: typeof setTimeout | typeof setInterval) => (run: () => void, ms = 0) => how(run, ms / 100);
Object.assign(globalThis, { setTimeout: quick(real.setTimeout), setInterval: quick(real.setInterval) });
const wait = (ms: number) => new Promise((done) => real.setTimeout(done, ms));

beforeEach(() => {
  [sent, read, answers, refuse, kept, room, noMicrophone, later] = [[], [], {}, {}, new Map(), null, false, 0];
  noWayBack = false;
  Date.now = () => real.now() + later;
  const store = {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  };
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
    sessionStorage: store,
    document: { hidden: false, title: "", visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} },
    window: {
      location: { pathname: "/phone", search: "", href: "https://example.test/phone", origin: "https://example.test", assign: (to: string) => sent.push({ path: to, method: "GO", json: null }) },
      addEventListener: () => {}, removeEventListener: () => {}, scrollTo: () => {},
    },
    testJoin: async (_access: unknown, handlers: Handlers) => {
      if (noWayBack) throw new Error("the network is gone");
      room = { ...handlers, left: 0, muted: false, joins: (room?.joins ?? 0) + 1 };
      const mine = room;
      return {
        disconnect: async () => {
          mine.left += 1;
          mine.onEnd(false);
        },
        on: () => {},
        canPlaybackAudio: true,
        localParticipant: { setMicrophoneEnabled: async (on: boolean) => void (mine.muted = !on) },
      };
    },
    fetch: async (path: string, ask?: { method?: string; body?: string }) => {
      const method = ask?.method ?? "GET";
      if (method !== "GET") sent.push({ path, method, json: ask?.body ? JSON.parse(ask.body) : null });
      else read.push(path);
      const no = refuse[`${method} ${path}`];
      if (no === "no answer") throw new TypeError("the network is gone");
      if (no) return Response.json({ detail: no[1] }, { status: no[0] });
      const found = answers[`${method} ${path}`] ?? (method === "GET" ? (answers[path] ?? space(path.split("?")[0])) : null);
      return found === null || found === undefined ? new Response(null, { status: 204 }) : Response.json(found);
    },
  });
});

type Page = Awaited<ReturnType<typeof screen>>;
let open: Page | null = null;
let pages: Page[] = [];
async function show(...given: Parameters<typeof screen>) {
  open = await screen(...given);
  pages.push(open);
  return open;
}
afterEach(() => {
  for (const page of pages) page.leave();
  [open, pages] = [null, []];
});
const PATH = `/api/people/${id}`;
const TOGETHER = "/api/together/c1";
const say = (state: string, outcome: string | null = null) => (answers[TOGETHER] = { state, outcome });
const posts = (path: string) => sent.filter((one) => one.method === "POST" && one.path === path).length;
const buttons = () => open!.all("button").map((one) => one.text);
const links = () => open!.all("a").map((one) => [one.text, one.props.href]);
/** Waits for something to happen, however slow this computer is just now. */
async function until(done: () => boolean, what: string) {
  for (const end = real.now() + 6_000; ; ) {
    await open!.settle();
    if (done()) return;
    if (real.now() > end) assert.fail(`it never came: ${what}. On the screen: ${open!.text()}`);
    await wait(4);
  }
}
const shows = (text: string) => until(() => open!.text().includes(text), text);
/** The page has asked `times` more how the call stands, one after the other. */
async function asksAgain(times = 2, path = TOGETHER) {
  const count = () => read.filter((one) => one === path).length;
  const before = count();
  await until(() => count() >= before + times, `asking ${path}`);
}

async function phone(ways: Partial<Ways> = {}, me: object = ALL, who: object = {}) {
  answers[PATH] = { ...person, ...who };
  answers[`${PATH}/ways`] = { ...best, ...ways };
  answers[`POST ${PATH}/together`] = { id: "c1", url: "wss://example.test", token: "a", person: name };
  say("waiting");
  return show(PhoneScreen, { personId: String(id) }, en, me);
}

// --- who sees anything of it

test("only for an adult without an account does Call ring a phone, and only where it is switched on", () => {
  const { ringsPhone, callPage } = phones;
  assert.equal(callPage(person, ALL), `/phone?person=${id}`);
  for (const me of [plain, null, undefined]) assert.equal(callPage(person, me), `/ring?person=${id}`);
  for (const other of [{ is_practice: true }, { is_sample: true }, { is_adult: false }, { connection: "on" }] as const) {
    assert.equal(ringsPhone({ ...person, ...other }, ALL), false);
  }
});

test("while it is off, no page shows a word of it or asks the server for it", async () => {
  const { TodayScreen } = await import("../app/(app)/today-screen.tsx");
  const { SettingsScreen } = await import("../app/(app)/settings/settings-screen.tsx");
  const { PersonScreen } = await import("../app/(app)/people/[id]/person-screen.tsx");
  const texts = [t.money.title, t.own.title, t.whatsapp.title, t.missed.title, t.onMine, en.ring.callNow];
  const news = /ways|missed-calls|phone-money|own-number|whatsapp|together/;
  const all: [unknown, Record<string, unknown>][] = [[TodayScreen, {}], [SettingsScreen, {}], [PersonScreen, { id: String(id) }]];
  for (const [page, props] of all) {
    await show(page, props, en, plain);
    assert.ok(open!.text().length > 50);
    for (const text of texts) assert.ok(!open!.text().includes(text), text);
    assert.deepEqual(read.filter((path) => news.test(path)), []);
    assert.ok(!links().some(([, to]) => String(to).startsWith("/phone")));
    open!.leave();
  }
  await phone({}, plain);
  assert.deepEqual(open!.went, [`/ring?person=${id}&link=1`]);
  assert.deepEqual(read.filter((path) => news.test(path)), []);
});

test("with it on, Today and their page lead there", async () => {
  const { TodayScreen } = await import("../app/(app)/today-screen.tsx");
  const { PersonScreen } = await import("../app/(app)/people/[id]/person-screen.tsx");
  answers["/api/me"] = ALL;
  await show(TodayScreen, {}, en, ALL);
  assert.ok(links().some(([text, to]) => text === en.ring.callNow && to === `/phone?person=${id}`));
  assert.ok(!links().some(([text]) => text === en.sendLink));
  open!.leave();
  await show(PersonScreen, { id: String(id) }, en, ALL);
  assert.ok(links().some(([text, to]) => text === en.ring.call(name) && to === `/phone?person=${id}`));
});

test("the tour knows nothing of it", () => {
  for (const flag of ["calls_phones", "takes_missed_calls", "phone_money"] as const) assert.ok(!plain[flag]);
});

// --- which way

test("each way goes to the page that knows it", async () => {
  const cases: [object, object, string][] = [
    [{ way: "app" }, {}, `/talk?person=${id}`],
    [{ way: "line" }, {}, `/ring?person=${id}&by=line`],
    [{ way: "whatsapp" }, {}, `/ring?person=${id}&by=whatsapp`],
    [{}, { connection: "on" }, `/talk?person=${id}`],
    [{}, { is_adult: false }, `/ring?person=${id}&link=1`],
  ];
  for (const [ways, who, to] of cases) {
    const page = await phone(ways, ALL, who);
    assert.deepEqual(page.went, [to]);
    page.leave();
  }
});

test("if the server knows of no such calls, the link is still there", async () => {
  refuse[`GET ${PATH}/ways`] = [404, "No phones are rung here"];
  assert.deepEqual((await phone()).went, [`/ring?person=${id}&link=1`]);
});

test("no phone can ring: the page says why, and is never a dead end", async () => {
  const link = [en.account.linkInstead, `/ring?person=${id}&link=1`];
  for (const reason of ["rang_enough", "still_ringing", "no_minutes", "adults_only", "other_country", "silent", "new one", null]) {
    const page = await phone({ way: "link", cannot: reason });
    const why = phones.whyNoPhone(reason, name, en) ?? t.why.nothing;
    assert.ok(page.text().includes(why), String(reason));
    assert.ok(links().some((one) => String(one) === String(link)), String(reason));
    assert.equal(links().some(([, to]) => to === "/settings"), reason === "no_minutes");
    page.leave();
  }
});

test("a missing number or yes is settled on that page, and then it asks again", async () => {
  await phone({ way: "link", cannot: "no_number" });
  assert.equal(open!.all("input").filter((one) => one.props.name === "phone").length, 1);
  open!.leave();
  for (const reason of ["not_told", "not_checked"]) {
    await phone({ way: "link", cannot: reason });
    const asked = read.filter((path) => path === `${PATH}/ways`).length;
    (open!.all("input")[0].props.onChange as (event: object) => void)({ target: { checked: true } });
    answers[`${PATH}/ways`] = best;
    await open!.settle();
    await open!.press(en.askFirst.save);
    assert.equal(posts(`${PATH}/phone-ring/yes`), 1, reason);
    assert.equal(read.filter((path) => path === `${PATH}/ways`).length, asked + 1);
    assert.ok(buttons().includes(en.ring.callNow), "and now it can ring");
    sent = [];
    open!.leave();
  }
});

test("someone who said no gets no link either", async () => {
  await phone({ way: "link", cannot: "stopped" }, ALL, { stopped: true, cannot_ring: "stopped" });
  assert.ok(open!.text().includes(en.whyNot.stopped));
  assert.ok(!links().some(([, to]) => String(to).startsWith("/ring")));
  open!.leave();
  await phone({ way: "link", cannot: "may_have_stopped" }, ALL, { cannot_ring: "may_have_stopped" });
  assert.ok(links().some(([, to]) => to === `/people/${id}`));
  assert.ok(!links().some(([, to]) => String(to).startsWith("/ring")));
});

// --- the call itself

test("before the press it says that the AI speaks first, and that Sarvam records the call", async () => {
  await phone({ minutes_left: 12 });
  assert.ok(open!.text().includes(t.about) && open!.text().includes(t.minutesLeft("12")));
  assert.match(t.about, /AI speaks first.*Sarvam records the call and keeps it for a day/);
  assert.equal(sent.length, 0);
});

test("in every language the page names Sarvam before a call that it records, and never says it is only a part", async () => {
  const { loadWords, wordsIn } = await import("./words/index.ts");
  for (const language of ALL_LANGUAGES) {
    await loadWords(language);
    const { about, aboutJoin } = wordsIn(language)!.phones;
    assert.match(about, /AI[^]*Sarvam/, language);
    assert.doesNotMatch(aboutJoin, /Sarvam/, language); // our own line and WhatsApp: it records nothing there
  }
});

test("one press: into the room first, then one ring, and the page follows the call to its end", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  assert.deepEqual(sent.map((one) => one.path), [`${PATH}/together`, `${TOGETHER}/ring`]);
  assert.deepEqual(sent[0].json, { confirmed: false, to_phone: false });
  assert.equal(room?.joins, 1);
  assert.ok(open!.text().includes(en.ring.phoneRinging) && open!.text().includes(t.waitHere));
  for (const [state, text] of [["asking", t.asking], ["coming", t.connecting]] as const) {
    say(state);
    await shows(text);
  }
  room!.onOther(true);
  await open!.settle();
  assert.ok(open!.text().includes(en.ring.talking(name)));
  await until(() => posts(`${TOGETHER}/talked`) > 0, "that they talked"); // after five seconds
  await asksAgain(12); // more than another five
  assert.equal(posts(`${TOGETHER}/talked`), 1, "said once, when it was heard");
  await open!.press(t.mute);
  assert.ok(room!.muted && open!.text().includes(t.muted));
  await open!.press(t.unmute);
  assert.ok(!room!.muted && !open!.text().includes(t.muted));
  later = 60_000;
  await open!.press(t.hangUp);
  assert.ok(open!.text().includes(en.ring.youTalked(name)));
  assert.ok(room!.left > 0 && sent.at(-1)?.method === "DELETE");
  assert.equal(kept.size, 0);
  assert.equal(posts(`${TOGETHER}/ring`), 1, "never a second ring");
});

test("pressed twice at once is one call and one ring, on both pages", async () => {
  const twice = async () => {
    const press = open!.all("button").find((one) => one.text === en.ring.callNow)!.props.onClick as () => void;
    press();
    press();
    await open!.settle();
  };
  await phone();
  await twice();
  await until(() => posts(`${TOGETHER}/ring`) > 0, "the ring");
  await asksAgain(3);
  assert.deepEqual([posts(`${PATH}/together`), posts(`${TOGETHER}/ring`)], [1, 1]);
  open!.leave();
  await ringBy("line");
  await twice();
  await until(() => posts(`${PATH}/phone-call`) > 0, "the call");
  await asksAgain(3, CALLED);
  assert.equal(posts(`${PATH}/phone-call`), 1);
});

test("that they talked is said again until the server has heard it", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  refuse[`POST ${TOGETHER}/talked`] = [409, "not_yet"];
  room!.onOther(true);
  await open!.settle();
  await until(() => posts(`${TOGETHER}/talked`) >= 2, "a second try");
  refuse = {};
  const before = posts(`${TOGETHER}/talked`);
  await until(() => posts(`${TOGETHER}/talked`) > before, "the one that is heard");
  await asksAgain(12);
  assert.equal(posts(`${TOGETHER}/talked`), before + 1);
});

test("how it ended is said, each in its own words", async () => {
  const ends: [string, string][] = [
    ["no_answer", en.timed.no_answer], ["busy", en.timed.busy], ["failed", en.timed.failed],
    ["message", t.messageSoon(name)], ["no_talk", t.didntTalkText(name)], ["talked", en.ring.youTalked(name)],
  ];
  for (const [outcome, text] of ends) {
    await phone();
    await open!.press(en.ring.callNow);
    say("ended", outcome);
    await shows(text);
    assert.equal(kept.size, 0);
    const again = buttons().includes(en.ring.ringAgain);
    assert.equal(again, ["no_answer", "busy", "failed"].includes(outcome), outcome);
    if (outcome !== "talked") assert.ok(links().some(([, to]) => to === `/ring?person=${id}&link=1`));
    open!.leave();
  }
});

test("giving up says that their phone may ring on, and that the AI then takes a message", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  await open!.press(t.hangUp);
  assert.ok(open!.text().includes(t.gaveUpText));
  assert.deepEqual(sent.at(-1), { path: TOGETHER, method: "DELETE", json: null });
});

test("without the microphone nothing is made and nothing rings", async () => {
  await phone();
  noMicrophone = true;
  await open!.press(en.ring.callNow);
  assert.ok(open!.text().includes(en.ring.allowMicrophone));
  assert.equal(sent.length, 0);
});

test("outside their times it asks first, also when only the server knows", async () => {
  await phone({}, ALL, { suits_now: false });
  await open!.press(en.ring.callNow);
  assert.ok(open!.text().includes(en.ring.callAnyway(name)));
  assert.equal(sent.length, 0);
  await open!.press(en.ring.callNow);
  assert.deepEqual(sent[0].json, { confirmed: true, to_phone: false });
  open!.leave();
  sent = [];
  await phone();
  refuse[`POST ${PATH}/together`] = [409, "outside_their_times"];
  await open!.press(en.ring.callNow);
  assert.ok(open!.text().includes(en.ring.callAnyway(name)));
  refuse = {};
  await open!.press(en.ring.callNow);
  assert.deepEqual(sent[1].json, { confirmed: true, to_phone: false });
  assert.equal(posts(`${TOGETHER}/ring`), 1);
});

test("a ring that was refused leaves the room, and says why", async () => {
  for (const reason of ["rang_enough", "no_minutes", "stopped"]) {
    await phone();
    refuse[`POST ${TOGETHER}/ring`] = [409, reason];
    await open!.press(en.ring.callNow);
    assert.ok(open!.text().includes(phones.whyNoPhone(reason, name, en)!), reason);
    assert.ok(room!.left > 0 && sent.at(-1)?.method === "DELETE" && kept.size === 0);
    [refuse, sent] = [{}, []];
    open!.leave();
  }
  await phone();
  refuse[`POST ${TOGETHER}/ring`] = [502, "It couldn't be rung"];
  await open!.press(en.ring.callNow);
  assert.ok(open!.text().includes(en.timed.failed));
});

test("without an answer to the ring it may be ringing, so it is never sent again", async () => {
  await phone();
  refuse[`POST ${TOGETHER}/ring`] = "no answer";
  await open!.press(en.ring.callNow);
  assert.ok(open!.text().includes(en.ring.phoneRinging));
  say("asking");
  await shows(t.asking);
  assert.equal(posts(`${TOGETHER}/ring`), 1);
});

test("when the line breaks, the page goes back into the call that goes on, by itself or with a press", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  say("talking");
  room!.onOther(true);
  await open!.settle();
  room!.onEnd(true);
  await until(() => room!.joins === 2, "back by itself");
  noWayBack = true;
  room!.onEnd(true);
  await shows(t.lost);
  await shows(en.ring.couldntJoin); // it tried for some time
  noWayBack = false;
  await open!.press(t.goBack);
  await until(() => room!.joins === 3, "back with a press");
  room!.onOther(true);
  await open!.settle();
  assert.ok(open!.text().includes(en.ring.talking(name)));
  assert.equal(posts(`${TOGETHER}/ring`), 1);
  room!.onEnd(true);
  say("ended", "talked");
  await shows(en.ring.youTalked(name));
});

test("two who are talking are never cut off by an answer that says it is over", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  room!.onOther(true);
  await open!.settle();
  say("ended", "talked"); // the page was asleep for a while
  await asksAgain();
  assert.ok(open!.text().includes(en.ring.talking(name)) && room!.left === 0);
});

test("loaded again, the page finds the call, and rings nobody a second time", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  const before = new Map(kept);
  assert.ok(before.size > 0);
  // The browser takes the page away without a word. Here it has to be left, or it would go on asking, so
  // what it kept is put back.
  open!.leave();
  kept = new Map(before);
  answers[TOGETHER] = { state: "talking", outcome: null };
  await show(PhoneScreen, { personId: String(id) }, en, ALL);
  await until(() => room!.joins === 2, "back by itself");
  room!.onOther(true);
  await open!.settle();
  assert.ok(open!.text().includes(en.ring.talking(name)));
  assert.equal(posts(`${TOGETHER}/ring`), 1);
  open!.leave();

  kept = new Map(before);
  noWayBack = true;
  await show(PhoneScreen, { personId: String(id) }, en, ALL);
  await shows(t.stillOn(name));
  await until(() => buttons().includes(t.goBack), "the way back");
  noWayBack = false;
  open!.leave();

  kept = new Map(before);
  say("ended", "message");
  await show(PhoneScreen, { personId: String(id) }, en, ALL);
  await shows(t.message); // or it says how it ended
  open!.leave();

  kept = new Map(before);
  say("waiting"); // it was loaded again before anything rang
  await show(PhoneScreen, { personId: String(id) }, en, ALL);
  await until(() => buttons().includes(en.ring.callNow), "the first page");
  assert.equal(kept.size, 0);
  assert.equal(posts(`${TOGETHER}/ring`), 1);
});

test("going to another page ends the call, but not one on the user's own phone", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  open!.leave();
  assert.ok(room!.left > 0 && sent.at(-1)?.method === "DELETE");
  assert.equal(kept.size, 0);

  await phone({ own_phone: true });
  sent = [];
  answers[`POST ${PATH}/together`] = { id: "c1", url: null, token: null, person: name };
  noMicrophone = true; // it isn't needed
  room = null;
  await open!.press(t.onMine);
  assert.deepEqual(sent[0].json, { confirmed: false, to_phone: true });
  assert.ok(!room && open!.text().includes(t.yourPhone));
  say("coming");
  await shows(t.yourPhoneRings);
  say("talking");
  await shows(t.hangUpThere);
  assert.ok(!buttons().includes(t.hangUp));
  open!.leave();
  assert.ok(!sent.some((one) => one.method === "DELETE"));
  assert.deepEqual([...kept.keys()], ["phone-call"]);
});

/** A call that is put through to the user's own phone, where the page can't see how it goes. */
async function onMine() {
  await phone({ own_phone: true });
  answers[`POST ${PATH}/together`] = { id: "c1", url: null, token: null, person: name };
  await open!.press(t.onMine);
  say("coming");
  await shows(t.yourPhoneRings);
}
const SAID = `${TOGETHER}/did-you-talk`;

test("after a call on the user's own phone the page asks whether the two talked, and never says that they didn't", async () => {
  await onMine();
  say("ended", "unknown");
  await shows(en.today.didYouTalk(name));
  assert.ok(!open!.text().includes(t.didntTalk));
  await open!.press(en.today.weTalked);
  assert.deepEqual(sent.at(-1), { path: SAID, method: "POST", json: { talked: true } });
  await shows(en.ring.youTalked(name));
  open!.leave();

  await onMine();
  await open!.press(t.hangUp); // that phone may go on
  await shows(en.today.didYouTalk(name));
  await open!.press(en.today.didntTalk);
  assert.deepEqual(sent.at(-1)?.json, { talked: false });
  await shows(t.didntTalk);
});

test("Today asks the same once, and asks again if the answer wasn't saved", async () => {
  const { TodayScreen } = await import("../app/(app)/today-screen.tsx");
  const today = space("/api/today") as object;
  answers["/api/today"] = { ...today, did_you_talk: [{ id: "c1", name }] };
  await show(TodayScreen, {}, en, ALL);
  assert.ok(open!.text().includes(en.today.didYouTalk(name)));
  refuse[`POST ${SAID}`] = [503, "down"];
  await open!.press(en.today.weTalked);
  await shows(en.didntSave);
  assert.ok(buttons().includes(en.today.weTalked));
  refuse = {};
  answers["/api/today"] = today;
  await open!.press(en.today.weTalked);
  assert.equal(posts(SAID), 2);
  await until(() => !open!.text().includes(en.today.didYouTalk(name)), "the question goes");
});

test("the call itself says that they may need help, also without a number of one's own", async () => {
  await phone();
  await open!.press(en.ring.callNow);
  answers[TOGETHER] = { state: "asking", outcome: null, help: "h2" };
  await shows(t.asking);
  assert.ok(open!.text().includes(en.today.mayNeedHelp(name)));
  assert.ok(links().some(([, to]) => to === "/help#h2"));
  answers[TOGETHER] = { state: "ended", outcome: "message", help: "h2" };
  await shows(t.message);
  assert.ok(links().some(([, to]) => to === "/help#h2"), "still there on the last screen");
});

test("the user's own phone is offered only once it was saved", async () => {
  await phone();
  assert.ok(!buttons().includes(t.onMine));
});

test("someone who may need help stands above the buttons while the page waits", async () => {
  answers["/api/live"] = [{ id: "l1", name, help: "h1" }];
  await phone({}, { ...ALL, has_line: true });
  await open!.press(en.ring.callNow);
  assert.ok(links().some(([, to]) => to === "/help#h1"));
  room!.onOther(true);
  await open!.settle();
  assert.ok(open!.text().includes(en.today.mayNeedHelp(name)));
  assert.ok(!links().some(([, to]) => to === "/help#h1"), "a press would end the talk");
});

// --- a relative's phone that has our app, without an account

const APP = { has_app: true };
async function ringApp(me: object = ALL, more: object = {}, rings = true, props: object = {}) {
  answers["/api/people"] = [{ ...person, ...APP, ...more }];
  answers["/api/me"] = me;
  answers["POST /api/calls"] = { id: "c3", host_key: "k", person: name, language: "hi", rings };
  answers["/api/calls/c3"] = { state: "waiting" };
  return show(RingScreen, { personId: String(id), inSetup: false, byLink: false, way: "recorded", ...props }, en, me);
}

test("Call leads to the page that rings their app, whether or not ordinary phones are rung", async () => {
  const { TodayScreen } = await import("../app/(app)/today-screen.tsx");
  const { PersonScreen } = await import("../app/(app)/people/[id]/person-screen.tsx");
  const paired = { ...person, ...APP };
  const today = space("/api/today") as { suggestion: object };
  for (const me of [ALL, plain]) {
    assert.equal(phones.callPage(paired, me), `/ring?person=${id}`);
    answers["/api/me"] = me;
    answers["/api/today"] = { ...today, suggestion: { ...today.suggestion, person: paired } };
    for (const path of [PATH, `${PATH}?beside_chat=true`]) answers[path] = { ...(space(PATH) as object), ...paired };
    await show(TodayScreen, {}, en, me);
    assert.ok(links().some(([text, to]) => text === en.ring.callNow && to === `/ring?person=${id}`));
    assert.ok(!links().some(([text]) => text === en.sendLink));
    open!.leave();
    await show(PersonScreen, { id: String(id) }, en, me);
    assert.ok(links().some(([text, to]) => text === en.ring.call(name) && to === `/ring?person=${id}`));
    assert.ok(!links().some(([text]) => text === en.sendLink));
    open!.leave();
  }
});

test("someone under 18 with the app is rung there, but someone with an account or a practice isn't", () => {
  assert.equal(phones.ringsApp({ ...person, ...APP, is_adult: false }), true);
  for (const other of [{ is_practice: true }, { is_sample: true }, { connection: "on" }, { has_app: false }] as const) {
    assert.equal(phones.ringsApp({ ...person, ...APP, ...other }), false);
  }
});

test("one press rings their app, with nothing about a link before it", async () => {
  await ringApp();
  assert.deepEqual(open!.went, [], "it doesn't go on to the page for ordinary phones");
  assert.ok(open!.text().includes(t.aboutJoin));
  assert.ok(!open!.text().includes(en.ring.appOrLink));
  assert.ok(buttons().includes(en.ring.callNow) && !buttons().includes(en.ring.makeLink));
  await open!.press(en.ring.callNow);
  assert.equal(posts("/api/calls"), 1);
  await shows(en.ring.phoneRinging);
  assert.ok(open!.text().includes(en.ring.ifNoAnswer));
});

test("if the app is gone from their phone by then, there is the link", async () => {
  await ringApp(ALL, {}, false);
  await open!.press(en.ring.callNow);
  await shows(en.ring.nowSend(name));
});

test("outside the times that suit them it asks first, and speaks of no link", async () => {
  await ringApp(ALL, { suits_now: false });
  await open!.press(en.ring.callNow);
  assert.equal(posts("/api/calls"), 0);
  assert.ok(open!.text().includes(en.ring.callAnyway(name)) && !buttons().includes(en.ring.confirm));
  await open!.press(en.ring.callNow);
  assert.equal(posts("/api/calls"), 1);
});

test("their ordinary phone and a link are still there, as another way", async () => {
  const phone = [t.onTheirPhone, `/phone?person=${id}&phone=1`];
  const link = [en.account.linkInstead, `/ring?person=${id}&link=1`];
  await ringApp();
  for (const one of [phone, link]) assert.ok(links().some((found) => String(found) === String(one)), one[0]);
  open!.leave();
  await ringApp(plain); // no ordinary phone is rung for this user
  assert.ok(!links().some(([text]) => text === t.onTheirPhone));
  assert.ok(links().some((found) => String(found) === String(link)));
  open!.leave();
  await ringApp(ALL, {}, true, { byLink: true });
  assert.ok(buttons().includes(en.ring.makeLink) && !open!.text().includes(t.aboutJoin));
});

test("the page for ordinary phones leads to their app, unless that phone was asked for", async () => {
  assert.deepEqual((await phone({}, ALL, APP)).went, [`/ring?person=${id}`]);
  open!.leave();
  answers[PATH] = { ...person, ...APP };
  answers[`${PATH}/ways`] = best;
  await show(PhoneScreen, { personId: String(id), ordinary: true }, en, ALL);
  assert.deepEqual(open!.went, []);
  assert.ok(buttons().includes(en.ring.callNow));
  open!.leave();
  // Nothing can ring any more once they are there: the page that says why, not a circle.
  assert.deepEqual((await ringBy("line", { way: "link", cannot: "no_number" }, APP)).went, [`/phone?person=${id}&phone=1`]);
});

// --- our own line and WhatsApp, where the AI is in the room

const CALLED = "/api/calls/c2";
async function ringBy(by: "line" | "whatsapp" | null, ways: object = {}, more: object = {}) {
  answers["/api/people"] = [{ ...person, ...more }];
  answers["/api/me"] = ALL;
  answers[`${PATH}/ways`] = { ...best, way: by ?? "agent", ...ways };
  answers[`POST ${PATH}/phone-call`] = { id: "c2", host_key: "k", person: name };
  answers[CALLED] ??= { state: "waiting" };
  return show(RingScreen, { personId: String(id), inSetup: false, byLink: false, by, way: "recorded" }, en, ALL);
}

test("/ring without a word goes to the page that rings, and with a link stays", async () => {
  assert.deepEqual((await ringBy(null)).went, [`/phone?person=${id}`]);
  open!.leave();
  answers["/api/people"] = [person];
  await show(RingScreen, { personId: String(id), inSetup: false, byLink: true, way: "recorded" }, en, ALL);
  assert.deepEqual(open!.went, []);
  assert.ok(buttons().includes(en.ring.makeLink));
});

test("on our own line the AI gets ready first, then their phone rings once, and then it is a call as by link", async () => {
  await ringBy("line");
  assert.ok(open!.text().includes(t.aboutJoin) && !open!.text().includes(en.ring.makeLink));
  assert.ok(!open!.text().includes(en.ring.howToOpen), "a copied voice never opens on a phone");
  await open!.press(en.ring.callNow);
  assert.deepEqual(sent, [{ path: `${PATH}/phone-call`, method: "POST", json: { confirmed: false, way: "line" } }]);
  assert.ok(open!.text().includes(t.gettingReadyText));
  answers[CALLED] = { state: "ready" };
  await until(() => posts(`${CALLED}/dial`) > 0, "the ring");
  assert.deepEqual(sent.at(-1)?.json, {});
  answers[CALLED] = { state: "ringing" };
  await shows(en.ring.phoneRinging);
  answers[CALLED] = { state: "ready" }; // an answer that was late
  await shows(t.gettingReady);
  await asksAgain(3, CALLED);
  assert.equal(posts(`${CALLED}/dial`), 1);
  answers[CALLED] = { state: "checking_me", seconds_left: 20 };
  await shows(en.ring.free(name));
  assert.ok(buttons().includes(en.ring.join));
});

test("nobody picked up, on our own line: why, and what else there is", async () => {
  for (const [outcome, text] of [
    ["line_busy", en.timed.busy], ["not_picked_up", en.timed.no_answer], ["not_reachable", t.notReachable],
    ["hung_up", t.hungUp], ["not_placed", en.timed.failed],
  ]) {
    delete answers[CALLED];
    await ringBy("whatsapp");
    await open!.press(en.ring.callNow);
    answers[CALLED] = { state: "ended", outcome };
    await shows(text);
    assert.ok(buttons().includes(en.ring.ringAgain));
    assert.ok(links().some(([text]) => text === en.account.linkInstead));
    assert.equal(kept.size, 0);
    open!.leave();
  }
});

test("hanging up before they pick up stops the ringing, and so does another page", async () => {
  await ringBy("line");
  await open!.press(en.ring.callNow);
  answers[CALLED] = { state: "ringing" };
  await shows(en.ring.phoneRinging);
  await open!.press(t.hangUp);
  await shows(t.gaveUp);
  assert.deepEqual(sent.at(-1), { path: `${CALLED}/dial`, method: "DELETE", json: null });
  open!.leave();
  delete answers[CALLED];
  await ringBy("line");
  await open!.press(en.ring.callNow);
  sent = [];
  open!.leave();
  assert.deepEqual(sent, [{ path: `${CALLED}/dial`, method: "DELETE", json: null }]);
});

test("an answer that comes just after hanging up doesn't make the phone ring again on the screen", async () => {
  await ringBy("line");
  await open!.press(en.ring.callNow);
  answers[CALLED] = { state: "ringing" };
  await shows(en.ring.phoneRinging);
  const real = globalThis.fetch;
  let arrives: (() => void) | null = null;
  globalThis.fetch = (async (path: string, ask?: { method?: string }) => {
    if (path === `${CALLED}/dial`) {
      // Right behind this one, before the page has stopped listening.
      void (async () => {
        for (let turn = 0; turn < 20; turn++) await null;
        arrives?.();
      })();
    }
    if (path !== CALLED) return real(path, ask as RequestInit);
    await new Promise<void>((done) => (arrives = done));
    return { ok: true, json: async () => ({ state: "ringing" }) };
  }) as typeof fetch;
  await until(() => arrives !== null, "a question that is still open");
  await open!.press(t.hangUp);
  await shows(t.gaveUp);
  assert.ok(!open!.text().includes(en.ring.phoneRinging));
});

test("loaded again on our own line, the call is found, or said to be over", async () => {
  await ringBy("line");
  await open!.press(en.ring.callNow);
  answers[CALLED] = { state: "ready" };
  await until(() => kept.size === 1, "what is kept of the call");
  const before = new Map(kept);
  open!.leave();
  kept = new Map(before);
  answers[CALLED] = { state: "companion" };
  await ringBy("line");
  await until(() => buttons().includes(en.ring.join), "Join");
  assert.equal(posts(`${CALLED}/dial`), 1);
  open!.leave();
  kept = new Map(before);
  answers[CALLED] = { state: "connected", outcome: "connected" };
  await ringBy("line");
  await shows(t.leftPage);
});

test("if no phone can ring after all, /ring leads to the page that says why", async () => {
  assert.deepEqual((await ringBy("line", { way: "link", cannot: "rang_enough" })).went, [`/phone?person=${id}`]);
});

// --- missed calls

test("a missed call names the number, never the person, and can be put away", async () => {
  const { MissedCalls, MissedNumber } = await import("../components/missed-calls.tsx");
  const one = { id: "8d5a2f60-0000-4000-8000-000000000001", person_id: id, name, at: new Date().toISOString() };
  answers["/api/missed-calls"] = { number: "+91 55500 12345", calls: [one] };
  await show(MissedCalls, { turn: 1 }, en, ALL);
  assert.ok(open!.text().includes(t.missed.rang(name)) && /number/.test(t.missed.rang(name)));
  assert.ok(links().some(([, to]) => to === `/phone?person=${id}`));
  answers["/api/missed-calls"] = { number: null, calls: [] };
  await open!.press(t.missed.away);
  assert.deepEqual(sent, [{ path: `/api/missed-calls/${one.id}`, method: "DELETE", json: null }]);
  assert.equal(open!.text(), "");
  answers["/api/missed-calls"] = { number: "+91 55500 12345", calls: [] };
  await show(MissedNumber, {}, en, ALL);
  assert.ok(open!.text().includes("+91 55500 12345") && open!.text().includes(t.missed.about));
  assert.match(t.missed.about, /busy tone. That is right, and it costs them nothing/);
});

// --- WhatsApp

const whatsapp = async (state: string, more: object = {}) => {
  const { OnWhatsapp } = await import("../app/(app)/people/[id]/on-whatsapp.tsx");
  answers[`${PATH}/whatsapp`] = { on: true, state, asked_at: "2026-12-28T10:00:00Z", until: null, may_ask: true, ...more };
  return show(OnWhatsapp, { person }, en, ALL);
};

test("WhatsApp: each state in its own words, and asked only where it may be", async () => {
  const w = t.whatsapp;
  assert.equal((await whatsapp("allowed", { on: false })).text(), "");
  await whatsapp("not_asked");
  assert.ok(open!.text().includes(w.about) && open!.text().includes(w.next) && buttons().includes(w.ask));
  answers[`${PATH}/whatsapp`] = { on: true, state: "asked", asked_at: "2026-12-28T10:00:00Z", until: null, may_ask: false };
  await open!.press(w.ask);
  assert.equal(posts(`${PATH}/whatsapp/ask`), 1);
  assert.ok(open!.text().includes(w.asked("28 December")) && !buttons().includes(w.ask));
  await whatsapp("allowed", { until: "2027-01-04T10:00:00Z", may_ask: false });
  assert.ok(open!.text().includes(w.allowed) && open!.text().includes(w.until("4 January")));
  await whatsapp("refused");
  assert.ok(open!.text().includes(w.refused) && !buttons().includes(w.ask), "a no is a no");
  await whatsapp("over", { may_ask: false });
  assert.ok(open!.text().includes(w.over) && open!.text().includes(w.wait));
});

// --- money

const money = { on: true, minutes_left: 72, plan: { key: "family", until: "2027-01-30T00:00:00Z" }, can_pay: true,
  plans: [{ key: "small", minutes: 30, price_paise: 19900, days: 30 }], lines: [] as MoneyLine[] };
const minutes = async (more: object = {}, search = "") => {
  const { PhoneMinutes } = await import("../components/phone-minutes.tsx");
  (globalThis as unknown as { window: { location: { search: string } } }).window.location.search = search;
  answers["/api/phone-money"] = { ...money, ...more };
  return show(PhoneMinutes, {}, en, ALL);
};

test("rupees come from whole paise, without a rounding", () => {
  const { rupees } = phones;
  assert.equal(rupees(19900, "en-IN"), "₹199");
  assert.equal(rupees(169950, "en-IN"), "₹1,699.50");
  assert.equal(rupees(5, "en-IN"), "₹0.05");
  assert.equal(rupees(-19900, "en-IN"), "−₹199");
  assert.equal(rupees(1010, "en-IN"), "₹10.10");
  for (let paise = 0; paise < 100_000; paise += 7) {
    const [whole, rest = "0"] = rupees(paise, "en-IN").slice(1).replaceAll(",", "").split(".");
    assert.equal(Number(whole) * 100 + Number(rest), paise);
  }
});

test("buying goes to Razorpay's page, and to no page that isn't secure", async () => {
  await minutes();
  assert.ok(open!.text().includes(t.minutesLeft("72")) && open!.text().includes(t.money.until("30 January")));
  answers["POST /api/phone-money/buy"] = { url: "https://pay.example.test/x" };
  const plan = t.money.plan("30", "₹199", "30");
  await open!.press(plan);
  assert.deepEqual(sent.map((one) => [one.method, one.path]), [["POST", "/api/phone-money/buy"], ["GO", "https://pay.example.test/x"]]);
  assert.deepEqual(sent[0].json, { plan: "small" });
  sent = [];
  await minutes();
  answers["POST /api/phone-money/buy"] = { url: "javascript:alert(1)" };
  await open!.press(plan);
  assert.ok(!sent.some((one) => one.method === "GO") && open!.text().includes(t.money.cannotPay));
  await minutes({ can_pay: false });
  assert.ok(!buttons().includes(plan) && open!.text().includes(t.money.cannotPay));
  assert.equal((await minutes({ on: false })).text(), "");
});

test("back from paying, it says that the money is awaited until it has arrived", async () => {
  const bought = (at: string) => ({ at, kind: "bought" as const, minutes: 30, paise: 19900, name: null });
  phones.noteBefore([bought("2026-12-01T00:00:00Z")]);
  await minutes({ lines: [bought("2026-12-01T00:00:00Z")] }, "?bought=1");
  assert.ok(open!.text().includes(t.money.waiting) && !open!.text().includes(t.money.arrived));
  answers["/api/phone-money"] = { ...money, lines: [bought("2026-12-30T00:00:00Z"), bought("2026-12-01T00:00:00Z")] };
  await shows(t.money.arrived);
  assert.ok(!open!.text().includes(t.money.waiting));
  // In another tab nothing was noted, so only a fresh one counts.
  kept.clear();
  assert.equal(phones.hasArrived([bought(new Date(Date.now() - 60_000).toISOString())]), true);
  assert.equal(phones.hasArrived([bought("2026-12-01T00:00:00Z")]), false);
  assert.equal(phones.hasArrived([]), false);
});

test("the lines say which way the minutes went, whatever their sign", async () => {
  const at = "2026-12-29T10:00:00Z";
  await minutes({ lines: [
    { at, kind: "used", minutes: 4.5, paise: null, name },
    { at, kind: "used", minutes: -2, paise: null, name: null },
    { at, kind: "given_back", minutes: 30, paise: 19900, name: null },
    { at, kind: "free", minutes: 10, paise: null, name: null },
  ] });
  const shown = open!.all("li").map((one) => one.text);
  assert.ok(shown[0].includes(t.money.usedWith(name)) && shown[0].endsWith("−4.5 min"));
  assert.ok(shown[1].startsWith(t.money.used) && shown[1].endsWith("−2 min"));
  assert.ok(shown[2].includes("₹199") && shown[2].endsWith("+30 min"));
  assert.ok(shown[3].endsWith("+10 min"));
});

test("the user's own number is saved, shown only by its ending, and removed", async () => {
  const { OwnNumber } = await import("../components/own-number.tsx");
  const FormDataBefore = globalThis.FormData;
  Object.assign(globalThis, { FormData: class { get() { return "+91 55500 12345"; } } });
  answers["/api/me/own-number"] = { ending: null };
  await show(OwnNumber, {}, en, ALL);
  refuse["PUT /api/me/own-number"] = [422, "no"];
  await open!.submit();
  assert.ok(open!.text().includes(en.line.wrong));
  refuse = {};
  answers["/api/me/own-number"] = { ending: "2345" };
  await open!.submit();
  assert.deepEqual(sent.at(-1), { path: "/api/me/own-number", method: "PUT", json: { phone: "+91 55500 12345" } });
  assert.ok(open!.text().includes(en.line.ending("2345")) && !open!.text().includes("55500"));
  await open!.press(en.line.forget);
  assert.equal(sent.at(-1)?.method, "DELETE");
  Object.assign(globalThis, { FormData: FormDataBefore });
});

// --- what the browser remembers

test("what is kept of a call is only for that person, for an hour, and goes with the space", () => {
  const { begun, keepTogether, keptTogether, forgetPhoneCalls } = phones;
  keepTogether(begun(id, { id: "c1", url: "u", token: "a" }));
  assert.equal(keptTogether(id)?.id, "c1");
  assert.equal(keptTogether(id + 1), null);
  later = 61 * 60_000;
  assert.equal(keptTogether(id), null);
  later = 0;
  kept.set("phone-call", "not json");
  assert.equal(keptTogether(id), null);
  keepTogether(begun(id, { id: "c1", url: "u", token: "a" }));
  forgetPhoneCalls();
  assert.equal(kept.size, 0);
});

test("a clock for a talk", () => {
  assert.deepEqual([0, 7_000, 247_900, 3_600_000, -5].map(phones.lasted), ["0:00", "0:07", "4:07", "60:00", "0:00"]);
});
