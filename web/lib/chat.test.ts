import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** The chat on a person's page: what is in it, and what must stand above it. */

const asked: string[] = [];
let answers: Record<string, unknown> = {};

const space = madeUpSpace(en);
const theirs = space(`/api/people/${AGREED}`) as { recaps: object[]; name: string };
const [sample] = theirs.recaps;
const CHAT = `/api/people/${AGREED}/chat`;

const recap = { kind: "recap", at: "2026-12-10T10:00:00Z", recap: sample };
const talked = { kind: "talked", at: "2026-12-11T10:00:00Z" };
const sent = {
  kind: "message", at: "2026-12-12T10:00:00Z", id: "m1", text: "<b>Hi</b> www.example.com",
  says: null, language: "hi", in_voice: false, opened: true,
};
const answer = {
  kind: "answer", at: "2026-12-13T10:00:00Z", id: "m1", text: "ठीक हूँ", shown: "I am fine", urgent: false,
};

beforeEach(() => {
  asked.length = 0;
  answers = {
    "/api/me": { ...madeUpMe(en), can_chat: true },
    [CHAT]: { entries: [recap, talked, sent, answer], more: false, help: null },
  };
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/1", search: "", origin: "https://example.test" } },
    fetch: async (path: string, { method = "GET" }: RequestInit = {}) => {
      asked.push(`${method} ${path}`);
      const plain = path.split("?")[0];
      if (method === "DELETE") return new Response(null, { status: 204 });
      return Response.json(answers[plain] ?? space(plain) ?? []);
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
  assert.ok(!shown.text().includes(en.person.chats));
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
  answers[CHAT] = { entries: [recap], more: true, help };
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
  answers[CHAT] = { entries: [sent, answer], more: true, help: null };
  const shown = await page();
  answers[CHAT] = { entries: [recap, talked], more: false, help: null };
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
  assert.ok(asked.at(-1)!.startsWith(`GET ${CHAT}`));
});

test("a text says if it was opened, and a message in a voice if it was heard", async () => {
  assert.ok((await page()).text().includes(en.chat.opened));
  answers[CHAT] = { entries: [{ ...sent, in_voice: true }], more: false, help: null };
  const text = (await page()).text();
  assert.ok(text.includes(en.family.sayHeard) && !text.includes(en.chat.opened));
});

test("an empty chat says so", async () => {
  answers[CHAT] = { entries: [], more: false, help: null };
  assert.ok((await page()).text().includes(en.chat.empty));
});
