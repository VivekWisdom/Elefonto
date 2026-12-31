import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { replace } from "./testing/screen.ts";

/** In the phone app a call has to sound like one: at the ear first, louder at a press. Android's web view
 * takes the loudspeaker by itself, and offers the one at the ear as a microphone called "Headset earpiece". */

replace("livekit-client", `
  export const createLocalAudioTrack = async (options) => globalThis.testMic(options);`);
const { callSound, openCallSound, setLoud } = await import("./call-sound.ts");

type Options = { deviceId?: { ideal: string } };
let opened: (string | null)[];
let stopped: number;
let labels: string[];
let told: { type: string; at?: string }[];
let changed: () => void;
let version: string | null;
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));
const page = globalThis as { ReactNativeWebView?: { postMessage: (message: string) => void } };
const which = (options?: Options) => options?.deviceId?.ideal ?? null;

beforeEach(() => {
  [opened, stopped, told, version] = [[], 0, [], "0.5.1"];
  labels = ["Default", "Speakerphone", "Headset earpiece"];
  changed = () => {};
  Object.assign(globalThis, {
    window: new EventTarget(),
    testMic: async (options: Options) => {
      opened.push(which(options));
      return { restartTrack: async (next: Options) => void opened.push(which(next)), stop: () => void stopped++ };
    },
  });
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {
      mediaDevices: {
        enumerateDevices: async () => labels.map((label) => ({ kind: "audioinput", label, deviceId: `id ${label}` })),
        addEventListener: (_: string, run: () => void) => (changed = run),
        removeEventListener: () => (changed = () => {}),
      },
    },
  });
  page.ReactNativeWebView = {
    postMessage: (message) => {
      const said = JSON.parse(message);
      if (said.type !== "version") return void told.push(said);
      const detail = { type: "version", version };
      if (version) window.dispatchEvent(new CustomEvent("phone-app", { detail }));
    },
  };
});

const EAR = "id Headset earpiece";
const at = () => told.map((one) => one.at);

test("in the app a call begins at the ear, and one press makes it loud and quiet again", async () => {
  const sound = await openCallSound();
  assert.deepEqual([opened, at()], [[EAR], ["ear"]]);
  assert.deepEqual(callSound(), { choice: true, loud: false });
  await setLoud(true);
  assert.deepEqual(callSound(), { choice: true, loud: true });
  await setLoud(false);
  assert.deepEqual([opened, at()], [[EAR, null, EAR], ["ear", "loud", "ear"]]);
  sound.over();
  assert.deepEqual([stopped, at().at(-1), callSound().choice], [1, "over", false]);
  sound.over();
  assert.equal(at().filter((one) => one === "over").length, 1);
});

test("the first time the names come only once the microphone was allowed", async () => {
  const real = labels;
  labels = ["", "", ""];
  Object.assign(globalThis, {
    testMic: async (options: Options) => {
      opened.push(which(options));
      labels = real;
      return { restartTrack: async (next: Options) => void opened.push(which(next)), stop: () => {} };
    },
  });
  const sound = await openCallSound();
  assert.deepEqual(opened, [null, EAR]);
  sound.over();
});

test("with headphones there is nothing to choose, and without them it is back at the ear", async () => {
  const sound = await openCallSound();
  for (const plugged of ["Wired headset", "Bluetooth headset", "USB audio"]) {
    labels.push(plugged);
    changed();
    await settle();
    assert.deepEqual([opened.at(-1), at().at(-1), callSound().choice], [null, "loud", false], plugged);
    labels.pop();
    changed();
    await settle();
    assert.deepEqual([opened.at(-1), at().at(-1), callSound().choice], [EAR, "ear", true]);
  }
  sound.over();
});

test("an app that can't darken the screen starts loud: a cheek could hang up", async () => {
  for (const old of ["0.5.0", "0.4.4", null]) {
    version = old;
    const sound = await openCallSound();
    assert.deepEqual(callSound(), { choice: true, loud: true }, String(old));
    sound.over();
  }
  for (const later of ["0.5.1", "0.10.0", "1.0.0"]) {
    version = later;
    const sound = await openCallSound();
    assert.equal(callSound().loud, false, later);
    sound.over();
  }
});

test("someone who was called hears the AI aloud, because it has to say first that it is one", async () => {
  const sound = await openCallSound(true);
  assert.deepEqual([opened, callSound()], [[null], { choice: true, loud: true }]);
  sound.over();
});

test("a browser is left alone", async () => {
  delete page.ReactNativeWebView;
  const sound = await openCallSound();
  assert.deepEqual([opened, callSound()], [[null], { choice: false, loud: true }]);
  sound.over();
  assert.equal(stopped, 1);
});

test("a phone without a speaker at the ear has no choice", async () => {
  labels = ["Default", "Speakerphone"];
  const sound = await openCallSound();
  assert.deepEqual([opened, callSound()], [[null], { choice: false, loud: true }]);
  sound.over();
});
