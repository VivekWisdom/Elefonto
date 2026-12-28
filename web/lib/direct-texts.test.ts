import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** The chat between two accounts: sending without a link, and looking for new texts. */

type Call = { method: string; path: string; body: { id: string; text: string } | null };
let asked: Call[] = [];
let answers: Record<string, unknown> = {};
let post: () => Response = () => Response.json(null, { status: 500 });
/** What the browser would do by itself: the clock, and what is on the screen. */
let [tick, seen]: ((on?: boolean) => void)[] = [];
let page = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };

const CHAT = `/api/people/${AGREED}/chat`;
const TEXTS = `${CHAT}/texts`;
const person = {
  ...(madeUpSpace(en)(`/api/people/${AGREED}`) as { name: string }),
  ...{ connection: "on", cannot_ring: null },
};
const text = (id: string, said: string, mine = false, at = "2026-12-12T10:00:00Z") => ({
  kind: "text", id, at, text: said, mine,
});
const real = globalThis.setInterval;

beforeEach(() => {
  [asked, page] = [[], { ...page, visibilityState: "visible" }];
  answers = { [CHAT]: { entries: [text("a", "Did you eat?")], more: false }, [TEXTS]: [] };
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/1", search: "", origin: "https://example.test" } },
    document: page,
    IntersectionObserver: class {
      constructor(changed: (news: object[]) => void) {
        seen = (on = true) => changed([{ isIntersecting: on }]);
      }
      observe() {}
      disconnect() {}
    },
    setInterval: (run: () => void) => ((tick = run), 1),
    clearInterval: () => null,
    fetch: async (path: string, { method = "GET", body }: RequestInit = {}) => {
      asked.push({ method, path, body: body ? JSON.parse(String(body)) : null });
      if (method === "DELETE") return new Response(null, { status: 204 });
      return method === "POST" ? post() : Response.json(answers[path.split("?")[0]] ?? null);
    },
  });
});
test.after(() => void (globalThis.setInterval = real));

const chat = async (over: object = {}, me: object = {}) => {
  const { ChatBelow } = await import("../components/chat.tsx");
  const props = { on: true, person: { ...person, ...over }, version: "", onRemoved: () => null };
  return screen(ChatBelow, props, en, { ...madeUpMe(en), ...me });
};
type Shown = Awaited<ReturnType<typeof chat>>;
const type = async (shown: Shown, value: string) => {
  (shown.all("textarea")[0].props.onChange as (event: object) => void)({ target: { value } });
  await shown.settle();
};
const looks = () => asked.filter((one) => one.method === "GET" && one.path.startsWith(TEXTS));
const posts = () => asked.filter((one) => one.method === "POST");

test("a text to someone who is connected goes off without a link", async () => {
  const shown = await chat();
  post = () => Response.json(text("b", "  Yes!\n", true, "2026-12-12T11:00:00Z"), { status: 201 });
  await type(shown, "  Yes!\n");
  await shown.submit();
  assert.deepEqual(posts().map(({ path, body }) => [path, body?.text]), [[TEXTS, "  Yes!\n"]]);
  assert.match(posts()[0].body!.id, /^[0-9a-f-]{36}$/);
  const all = shown.text();
  assert.ok(all.indexOf("Did you eat?") < all.indexOf("Yes!")); // it stands there at once
  assert.ok(!all.includes(en.chat.sendLink) && !all.includes("https://"));
  assert.equal(shown.all("textarea")[0].props.value, "");
  assert.equal(shown.focused(), "textarea");
});

test("one that may not have arrived is sent again as the same text, and another one isn't", async () => {
  const shown = await chat();
  post = () => Response.json({}, { status: 503 });
  await type(shown, "Hello");
  await shown.submit();
  assert.equal(shown.all("textarea")[0].props.value, "Hello");
  assert.equal(shown.all("p").filter((one) => one.props.role === "alert").length, 1);
  await shown.submit();
  await type(shown, "Hello again");
  await shown.submit();
  const [first, second, third] = posts().map((one) => one.body!.id);
  assert.equal(first, second);
  assert.notEqual(second, third);
});

test("new texts are looked for only while the chat is on the screen and the page in sight", async () => {
  const shown = await chat();
  tick();
  await shown.settle();
  assert.equal(looks().length, 0); // it is further down
  seen();
  await shown.settle();
  assert.deepEqual(looks().map((one) => one.path), [
    `${TEXTS}?after=${encodeURIComponent("2026-12-12T10:00:00Z")}`,
  ]);
  tick();
  await shown.settle();
  assert.equal(looks().length, 2);
  page.visibilityState = "hidden";
  tick();
  page.visibilityState = "visible";
  seen(false);
  tick();
  await shown.settle();
  assert.equal(looks().length, 2);
});

