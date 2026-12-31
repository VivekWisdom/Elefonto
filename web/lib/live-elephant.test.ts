import assert from "node:assert/strict";
import { test } from "node:test";
import { replace } from "./testing/screen.ts";

replace("livekit-client", `
  export const Track = { Kind: { Audio: "audio" } };
  export const RoomEvent = new Proxy({}, { get: (_, name) => String(name) });
  export class RemoteParticipant {}
  export const createLocalAudioTrack = async () => {
    globalThis.testDid.push("microphone");
    return { stop: () => globalThis.testDid.push("microphone off") };
  };
  export class Room {
    localParticipant = { audioTrackPublications: new Map(), publishTrack: async () => globalThis.testDid.push("speak") };
    on() { return this; }
    removeAllListeners() {}
    registerTextStreamHandler() {}
    async connect() { globalThis.testDid.push("connect"); await globalThis.testConnects; }
    async disconnect() {}
  }`);
replace("./api.ts", `
  export const api = async () => ({ url: "wss://example.test", token: "t" });
  export const askForSound = async () => null;`);
const { talkToHim } = await import("./live-elephant.ts");

const nothing = { onHappened: () => {}, onWords: () => {}, onEnd: () => {} };
const did = () => {
  const all: string[] = [];
  Object.assign(globalThis, { testDid: all, testConnects: Promise.resolve() });
  return all;
};

test("the microphone is open before he can be heard, or Android takes his voice for music", async () => {
  const all = did();
  const live = await talkToHim(nothing, () => false);
  assert.deepEqual(all, ["microphone", "connect", "speak"]);
  live?.leave();
  assert.equal(all.at(-1), "microphone off");
});

test("closing him while he still connects frees the microphone at once", async () => {
  const all = did();
  let connected!: () => void;
  Object.assign(globalThis, { testConnects: new Promise<void>((resolve) => (connected = resolve)) });
  let closed = false;
  const wait = talkToHim(nothing, () => closed);
  await new Promise((resolve) => setTimeout(resolve, 20));
  closed = true;
  await new Promise((resolve) => setTimeout(resolve, 250));
  assert.equal(all.at(-1), "microphone off");
  connected();
  assert.equal(await wait, null);
  assert.ok(!all.includes("speak"));
});
