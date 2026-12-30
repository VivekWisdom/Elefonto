import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { CALL_PAGE, MESSAGE_LINK, MESSAGE_PAGE, TEXT_PAGE } from "./to-them.ts";
import { en } from "./words/en.ts";

/** Writing to someone, and the page that they open. */

type Call = { method: string; path: string; body: unknown };
let asked: Call[] = [];
let answer: (call: Call) => Response;
const TEXT = "  Hi <b>Mammi</b>\nwww.example.com  ";

function at(pathname: string, hash = "") {
  const location = { pathname, search: "", hash, origin: "https://example.test" };
  Object.assign(globalThis, { window: { location, addEventListener: () => {}, removeEventListener: () => {} } });
}

beforeEach(() => {
  asked = [];
  Object.assign(globalThis, {
    fetch: async (path: string, { method = "GET", body }: RequestInit = {}) => {
      const call = { method, path, body: typeof body === "string" ? JSON.parse(body) : body };
      asked.push(call);
      return answer(call);
    },
  });
});

const type = async (shown: Awaited<ReturnType<typeof screen>>, value: string) => {
  const [box] = shown.all("textarea");
  (box.props.onChange as (event: object) => void)({ target: { value } });
  await shown.sized(0); // draws it again
};

// --- the user

const person = (madeUpSpace(en)("/api/people") as { id: number }[]).find((one) => one.id === AGREED)!;
const writer = async () => {
  const { WriteText } = await import("../components/write-text.tsx");
  return screen(WriteText, { person, onSent: () => null }, en);
};

test("a text goes off as it was typed, and the user sends the link", async () => {
  at("/people/1");
  answer = () => Response.json({ code: "secret", language: "hi" }, { status: 201 });
  const shown = await writer();
  assert.ok(!shown.all("button").some((one) => one.text === en.chat.send)); // nothing to send yet
  await type(shown, TEXT);
  await shown.submit();
  assert.deepEqual(asked, [{ method: "POST", path: `/api/people/${AGREED}/texts`, body: { text: TEXT } }]);
  assert.ok(shown.text().includes(en.chat.sendLink));
  assert.ok(shown.text().includes("https://example.test/message?in=hi#secret"));
  assert.equal(shown.focused(), "p"); // the button they pressed is gone
  await shown.press(en.chat.another);
  assert.equal(shown.focused(), "textarea");
  assert.equal(shown.all("textarea")[0].props.value, "");
});

/** A microphone that records at once, and says no if `allowed` is false. */
function microphone(allowed = true) {
  const seen = { asked: 0, off: 0 };
  const getUserMedia = async () => {
    seen.asked += 1;
    if (!allowed) throw new DOMException("no", "NotAllowedError");
    return { getTracks: () => [{ stop: () => (seen.off += 1) }] };
  };
  Object.defineProperty(globalThis, "navigator", { value: { mediaDevices: { getUserMedia } }, configurable: true });
  const sound = { length: 4, numberOfChannels: 1, getChannelData: () => new Float32Array(4) };
  Object.assign(globalThis, {
    MediaRecorder: class {
      state = "inactive";
      onstop = () => {};
      ondataavailable: (part: object) => void = () => {};
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable({ data: new Blob(["sound"]) });
        this.onstop();
      }
    },
    OfflineAudioContext: class {
      decodeAudioData = async () => sound;
    },
  });
  return seen;
}
const button = (shown: Awaited<ReturnType<typeof screen>>, name: string) =>
  shown.all("button").find((one) => one.props["aria-label"] === name);
const pressOn = async (shown: Awaited<ReturnType<typeof screen>>, name: string) => {
  (button(shown, name)!.props.onClick as () => void)();
  for (let i = 0; i < 3; i++) await shown.settle();
};

