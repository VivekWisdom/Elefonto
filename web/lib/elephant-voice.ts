import { useSyncExternalStore } from "react";
import { askForSound } from "./api.ts";
import { kept } from "./late.ts";

/**
 * What the elephant on Today says aloud, one thing at a time. He only names a line that the server
 * has, and whom or what it is about: never words. Whatever fails, he is silent, and the screen has it
 * all as text. Nothing here is loaded before he has something to say.
 */

/** The same as in core/words/shape.py. A test compares them. */
export const LINES = [
  "saved", "put_aside", "taken_back", "didnt_save", "call", "talked", "not_today", "suggest", "which", "who",
  "is_it", "which_day", "what_time", "check", "cannot_call", "on_screen", "by_hand", "not_here",
  "unknown", "one_thing", "missed", "no_yes", "danger",
] as const;
export type Spoken = {
  line: (typeof LINES)[number];
  person_id?: number;
  reminder_id?: number;
};

const KEY = "elephant-quiet";
// A tenth of a second of nothing, played at a press: Safari then lets the same player speak later.
const NOTHING = `data:audio/wav;base64,UklGRmQGAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YUAG${"A".repeat(2136)}`;

const watching = new Set<() => void>();
let player: HTMLAudioElement | null = null;
let url: string | null = null;
let turn = 0; // whatever began before the last `hush` is dropped
let ends: ((heard: boolean) => void) | null = null;
let asking: AbortController | null = null;
let ringing = false;
const [keepRinging, useRing] = kept<true>();
/** While a call rings: a live talk ends then. */
export const useRinging = () => useRing() !== null;
let quietNow = false; // where the browser keeps nothing, until the page is loaded again

export function isQuiet() {
  try {
    return localStorage.getItem(KEY) !== null;
  } catch {
    return quietNow;
  }
}

/** Kept in this browser only. */
export function setQuiet(quiet: boolean) {
  quietNow = quiet;
  try {
    if (quiet) localStorage.setItem(KEY, "1");
    else localStorage.removeItem(KEY);
  } catch {
    // It counts until the page is loaded again.
  }
  if (quiet) hush();
  watching.forEach((changed) => changed());
}

function watch(changed: () => void) {
  watching.add(changed);
  window.addEventListener("storage", changed);
  return () => {
    watching.delete(changed);
    window.removeEventListener("storage", changed);
  };
}

export const useQuiet = () => useSyncExternalStore(watch, isQuiet, () => false);

/** Stop at once: also a sound that is still on its way, and listening for a yes. */
export function hush() {
  turn += 1;
  asking?.abort();
  asking = null;
  player?.pause();
  if (url) URL.revokeObjectURL(url);
  url = null;
  ends?.(false);
  ends = null;
}

/** For something that has to stop with him. False once `hush` was called after it. */
export function untilHushed() {
  const mine = turn;
  return () => mine === turn;
}

/** While a call rings he says nothing. */
export function whileRinging(rings: boolean) {
  ringing = rings;
  keepRinging(rings || null);
  if (rings) hush();
}

/** At a press, before he has anything to say. */
export function unlock() {
  if (isQuiet()) return;
  player ??= new Audio();
  player.src = NOTHING;
  void player.play().catch(() => {}); // then he stays silent
}

const leftThePage = () => {
  if (document.visibilityState === "hidden") hush();
};

let speaking: Promise<boolean> | null = null;

/** Say it. True only if it was played to its end. */
export function say(spoken: Spoken): Promise<boolean> {
  const mine = speak(spoken).finally(() => {
    if (speaking === mine) speaking = null;
  });
  speaking = mine;
  return mine;
}

export const isSpeaking = () => speaking !== null;

/** Whether he can be heard right now, and not only that his words are on their way. */
export const isAudible = () => speaking !== null && player !== null && !player.paused && url !== null;

/** Until he says nothing, also when one line follows another. */
export async function afterHim() {
  while (speaking) await speaking;
}

async function speak(spoken: Spoken): Promise<boolean> {
  hush();
  if (isQuiet() || ringing || document.visibilityState === "hidden") return false;
  const goesOn = untilHushed();
  const asked = new AbortController();
  asking = asked;
  document.addEventListener("visibilitychange", leftThePage); // the same one is added only once
  try {
    const found = await askForSound("/api/tell/speak", spoken, asked.signal);
    if (!goesOn()) {
      URL.revokeObjectURL(found.url);
      return false;
    }
    url = found.url;
    player ??= new Audio();
    const sound = player;
    const heard = new Promise<boolean>((resolve) => {
      ends = resolve;
      sound.onended = () => goesOn() && resolve(true);
      sound.onerror = () => goesOn() && resolve(false);
    });
    sound.src = url;
    await sound.play();
    return await heard;
  } catch {
    return false; // no voice, no more for today, or the browser refuses to play
  }
}
