import { createLocalAudioTrack, type LocalAudioTrack } from "livekit-client";
import { useSyncExternalStore } from "react";
import { askVersion, inPhoneApp, tellApp } from "./phone-app.ts";

/**
 * The sound of a call: the microphone, and where the others are heard. It has to be open before anyone
 * can be heard. Android's web view decides for each voice as it begins whether it is part of a call or
 * music, and it is a call only while a microphone is open. A voice taken for music is heard from the
 * loudspeaker, and the volume buttons then change something else.
 *
 * In our Android app a call is at the ear first, as on any phone, with a button to make it loud. The web
 * view takes the loudspeaker by itself. It offers the speaker at the ear as a microphone of this name.
 */
const EAR = "Headset earpiece";
/** What the web view chooses by itself, and rightly so. */
const PLUGGED = ["Wired headset", "Bluetooth headset", "USB audio"];

const MIC = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };

/** From this app on the screen goes dark at the ear. Before it, a cheek could press "Hang up". */
const DARKENS = [0, 5, 1];
const ANSWER_MS = 300; // an app before 0.4.0 doesn't say its version

type Sound = {
  /** Whether there is something to choose: not in a browser, and not with headphones. */
  choice: boolean;
  loud: boolean;
};

const NONE: Sound = { choice: false, loud: true };
let now = NONE;
const watchers = new Set<() => void>();
let choose: ((loud: boolean) => Promise<void>) | null = null;

function show(next: Sound) {
  now = next;
  watchers.forEach((watcher) => watcher());
}

export const callSound = () => now;

export function useCallSound() {
  return useSyncExternalStore(
    (watcher) => {
      watchers.add(watcher);
      return () => void watchers.delete(watcher);
    },
    callSound,
    () => NONE,
  );
}

/** The loudspeaker, or the one at the ear. */
export const setLoud = async (loud: boolean) => choose?.(loud);

/** The speaker at the ear, if this is our Android app and nothing is plugged in. */
async function atTheEar() {
  const all = await navigator.mediaDevices.enumerateDevices().catch(() => []);
  const inputs = all.filter((one) => one.kind === "audioinput");
  if (inputs.some((one) => PLUGGED.includes(one.label))) return null;
  return inputs.find((one) => one.label === EAR)?.deviceId ?? null;
}

function darkens() {
  return new Promise<boolean>((resolve) => {
    const silence = setTimeout(() => done(false), ANSWER_MS);
    const stop = askVersion((version) => {
      const parts = version.split(".").map(Number);
      const differs = DARKENS.findIndex((part, place) => (parts[place] ?? 0) !== part);
      done(differs < 0 || (parts[differs] ?? 0) > DARKENS[differs]);
    });
    function done(is: boolean) {
      clearTimeout(silence);
      // The answer can come while the question is still being asked.
      queueMicrotask(() => stop());
      resolve(is);
    }
  });
}

/**
 * Opens the microphone for a call. Fails if it isn't allowed. `loud`: begins on the loudspeaker.
 * `over` frees it, and has to be called however the call ends.
 */
export async function openCallSound(loud = false): Promise<{ track: LocalAudioTrack; over: () => void }> {
  if (!inPhoneApp()) {
    const track = await createLocalAudioTrack(MIC);
    return { track, over: () => track.stop() };
  }
  const options = (ear: string | null) => (ear ? { ...MIC, deviceId: { ideal: ear } } : MIC);
  const [known, dark] = await Promise.all([atTheEar(), darkens()]);
  let wantsLoud = loud || !dark;
  let using = wantsLoud ? null : known;
  let gone = false;
  const track = await createLocalAudioTrack(options(using));

  async function arrange() {
    const ear = await atTheEar();
    const next = wantsLoud ? null : ear;
    if (gone) return;
    if (next !== using) {
      using = next;
      await track.restartTrack(options(next)).catch(() => {
        using = null;
        return track.restartTrack(MIC).catch(() => null);
      });
      if (gone) return track.stop();
    }
    show({ choice: ear !== null, loud: using === null });
    tellApp({ type: "call", at: using ? "ear" : "loud" });
  }
  // One after the other: each opens the microphone anew.
  let work = Promise.resolve();
  const again = () => (work = work.then(arrange));
  const change = () => void again();

  const mine = (on: boolean) => {
    wantsLoud = on;
    return again();
  };
  choose = mine;
  navigator.mediaDevices.addEventListener("devicechange", change);
  await again(); // the names are there only once the microphone was allowed

  return {
    track,
    over: () => {
      if (gone) return;
      gone = true;
      navigator.mediaDevices.removeEventListener("devicechange", change);
      track.stop();
      if (choose !== mine) return; // another call has begun
      choose = null;
      show(NONE);
      tellApp({ type: "call", at: "over" });
    },
  };
}
