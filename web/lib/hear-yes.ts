import { api } from "./api.ts";
import { untilHushed } from "./elephant-voice.ts";
import { type Recording, startRecording } from "./recorder.ts";

/**
 * Listens once for a few seconds, after "Call Mammi now?" was heard. Whatever isn't a clear yes, a
 * silence and every failure mean that nobody is called. The server decides what was a yes, and looks
 * for danger first. Once somebody has spoken, not knowing what they said counts as not checked, and
 * then the screen shows 112.
 */

export type Heard = { answer: "yes" | "danger" | "silent" | "unclear"; checked: boolean };

const STEP_MS = 100;
const SHORTEST = 13; // steps. The server refuses less than a second
const LONGEST = 50;
const PAUSE = 9; // steps of silence after some words
const QUIETEST = 0.004; // below this it is never a voice
const SETTLE_MS = 300; // the last of his own words is still in the room
const ANSWER_MS = 30_000; // the server gives up sooner. Without a network nobody says so
const UNSURE: Heard = { answer: "unclear", checked: false };

/**
 * Whether to go on, from the loudness of each step so far. null once the browser no longer says how
 * loud it is: then nobody could tell a silence, and a silence is never sent.
 */
export function goOn(levels: (number | null)[]): "on" | "send" | "drop" {
  if (levels.includes(null)) return "drop";
  const over = levels.length >= LONGEST;
  const all = levels as number[];
  const last = lastWord(all);
  if (last < 0) return over ? "drop" : "on"; // nobody spoke, so nothing leaves the browser
  const paused = all.length >= SHORTEST && all.length - 1 - last >= PAUSE;
  return over || paused ? "send" : "on";
}

/** The last step in which somebody spoke, or -1. */
function lastWord(levels: number[]) {
  const room = Math.min(...levels.filter((level) => level > 0)); // 0 is before the first sound arrives
  return levels.map((level) => level > Math.max(QUIETEST, room * 3)).lastIndexOf(true);
}

/**
 * The same once no yes is wanted any more. Without a word so far it ends at once. With one it is sent
 * as soon as it is long enough for the server, because it may have been a call for help.
 */
export function goOnUnwanted(levels: (number | null)[]): "on" | "send" | "drop" {
  if (levels.includes(null) || lastWord(levels as number[]) < 0) return "drop";
  return levels.length >= SHORTEST ? "send" : "on";
}

/** How loud it is now, from 0 to 1. null while it doesn't run: Safari may want a press for that. */
function loudness() {
  const context = new AudioContext();
  const hears = context.createAnalyser();
  hears.fftSize = 2048;
  const wave = new Float32Array(hears.fftSize);
  return {
    runs: () => context.state === "running",
    listen: (stream: MediaStream) => context.createMediaStreamSource(stream).connect(hears),
    now() {
      if (context.state !== "running") return null;
      hears.getFloatTimeDomainData(wave);
      return Math.sqrt(wave.reduce((sum, one) => sum + one * one, 0) / wave.length);
    },
    close: () => void context.close().catch(() => {}),
  };
}

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/**
 * null if nothing was sent: nobody said anything, it was stopped, or this browser can't tell how loud
 * it is, and then the microphone isn't even asked for. `onStep` once it is on, and once it is off
 * again and the answer is being checked. After `unwanted` a yes counts for nothing, and danger does.
 */
export async function hearYes(
  person_id: number,
  onStep: (step: "listening" | "checking") => void,
  unwanted: () => boolean = () => false,
): Promise<Heard | null> {
  const before = untilHushed();
  const room = loudness();
  let recording: Recording | undefined;
  try {
    await wait(SETTLE_MS); // it also needs a moment to start
    if (!before() || !room.runs()) return null;
    const starting = startRecording(); // hushes, so what counts is from here on
    const goesOn = untilHushed();
    recording = await starting;
    if (!goesOn()) return null;
    room.listen(recording.stream);
    onStep("listening");
    const levels: (number | null)[] = [];
    let next = goOn(levels);
    while (next === "on") {
      await wait(STEP_MS);
      if (!goesOn()) return null;
      levels.push(room.now());
      next = unwanted() ? goOnUnwanted(levels) : goOn(levels);
    }
    if (next === "drop") return null;
    recording.stop();
    onStep("checking");
    const heard = await check(person_id, recording);
    // Danger counts whatever has happened since. A yes only if nothing has.
    return heard.answer === "yes" && (unwanted() || !goesOn()) ? null : heard;
  } finally {
    room.close();
    recording?.cancel();
  }
}

/** Somebody has spoken. Whatever goes wrong from here on, it may have been a call for help. */
async function check(person_id: number, { done }: Recording): Promise<Heard> {
  async function ask() {
    const body = await done;
    if (!body) return UNSURE;
    return api<Heard>(`/api/tell/yes?person_id=${person_id}`, { method: "POST", body });
  }
  return Promise.race([ask(), wait(ANSWER_MS).then(() => UNSURE)]).catch(() => UNSURE);
}