test("what is said into the box comes back as text, after what stood there, and nothing goes by itself", async () => {
  at("/people/1");
  const seen = microphone();
  answer = () => Response.json({ text: "see you on Sunday" });
  const shown = await writer();
  await type(shown, "Hello Mammi,");
  await pressOn(shown, en.family.saySpeak);
  assert.ok(shown.text().includes(en.chat.byVoice) && !button(shown, en.family.saySpeak));
  const send = () => shown.all("button").find((one) => one.text === en.chat.send);
  assert.equal(send()?.props.disabled, true); // not half of it
  assert.equal(asked.length, 0); // nothing leaves the browser before they stop
  await pressOn(shown, en.record.stop);
  assert.deepEqual(asked.map((one) => one.path), [`/api/people/${AGREED}/texts/say`]);
  assert.equal(shown.all("textarea")[0].props.value, "Hello Mammi, see you on Sunday");
  assert.ok(!send()?.props.disabled && button(shown, en.family.saySpeak));
  assert.ok(!shown.text().includes(en.chat.byVoice));
  assert.deepEqual(seen, { asked: 1, off: 1 });
});

test("without the microphone or an answer the words in the box stay, and leaving switches it off", async () => {
  at("/people/1");
  microphone(false);
  const shown = await writer();
  await type(shown, "Hello");
  await pressOn(shown, en.family.saySpeak);
  assert.ok(shown.text().includes(en.record.allowMicrophone));
  const seen = microphone();
  answer = () => Response.json({}, { status: 503 });
  await pressOn(shown, en.family.saySpeak);
  assert.ok(!shown.text().includes(en.record.allowMicrophone));
  await pressOn(shown, en.record.stop);
  assert.equal(shown.all("textarea")[0].props.value, "Hello");
  assert.ok(shown.all("p").some((one) => one.props.role === "alert"));
  await pressOn(shown, en.family.saySpeak);
  const before = asked.length;
  shown.leave();
  await new Promise((done) => setTimeout(done));
  assert.deepEqual([seen.off, asked.length], [2, before]);
});

test("what is typed while a text is being sent is still there afterwards", async () => {
  at("/people/1");
  let sent = () => {};
  answer = () => new Promise<Response>((done) => {
    sent = () => done(Response.json({ code: "secret", language: "hi" }, { status: 201 }));
  }) as unknown as Response;
  const shown = await writer();
  await type(shown, "Hello");
  await shown.submit();
  await type(shown, "Hello and see you");
  sent();
  await shown.sized(0);
  await shown.press(en.chat.another);
  assert.equal(shown.all("textarea")[0].props.value, "and see you");
});

test("a refusal is explained, and the words stay", async () => {
  at("/people/1");
  answer = () => Response.json({ detail: "stopped" }, { status: 409 });
  const shown = await writer();
  await type(shown, TEXT);
  await shown.submit();
  assert.ok(shown.text().includes(en.texts.whyNot.stopped));
  assert.equal(shown.all("textarea")[0].props.value, TEXT);
});

test("only someone of 18 or over who may be called can be written to", async () => {
  at("/people/1");
  const space = madeUpSpace(en);
  const look = async (changed: object) => {
    answer = ({ path }) => {
      const plain = path.split("?")[0];
      if (plain === "/api/me") return Response.json({ ...madeUpMe(en), can_chat: true });
      if (plain.endsWith("/chat")) return Response.json({ entries: [], more: false });
      if (plain.endsWith("/help")) return Response.json(null);
      const found = space(plain) ?? [];
      return Response.json(plain === `/api/people/${AGREED}` ? { ...found, ...changed } : found);
    };
    const { PersonScreen } = await import("../app/(app)/people/[id]/person-screen.tsx");
    const shown = await screen(PersonScreen, { id: String(AGREED) }, en);
    return shown.all("textarea").some((one) => one.props["aria-label"] === en.chat.write);
  };
  assert.equal(await look({}), true); // also without a copied voice, and with those switched off
  assert.equal(await look({ is_adult: false }), false);
  assert.equal(await look({ is_practice: true }), false); // whatever their name, nobody asked them
  assert.equal(await look({ cannot_ring: "stopped", stopped: true }), false);
  assert.equal(await look({ cannot_ring: "no_consent", consent_at: null }), false);
});

// --- whoever gets it

