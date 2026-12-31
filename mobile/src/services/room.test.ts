import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";

const LIVEKIT = `
  export const Track = { Kind: { Audio: "audio" } };
  export const RoomEvent = new Proxy({}, { get: (_, name) => String(name) });
  export class Room {
    remoteParticipants = new Map(); metadata = ""; on_ = {};
    localParticipant = { identity: "relative", setMicrophoneEnabled: async () => {} };
    constructor() { globalThis.testRoom = this; }
    on(name, run) { this.on_[name] = run; return this; }
    async connect() {}
  }`;
registerHooks({
  resolve: (name, context, next) =>
    name === "livekit-client"
      ? { url: `data:text/javascript,${encodeURIComponent(LIVEKIT)}`, shortCircuit: true }
      : next(name, context),
});
const { joinRoom } = await import("./room.ts");

test("while the AI translates, the app plays only the translation, and in doubt their own voice", async () => {
  const nothing = () => {};
  const events = { onAudio: nothing, onStatus: nothing, onAi: nothing, onCaption: nothing, onEnd: nothing };
  await joinRoom({ url: "wss://example.test", token: "t" }, events);
  const room = (globalThis as unknown as { testRoom: { metadata: string; on_: Record<string, (...given: unknown[]) => void> } }).testRoom;
  const hears = (isAgent: boolean, trackName = "") => {
    const track = { kind: "audio", volume: 1, setVolume: (to: number) => void (track.volume = to) };
    room.on_.TrackSubscribed(track, { trackName }, { isAgent });
    return track;
  };
  const now = (state: string) => {
    room.metadata = JSON.stringify({ state });
    room.on_.RoomMetadataChanged();
  };
  const own = hears(false);
  now("translating");
  assert.equal(own.volume, 1);
  hears(true, "for-host");
  assert.equal(own.volume, 1);
  const ai = hears(true, "for-relative");
  assert.deepEqual([own.volume, ai.volume], [0, 1]);
  room.on_.TrackUnsubscribed(ai);
  assert.equal(own.volume, 1);
  hears(true, "for-relative");
  assert.equal(own.volume, 0);
  now("connected");
  assert.equal(own.volume, 1);
});
