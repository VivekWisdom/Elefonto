import assert from "node:assert/strict";
import { test } from "node:test";
import { type Access, Refused } from "./api.ts";
import { ASK_EVERY_MS, type LineEvents, makeCalls, type PhoneEvents, RETRY_MS } from "./calls.ts";

const access: Access = { url: "wss://example.com", token: "t" };
const settle = () => new Promise((resolve) => setImmediate(resolve));
const now = Date.parse("2026-12-26T10:00:00Z");
const push = {
  serverCallId: "call-1",
  caller: { displayName: "Rohan" },
  metadata: { language: "hi", expiresAt: "2026-12-26T10:00:45+00:00" },
};

function setUp({
  paired = true,
  token = "mine" as string | null,
  state = "ringing" as "ringing" | "talking" | "ended",
  answer = async () => access,
  writesFor = null as string | null,
  refuse = async (): Promise<object> => ({}),
} = {}) {
  const did: string[] = [];
  let events!: PhoneEvents;
  let room!: LineEvents;
  let at = "over";
  /** Where it is heard, apart from the rest. */
  const sound: string[] = [];
  const note = async (...what: unknown[]) => void did.push(what.join(" "));
  const calls = makeCalls({
    mayRing: async (kind) => (kind === "call" ? paired : token !== null),
    accountToken: async () => token,
    server: {
      answerDirect: (id, token) => (note("answer direct", id, token), answer()),
      declineDirect: async (id, token) => (await note("decline", id, token), null),
      directState: async () => ({ state }),
      answer: (id) => (note("answer", id), answer()),
      words: async () => ({ writes_for: writesFor }),
      dontWrite: async (id) => (await note("don't write", id), refuse()),
      withoutAi: async (id) => (await note("without ai", id), null),
    },
    join: async (_, listener) => {
      room = listener;
      return { leave: () => note("leave"), setMuted: (on) => note("microphone", !on) };
    },
    phone: {
      listen: (listener) => void (events = listener),
      answer: (id) => note("pick up", id),
      callBack: async () => "p2",
      connected: (id, request) => note("connected", id, request),
      hangUp: async (id) => events.onOver(id),
      over: (id, why) => note("over", id, why),
      setMuted: async (_, on) => events.onMuted(on),
      setSpeaker: (on) => {
        sound.push(`speaker ${on}`);
        events.onSound(on ? "loud" : "ear");
      },
      at: (where) => void (where !== at && sound.push(`at ${(at = where)}`)),
    },
  });
  return { calls, did, sound, phone: events, room: () => room };
}

test("a ring, an answer, a talk and a goodbye", async () => {
  const { calls, did, phone, room } = setUp();
  phone.onRing("p1", push, now);
  await settle();
  assert.equal(calls.now()?.phase, "ringing");
  assert.deepEqual(did, []); // the server only says if the chat is written down
  phone.onAnswered("p1", push, "r1");
  await settle();
  assert.deepEqual(did, ["answer call-1", "connected p1 r1"]);
  room().onAudio();
  assert.equal(calls.now()?.phase, "live");
  room().onEnd();
  assert.equal(calls.now()?.phase, "ended");
  assert.deepEqual(did.slice(2), ["leave", "over p1 remoteEnded"]);
});

test("a ring is dropped if it expired, isn't ours, or this phone is connected to nobody", async () => {
  for (const { paired, details, at } of [
    { paired: true, details: push, at: now + 60_000 },
    { paired: true, details: { ...push, metadata: {} }, at: now },
    { paired: true, details: null, at: now },
    { paired: false, details: push, at: now },
  ]) {
    const { calls, did, phone } = setUp({ paired });
    phone.onRing("p1", details, at);
    await settle();
    assert.equal(calls.now(), null);
    assert.deepEqual(did, ["over p1 failed"]);
  }
});

test("a call answered before the app had started still connects", async () => {
  const { calls, did, phone } = setUp();
  phone.onAnswered("p1", push, "r1");
  await settle();
  // The ring itself is told late, and changes nothing.
  phone.onRing("p1", push, now);
  await settle();
  assert.equal(calls.now()?.phase, "connecting");
  assert.deepEqual(did, ["answer call-1", "connected p1 r1"]);
});

test("a phone that is connected to nobody never reaches the server", async () => {
  const { calls, did, phone } = setUp({ paired: false });
  phone.onAnswered("p1", push, "r1");
  await settle();
  assert.equal(calls.now()?.phase, "failed");
  assert.deepEqual(did, ["over p1 failed"]);
});

test("the server's refusal ends the phone's own call too", async () => {
  const { calls, did, phone } = setUp({
    answer: async () => {
      throw new Refused(409, "stopped");
    },
  });
  phone.onAnswered("p1", push, "r1");
  await settle();
  assert.equal(calls.now()?.phase, "stopped");
  assert.deepEqual(did, ["answer call-1", "over p1 failed"]);
});

