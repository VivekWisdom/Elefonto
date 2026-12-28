/**
 * The alert about long calls: what the website may ask of the phone, and what it learns. The rest is in
 * `modules/long-calls`, which goes on while the app is closed. Nothing about a call ever gets here.
 */

export type Allowed = {
  /** This phone can do it: Android 10 or later, in an app that was built with it. */
  there: boolean;
  /** It watches. */
  on?: boolean;
  /** What Android allows now: ordinary calls, WhatsApp's notices, and our own notices. */
  calls?: boolean;
  whatsapp?: boolean;
  notices?: boolean;
  /** Android lets the app run without saving battery. */
  runs?: boolean;
};

export const ASKS = ["look", "stop", "calls", "whatsapp", "notices", "settings"] as const;
export type Ask = (typeof ASKS)[number];

/** What the phone's own notices say, in the language of the screens. */
export const SAYS = ["title", "alert", "fine", "saidFine", "failed", "stopped"] as const;
export type Says = Record<(typeof SAYS)[number], string>;

const LONGEST = 300;
const KEY = /^[A-Za-z0-9_-]{20,100}$/;

/** The page switches it on: with the key that our server gave it, and the words of the notices. */
export function readStart(key: unknown, says: unknown): { key: string; says: Says } | null {
  if (typeof key !== "string" || !KEY.test(key) || typeof says !== "object" || says === null) {
    return null;
  }
  const words = says as Record<string, unknown>;
  const fits = (name: string) =>
    typeof words[name] === "string" && words[name].trim() !== "" && words[name].length <= LONGEST;
  if (Object.keys(words).length !== SAYS.length || !SAYS.every(fits)) return null;
  return { key, says: words as Says };
}

/** What the services do for it. On an iPhone `look` says that it isn't there. */
export type LongCalls = {
  look: () => Promise<Allowed>;
  start: (key: string, says: Says) => Promise<void>;
  stop: () => Promise<void>;
  /** Opens Android's own question or page. What they chose is looked up once they are back. */
  allow: (what: "calls" | "whatsapp" | "notices" | "settings") => Promise<void>;
};
