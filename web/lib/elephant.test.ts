import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { sound, wait, withSound } from "./testing/sound.ts";
import type { Card } from "./tell.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";

/** What is counted on the elephant's screen, "That's wrong", and what the two said. */

withSound();
const { hush } = await import("./elephant-voice.ts");
const { keepLate } = await import("./at-once.ts");
const { keepHelp } = await import("./late.ts");
const { goOnHere } = await import("./focus.ts");
const { closed, shows } = await import("./tally.ts");

type Asked = { path: string; method: string; json?: Record<string, unknown> };
let asked: Asked[] = [];
let answers: Record<string, () => Response | Promise<Response>> = {};

globalThis.fetch = (async (path: string, { method = "GET", body }: RequestInit = {}) => {
  asked.push({ path, method, json: typeof body === "string" ? JSON.parse(body) : undefined });
  const answer = answers[`${method} ${path.split("?")[0]}`];
  return answer ? answer() : new Response("{}", { status: 404 });
}) as typeof fetch;

beforeEach(() => {
  hush();
  keepLate(null);
  keepHelp(null);
  shows(null);
  Object.assign(sound, { loud: [0.05], runs: true, refused: false, broken: false });
  asked = [];
  answers = {};
});

const me = { tell_speaks: false, can_tell: true };
const nani = { id: 3, name: "Nani" };
const counts = () =>
  asked.filter(({ path }) => path === "/api/tell/count").map(({ json }) => json);
const sentences = () => asked.filter(({ path }) => path === "/api/tell/sentence");
const only = (what: string, task: string | null) => [{ what, language: "en", task }];

let number = 0;
/** As the server answers: each sentence has its own proof. */
function said(text: string, card: Partial<Card>): Card {
  const told = { text, language: "en" as const, to_send: text.replace("Nani", "…"), ticket: `t${++number}` };
  return { outcome: "card", checked: true, told, ...card };
}

type Page = Awaited<ReturnType<typeof screen>>;

/** The elephant's screen, with a chat that Today would hold. */
async function telling() {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const ended: unknown[] = [];
  const props: Record<string, unknown> = {
    suggestion: null,
    onClose: (noted?: string) => ended.push(noted),
    chat: [],
    onChat: (change: (chat: unknown[]) => unknown[]) => {
      props.chat = change(props.chat as unknown[]);
    },
  };
  const page = await screen(TellScreen, props, en, me);
  return Object.assign(page, { props, ended });
}

async function tell(page: Page, card: Card | Response) {
  answers["POST /api/tell"] = () => (card instanceof Response ? card : Response.json(card));
  await page.press(en.moment.say);
  await page.press(en.record.stop);
  await wait(30);
  await page.settle();
}

const buttons = (page: Page) => page.all("button").map(({ text }) => text);
const link = (page: Page, text: string) => page.all("a").find((one) => one.text === text);
const call = () => said("Call Nani", { task: "call", person: nani });

// --- pressed or closed

test("a press counts once, and leaving afterwards adds nothing", async () => {
  const page = await telling();
  await tell(page, call());
  assert.deepEqual(counts(), []);
  (link(page, en.tell.yesCall)?.props.onClick as () => void)();
  page.leave();
  assert.deepEqual(counts(), only("pressed", "call"));
});

test("leaving, or saying something else, counts as closed, also only once", async () => {
  for (const leave of [(page: Page) => page.leave(), (page: Page) => page.press(en.tell.again)]) {
    asked = [];
    const page = await telling();
    await tell(page, call());
    await leave(page);
    page.leave();
    assert.deepEqual(counts(), only("closed", "call"));
  }
});

test("coming back to a card that was counted doesn't count it again", async () => {
  const page = await telling();
  await tell(page, call());
  await page.again(); // away and back
  page.leave();
  assert.deepEqual(counts(), only("closed", "call"));
});

