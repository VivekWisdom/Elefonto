import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { replace } from "./testing/screen.ts";

/** Whose voice is heard in a call. While the AI translates, only the translation: hearing both was confusing.
 * In doubt the other one's own voice, so that nobody ever sits in silence. */

const LIVEKIT = `
  export const Track = { Kind: { Audio: "audio" } };
  export const DisconnectReason = { CLIENT_INITIATED: 1 };
  export const RoomEvent = new Proxy({}, { get: (_, name) => String(name) });
  export class Room {
    remoteParticipants = new Map(); metadata = ""; on_ = {};
    localParticipant = {
      identity: "relative",
      publishTrack: async () => void globalThis.testDid?.push("speak"),
    };
    constructor() { globalThis.testRoom = this; }
    on(name, run) { this.on_[name] = run; return this; }
    removeAllListeners() {}
    async connect() {
      globalThis.testDid?.push("connect");
      if (globalThis.testNoRoom) throw new Error("no room");
    }
    async disconnect() {}
  }`;
replace("livekit-client", LIVEKIT);
replace("./call-sound.ts", `
  export const openCallSound = async (loud) => {
    globalThis.testDid?.push(loud ? "microphone, loud" : "microphone");
    return { track: {}, over: () => globalThis.testDid?.push("sound over") };
  };`);
const { joinCall } = await import("./call.ts");

type Element = { muted: boolean; volume: number; hidden: boolean; played: number; remove: () => void; play: () => Promise<void> };
type Person = { identity: string; isAgent: boolean };
type FakeRoom = { metadata: string; on_: Record<string, (...given: unknown[]) => void> };
const room = () => (globalThis as unknown as { testRoom: FakeRoom }).testRoom;
const USER: Person = { identity: "host", isAgent: false };
const AI: Person = { identity: "agent-1", isAgent: true };
let speaks: boolean[];

beforeEach(async () => {
  speaks = [];
  const nothing = () => {};
  const listens = { addEventListener: nothing, removeEventListener: nothing };
  Object.assign(globalThis, { window: listens, document: { ...listens, body: { append: nothing } } });
  await joinCall({ url: "wss://example.test", token: "t" }, { onEnd: nothing, onSpeaking: (on) => speaks.push(on) });
});

function hears(person: Person, trackName = "") {
  const element: Element = { muted: false, volume: 1, hidden: false, played: 0, remove: () => {}, play: async () => void element.played++ };
  const track = { kind: "audio", attach: () => element, detach: () => {} };
  room().on_.TrackSubscribed(track, { trackName }, person);
  return { element, gone: () => room().on_.TrackUnsubscribed(track) };
}
function now(state: string) {
  room().metadata = JSON.stringify({ state });
  room().on_.RoomMetadataChanged();
}

test("while the AI translates, only the translation is heard", () => {
  const own = hears(USER);
  assert.equal(own.element.muted, false);
  now("translating");
  assert.equal(own.element.muted, false, "the AI has no voice here yet");
  const ai = hears(AI, "for-relative");
  assert.equal(own.element.muted, true); // and not only low: iPhones ignore a volume
  assert.equal(ai.element.muted, false);
});

test("whichever comes first", () => {
  hears(AI, "for-relative");
  now("translating");
  assert.equal(hears(USER).element.muted, true);
});

test("their own voice is back as soon as nobody translates", () => {
  for (const ends of ["connected", "help", "the AI has gone"]) {
    now("translating");
    const [own, ai] = [hears(USER), hears(AI, "for-relative")];
    assert.equal(own.element.muted, true);
    if (ends === "the AI has gone") ai.gone(); // it crashed, and the room still says "translating"
    else now(ends);
    assert.equal(own.element.muted, false, ends);
    assert.equal(own.element.played, 1, "some browsers stop a sound that is unmuted without a press");
    own.gone();
    ai.gone();
  }
});

test("another voice of the AI takes nobody's away", () => {
  now("translating");
  const own = hears(USER);
  hears(AI, "for-host");
  hears(AI, "roomio_audio");
  assert.equal(own.element.muted, false);
});

test("the page learns when the other one speaks, because it isn't heard", () => {
  const say = (...who: Person[]) => room().on_.ActiveSpeakersChanged(who);
  say(USER);
  say(AI);
  say({ identity: "relative", isAgent: false }); // whoever sits here
  say(AI, USER);
  assert.deepEqual(speaks, [true, false, false, true]);
});

test("the worker names its tracks as the page expects", () => {
  const worker = readFileSync(new URL("../../backend/src/elefonto/worker/interpreter.py", import.meta.url), "utf8");
  assert.ok(worker.includes('create_audio_track(f"for-{side.identity}"'));
});

const did = (given: object = {}) => {
  const all: string[] = [];
  Object.assign(globalThis, { testDid: all, testNoRoom: false, ...given });
  return all;
};
const access = { url: "wss://example.test", token: "t" };

test("the microphone is open before anyone can be heard, or Android takes their voice for music", async () => {
  const all = did();
  await joinCall(access, { onEnd: () => {} });
  assert.deepEqual(all, ["microphone", "connect", "speak"]);
  room().on_.Disconnected(1);
  assert.equal(all.at(-1), "sound over");
});

test("who was called hears it aloud, and a room that fails frees the microphone", async () => {
  const all = did({ testNoRoom: true });
  await assert.rejects(joinCall(access, { onEnd: () => {}, loud: true }));
  assert.deepEqual(all, ["microphone, loud", "connect", "sound over"]);
  did();
});
