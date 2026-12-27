import cast from "./cast.json" with { type: "json" };

/**
 * The recorded practice call: a made-up Mammi, played by an AI voice, whom anyone can ring without a
 * microphone, an account or the server. This is only how it goes. The lines are in `lines`, who says
 * each is in `cast.json`, and `scripts/practice_sounds.py` makes the sound from the same two.
 */

export type Line = keyof typeof cast;
/** `recap` lines are read, never said. */
export type Speaker = "ai" | "companion" | "mammi" | "you" | "recap";
export type Lines = Record<Line, string>;

export const CAST = cast as Record<Line, Speaker>;
export const isSpoken = (line: Line) => !["you", "recap"].includes(CAST[line]);

export type Scene =
  | "before"
  | "ringing"
  | "opening" // the AI says who it is, and asks if she is free
  | "asking" // 25 seconds to join
  | "together"
  | "talked"
  | "company" // the AI chats with her
  | "recap";

/** What comes after each line: another one, two for the visitor to choose from, or a scene. */
const AFTER: Partial<Record<Line, Line | [Line, Line] | { scene: Scene }>> = {
  opening: "yes",
  yes: "hold",
  hold: { scene: "asking" },

  handover: "beta",
  beta: ["not_yet", "eaten"],
  not_yet: "cooked",
  eaten: "well",
  cooked: "umbrella",
  well: "umbrella",
  umbrella: ["which", "how_is"],
  which: "school",
  how_is: "mischief",
  school: "second",
  mischief: "second",
  second: ["why", "wet"],
  why: "because",
  wet: "not_for_nothing",
  because: "like_this",
  not_for_nothing: "like_this",
  like_this: ["sunday", "miss"],
  sunday: "pickle",
  miss: "miss_too",
  pickle: { scene: "talked" },
  miss_too: { scene: "talked" },

  intro: "walks",
  walks: "remembered",
  remembered: "colour",
  colour: "suns",
  suns: "message",
  message: "will_tell",
  will_tell: "ticket",
  ticket: "wont",
  wont: "stove",
  stove: "chat_over",
  chat_over: { scene: "recap" },
};

/** The line that opens a scene. */
const FIRST: Partial<Record<Scene, Line>> = { opening: "opening", together: "handover", company: "intro" };

export type State = {
  scene: Scene;
  /** What was said in this call, in order. The last one is being said, or was. */
  said: Line[];
  /** Whether the last one is still being said. */
  saying: boolean;
  /** What the visitor may say now. */
  choice: [Line, Line] | null;
  /** The 25 seconds passed without an answer. */
  ranOut: boolean;
  /** How the call was answered before, so that the other way is offered. */
  seen: { together: boolean; company: boolean };
};

export const START: State = {
  scene: "before",
  said: [],
  saying: false,
  choice: null,
  ranOut: false,
  seen: { together: false, company: false },
};

/** As long as the real one: JOIN_SECONDS in ring-screen.tsx. */
export const JOIN_MS = 25_000;
export const RINGS_MS = 2_800;
/** A breath between two lines, before the sound of the next begins. */
export const BREATH_MS = 300;
/** How long a line waits for its sound. After that it is only read. */
export const GRACE_MS = 1_200;

/** How long someone needs to read a line. Vowel signs are part of a letter, so they don't count. */
export function readingMs(text: string) {
  const letters = text.replace(/\p{M}/gu, "").length;
  return Math.max(1_600, 900 + 55 * letters);
}

function say(state: State, line: Line): State {
  return { ...state, said: [...state.said, line], saying: true, choice: null };
}

function enter(state: State, scene: Scene): State {
  const next: State = { ...state, scene, saying: false, choice: null };
  if (scene === "together" || scene === "company") next.seen = { ...state.seen, [scene]: true };
  const first = FIRST[scene];
  return first ? say(next, first) : next;
}

function goOn(state: State): State {
  const after = AFTER[state.said.at(-1)!];
  if (!after) return { ...state, saying: false };
  if (Array.isArray(after)) return { ...state, saying: false, choice: after };
  return typeof after === "string" ? say(state, after) : enter(state, after.scene);
}

export type Heard =
  | "waiting" // its sound is still on the way
  | "playing"
  | "over"
  | "nothing"; // there is no sound for it, so it is read

/**
 * What the time that has passed changes, or the same state. `at` is how long the line, the ringing or
 * the question has lasted, `text` what is being said, and `ready` whether the words are here.
 */
export function pass(state: State, at: number, heard: Heard, text: string, ready = true): State {
  if (state.scene === "ringing") return at >= RINGS_MS && ready ? enter(state, "opening") : state;
  if (state.scene === "asking") {
    return at >= JOIN_MS ? enter({ ...state, ranOut: true }, "company") : state;
  }
  if (!state.saying) return state;
  // What the visitor says is only shown.
  if (CAST[state.said.at(-1)!] === "you") return at >= 1_100 ? goOn(state) : state;
  const reads = readingMs(text);
  const done =
    heard === "over" ||
    (heard === "nothing" && at >= reads) ||
    at >= 3 * reads + 4_000; // the sound got stuck
  return done ? goOn(state) : state;
}

/** Rings, for the first time or again. What was seen before is kept. */
export const ring = (state: State): State => enter({ ...START, seen: state.seen }, "ringing");

/** Also while the AI keeps her company, as on a real call. */
export function join(state: State): State {
  return state.scene === "asking" || state.scene === "company" ? enter(state, "together") : state;
}

export const notNow = (state: State): State => (state.scene === "asking" ? enter(state, "company") : state);

/** What would have happened with the other answer, from the moment they were asked. */
export const otherWay = (state: State): State =>
  enter({ ...state, said: [], ranOut: false }, state.seen.together ? "company" : "together");

export function answer(state: State, line: Line): State {
  return state.choice?.includes(line) ? say(state, line) : state;
}

/** Without waiting for the end of the talk. */
export function leave(state: State): State {
  if (state.scene === "together") return enter(state, "talked");
  return state.scene === "company" ? enter(state, "recap") : state;
}

/** The AI is on the line until it has handed over. */
export function aiHere({ scene, said, saying }: State) {
  if (scene === "opening" || scene === "asking" || scene === "company") return true;
  return scene === "together" && said.at(-1) === "handover" && saying;
}

/** The line being said and those that may follow it soon, so that their sound is here in time. */
export function ahead(state: State, count = 3): Line[] {
  let edge: Line[] =
    state.scene === "ringing" ? ["opening"] : state.scene === "asking" ? TO_COME : state.said.slice(-1);
  const found = [...edge];
  for (let step = 0; step < count; step++) {
    edge = edge.flatMap((line) => {
      const after = AFTER[line];
      if (typeof after === "string") return [after];
      return Array.isArray(after) ? after : after?.scene === "asking" ? TO_COME : [];
    });
    found.push(...edge);
  }
  return [...new Set(found)].filter(isSpoken);
}

const TO_COME: Line[] = ["handover", "intro"];