test("choosing who is meant isn't the end of it, and saving is", async () => {
  const page = await telling();
  const who = { outcome: "who", task: "talked", could_be: [nani, { id: 4, name: "Nina" }] } as const;
  await tell(page, said("I talked to Nani", { ...who, could_be: [...who.could_be] }));
  await page.press("Nani");
  assert.deepEqual(counts(), []);
  answers["POST /api/people/3/talked"] = () => new Response(null, { status: 204 });
  await page.press(en.today.weTalked);
  page.leave();
  assert.deepEqual(counts(), only("pressed", "talked"));
});

test("what has nothing to press is neither", async () => {
  for (const card of [
    said("Help", { task: "help" }),
    said("Blue", { outcome: "missed" }),
    said("Call Sunita", { outcome: "unknown", task: "call", word: "Sunita" }),
    said("Who should I call?", { task: "suggest" }), // and there is nobody
  ]) {
    const page = await telling();
    await tell(page, card);
    page.leave();
  }
  assert.deepEqual(counts(), []);
});

test("a count that fails is dropped without a word", async () => {
  answers["POST /api/tell/count"] = () => Promise.reject(new TypeError("offline"));
  const page = await telling();
  await tell(page, call());
  await page.press(en.tell.wrong);
  await wait(10);
  assert.ok(page.text().includes(en.tell.maySend));
  assert.ok(!page.text().includes(en.didntSave));
  page.leave();
});

// --- "That's wrong"

test("the press only counts, and the question comes after it with No first", async () => {
  const page = await telling();
  await tell(page, call());
  assert.ok(!page.text().includes(en.tell.maySend));
  await page.press(en.tell.wrong);
  assert.deepEqual(counts(), only("wrong", "call"));
  assert.deepEqual(sentences(), []);
  assert.deepEqual(buttons(page).slice(-2), [en.tell.sendNo, en.tell.sendYes]);
  // The keyboard goes to "No", so that Enter sends nothing.
  const first = page.all("button").filter(({ props }) => props.ref === goOnHere);
  assert.deepEqual(first.map(({ text }) => text), [en.tell.sendNo]);
  const shown = page.all("p").find(({ props }) => props.id === "to-send");
  assert.equal(shown?.text, "Call …"); // what would be sent, not what was said
  await page.press(en.tell.sendNo);
  assert.deepEqual(sentences(), []);
  assert.ok(page.text().includes(en.tell.counted) && !page.text().includes(en.tell.maySend));
  page.leave();
});

test("after a yes exactly what was shown is sent, with nothing about them", async () => {
  answers["POST /api/tell/sentence"] = () => new Response("{}", { status: 503 });
  const card = call();
  const page = await telling();
  await tell(page, card);
  await page.press(en.tell.wrong);
  await page.press(en.tell.sendYes);
  assert.ok(page.text().includes(en.didntSave)); // and it can be tried again
  answers["POST /api/tell/sentence"] = () => new Response(null, { status: 204 });
  await page.press(en.tell.sendYes);
  assert.deepEqual(sentences().at(-1)?.json, {
    said: "Call …",
    language: "en",
    outcome: "card",
    task: "call",
    ticket: card.told?.ticket,
  });
  assert.ok(page.text().includes(en.about.thanks));
  page.leave();
});

test("the proof fits what the server sent, also after they said who is meant", async () => {
  answers["POST /api/tell/sentence"] = () => new Response(null, { status: 204 });
  const page = await telling();
  await tell(page, said("I talked to Nani", { outcome: "who", task: "talked", could_be: [nani, { id: 4, name: "Nina" }] }));
  await page.press("Nani");
  await page.press(en.tell.wrong);
  await page.press(en.tell.sendYes);
  assert.equal(sentences()[0].json?.outcome, "who");
  page.leave();
});

test("nothing is asked or counted where someone may need help", async () => {
  for (const card of [
    said("She fell", { outcome: "danger" }),
    said("Call Nani", { task: "call", person: nani, checked: false }),
    new Response("{}", { status: 502 }),
  ]) {
    const page = await telling();
    await tell(page, call());
    await page.press(en.tell.again);
    asked = [];
    await tell(page, card);
    assert.ok(page.all("a").some(({ props }) => props.href === "tel:112"));
    assert.ok(!buttons(page).includes(en.tell.wrong));
    assert.ok(!page.text().includes("Call Nani ") && !page.text().includes(en.tell.before));
    page.leave();
    assert.deepEqual(counts(), []);
  }
});