test("hanging up while it connects never opens the microphone", async () => {
  let let_in!: (access: Access) => void;
  const { calls, did, phone, room } = setUp({
    answer: () => new Promise((resolve) => (let_in = resolve)),
  });
  phone.onAnswered("p1", push, "r1");
  await settle();
  calls.hangUp();
  let_in(access);
  await settle();
  assert.equal(room(), undefined);
  assert.deepEqual(did, ["answer call-1"]);
  assert.equal(calls.now()?.phase, "ended");
});

test("hanging up leaves the room, and what the room says later is ignored", async () => {
  const { calls, did, phone, room } = setUp();
  phone.onAnswered("p1", push, "r1");
  await settle();
  calls.hangUp();
  assert.equal(did.at(-1), "leave");
  room().onAudio();
  room().onEnd();
  assert.equal(calls.now()?.phase, "ended");
  assert.equal(did.at(-1), "leave");
});

test("mute goes through the phone, so that both screens agree", async () => {
  const { calls, did, phone } = setUp();
  phone.onAnswered("p1", push, "r1");
  await settle();
  calls.setMuted(true);
  assert.equal(calls.now()?.muted, true);
  assert.equal(did.at(-1), "microphone false");
  calls.setMuted(false);
  assert.equal(did.at(-1), "microphone true");
});

test("talking again uses the same call", async () => {
  const { calls, did, phone, room } = setUp();
  phone.onAnswered("p1", push, "r1");
  await settle();
  room().onEnd();
  calls.talkAgain();
  phone.onCallingBack("p2");
  await settle();
  assert.deepEqual(did.slice(-2), ["answer call-1", "connected p2 "]);
});

test("not now ends the ring and shows nothing", async () => {
  const { calls, phone } = setUp();
  phone.onRing("p1", push, now);
  await settle();
  calls.hangUp();
  await settle();
  assert.equal(calls.now(), null);
});

test("a ring declined at once doesn't come up afterwards", async () => {
  const { calls, phone } = setUp();
  phone.onRing("p1", push, now);
  phone.onOver("p1");
  await settle();
  assert.equal(calls.now(), null);
});

const direct = { ...push, metadata: { ...push.metadata, kind: "direct" } };

test("another account's ring is answered with this phone's own token", async () => {
  const { calls, did, phone } = setUp({ paired: false });
  phone.onRing("p1", direct, now);
  await settle();
  assert.equal(calls.now()?.phase, "ringing");
  phone.onAnswered("p1", direct, "r1");
  await settle();
  assert.deepEqual(did, ["answer direct call-1 mine", "connected p1 r1"]);
  calls.hangUp();
  await settle();
  assert.ok(!did.some((what) => what.startsWith("decline")));
});

test("it doesn't ring a phone where nobody is signed in", async () => {
  const { calls, did, phone } = setUp({ token: null });
  phone.onRing("p1", direct, now);
  await settle();
  assert.equal(calls.now(), null);
  assert.deepEqual(did, ["over p1 failed"]);
});

test("not now tells the server, but only for another account's ring", async () => {
  for (const [details, said] of [
    [direct, ["decline call-1 mine"]],
    [push, []],
  ] as const) {
    const { calls, did, phone } = setUp();
    phone.onRing("p1", details, now);
    await settle();
    calls.hangUp();
    await settle();
    assert.deepEqual(did, said);
  }
});

test("a ring the caller gave up, or another device answered, stops here", async (t) => {
  t.mock.timers.enable({ apis: ["setInterval"] });
  for (const state of ["ended", "talking"] as const) {
    const { calls, did, phone } = setUp({ state });
    phone.onRing("p1", direct, now);
    await settle();
    t.mock.timers.tick(ASK_EVERY_MS);
    await settle();
    assert.equal(calls.now(), null);
    phone.onOver("p1"); // the phone says it ended too: that is not declining
    await settle();
    assert.deepEqual(did, ["over p1 remoteEnded"]);
  }
});

test("while it still rings it goes on, and nothing is asked once answered", async (t) => {
  t.mock.timers.enable({ apis: ["setInterval"] });
  const { calls, phone } = setUp();
  phone.onRing("p1", direct, now);
  await settle();
  t.mock.timers.tick(ASK_EVERY_MS);
  await settle();
  assert.equal(calls.now()?.phase, "ringing");
});

test("while it rings, they read that the chat is written down, and can say no", async () => {
  const { calls, did, phone } = setUp({ writesFor: "Rohan" });
  phone.onRing("p1", push, now);
  await settle();
  assert.deepEqual(calls.now()?.written, { name: "Rohan", answer: "none" });
  const asked = calls.dontWrite();
  assert.equal(calls.now()?.written?.answer, "asking");
  await calls.dontWrite(); // pressed twice
  await asked;
  assert.equal(calls.now()?.written?.answer, "no");
  assert.deepEqual(did, ["don't write call-1"]);
});

