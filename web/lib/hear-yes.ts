import { api } from "./api.ts";
import { untilHushed } from "./elephant-voice.ts";
import { startRecording } from "./recorder.ts";

/**
 * Listens once for a few seconds, after "Call Mammi now?" was heard. Whatever isn't a clear yes, a
 * silence and every failure mean that nobody is called. The server decides what was a yes, and looks
 * for danger first.
 */

export type Heard = { answer: "yes" | "danger" | "silent" | "unclear"; checked: boolean };

const STEP_MS = 100;
const SHORTEST = 13; // steps. The server refuses less than a second
const LONGEST = 50;
const PAUSE = 9; // steps of silence after some words
const QUIETEST = 0.004; // below this it is never a voice
const SETTLE_MS = 300; // the last of his own words is still in the room

/** Whether to go on, from the loudness of each step so far. null where the browser doesn't say. */
export function goOn(levels: (number | null)[]): "on" | "send" | "drop" {
  const over = levels.length >= LONGEST;
  if (levels.includes(null)) return over ? "send" : "on";
  const all = levels as number[];
  const room = Math.min(...all.filter((level) => level > 0)); // 0 is before the first sound arrives
  const loud = all.map((level) => level > Math.max(QUIETEST, room * 3));
  const last = loud.lastIndexOf(true);
  if (last < 0) return over ? "drop" : "on"; // nobody spoke, so nothing leaves the browser
  const paused = all.length >= SHORTEST && all.length - 1 - last >= PAUSE;
  return over || paused ? "send" : "on";
}

/** How loud it is now, from 0 to 1. */
function loudness(stream: MediaStream) {
  const context = new AudioContext();
  const hears = context.createAnalyser();
  hears.fftSize = 2048;
  context.createMediaStreamSource(stream).connect(hears);
  const wave = new Float32Array(hears.fftSize);
  return {
    now() {
      if (context.state !== "running") return null; // Safari may want a press for this
      hears.getFloatTimeDomainData(wave);
      return Math.sqrt(wave.reduce((sum, one) => sum + one * one, 0) / wave.length);
    },
    close: () => void context.close().catch(() => {}),
  };
}

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** null if nobody said anything, or if it was stopped. `onOpen` once the microphone is on. */
export async function hearYes(person_id: number, onOpen: () => void): Promise<Heard | null> {
  const before = untilHushed();
  await wait(SETTLE_MS);
  if (!before()) return null;
  const starting = startRecording(); // hushes, so what counts is from here on
  const goesOn = untilHushed();
  const recording = await starting;
  if (!goesOn()) {
    recording.cancel();
    return null;
  }
  let room: ReturnType<typeof loudness> | undefined;
  try {
    onOpen();
    room = loudness(recording.stream);
    const levels: (number | null)[] = [];
    let next = goOn(levels);
    while (next === "on") {
      await wait(STEP_MS);
      if (!goesOn()) return null;
      levels.push(room.now());
      next = goOn(levels);
    }
    if (next === "drop") return null;
    recording.stop();
    const clip = await recording.done;
    if (!clip || !goesOn()) return null;
    const heard = await api<Heard>(`/api/tell/yes?person_id=${person_id}`, {
      method: "POST",
      body: clip,
    });
    return goesOn() ? heard : null;
  } finally {
    room?.close();
    recording.cancel();
  }
}