const WAITING = {
  user_name: "Rohan", language: "en", in_voice: false, can_open: true, can_answer: true, text: TEXT,
};
const VOICE = { ...WAITING, in_voice: true, text: undefined };
const [t, call, own, link] = [MESSAGE_PAGE.en, CALL_PAGE.en, TEXT_PAGE.en, MESSAGE_LINK.en];
const theirs = async (said: object | number, waiting: object = WAITING, detail = "x") => {
  at("/message", "#secret");
  answer = ({ path }) =>
    path.endsWith("/open")
      ? Response.json(waiting)
      : typeof said === "number"
        ? said === 204 ? new Response(null, { status: 204 }) : Response.json({ detail }, { status: said })
        : Response.json(said);
  const { MessageScreen } = await import("../app/message/message-screen.tsx");
  return screen(MessageScreen, { language: "en" }, en);
};

test("their page has who wrote, the text as it was typed and a way to answer, and little else", async () => {
  const shown = await theirs({});
  assert.deepEqual(asked, [{ method: "POST", path: "/api/messages/open", body: { code: "secret" } }]);
  assert.ok(shown.all("p").some((one) => one.text === TEXT));
  assert.match(String(shown.all("p").find((one) => one.text === TEXT)!.props.className), /whitespace-pre-wrap/);
  assert.equal(shown.all("a").length + shown.all("b").length, 0);
  assert.equal(shown.text(), [t.ready("Rohan"), TEXT, t.answer, own.about("Rohan"), link.stop].join(" "));
});

test("their answer goes off as it was typed", async () => {
  const shown = await theirs({ text: " Yes! ", emergency: false, stopped: false });
  await type(shown, " Yes! ");
  await shown.submit();
  assert.deepEqual(asked.at(-1), {
    method: "POST",
    path: "/api/messages/write-back",
    body: { code: "secret", text: " Yes! " },
  });
  assert.equal(shown.text(), [t.sent("Rohan"), link.stop].join(" "));
  assert.equal(shown.focused(), "h1"); // the button is gone
});

const has112 = (shown: Awaited<ReturnType<typeof theirs>>) =>
  shown.all("a").some((one) => one.props.href === "tel:112" && one.text === call.call112);

test("an answer that couldn't be checked is still there to send again, with 112 beside it", async () => {
  const shown = await theirs(502);
  assert.ok(!has112(shown));
  await type(shown, "Yes");
  await shown.submit();
  assert.ok(shown.text().includes(t.failed) && has112(shown));
  assert.equal(shown.all("textarea")[0].props.value, "Yes");
});

test("112 stands beside every other reason why an answer didn't arrive", async () => {
  for (const [status, detail, says] of [
    [429, "visitor_limit", t.failed],
    [429, "link_used_up", t.expired],
    [404, "x", t.expired],
    [409, "stopped", link.stopped],
    [503, "x", t.failed],
  ] as const) {
    const shown = await theirs(status, WAITING, detail);
    await type(shown, "I fell");
    await shown.submit();
    assert.ok(shown.text().includes(says) && has112(shown), `${status} ${detail}`);
  }
});

test("a message that can't be opened again can still be answered and stopped", async () => {
  const shut = { ...WAITING, can_open: false, text: undefined };
  let shown = await theirs({}, shut);
  assert.ok(shown.text().includes(link.notAgain) && !shown.text().includes(TEXT));
  assert.equal(shown.all("textarea").length, 1);
  shown = await theirs({}, { ...VOICE, can_open: false });
  const buttons = shown.all("button").map((one) => one.text);
  assert.deepEqual(buttons, [t.answer, link.stop]); // nothing to listen to
  assert.ok(shown.text().includes(link.notAgain) && shown.text().includes(t.answerAbout("Rohan")));
  for (const kind of [shut, { ...VOICE, can_open: false }]) {
    shown = await theirs({}, { ...kind, can_answer: false });
    assert.equal(shown.text(), [t.expired, link.stop].join(" "));
  }
});

test("a message in a voice is as before: hear it first, then answer", async () => {
  const shown = await theirs({}, VOICE);
  assert.deepEqual(shown.all("button").map((one) => one.text), [t.listen, link.stop]);
  assert.ok(shown.text().includes(t.about("Rohan")));
});

