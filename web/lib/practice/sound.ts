import type { Language } from "../languages.ts";
import { BREATH_MS, GRACE_MS, type Heard, type Line } from "./story.ts";

/** The part of an audio element that this needs. */
export type Player = Pick<
  HTMLAudioElement,
  "src" | "loop" | "muted" | "ended" | "error" | "play" | "pause" | "currentTime"
>;

type Tools = { player: () => Player; fetch: (address: string) => Promise<Response>; address: (blob: Blob) => string };
const BROWSER: Tools = {
  player: () => new Audio(),
  fetch: (address) => fetch(address),
  address: (blob) => URL.createObjectURL(blob),
};

export const soundOf = (language: Language, line: Line) => `/practice/${language}/${line}.mp3`;

/**
 * The sound of the call. iOS lets a page play only through something that a press has started, so one
 * player does it all: the ringing, and then each line. Any line may have no sound. The call never
 * waits for one longer than a moment, because its words are on the screen.
 */
export class PracticeSound {
  /** The browser refused to play, although it was after a press. */
  refused = false;
  private tools: Tools;
  private audio: Player | null = null;
  private files = new Map<string, string | null | undefined>(); // undefined while it is on its way
  private now: string | null = null;
  private heard: Heard = "nothing";
  private paused = false;
  private turn = 0;

  constructor(tools: Partial<Tools> = {}) {
    this.tools = { ...BROWSER, ...tools };
  }

  /** Straight from the press. */
  ring() {
    this.audio ??= this.tools.player();
    this.now = null;
    this.paused = false;
    this.play(ringTone(this.tools.address), true);
  }

  /** From another press, once the browser has refused. The next line is heard. */
  allow() {
    this.refused = false;
    this.play(silence(this.tools.address), false);
  }

  mute(off: boolean) {
    if (this.audio) this.audio.muted = off;
  }

  fetch(language: Language, lines: Line[]) {
    for (const address of lines.map((line) => soundOf(language, line))) {
      if (this.files.has(address)) continue;
      this.files.set(address, undefined);
      this.tools
        .fetch(address)
        .then(async (answer) => {
          if (!answer.ok) throw new Error("no such sound");
          this.files.set(address, this.tools.address(await answer.blob()));
        })
        .catch(() => this.files.set(address, null));
    }
  }

  /** Called again and again while a line is said, `at` milliseconds into it. */
  follow(language: Language, line: Line | null, at: number, turn: number): Heard {
    const address = line && soundOf(language, line);
    if (address !== this.now || turn !== this.turn) {
      this.hush();
      [this.now, this.turn] = [address, turn];
      this.heard = address && this.files.has(address) ? "waiting" : "nothing";
    }
    if (this.heard === "waiting" && at >= BREATH_MS) {
      const file = this.files.get(address!);
      if (file) {
        this.heard = "playing";
        this.play(file, false);
      } else if (file === null || at > BREATH_MS + GRACE_MS) this.heard = "nothing";
    }
    if (this.heard === "playing" && this.audio) {
      if (this.audio.error) this.heard = "nothing";
      else if (this.audio.ended) this.heard = "over";
    }
    return this.heard;
  }

  /** While the page is hidden. */
  pause() {
    if (this.paused) return;
    this.paused = true;
    this.audio?.pause();
  }

  resume() {
    if (!this.paused) return;
    this.paused = false;
    if (this.audio && (this.heard === "playing" || this.audio.loop)) this.start();
  }

  hush() {
    if (this.audio) {
      this.audio.loop = false;
      this.audio.pause();
    }
    this.heard = "nothing";
  }

  private play(address: string, loop: boolean) {
    if (!this.audio) return;
    this.audio.loop = loop;
    this.audio.src = address;
    this.start();
  }

  private start() {
    const [now, turn] = [this.now, this.turn];
    this.audio!.play().catch((reason: unknown) => {
      // Stopping it, or putting the next line in, ends the promise of the last one too.
      if (now !== this.now || turn !== this.turn || this.paused) return;
      if (reason instanceof Error && reason.name === "AbortError") return;
      if (reason instanceof Error && reason.name === "NotAllowedError") this.refused = true;
      this.heard = "nothing";
    });
  }
}

const RATE = 8_000;
let tone: string | null = null;
let nothing: string | null = null;

/** Indian phones ring at 400 Hz: twice, then a pause. It is made here, so there is nothing to fetch. */
function ringTone(address: Tools["address"]) {
  tone ??= address(
    wave(3, (at) => {
      const on = at < 0.4 || (at > 0.6 && at < 1);
      return on ? 0.16 * Math.sin(2 * Math.PI * 400 * at) * (0.75 + 0.25 * Math.sin(2 * Math.PI * 25 * at)) : 0;
    }),
  );
  return tone;
}

function silence(address: Tools["address"]) {
  nothing ??= address(wave(0.1, () => 0));
  return nothing;
}

/** A small sound file, 16 bits, one channel. */
export function wave(seconds: number, at: (second: number) => number) {
  const count = Math.round(seconds * RATE);
  const view = new DataView(new ArrayBuffer(44 + 2 * count));
  const word = (from: number, text: string) =>
    [...text].forEach((letter, n) => view.setUint8(from + n, letter.charCodeAt(0)));
  word(0, "RIFF");
  view.setUint32(4, 36 + 2 * count, true);
  word(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true);
  view.setUint32(28, 2 * RATE, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  word(36, "data");
  view.setUint32(40, 2 * count, true);
  for (let n = 0; n < count; n++) view.setInt16(44 + 2 * n, 32_767 * at(n / RATE), true);
  return new Blob([view], { type: "audio/wav" });
}
