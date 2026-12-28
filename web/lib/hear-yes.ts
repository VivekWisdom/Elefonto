import { api } from "./api.ts";
import { hush, isAudible, isSpeaking, untilHushed } from "./elephant-voice.ts";
import { type Recording, startRecording } from "./recorder.ts";

/**
 * `hearYes` listens once for a few seconds, after "Call Mammi now?" was heard. Whatever isn't a clear yes, a
 * silence and every failure mean that nobody is called. The server decides what was a yes, and looks
 * for danger first. Once somebody has spoken, not knowing what they said counts as not checked, and
 * then the screen shows 112.
 *
 * `hearSentence` listens for the next thing they want, while he stays open.
 */

export type Heard = {
  answer: "yes" | "danger" | "silent" | "unclear";
  checked: boolean;
  /** What wasn't a yes. While he stays open, it may be the next thing they want. */
  clip?: Blob;
};

const STEP_MS = 100;
const SHORTEST = 13; // steps. The server refuses less than a second
/**
 * In steps: the end in any case, the silence after some words, the same after hardly any, and how long
 * nobody may say a word.
 */
type Limits = { longest: number; pause: number; begun: number; patience: number };
const YES: Limits = { longest: 50, pause: 9, begun: 9, patience: 50 };
/** People stop to think in the middle of a sentence, and longer after "Umm…". */
export const SENTENCE: Limits = { longest: 150, pause: 14, begun: 22, patience: 80 };
const HARDLY_ANY = 6; // steps with a voice in them
const OTHERS = 0.25; // a television is quieter than this part of whoever speaks to him
const QUIETEST = 0.004; // below this it is never a voice
const SETTLE_MS = 300; // the last of his own words is still in the room
const ANSWER_MS = 30_000; // the server gives up sooner. Without a network nobody says so
const UNSURE: Heard = { answer: "unclear", checked: false };

/**
 * Whether to go on, from the loudness of each step so far. null once the browser no longer says how
 * loud it is: then nobody could tell a silence, and a silence is never sent.
 */
export function goOn(levels: (number | null)[], limits = YES): "on" | "send" | "drop" {
  if (levels.includes(null)) return "drop";
  const over = levels.length >= limits.longest;
  const all = levels as number[];
  const spoken = wordsIn(all);
  const last = spoken.lastIndexOf(true);
  if (last < 0) return levels.length >= limits.patience ? "drop" : "on"; // nobody spoke, so nothing leaves the browser
  const pause = spoken.filter(Boolean).length < HARDLY_ANY ? limits.begun : limits.pause;
  const paused = all.length >= SHORTEST && all.length - 1 - last >= pause;
  return over || paused ? "send" : "on";
}

/** In which steps they spoke: louder than the room, and than somebody talking further away. */
function wordsIn(levels: number[]) {
  const room = Math.min(...levels.filter((level) => level > 0)); // 0 is before the first sound arrives
  const heard = levels.filter((level) => level > Math.max(QUIETEST, room * 3));
  // The fourth loudest: a door or a cough is short.
  const theirs = heard.sort((one, other) => other - one)[3] ?? 0;
  return levels.map((level) => level > Math.max(QUIETEST, room * 3, theirs * OTHERS));
}

/**
 * The same once no yes is wanted any more. Without a word so far it ends at once. With one it is sent
 * as soon as it is long enough for the server, because it may have been a call for help.
 */
export function goOnUnwanted(levels: (number | null)[]): "on" | "send" | "drop" {
  if (levels.includes(null) || !wordsIn(levels as number[]).includes(true)) return "drop";
  return levels.length >= SHORTEST ? "send" : "on";
}

let ear: AudioContext | null = null;

/** At the press that opens him: the same meter then runs until he is closed, also in Safari. */
export function openEar() {
  ear ??= new AudioContext();
  void ear.resume?.().catch(() => {});
}

export function closeEar() {
  void ear?.close().catch(() => {});
  ear = null;
}

