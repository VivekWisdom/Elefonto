import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** The chat on a person's page: what is in it, and what must stand above it. */

const asked: string[] = [];
let answers: Record<string, unknown> = {};
/** What never answers, and what answers with an error. */
let [silent, broken]: string[][] = [[], []];

const space = madeUpSpace(en);
const theirs = space(`/api/people/${AGREED}`) as { recaps: object[]; name: string };
const [sample] = theirs.recaps;
const CHAT = `/api/people/${AGREED}/chat`;
const HELP = `${CHAT}/help`;

const recap = { kind: "recap", at: "2026-12-10T10:00:00Z", recap: sample };
const talked = { kind: "talked", at: "2026-12-11T10:00:00Z" };
const sent = {
  kind: "message", at: "2026-12-12T10:00:00Z", id: "m1", text: "<b>Hi</b> www.example.com",
  says: null, language: "hi", in_voice: false, opened: true, urgent: false,
};
const answer = {
  kind: "answer", at: "2026-12-13T10:00:00Z", id: "m1", text: "ठीक हूँ", shown: "I am fine", urgent: false,
};

beforeEach(() => {
  asked.length = 0;
  [silent, broken] = [[], []];
  answers = {
    "/api/me": { ...madeUpMe(en), can_chat: true },
    [CHAT]: { entries: [recap, talked, sent, answer], more: false },
    [HELP]: null,
  };
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/1", search: "", origin: "https://example.test" } },
    fetch: async (path: string, { method = "GET" }: RequestInit = {}) => {
      asked.push(`${method} ${path}`);
      const plain = path.split("?")[0];
      if (method === "DELETE") return new Response(null, { status: 204 });
      if (silent.includes(plain)) return new Promise<Response>(() => null);
      if (broken.includes(plain)) return Response.json({}, { status: 503 });
      return Response.json(plain in answers ? answers[plain] : (space(plain) ?? []));
    },
  });
});

const page = async () => {
  const { PersonScreen } = await import("../app/(app)/people/[id]/person-screen.tsx");
  return screen(PersonScreen, { id: String(AGREED) }, en);
};
const box = (shown: Awaited<ReturnType<typeof page>>) =>
  shown.all("div").find((one) => one.props.role === "log");

test("without the switch the page is as before and asks for no chat", async () => {
  answers["/api/me"] = { ...madeUpMe(en), can_chat: false };
  const shown = await page();
  assert.ok(!asked.some((one) => one.includes("/chat")));
  assert.equal(box(shown), undefined);
  for (const text of [en.chat.onlyYou, en.chat.recap, en.chat.talked]) {
    assert.ok(!shown.text().includes(text), text);
  }
  assert.match(shown.text(), new RegExp(en.recap.shared)); // the newest recap, in full
});

test("the chat has all of it once, in order, and takes the place of the lists", async () => {
  const shown = await page();
  const text = box(shown)!.text;
  const places = [en.chat.recap, en.chat.talked, sent.text, answer.shown].map((one) => text.indexOf(one));
  assert.ok(places.every((at) => at >= 0), String(places));
  assert.deepEqual([...places].sort((a, b) => a - b), places);
  assert.equal(shown.text().split(en.recap.nextTime).length, 2); // the recap isn't there twice
  assert.ok(!shown.all("summary").some((one) => one.text.includes(en.person.chats)));
  // What else the page has can still be reached.
  for (const rest of [en.thread.title, en.moment.title, en.declutter.theirSettings(theirs.name)]) {
    assert.ok(shown.text().includes(rest), rest);
  }
});

test("a recap says that only the user sees it, also while it is shut, and a sample is labelled", async () => {
  const shown = await page();
  const card = shown.all("summary").find((one) => one.text.includes(en.chat.recap))!;
  assert.ok(card.text.includes(en.chat.onlyYou));
  assert.ok(card.text.includes(en.person.sample));
  assert.ok(shown.text().includes(en.person.samples));
  const looks = (tag: string, text: string) =>
    String(shown.all(tag).find((one) => one.text.includes(text))!.props.className);
  assert.match(looks("details", en.chat.recap), /border-dashed/);
  assert.doesNotMatch(looks("p", sent.text), /border-dashed/);
});

test("a text is shown as it is: no HTML and nothing to press in it", async () => {
  const shown = await page();
  assert.ok(shown.all("p").some((one) => one.text.endsWith(sent.text)));
  assert.equal(shown.all("b").length, 0);
  assert.ok(!shown.all("a").some((one) => one.text.includes("example.com")));
  for (const file of ["../components/chat.tsx", "../app/message/message-screen.tsx"]) {
    const source = readFileSync(new URL(file, import.meta.url), "utf8");
    assert.doesNotMatch(source, /dangerouslySetInnerHTML|innerHTML/, file);
  }
});