test("a no that didn't get through says so, and can be pressed again", async () => {
  let works = false;
  const refuse = async () => {
    if (!works) throw new Refused(503, null);
    return {};
  };
  const { calls, phone } = setUp({ writesFor: "Rohan", refuse });
  phone.onRing("p1", push, now);
  await settle();
  await calls.dontWrite();
  assert.equal(calls.now()?.written?.answer, "failed");
  works = true;
  await calls.dontWrite();
  assert.equal(calls.now()?.written?.answer, "no");
});

test("nothing is said of writing when it isn't so, and never on another account's ring", async () => {
  const off = setUp();
  off.phone.onRing("p1", push, now);
  await settle();
  assert.equal(off.calls.now()?.written, null);
  await off.calls.dontWrite();
  assert.deepEqual(off.did, []);
  const direct = setUp({ writesFor: "Rohan" });
  const metadata = { ...push.metadata, kind: "direct" };
  direct.phone.onRing("p1", { ...push, metadata }, now);
  await settle();
  assert.equal(direct.calls.now()?.phase, "ringing");
  assert.equal(direct.calls.now()?.written, null);
  direct.phone.onOver("p1"); // or it goes on asking if it still rings
});

for (const works of [true, false]) {
  test(`a no that fails as they answer is tried again, and ${works ? "counts" : "says so"}`, async (at) => {
    at.mock.timers.enable({ apis: ["setTimeout"] });
    let fail = () => {};
    let tries = 0;
    const refuse = () =>
      ++tries === 1
        ? new Promise<object>((_, reject) => (fail = () => reject(new Refused(503, null))))
        : works
          ? Promise.resolve({})
          : Promise.reject(new Refused(503, null));
    const { calls, phone } = setUp({ writesFor: "Rohan", refuse });
    phone.onRing("p1", push, now);
    await settle();
    void calls.dontWrite();
    phone.onAnswered("p1", push, "r1");
    await settle();
    fail();
    await settle();
    assert.equal(calls.now()?.written?.answer, "asking");
    at.mock.timers.tick(RETRY_MS);
    await settle();
    assert.equal(tries, 2);
    assert.equal(calls.now()?.written?.answer, works ? "no" : "failed");
  });
}

test("a no that failed while it rang is sent again when they answer", async () => {
  let tries = 0;
  const refuse = async () => {
    if (++tries === 1) throw new Refused(503, null);
    return {};
  };
  const { calls, phone } = setUp({ writesFor: "Rohan", refuse });
  phone.onRing("p1", push, now);
  await settle();
  await calls.dontWrite();
  assert.equal(calls.now()?.written?.answer, "failed");
  phone.onAnswered("p1", push, "r1");
  await settle();
  assert.equal(tries, 2);
  assert.equal(calls.now()?.written?.answer, "no");
});

async function answered(given = {}) {
  const all = setUp(given);
  all.phone.onRing("p1", push, now);
  await settle();
  all.phone.onSound("ear");
  all.phone.onAnswered("p1", push, "r1");
  await settle();
  return all;
}

test("a call begins at the ear, with a dark screen there, and that ends with it", async () => {
  const { sound, phone, room, calls } = await answered();
  assert.deepEqual(sound, ["at ear", "speaker false"]);
  calls.setSpeaker(true);
  assert.deepEqual(sound.slice(2), ["speaker true", "at loud"]);
  phone.onSound("other"); // headphones
  assert.equal(calls.now()?.speaker, false);
  room().onEnd();
  assert.equal(sound.at(-1), "at over");
});

test("a call that Android puts on the loudspeaker by itself is put back once", async () => {
  const { sound, phone, calls } = await answered();
  phone.onSound("loud");
  assert.equal(calls.now()?.speaker, false);
  assert.deepEqual(sound.filter((one) => one === "speaker false").length, 2);
  phone.onSound("loud"); // pressed on the phone's own screen
  assert.equal(calls.now()?.speaker, true);
});

test("a press on Speaker while it connects is kept", async () => {
  let letIn!: (access: Access) => void;
  const all = await answered({ answer: () => new Promise((resolve) => (letIn = resolve)) });
  all.calls.setSpeaker(true);
  letIn(access);
  await settle();
  assert.equal(all.calls.now()?.speaker, true);
  assert.ok(!all.sound.includes("speaker false"));
});

test("a phone that only rings has no dark screen yet", async () => {
  const { sound, phone } = setUp();
  phone.onRing("p1", push, now);
  await settle();
  phone.onSound("ear");
  assert.deepEqual(sound, []);
});
