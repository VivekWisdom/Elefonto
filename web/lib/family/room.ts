import { isLanguage, type Language } from "../languages.ts";

/**
 * What a family call shows and plays, worked out apart from LiveKit and the screen. Up to 12 people
 * are in it. Everyone chooses one language, which they speak, hear and read.
 */

/** As in the API. */
export const MOST = 12;

export type Someone = {
  identity: string;
  name: string;
  language: Language | null;
  /** They made the link. */
  host: boolean;
  speaking: boolean;
  muted: boolean;
};

/** One line under the names: who said it, in the reader's language. */
export type Line = {
  id: string;
  from: string;
  /** Their name when they said it, so that it stays once they have gone. */
  name: string;
  /** Null if it couldn't be translated safely. Then there are only their own words. */
  text: string | null;
  original: string | null;
  originalLanguage: Language | null;
};

/** Why nobody translates. Anything else the server says only means that the AI isn't there. */
export const WHY = ["no_place", "stopped", "rest", "failed", "one_language", "break"] as const;
export type Why = (typeof WHY)[number];

export type Status = {
  state: "talking" | "together_only" | "over";
  ai: boolean;
  why: Why | null;
  /** More is said than can be spoken again, so some of it is only written. */
  onlyWritten: boolean;
  /** Who may need help. */
  help: string | null;
};

const text = (value: unknown): value is string => typeof value === "string" && value !== "";

