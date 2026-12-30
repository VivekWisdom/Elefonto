import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { ALL_LANGUAGES } from "./languages.ts";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import type { Me } from "./people.ts";
import { screen } from "./testing/screen.ts";
import { clockIn, dayAndMonth, ownZone } from "./times.ts";
import { en } from "./words/en.ts";
import { loadWords, wordsIn } from "./words/index.ts";

/** The chat between two accounts: sending without a link, and looking for new texts. */

type Call = { method: string; path: string; body: { id: string; text: string; ids?: string[] } | null };
let asked: Call[] = [];
let answers: Record<string, unknown> = {};
let post: () => Response = () => Response.json(null, { status: 500 });
/** What the browser would do by itself: the clock, and what is on the screen. The chat is watched as a
 * whole (`section`), and its end by itself (`div`). */
let timers = new Set<() => void>();
const tick = () => timers.forEach((run) => run());
const watched = new Map<string, (on: boolean) => void>();
const seen = (on = true) => watched.get("section")?.(on);
const atTheEnd = (on = true) => watched.get("div")?.(on);
/** What can't be reached: a lost connection, or a server that is down. */
let lost: (path: string, method: string) => boolean = () => false;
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
  [timers, lost] = [new Set(), () => false];
  watched.clear();
  answers = {
    [CHAT]: { entries: [text("a", "Did you eat?")], more: false, has_texts: true, writing: "on" },
    [TEXTS]: [],
  };
  Object.assign(globalThis, {
    window: { location: { pathname: "/people/1", search: "", origin: "https://example.test" } },
    document: page,
    IntersectionObserver: class {
      changed: (news: object[]) => void;
      constructor(changed: (news: object[]) => void) {
        this.changed = changed;
      }
      observe({ tag }: { tag: string }) {
        watched.set(tag, (on) => this.changed([{ isIntersecting: on }]));
      }
      disconnect() {}
    },
    setInterval: (run: () => void) => (timers.add(run), run),
    clearInterval: (run: () => void) => timers.delete(run),
    fetch: async (path: string, { method = "GET", body }: RequestInit = {}) => {
      asked.push({ method, path, body: body ? JSON.parse(String(body)) : null });
      if (lost(path, method)) throw new TypeError("no connection");
      if (path === `${TEXTS}/seen`) return new Response(null, { status: 204 });
      if (path === `${TEXTS}/agreed`) return Response.json({ writing: answers[path] });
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
const looks = () => asked.filter((one) => one.method === "GET" && one.path.startsWith(`${TEXTS}?`));
const posts = () => asked.filter((one) => one.method === "POST" && one.path === TEXTS);
const shownOnes = () =>
  asked.filter((one) => one.path === `${TEXTS}/seen`).map((one) => one.body!.ids!);
/** What the last look asked after, and what it said it has. */
const lastLook = () => {
  const asks = new URL(looks().at(-1)!.path, "https://example.test").searchParams;
  return { after: asks.get("after"), have: asks.getAll("have") };
};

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
  assert.equal(looks().length, 1);
  assert.deepEqual(lastLook(), { after: "2026-12-12T10:00:00Z", have: ["a"] });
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
    await chat({ connection });
    assert.ok(!watched.has("section"));
  }
  assert.equal(looks().length, 0);
});