test("after a sentence that he missed, one that nobody could check shows 112", async () => {
  const { TellScreen } = await import("../app/(app)/tell-screen.tsx");
  const refused = (status: number, code: string) => () =>
    new Response(JSON.stringify({ code, detail: code }), { status });
  const failures: [string, () => Response | Promise<Response>][] = [
    ["422", refused(422, "silent")],
    ["429", refused(429, "visitor")],
    ["500", refused(500, "")],
    ["502", refused(502, "")],
    ["no network", () => Promise.reject(new TypeError("offline"))],
  ];
  const has112 = (page: Page) => page.all("a").some(({ props }) => props.href === "tel:112");
  for (const tell_speaks of [false, true]) {
    for (const [name, answer] of failures) {
      const about = `${name}, ${tell_speaks}`;
      const props = { suggestion: null, onClose: () => {}, chat: [], onChat: () => {} };
      const page = await screen(TellScreen, props, en, { ...me, tell_speaks });
      await tell(page, said("Blue", { outcome: "missed", said: "Blue" }));
      assert.equal(has112(page), false, about);
      answers["POST /api/tell"] = answer;
      await page.press(en.moment.say);
      await page.press(en.record.stop);
      await wait(30);
      await page.settle();
      assert.equal(has112(page), true, about);
      assert.ok(!buttons(page).includes(en.tell.wrong), about);
      page.leave();
    }
  }
});

test("after a try the longest example goes, so that That's wrong stands above the tabs", async () => {
  const page = await telling();
  assert.ok(page.text().includes(en.tell.sayRemind));
  await tell(page, said("Blue", { outcome: "missed", said: "Blue" }));
  assert.ok(page.text().includes(en.tell.sayCall) && page.text().includes(en.tell.sayLast));
  assert.ok(!page.text().includes(en.tell.sayRemind));
  assert.ok(buttons(page).includes(en.tell.wrong));
  page.leave();
});

test("a sentence without a proof is only counted", async () => {
  const page = await telling();
  await tell(page, said("Call Nani", { task: "call", person: nani, told: { text: "Call Nani", language: "en" } }));
  await page.press(en.tell.wrong);
  assert.ok(page.text().includes(en.tell.counted) && !page.text().includes(en.tell.maySend));
  page.leave();
});

test("the thanks promise nothing, and the hint names all that goes, also the day", () => {
  // A count that fails is dropped, so nobody is told that it was counted.
  const says: Record<string, [thanks: string, day: string]> = {
    en: ["Thank you.", "the day"],
    hi: ["धन्यवाद।", "आज का दिन"],
    mr: ["धन्यवाद.", "आजचा दिवस"],
    gu: ["આભાર.", "આજનો દિવસ"],
    pa: ["ਧੰਨਵਾਦ।", "ਅੱਜ ਦਾ ਦਿਨ"],
    ta: ["நன்றி.", "என்ன நாள்"],
    te: ["ధన్యవాదాలు.", "తేదీ"],
    kn: ["ಧನ್ಯವಾದಗಳು.", "ದಿನ"],
    ml: ["നന്ദി.", "ദിവസ"],
    od: ["ଧନ୍ୟବାଦ।", "ଆଜିର ଦିନ"],
    bn: ["ধন্যবাদ।", "আজকের দিন"],
  };
  for (const [language, [thanks, day]] of Object.entries(says)) {
    const flat = () =>
      JSON.parse(readFileSync(new URL(`./words/more/${language}.json`, import.meta.url), "utf8"));
    const { counted, sendHint } =
      language === "en" ? en.tell : language === "bn" ? bn.tell
      : { counted: flat()["tell.counted"], sendHint: flat()["tell.sendHint"] };
    assert.equal(counted, thanks, language);
    assert.ok(sendHint.split(/[.।]/)[0].includes(day) || sendHint.split(/[.।]/)[1].includes(day), language);
  }
});

