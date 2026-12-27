"use client";

import { useEffect, useState } from "react";
import type { Language } from "../languages.ts";
import { linesIn, loadLines } from "./lines.ts";
import { PracticeSound } from "./sound.ts";
import { ahead, isSpoken, JOIN_MS, pass, ring, START, type State } from "./story.ts";

const TICK_MS = 100;
/** After a longer step the page was asleep, so the call was too. */
const LONGEST_MS = 500;
const SOUNDS = (process.env.PRACTICE_SOUNDS ?? "").split(",");
const STANDS_STILL = ["before", "talked", "recap"];

/** The words must come while it rings. English is always here. */
const WORDS_MS = 10_000;

/** Runs the recorded call. All of it happens in this browser. */
export function usePractice(wanted: Language) {
  const [noWords, setNoWords] = useState<Language | null>(null);
  const language = noWords === wanted ? "en" : wanted;
  const [state, setState] = useState<State>(START);
  const [secondsLeft, setSecondsLeft] = useState(JOIN_MS / 1000);
  const [sound] = useState(() => new PracticeSound());
  const [muted, setMuted] = useState(false);
  const [refused, setRefused] = useState(false);
  const hasSound = SOUNDS.includes(language);

  // Before the press, so that it doesn't ring for longer than a phone would.
  useEffect(() => void loadLines(wanted).catch(() => null), [wanted]);

  useEffect(() => {
    if (state.scene !== "ringing" || linesIn(wanted)) return;
    const timer = setTimeout(() => setNoWords(wanted), WORDS_MS);
    loadLines(wanted).catch(() => setNoWords(wanted));
    return () => clearTimeout(timer);
  }, [state.scene, wanted]);

  useEffect(() => {
    if (STANDS_STILL.includes(state.scene)) return sound.hush();
    if (hasSound) sound.fetch(language, ahead(state));
    let at = 0;
    let last = performance.now();
    const timer = setInterval(() => {
      const now = performance.now();
      const passed = Math.min(now - last, LONGEST_MS);
      last = now;
      if (document.hidden) return sound.pause();
      at += passed;
      const line = state.saying ? state.said.at(-1)! : null;
      const lines = linesIn(language);
      const heard =
        state.scene === "ringing"
          ? "nothing"
          : sound.follow(language, line && isSpoken(line) ? line : null, at, state.said.length);
      sound.resume();
      setRefused(sound.refused);
      if (state.scene === "asking") setSecondsLeft(Math.max(0, Math.ceil((JOIN_MS - at) / 1000)));
      const next = pass(state, at, heard, (line && lines?.[line]) || "", lines !== undefined);
      if (next === state) return;
      clearInterval(timer);
      setState(next);
    }, TICK_MS);
    return () => {
      clearInterval(timer);
      sound.pause();
    };
  }, [state, language, hasSound, sound]);

  return {
    state,
    /** For what a press changes. */
    change: (how: (state: State) => State) => setState(how),
    /** The one it is in: the wanted one, unless its words never came. */
    language,
    secondsLeft,
    /** In the press itself, or iOS plays nothing. */
    start() {
      sound.ring();
      sound.mute(muted);
      setSecondsLeft(JOIN_MS / 1000);
      setNoWords(null);
      setState(ring);
    },
    sound: {
      here: hasSound,
      muted,
      refused,
      mute(off: boolean) {
        sound.mute(off);
        setMuted(off);
      },
      allow() {
        sound.allow();
        setRefused(false);
      },
    },
  };
}