function parsed(json: string): Record<string, unknown> | null {
  try {
    const found: unknown = JSON.parse(json);
    return typeof found === "object" && found !== null ? (found as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** What the room says about itself. Null while it says nothing that we know. */
export function readStatus(metadata: string | undefined): Status | null {
  const found = metadata ? parsed(metadata) : null;
  if (!found) return null;
  const { state, ai, note, help } = found;
  if (state !== "talking" && state !== "together_only" && state !== "over") return null;
  return {
    state,
    ai: ai === true,
    why: WHY.find((one) => one === note) ?? null,
    onlyWritten: note === "captions",
    help: text(help) ? help : null,
  };
}

export type News =
  | (Omit<Line, "name"> & { kind: "line" })
  /** `to` should say it again. `from` asks, or the AI does. */
  | { kind: "again"; from: string | null; to: string }
  | { kind: "help"; from: string };

/**
 * A message in the room. Only the AI may say what somebody said, or that somebody needs help: anyone
 * in the call could send the same. A line in another language isn't for this reader.
 */
export function readNews(
  data: Uint8Array,
  sender: { identity: string; isAgent: boolean } | undefined,
  reads: Language,
): News | null {
  const found = parsed(new TextDecoder().decode(data));
  if (!found || !sender) return null;
  const { kind, from, to } = found;
  if (kind === "again" && text(to)) {
    return { kind, to, from: sender.isAgent ? null : sender.identity };
  }
  if (!sender.isAgent || !text(from)) return null;
  if (kind === "help") return { kind, from };
  if (kind !== "line" || found.lang !== reads) return null;
  const translated = text(found.text) ? found.text : null;
  const original = text(found.original) && found.original !== translated ? found.original : null;
  const words = translated ?? original;
  if (!words) return null;
  return {
    kind,
    id: text(found.id) || typeof found.id === "number" ? String(found.id) : `${from}:${words}`,
    from,
    text: translated,
    original,
    originalLanguage: original && isLanguage(found.original_lang) ? found.original_lang : null,
  };
}

/** Enough to read back a little. They are only in the page, and go with it. */
const LINES = 60;

/** The newest at the end. One that comes again takes the place of the first. */
export function addLine(lines: Line[], line: Line): Line[] {
  if (!lines.some((one) => one.id === line.id)) return [...lines, line].slice(-LINES);
  return lines.map((one) => (one.id === line.id ? line : one));
}

/** A sound that somebody in the room sends. */
export type Sound = { from: string; isAgent: boolean; name: string };

/** The AI's track for one speaker and one listener's language. */
function translationOf(name: string) {
  const found = /^t:(.+):([a-z]{2})$/.exec(name);
  return found && { speaker: found[1], language: found[2] };
}

/**
 * Whether to play a sound. Someone is heard in one voice only: their own if they share the listener's
 * language, else the translated one. While there is none for them, or nobody translates (`together`), it
 * is their own again, so that nobody is silent when the AI isn't there, can't do it, or has gone. What
 * the AI itself says comes to each on a track of their own.
 */
export function plays(
  sound: Sound,
  me: { identity: string; language: Language },
  languages: ReadonlyMap<string, Language | null>,
  sounds: readonly Sound[],
  together = false,
): boolean {
  if (sound.isAgent) {
    if (sound.name === `a:${me.identity}`) return true;
    const one = translationOf(sound.name);
    if (!one || together) return false;
    if (one.speaker === me.identity || one.language !== me.language) return false;
    return languages.get(one.speaker) !== me.language;
  }
  if (together || languages.get(sound.from) === me.language) return true;
  return !sounds.some(({ isAgent, name }) => {
    const one = isAgent ? translationOf(name) : null;
    return one?.speaker === sound.from && one.language === me.language;
  });
}

/** Someone's place on the screen. It stays where it is, also once they have gone. */
export type Place = Someone & { here: boolean };

/**
 * Keeps everyone where they are, so that nothing jumps under a finger. Whoever leaves is still shown
 * for a while in their place, and the next one to come takes it. Empty places at the end go away.
 */
export function places(before: readonly Place[], now: readonly Someone[]): Place[] {
  const left = new Map(now.map((one) => [one.identity, one]));
  const next = before.map((place): Place => {
    const same = left.get(place.identity);
    left.delete(place.identity);
    return same ? { ...same, here: true } : { ...place, here: false, speaking: false };
  });
  for (const someone of left.values()) {
    const free = next.findIndex((place) => !place.here);
    const place = { ...someone, here: true };
    if (free >= 0) next[free] = place;
    else next.push(place);
  }
  return next;
}

/** Without those who have gone, but only at the end, where nobody else would move. */
export function tidied(all: readonly Place[]): Place[] {
  return all.slice(0, all.map((place) => place.here).lastIndexOf(true) + 1);
}

/** Whom "say it again" is for: the last one who spoke, apart from the reader. */
export function lastSpeaker(lines: readonly Line[], spoke: string | null, me: string, all: readonly Place[]) {
  const here = (identity: string | null | undefined) =>
    all.find((place) => place.here && place.identity === identity && identity !== me);
  const others = lines.filter((line) => line.from !== me);
  return here(spoke) ?? here(others.at(-1)?.from) ?? null;
}

/**
 * What the label at the top says about the AI. `present` is taken from the room itself. It may be in
 * the room without translating: it has only just come, or it rests.
 */
export function aiIs(status: Status | null, present: boolean): "here" | "coming" | "away" {
  if (present && status?.state === "talking") return "here";
  return status?.ai && !status.why ? "coming" : "away";
}

/** How long to wait before asking for the AI again. */
export const ASK_MS = 15_000;

/**
 * Whether to ask the server for the AI: people of two languages are here and it isn't. Not once
 * somebody has sent it away, or its time is used up. Everyone's page may ask at once.
 */
export function needsAi(status: Status | null, present: boolean, languages: Iterable<Language | null>) {
  if (present || status?.state === "over" || status?.why === "stopped" || status?.why === "rest") {
    return false;
  }
  return new Set([...languages].filter(Boolean)).size > 1;
}

/** What went wrong at the door. The API names it, or it is only known by its number. */
export type Closed = "over" | "full" | "out" | "busy" | "failed";

export function whyClosed(status: number, detail: unknown): Closed {
  if (detail === "full" || detail === "out" || detail === "over" || detail === "busy") return detail;
  if (status === 404 || status === 410) return "over";
  return status === 429 || status === 503 ? "busy" : "failed";
}

/** Letters that a name can't have. The API refuses them, so they never get into the field. */
const NOT_IN_NAMES = /[।.!?<>[\]{}]/g;
export const LONGEST_NAME = 40;

export const asName = (typed: string) => typed.replace(NOT_IN_NAMES, "").slice(0, LONGEST_NAME);