test("nobody is promised that a sender can't be guessed", async () => {
  const read = (path: string) =>
    readFileSync(new URL(`../../${path}`, import.meta.url), "utf8").replace(/\s+(-- )?/g, " ");
  const { elephant: owner } = await import("../app/(app)/admin/texts.ts");
  assert.match(owner.sentAbout, /isn’t saved who it was\. With few users you may still be able to guess/);
  assert.match(owner.fewHint, /Five can still all be from one person/);
  assert.match(read("docs/admin-app.md"), /it isn't saved who sent it\. With few users the owner may still be able to guess/);
  assert.match(read("docs/admin-app.md"), /five sentences, which can all be one person's/);
  const migration = read("supabase/migrations/20261228170000_elephant_counts.sql");
  assert.match(migration, /the five are sentences, not people/);
  const all = [JSON.stringify(owner), read("docs/admin-app.md"), migration, read("web/app/privacy/page.tsx")];
  for (const text of all) {
    assert.doesNotMatch(text, /[Nn]obody can (tell|see) who|can't be told from the page|[Nn]othing says who sent/);
  }
});

// --- what the two said

test("the card is his answer, and after it both stand there, with the ones before in one line", async () => {
  const page = await telling();
  await tell(page, call());
  assert.equal(page.all("details").length, 0);
  assert.ok(page.text().includes("Call Nani")); // theirs, above the card
  assert.equal(page.all("h1")[0].text, en.tell.call("Nani"));
  await page.press(en.tell.again);
  assert.ok(page.all("p").some(({ text }) => text.endsWith(`: ${en.tell.call("Nani")}`)));
  assert.equal(page.all("details").length, 0);

  await tell(page, said("Blue", { outcome: "missed", said: "Blue" }));
  assert.equal(page.all("details").length, 1);
  assert.equal(page.all("p").filter(({ text }) => text.includes("Blue")).length, 1); // said once
  for (const text of ["One", "Two", "Three", "Four"]) {
    await tell(page, said(text, { outcome: "missed", said: text }));
  }
  assert.equal((page.props.chat as unknown[]).length, 4); // the last few only
  assert.ok(!page.text().includes("Blue"));
  page.leave();
});

test("what they said is kept nowhere but in the page that is open", () => {
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  for (const path of ["tell-chat", "tell-screen", "tell-wrong", "today-screen"]) {
    assert.doesNotMatch(read(`app/(app)/${path}.tsx`), /Storage|cookie|indexedDB|console\./, path);
  }
  assert.doesNotMatch(read("lib/tally.ts"), /Storage|cookie|console\.|text|person/);
  // Every visit to Today is a new one.
  assert.match(read("app/(app)/page.tsx"), /<Fresh>\s*<TodayScreen \/>\s*<\/Fresh>/);
  assert.match(read("app/(app)/today-screen.tsx"), /useState<Exchange\[\]>\(\[\]\)/);
});

test("/privacy says what is counted, and the one exception to keeping no words", () => {
  const page = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8").replace(/\s+/g, " ");
  assert.match(page, /neither the recording nor the words, unless you choose to send one sentence to the maker/);
  assert.match(page, /They never hold what you said, a name or whose it was, and they go after 90 days/);
  assert.match(page, /Only if you say yes, we keep those words, their language, the day and what he understood/);
  assert.match(page, /We don’t save who sent it, though while few people use the app the maker may be able to guess\. So it also stays when you delete everything/);
  const python = readFileSync(new URL("../../backend/src/elefonto/core/elephant.py", import.meta.url), "utf8");
  assert.match(python, /SENTENCES_KEPT = timedelta\(days=30\)/);
  assert.match(python, /COUNTS_KEPT = timedelta\(days=90\)/);
});

test("closing a card that was never there does nothing", () => {
  closed();
  assert.deepEqual(counts(), []);
});