test("a new one appears once, though the server sends it again", async () => {
  const shown = await chat();
  answers[TEXTS] = [text("a", "Did you eat?"), text("c", "Laddoos are ready", false, "2026-12-12T12:00:00Z")];
  seen();
  await shown.settle();
  tick();
  await shown.settle();
  assert.equal(shown.text().split("Laddoos are ready").length, 2);
  assert.equal(shown.text().split("Did you eat?").length, 2);
});

test("nothing is looked for where the two aren't connected", async () => {
  for (const connection of ["none", "ended"]) {
    seen = () => assert.fail("it was watched");
    await chat({ connection });
  }
  assert.equal(looks().length, 0);
});

test("it says that no AI reads this, and never whether the other one has read it", async () => {
  const shown = await chat();
  assert.ok(shown.text().includes(en.chat.noAi));
  for (const never of [en.chat.opened, en.chat.unopened]) assert.ok(!shown.text().includes(never));
  assert.match(en.chat.noAi, /112/);
  assert.ok(!(await chat({ connection: "none" })).text().includes(en.chat.noAi)); // there one does
});

test("after the connection has ended, what was written stays, and nothing new can be", async () => {
  const shown = await chat({ connection: "ended", cannot_ring: "stopped" });
  assert.ok(shown.text().includes("Did you eat?"));
  assert.equal(shown.all("textarea").length, 0);
});

test("while the chat is switched off, the texts are there and there is no box to write in", async () => {
  const shown = await chat({}, { paused: ["chat"] });
  assert.ok(shown.text().includes("Did you eat?"));
  assert.equal(shown.all("textarea").length, 0);
});

test("one text is deleted from the user's own chat only, and that is said beside the button", async () => {
  const shown = await chat();
  const fold = shown.all("details").find((one) => one.text.includes(en.family.sayRemove))!;
  assert.ok(fold.text.includes(en.chat.ownCopy));
  await shown.press(en.family.sayRemove);
  assert.ok(asked.some((one) => one.method === "DELETE" && one.path === `${TEXTS}/a`));
});

test("the whole chat goes only after a second press, and the safe button comes first", async () => {
  const shown = await chat();
  const small = shown.all("button").find((one) => one.text === en.chat.removeAll)!;
  assert.match(String(small.props.className), /underline/); // it must not look like "Send"
  await shown.press(en.chat.removeAll);
  assert.ok(!asked.some((one) => one.method === "DELETE"));
  assert.ok(shown.text().includes(en.chat.removeAllWarning) && shown.text().includes(en.chat.ownCopy));
  const buttons = shown.all("button").map((one) => one.text);
  assert.ok(buttons.indexOf(en.keepIt) < buttons.indexOf(en.chat.removeAll));
  await shown.press(en.keepIt);
  await shown.press(en.chat.removeAll);
  answers[CHAT] = { entries: [], more: false };
  await shown.press(en.chat.removeAll);
  assert.ok(asked.some((one) => one.method === "DELETE" && one.path === CHAT));
  assert.ok(shown.text().includes(en.chat.empty));
  assert.ok(!shown.all("button").some((one) => one.text === en.chat.removeAll));
});

test("a look that began before something was deleted doesn't bring it back", async () => {
  const shown = await chat();
  let late: (found: Response) => void;
  const before = globalThis.fetch;
  globalThis.fetch = (async (path: string, ask: RequestInit) =>
    path.startsWith(`${TEXTS}?`) ? new Promise<Response>((done) => (late = done)) : before(path, ask)) as typeof fetch;
  seen();
  answers[CHAT] = { entries: [], more: false };
  await shown.press(en.family.sayRemove);
  late!(Response.json([text("a", "Did you eat?")]));
  await shown.settle();
  assert.ok(!shown.text().includes("Did you eat?"));
});

test("Today says that someone wrote, apart from an answer, and never what", async () => {
  const { Answers } = await import("../components/voice-message.tsx");
  answers["/api/me"] = { ...madeUpMe(en), can_chat: true };
  answers["/api/messages/answers"] = [
    { person_id: 1, name: "Kamla", urgent: false, wrote: true },
    { person_id: 2, name: "Tara", urgent: false, wrote: false },
  ];
  const shown = await screen(Answers, {}, en);
  const rows = shown.all("li").map((one) => one.text);
  assert.ok(rows[0].includes("Kamla") && rows[0].includes(en.notify.wrote));
  assert.ok(rows[1].includes("Tara") && rows[1].includes(en.family.answered));
});
