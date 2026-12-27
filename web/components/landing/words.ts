import type { Language } from "../../lib/languages.ts";
import { en } from "../../lib/words/en.ts";

/** What the landing page has in every language alike. Its texts are in `page-words`. */

/** How many languages calls work in, besides the reader's own. */
export const MORE = Object.keys(en.callLanguages).length - 1;

/** Hello, as the elephant says it at the top of the page. */
export const HELLOS: [lang: string, word: string][] = [
  ["hi", "नमस्ते!"],
  ["bn", "নমস্কার!"],
  ["en", "Hello!"],
  ["ta", "வணக்கம்!"],
  ["te", "నమస్కారం!"],
  ["kn", "ನಮಸ್ಕಾರ!"],
  ["ml", "നമസ്കാരം!"],
  ["mr", "नमस्कार!"],
  ["gu", "નમસ્તે!"],
  ["pa", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ!"],
  ["or", "ନମସ୍କାର!"],
];

/**
 * The openings in `examples.ts` that can be heard, and when each line starts in the file, in seconds.
 */
export const SOUNDS: Partial<Record<Language, { file: string; starts: number[] }>> = {
  hi: { file: "/example-opening.mp3", starts: [0, 1.1, 3, 4.6] },
  en: { file: "/example-opening-en.mp3", starts: [0, 1, 3.45, 5.63] },
};

/** Sarvam's own names for its models, and what each does here: a text in `page-words`. */
export const TOOLS = [
  ["Instant Voice Cloning", "cloning"],
  ["Saaras v4", "saaras"],
  ["Prism", "prism"],
  ["Sarvam 105B", "chat"],
  ["Bulbul v4 Flash", "bulbul"],
  ["Sarvam Translate", "translate"],
  ["Sarvam Dictate", "dictate"],
  ["Document AI", "documents"],
  ["Voice Agents", "agents"],
  ["Cowork", "cowork"],
  ["Token Factory", "tokens"],
] as const;