/** How loud it is now, from 0 to 1. null while it doesn't run: Safari may want a press for that. */
function loudness() {
  const context = ear ?? new AudioContext();
  let from: MediaStreamAudioSourceNode | undefined;
  const hears = context.createAnalyser();
  hears.fftSize = 2048;
  const wave = new Float32Array(hears.fftSize);
  return {
    runs: () => context.state === "running",
    listen(stream: MediaStream) {
      from = context.createMediaStreamSource(stream);
      from.connect(hears);
    },
    now() {
      if (context.state !== "running") return null;
      hears.getFloatTimeDomainData(wave);
      return Math.sqrt(wave.reduce((sum, one) => sum + one * one, 0) / wave.length);
    },
    close() {
      if (context === ear) from?.disconnect?.();
      else void context.close().catch(() => {});
    },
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
    if (heard.answer === "yes" && (unwanted() || !goesOn())) return null;
    const clip = heard.checked && heard.answer === "unclear" && (await recording.done);
    return clip ? { ...heard, clip } : heard;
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

/**
 * What they say next, once they have said it. "silent" if nobody spoke for a while, "hushed" if
 * something else stopped it, and "deaf" where the browser can't tell how loud it is: then only a
 * press can say when they are done. `said` is null if somebody spoke and it can't be read, so nobody
 * can tell whether it was a call for help. Nothing leaves the browser here.
 *
 * With `overHim` the microphone is on while he speaks, and he stops when somebody speaks up. `over`
 * says that they did.
 */
export type Said = { said: Blob | null; over: boolean } | "silent" | "hushed" | "deaf";

const OVER_HIM = 0.03; // what is left of his own voice in the microphone is quieter than this
const SPEAKS_UP = 3; // steps in a row. A cough is shorter
const BEFORE_S = 0.6; // of what was said until he noticed

export async function hearSentence(
  onListening: () => void,
  gone: () => boolean,
  overHim = false,
): Promise<Said> {
  let goesOn = untilHushed();
  const room = loudness();
  const stopped = () => gone() || !goesOn() || document.visibilityState === "hidden";
  let recording: Recording | undefined;
  try {
    await wait(SETTLE_MS);
    if (stopped() || (isSpeaking() && !overHim)) return "hushed";
    if (!room.runs()) return "deaf";
    const starting = startRecording({ overHim });
    goesOn = untilHushed();
    recording = await starting;
    if (stopped()) return "hushed";
    // Without this he would hear himself, and answer himself.
    if (isSpeaking() && !takesHimOut(recording.stream)) return "hushed";
    room.listen(recording.stream);
    onListening();

    let over = false;
    const levels: (number | null)[] = [];
    for (let loud = 0; isSpeaking() && !over; ) {
      await wait(STEP_MS);
      if (stopped()) return "hushed";
      const level = room.now();
      if (level === null) return "deaf";
      loud = level > (isAudible() ? OVER_HIM : QUIETEST * 3) ? loud + 1 : 0;
      if (loud < SPEAKS_UP) continue;
      over = true;
      hush();
      goesOn = untilHushed();
      // A quiet step first, so that the meter knows what they are louder than.
      levels.push(QUIETEST / 2, ...Array<number>(loud).fill(level));
    }
    if (overHim) recording.keepFrom(over ? BEFORE_S : 0);

    let next = goOn(levels, SENTENCE);
    while (next === "on") {
      await wait(STEP_MS);
      if (stopped()) return "hushed";
      levels.push(room.now());
      next = goOn(levels, SENTENCE);
    }
    if (next === "drop") return levels.includes(null) ? "deaf" : "silent";
    recording.stop();
    return { said: await recording.done.catch(() => null), over };
  } finally {
    room.close();
    recording?.cancel();
  }
}

const takesHimOut = (stream: MediaStream) =>
  stream.getAudioTracks().every((track) => track.getSettings().echoCancellation === true);