test("someone who may need help stands above the chat and everything else, in no fold", async () => {
  const help = { ...answer, shown: "I fell", urgent: true };
  answers[CHAT] = { entries: [recap], more: true };
  answers[HELP] = help;
  const shown = await page();
  const notice = shown.all("section").find((one) => "data-urgent" in one.props)!;
  assert.ok(notice.text.includes(en.family.sayUrgent) && notice.text.includes("I fell"));
  assert.ok(!shown.all("details").some((one) => one.text.includes("I fell")));
  assert.ok(!box(shown)!.text.includes("I fell"));
  const text = shown.text();
  assert.ok(text.indexOf("I fell") < text.indexOf(en.sendLink));
});

test("a stop they may have asked for and a missing yes stand above the chat too", async () => {
  answers[`/api/people/${AGREED}`] = {
    ...theirs, may_have_stopped: true, cannot_ring: "may_have_stopped",
  };
  let shown = await page();
  const above = (text: string) => {
    const at = shown.text().indexOf(text);
    assert.ok(at >= 0 && at < shown.text().indexOf(sent.text), text);
    assert.ok(!box(shown)!.text.includes(text), text);
  };
  above(en.person.didTheyStop);
  answers[`/api/people/${AGREED}`] = { ...theirs, consent_at: null, cannot_ring: "no_consent" };
  shown = await page();
  above(en.person.withoutAccount); // under the button that invites them
});

test("earlier parts come above, asked for by the time of the oldest one shown", async () => {
  answers[CHAT] = { entries: [sent, answer], more: true };
  const shown = await page();
  answers[CHAT] = { entries: [recap, talked], more: false };
  await shown.press(en.chat.older);
  assert.ok(asked.at(-1)!.endsWith(`&before=${encodeURIComponent(sent.at)}`));
  const text = box(shown)!.text;
  assert.ok(text.indexOf(en.chat.talked) < text.indexOf(sent.text));
  assert.ok(!shown.all("button").some((one) => one.text === en.chat.older));
});

test("one message can be deleted, and the chat is read again", async () => {
  const shown = await page();
  await shown.press(en.family.sayRemove);
  assert.ok(asked.includes(`DELETE /api/people/${AGREED}/messages/m1`));
  assert.ok(asked.slice(-2).includes(`GET ${HELP}`)); // the box goes if that was the one
  assert.ok(asked.slice(-2).some((one) => one.startsWith(`GET ${CHAT}?`)));
});

test("one whose answer may be a call for help is deleted only after a second press", async () => {
  answers[CHAT] = { entries: [{ ...sent, urgent: true }], more: false };
  const shown = await page();
  const deleted = () => asked.some((one) => one.startsWith("DELETE"));
  await shown.press(en.family.sayRemove);
  assert.ok(!deleted() && shown.text().includes(en.chat.removeHelp));
  await shown.press(en.keepIt);
  assert.ok(!deleted() && !shown.text().includes(en.chat.removeHelp));
  await shown.press(en.family.sayRemove);
  await shown.press(en.family.sayRemove);
  assert.ok(deleted());
});

test("an answer can be deleted alone, and one that may be a call for help only after a warning", async () => {
  let shown = await page();
  await shown.press(en.chat.removeAnswer);
  assert.ok(asked.includes(`DELETE /api/people/${AGREED}/messages/m1/answer`));
  asked.length = 0;
  answers[CHAT] = { entries: [sent, { ...answer, urgent: true }], more: false };
  shown = await page();
  await shown.press(en.chat.removeAnswer);
  assert.ok(!asked.some((one) => one.startsWith("DELETE")));
  assert.ok(shown.text().includes(en.chat.mayBeHelp));
  await shown.press(en.chat.removeAnswer);
  assert.ok(asked.some((one) => one.startsWith("DELETE")));
});

test("a call for help whose words can't be opened still shows", async () => {
  answers[HELP] = { ...answer, text: "", shown: null, urgent: true };
  const shown = await page();
  assert.ok(shown.all("section").some((one) => "data-urgent" in one.props && one.text.includes(en.family.sayUrgent)));
});

test("the box for help waits for nothing else on the page, and outlives it", async () => {
  answers[HELP] = { ...answer, shown: "I fell", urgent: true };
  const person = `/api/people/${AGREED}`;
  silent = [person, CHAT];
  assert.ok((await page()).text().includes("I fell"));
  [silent, broken] = [[], [person, CHAT]];
  assert.ok((await page()).text().includes("I fell"));
  broken = ["/api/me"]; // we don't even know if there is a chat
  assert.ok((await page()).text().includes("I fell"));
});

test("the box for help is asked for again when it couldn't be read", async () => {
  const [real, later] = [globalThis.setInterval, [] as (() => void)[]];
  Object.assign(globalThis, { setInterval: (run: () => void) => later.push(run), clearInterval: () => null });
  try {
    broken = [HELP];
    const shown = await page();
    assert.equal(later.length, 1);
    broken = [];
    answers[HELP] = { ...answer, shown: "I fell", urgent: true };
    later[0]();
    await shown.sized(0);
    assert.ok(shown.text().includes("I fell"));
  } finally {
    globalThis.setInterval = real;
  }
});