test("one button ends messages and calls, after one question", async () => {
  for (const kind of [WAITING, VOICE]) {
    const shown = await theirs(204, kind);
    const before = asked.length;
    await shown.press(link.stop);
    assert.ok(shown.text().includes(link.stopAsk));
    const order = shown.all("button").map((one) => one.text);
    assert.ok(order.indexOf(call.reportNo) < order.indexOf(link.stopYes)); // the safe one first
    await shown.press(call.reportNo);
    assert.equal(asked.length, before);
    await shown.press(link.stop);
    await shown.press(link.stopYes);
    assert.deepEqual(asked.at(-1), { method: "POST", path: "/api/messages/stop", body: { code: "secret" } });
    assert.equal(shown.text(), link.stopped);
  }
});

test("a stop that didn't get through says so and can be pressed again", async () => {
  const shown = await theirs(503);
  await shown.press(link.stop);
  await shown.press(link.stopYes);
  assert.ok(shown.text().includes(t.failed) && !shown.text().includes(link.stopped));
  assert.ok(shown.all("button").some((one) => one.text === link.stopYes));
});

test("a long name can break on their page", async () => {
  for (const kind of [WAITING, VOICE]) {
    const [main] = (await theirs({}, kind)).all("main");
    assert.match(String(main.props.className), /wrap-anywhere/);
  }
});

test("an emergency shows 112 and nothing else, and a stop says that it is over", async () => {
  let shown = await theirs({ text: "I fell", emergency: true, stopped: false });
  await type(shown, "I fell");
  await shown.submit();
  assert.equal(shown.all("a")[0].props.href, "tel:112");
  assert.ok(shown.text().includes(call.callNow112) && !shown.text().includes(TEXT));
  shown = await theirs({ text: "Stop", emergency: false, stopped: true });
  await type(shown, "Stop");
  await shown.submit();
  assert.equal(shown.text(), link.stopped);
});

test("a link that is over says that it doesn't work any more", async () => {
  for (const status of [404, 409]) {
    at("/message", "#secret");
    answer = () => Response.json({ detail: "x" }, { status });
    const { MessageScreen } = await import("../app/message/message-screen.tsx");
    assert.equal((await screen(MessageScreen, { language: "en" }, en)).text(), t.expired);
  }
});

test("the privacy page says what happens to a text, whether or not they are switched on", () => {
  const page = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8").replace(/\s+/g, " ");
  for (const claim of [
    "No AI reads or translates your text",
    "Your text and the answer stay in your space until you delete them", "No AI reads these texts once they are sent, and nobody checks them", "Sarvam’s AI writes it down first", "that never takes away the other’s",
    "never a recap or anything else ${app.name} AI wrote",
  ]) {
    assert.ok(page.includes(claim), claim);
  }
  assert.doesNotMatch(page.split("If you write to someone")[1].slice(0, 200), /off for now/);
});

test("the privacy page says what the questions from recaps are made of, whether or not they are switched on", () => {
  const page = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8").replace(/\s+/g, " ");
  const said = page.split('"Questions made from your recaps",')[1].slice(0, 450);
  assert.match(said, /Sarvam’s model writes them from up to eight notes/);
  assert.match(said, /Your names are taken out first/);
  assert.doesNotMatch(said, /off for now/i);
});

test("no page says any more that texts go by themselves after 30 days", () => {
  for (const page of ["privacy/page.tsx", "privacy/promises.tsx", "terms/page.tsx", "message/message-screen.tsx"]) {
    const source = readFileSync(new URL(`../app/${page}`, import.meta.url), "utf8").replace(/\s+/g, " ");
    // What is left is about the words of a chat with the AI, calls to the phone number, and a sentence
    // for the elephant that went to the maker.
    for (const [around] of source.matchAll(/.{80}30 days.{40}/g)) {
      assert.match(around, /a year|last four digits|those four digits|a sentence that he got wrong|before 30 December 2026 stays/, around);
    }
  }
});