test("it says that no AI reads this, and never whether the other one has read it", async () => {
  const shown = await chat();
  const noAi = en.chat.noAi.replace(/[[\]]/g, "");
  assert.ok(shown.all("p").some((one) => one.text === noAi));
  for (const never of [en.chat.opened, en.chat.unopened]) assert.ok(!shown.text().includes(never));
  // 112 can be pressed.
  assert.deepEqual(shown.all("a").map((one) => [one.props.href, one.text]), [["tel:112", "112"]]);
  const other = await chat({ connection: "none" });
  assert.ok(!other.all("p").some((one) => one.text === noAi)); // there one does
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
  answers[CHAT] = { entries: [], more: false, writing: "on" };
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

test("after a lost connection, what they wrote before the user's own text still comes", async () => {
  const shown = await chat();
  seen();
  await shown.settle();
  lost = (path) => path.startsWith(`${TEXTS}?`);
  tick(); // and in the meantime they write at 11:00
  await shown.settle();
  post = () => Response.json(text("mine", "Yes!", true, "2026-12-12T11:30:00Z"), { status: 201 });
  await type(shown, "Yes!");
  await shown.submit();
  lost = () => false;
  tick();
  await shown.settle();
  assert.deepEqual(lastLook(), { after: "2026-12-12T10:00:00Z", have: ["a", "mine"] });
  answers[TEXTS] = [text("missed", "Come home soon", false, "2026-12-12T11:00:00Z")];
  tick();
  await shown.settle();
  const all = shown.text();
  assert.ok(all.indexOf("Did you eat?") < all.indexOf("Come home soon"));
  assert.ok(all.indexOf("Come home soon") < all.indexOf("Yes!"));
  answers[TEXTS] = [];
  tick();
  await shown.settle();
  assert.equal(lastLook().after, "2026-12-12T11:00:00Z"); // what a look brings does move it
});

test("theirs count as seen once, and only when the end of the chat is on the screen", async () => {
  answers[CHAT] = {
    entries: [text("a", "Did you eat?"), text("b", "Yes", true)], more: false, writing: "on",
  };
  const shown = await chat();
  seen();
  await shown.settle();
  assert.deepEqual(shownOnes(), []); // only its title is in sight
  atTheEnd();
  await shown.settle();
  tick();
  await shown.settle();
  assert.deepEqual(shownOnes(), [["a"]]);
  atTheEnd(false);
  answers[TEXTS] = [text("c", "And now?", false, "2026-12-12T12:00:00Z")];
  tick();
  await shown.settle();
  assert.deepEqual(shownOnes(), [["a"]]);
  lost = (path) => path.endsWith("/seen");
  atTheEnd();
  await shown.settle();
  lost = () => false;
  tick();
  await shown.settle();
  assert.deepEqual(shownOnes().at(-1), ["c"]); // again, because the first try was lost
});

test("they count as seen after the connection has ended too", async () => {
  await chat({ connection: "ended", cannot_ring: "stopped" });
  atTheEnd();
  assert.equal(shownOnes().length, 1);
});

const asks = (writing: string) => ({ entries: [text("a", "Did you eat?")], more: false, writing });

test("two who were connected before there were texts are asked once, with one button", async () => {
  answers[CHAT] = asks("ask");
  const shown = await chat();
  assert.ok(shown.text().includes(en.texts.ask));
  assert.equal(shown.all("textarea").length, 0);
  answers[`${TEXTS}/agreed`] = "wait";
  await shown.press(en.texts.yes);
  assert.ok(asked.some((one) => one.method === "POST" && one.path === `${TEXTS}/agreed`));
  assert.ok(shown.text().includes(en.texts.wait(person.name)));
  assert.ok(!shown.text().includes(en.texts.ask));
  assert.equal(shown.all("textarea").length, 0);
  // The other one says yes, and this page notices.
  answers[`${TEXTS}/agreed`] = "on";
  seen();
  await shown.settle();
  assert.equal(shown.all("textarea").length, 1);
  assert.ok(!shown.text().includes(en.texts.wait(person.name)));
});

test("a yes that wasn't saved can be said again", async () => {
  answers[CHAT] = asks("ask");
  const shown = await chat();
  lost = () => true;
  await shown.press(en.texts.yes);
  assert.equal(shown.all("p").filter((one) => one.props.role === "alert").length, 1);
  assert.ok(shown.all("button").some((one) => one.text === en.texts.yes && !one.props.disabled));
});

test("nobody is asked while the chat is switched off", async () => {
  answers[CHAT] = asks("ask");
  const shown = await chat({}, { paused: ["chat"] });
  assert.ok(!shown.text().includes(en.texts.ask));
});

test("a refused text says why in words about writing, and a missing yes is asked for", async () => {
  const shown = await chat();
  for (const why of ["no_consent", "stopped"] as const) {
    post = () => Response.json({ detail: why }, { status: 409 });
    await type(shown, `Hello ${why}`);
    await shown.submit();
    assert.ok(shown.text().includes(en.texts.whyNot[why]));
    assert.ok(!shown.text().includes(en.whyNot[why]));
  }
  post = () => Response.json({ detail: "texts_wait" }, { status: 409 });
  await shown.submit();
  assert.ok(shown.text().includes(en.texts.wait(person.name)));
});

for (const why of ["ask", "wait"] as const) {
  test(`what was typed is still there once both have said yes (${why})`, async () => {
    const shown = await chat();
    post = () => Response.json({ detail: `texts_${why}` }, { status: 409 });
    await type(shown, "Saffron laddoos on Sunday?");
    await shown.submit();
    assert.equal(shown.all("textarea").length, 0);
    answers[`${TEXTS}/agreed`] = "on";
    if (why === "ask") await shown.press(en.texts.yes);
    else {
      // The other one has said it meanwhile, and the next look finds out.
      seen();
      tick();
      await shown.settle();
    }
    assert.equal(shown.all("textarea")[0].props.value, "Saffron laddoos on Sunday?");
  });
}

test("who waits reads where the other one finds it, by the name it has there", async () => {
  answers[CHAT] = asks("wait");
  const shown = await chat();
  assert.ok(shown.text().includes(en.texts.tell));
  for (const language of ALL_LANGUAGES) {
    await loadWords(language);
    const { texts, chat: its } = wordsIn(language)!;
    assert.ok(texts.tell.includes(`“${its.title}”`), language);
    assert.ok(texts.tell.length < 130, language);
  }
});

/** Every invitation carries the user's own yes to texts, so they read of it above the button. */
const inviting = async (many: boolean, me: object) => {
  const one = { ...person, connection: "none", consent_at: null, is_adult: true, is_practice: false };
  const mine = { ...madeUpMe(en), signed_in: true, said_adult: true, ...me };
  if (many) {
    const { InviteAdded } = await import("../components/invite-added.tsx");
    const people = [{ person: one, phone: "" }, { person: { ...one, id: 99, name: "Didi" }, phone: "" }];
    return screen(InviteAdded as never, { me: mine, people, onDone: () => null } as never, en, mine);
  }
  const { InviteFirst } = await import("../app/(app)/people/[id]/connection.tsx");
  return screen(InviteFirst as never, { person: one, me: mine } as never, en, mine);
};
for (const many of [false, true]) {
  test(`an invitation says that it is a yes to texts, above its button (${many ? "many" : "one"})`, async () => {
    const line = many ? en.texts.invites : en.texts.account.togetherAbout(person.name);
    for (const [me, writes] of [[{ can_chat: true }, true], [{ can_chat: true, paused: ["chat"] }, false]] as const) {
      asked = [];
      const shown = await inviting(many, me);
      const at = shown.text().indexOf(line);
      assert.equal(at >= 0, writes);
      if (writes) assert.ok(at < shown.text().lastIndexOf(en.account.inviteShort));
      post = () => Response.json({ code: "secret" });
      await shown.press(en.account.inviteShort);
      const [made] = asked.filter((call) => call.path.endsWith("/connect"));
      assert.equal((made.body as unknown as { texts: boolean }).texts, writes);
    }
  });
}

test("a deleted text is gone and new ones stay, also when the chat can't be read again", async () => {
  const shown = await chat();
  answers[TEXTS] = [text("c", "Laddoos are ready", false, "2026-12-12T12:00:00Z")];
  seen();
  await shown.settle();
  lost = (path, method) => method === "GET" && path.startsWith(`${CHAT}?`);
  await shown.press(en.family.sayRemove); // the first one
  assert.ok(!shown.text().includes("Did you eat?"));
  assert.ok(shown.text().includes("Laddoos are ready"));
});

test("new texts stay while the chat is read again", async () => {
  const shown = await chat();
  answers[TEXTS] = [text("c", "Laddoos are ready", false, "2026-12-12T12:00:00Z")];
  seen();
  await shown.settle();
  let read: (found: Response) => void;
  const before = globalThis.fetch;
  globalThis.fetch = (async (path: string, ask: RequestInit) =>
    path.startsWith(`${CHAT}?`) ? new Promise<Response>((done) => (read = done)) : before(path, ask)) as typeof fetch;
  await shown.press(en.family.sayRemove);
  assert.ok(shown.text().includes("Laddoos are ready"));
  read!(Response.json({ ...asks("on"), entries: answers[TEXTS] }));
  await shown.settle();
  assert.equal(shown.text().split("Laddoos are ready").length, 2);
});

test("the whole chat can be deleted when its texts are further back, with the same warning", async () => {
  const talked = { kind: "talked", at: "2026-12-12T10:00:00Z" };
  answers[CHAT] = { entries: [talked], more: true, has_texts: true, had_help: true, writing: "on" };
  const shown = await chat();
  await shown.press(en.chat.removeAll);
  assert.ok(shown.text().includes(en.chat.removeHelp));
  answers[CHAT] = { entries: [talked], more: false, has_texts: false, had_help: false, writing: "on" };
  const none = await chat();
  assert.ok(!none.all("button").some((one) => one.text === en.chat.removeAll));
});

test("one that can't be opened says so, beside the others, and can be deleted", async () => {
  answers[CHAT] = {
    entries: [{ ...text("a", ""), broken: true }, text("b", "Did you eat?")], more: false, writing: "on",
  };
  const shown = await chat();
  assert.ok(shown.text().includes(en.texts.broken) && shown.text().includes("Did you eat?"));
  await shown.press(en.family.sayRemove);
  assert.ok(asked.some((one) => one.method === "DELETE" && one.path === `${TEXTS}/a`));
});

test("the date stands once above each day, and only the time below each text", async () => {
  const days = ["2026-12-12T06:00:00Z", "2026-12-12T07:00:00Z", "2026-12-13T07:00:00Z"];
  answers[CHAT] = {
    entries: days.map((at, i) => text(String(i), `Text ${i}`, false, at)), more: false, writing: "on",
  };
  const shown = await chat();
  for (const day of ["2026-12-12T06:00:00Z", "2026-12-13T07:00:00Z"]) {
    assert.equal(shown.text().split(dayAndMonth(new Date(day), en)).length, 2);
  }
  const under = shown.all("summary").map((one) => one.text.trim());
  assert.deepEqual(under, days.map((at) => clockIn(ownZone(), new Date(at), en)));
});

test("what is said of two accounts speaks of writing only while they can write", async () => {
  const { accountWords, canWrite } = await import("./people.ts");
  const me = (over: object) => ({ ...madeUpMe(en), ...over }) as Me;
  assert.ok(canWrite(me({ can_chat: true })));
  for (const off of [{ can_chat: false }, { can_chat: true, paused: ["chat"] }]) assert.ok(!canWrite(me(off)));
  assert.ok(!canWrite(null));
  for (const language of ALL_LANGUAGES) {
    await loadWords(language);
    const words = wordsIn(language)!;
    const said = (texts: boolean) => {
      const { means, togetherAbout, connected, apart, endWarning, hoursAbout } = accountWords(words, texts);
      const named = [togetherAbout, connected, apart, endWarning].map((one) => one("Didi"));
      return [means, hoursAbout, ...named];
    };
    const [calls, both] = [said(false), said(true)];
    both.forEach((one, i) => {
      assert.notEqual(one, calls[i], language);
      assert.ok(one.length < calls[i].length + 30, `${language}: ${one}`);
    });
    assert.ok(words.texts.wait("Didi").includes("Didi"));
    assert.match(words.chat.noAi, /\[112\]/, language);
    // The app holds the key, so no text may say that only the two can read it. They see it here.
    assert.ok(words.texts.ask.length < 110 && words.texts.yes.length < 25, language);
  }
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

test("where there is no box yet, the way to a message in one's own voice has its name on it", async () => {
  answers["/api/me"] = { ...madeUpMe(en), can_send_messages: true };
  answers[CHAT] = asks("wait");
  const shown = await chat();
  await shown.press(en.family.sayTitle);
  assert.ok(shown.all("button").some((one) => one.text === en.back));
  answers[CHAT] = asks("on"); // then it is the microphone beside the box
  assert.ok(!(await chat()).text().includes(en.family.sayTitle));
});