test("the box is looked at again once the two have talked", async () => {
  answers[HELP] = { ...answer, shown: "I fell", urgent: true };
  answers[`/api/people/${AGREED}`] = { ...theirs, days_since: 3 };
  const shown = await page();
  answers[HELP] = null;
  await shown.press(en.person.talkedToday);
  assert.ok(!shown.text().includes("I fell"));
});

test("earlier ones that couldn't be read are not called something that wasn't saved", async () => {
  answers[CHAT] = { entries: [sent, answer], more: true };
  const shown = await page();
  broken = [CHAT];
  await shown.press(en.chat.older);
  assert.ok(shown.text().includes(en.chat.olderFailed));
  assert.ok(!shown.text().includes(en.didntSave));
  assert.ok(shown.text().includes(answer.shown));
});

test("a long name can break on the whole page", async () => {
  const shown = await page();
  const around = shown.all("div")[0];
  assert.match(String(around.props.className), /wrap-anywhere/);
  assert.ok(around.text.includes(theirs.name));
});

test("a text says if it was opened, and a message in a voice if it was heard", async () => {
  assert.ok((await page()).text().includes(en.chat.opened));
  answers[CHAT] = { entries: [{ ...sent, in_voice: true }], more: false };
  const text = (await page()).text();
  assert.ok(text.includes(en.family.sayHeard) && !text.includes(en.chat.opened));
});

test("an empty chat says so", async () => {
  answers[CHAT] = { entries: [], more: false };
  assert.ok((await page()).text().includes(en.chat.empty));
});

// --- the microphone beside the box

const speaks = { ...madeUpMe(en), can_chat: true, can_send_messages: true, paused: [] as string[] };
const callable = { ...theirs, cannot_ring: null };
const mic = (shown: Awaited<ReturnType<typeof page>>) =>
  shown.all("button").find((one) => one.props["aria-label"] === en.family.sayTitle);
const pressMic = async (shown: Awaited<ReturnType<typeof page>>) => {
  (mic(shown)!.props.onClick as () => void)();
  await shown.settle();
};
/** Counts how often the microphone was asked for. This browser says no each time. */
function microphone() {
  const seen = { asked: 0 };
  const getUserMedia = async () => {
    seen.asked += 1;
    throw new DOMException("no", "NotAllowedError");
  };
  Object.defineProperty(globalThis, "navigator", { value: { mediaDevices: { getUserMedia } }, configurable: true });
  return seen;
}

test("a message in one's own voice begins at the microphone beside the box, and nothing of it stands below", async () => {
  const seen = microphone();
  answers["/api/me"] = { ...speaks, styles: [{ style: "warm", recorded: true }] };
  answers[`/api/people/${AGREED}`] = callable;
  const shown = await page();
  assert.ok(!shown.text().includes(en.family.sayTitle) && shown.all("textarea").length === 1);
  await pressMic(shown);
  assert.equal(seen.asked, 1); // it listens at once, and doesn't try again by itself
  assert.ok(shown.text().includes(en.record.allowMicrophone));
  assert.ok(shown.text().includes(en.family.sayTitle) && !mic(shown));
  assert.equal(shown.all("textarea").length, 0); // nothing to read or fill in while they speak
  await shown.press(en.back);
  assert.ok(mic(shown) && shown.all("textarea").length === 1);
  assert.equal(seen.asked, 1);
});

test("what was typed goes along, and then the microphone stays off", async () => {
  const seen = microphone();
  answers["/api/me"] = { ...speaks, styles: [{ style: "warm", recorded: true }] };
  answers[`/api/people/${AGREED}`] = callable;
  const shown = await page();
  const type = async (value: string) => {
    (shown.all("textarea")[0].props.onChange as (event: object) => void)({ target: { value } });
    await shown.settle();
  };
  await type("x".repeat(301));
  assert.equal(mic(shown)!.props.disabled, true); // too long for a voice
  await type("See you on Sunday");
  await pressMic(shown);
  assert.equal(shown.all("textarea")[0].props.value, "See you on Sunday");
  assert.equal(seen.asked, 0);
  await shown.press(en.back);
  assert.equal(shown.all("textarea")[0].props.value, "See you on Sunday");
});

test("without a voice the microphone leads to recording one, and it is there only where it may be used", async () => {
  const seen = microphone();
  answers["/api/me"] = { ...speaks, styles: [{ style: "warm", recorded: false }] };
  answers[`/api/people/${AGREED}`] = callable;
  const shown = await page();
  await pressMic(shown);
  assert.ok(shown.text().includes(en.family.sayNoVoice) && seen.asked === 0);
  for (const [me, who] of [
    [{ ...speaks, can_send_messages: false }, callable],
    [{ ...speaks, paused: ["own_voice"] }, callable],
    [speaks, { ...callable, is_adult: false }],
    [speaks, { ...callable, is_practice: true }],
    [speaks, { ...callable, cannot_ring: "stopped" }],
  ] as const) {
    answers["/api/me"] = me;
    answers[`/api/people/${AGREED}`] = who;
    const other = await page();
    assert.ok(!mic(other) && !other.text().includes(en.family.sayTitle));
  }
});
