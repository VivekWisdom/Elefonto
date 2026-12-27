import type { Language } from "../../lib/languages.ts";
import { en } from "../../lib/words/en.ts";

/** What the landing page says. Every promise here is held in code and has a test. */

/** How many languages calls work in. */
export const LANGUAGES = Object.keys(en.callLanguages).length;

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

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** A made-up week: a line for each scene in `lib/story-motion.ts`. The last three are the Sunday. */
export const WEEK: [line: string, more?: string][] = [
  ["I’ll call Mammi tonight."],
  ["The meeting ran late."],
  ["She must be asleep by now."],
  ["Tomorrow. Definitely."],
  ["Groceries, dishes, one more email."],
  ["Where did this week go?"],
  ["You send Mammi a link."],
  ["An AI says hello for you.", "You’re Rohan."],
  ["“Beta! You called!”", "The AI has left. It’s just you two."],
];
export const HELLO_MAMMI = "I’m Rohan’s AI assistant.";
export const NEWS = "The marigolds bloomed!";

export type Moment = { said: string; answer: string; rest: string };

/** The three that matter most. The README has them all. */
export const PROMISES: Moment[] = [
  { said: "Who is this?", answer: "I’m an AI.", rest: "No AI can skip this line." },
  { said: "Don’t tell him about my knee.", answer: "Then it won’t.", rest: "In doubt, it’s left out." },
  { said: "Is it still listening?", answer: "No, it has left.", rest: "It stays only to translate." },
];

export const LIMITS: Moment[] = [
  { said: "I fell. Help!", answer: "Call 112 now.", rest: "It tries to alert you, but can’t send help." },
  { said: "Is the recap always right?", answer: "No.", rest: "About one in seven has a mistake." },
  {
    said: "Does it speak my language?",
    answer: `Yes, and ${LANGUAGES - 1} more.`,
    rest: "Fluent speakers checked them, but not every newer text.",
  },
];

/** Where it works today. */
export const PLACES: [where: string, how: string][] = [
  ["Any browser", "No account needed."],
  ["Android", "An early app, not in the Play Store yet."],
  ["iPhone", "Opens in its browser. There’s no iPhone app."],
];

/** Every AI model runs at Sarvam. The last tile is the part that isn't AI. */
export const TOOLS: [name: string, job: string][] = [
  ["Instant Voice Cloning", "Says hello"],
  ["Saaras v4", "Listens"],
  ["Prism", "Checks"],
  ["Sarvam 105B", "Chats"],
  ["Bulbul v4 Flash", "Speaks"],
  ["Sarvam Translate", "Translates"],
  ["Sarvam Dictate", "Takes dictation"],
  ["Document AI", "Reads letters"],
  ["Voice Agents", "Answers one phone"],
  ["Cowork", "Changes plans"],
  ["Token Factory", "Picks moments"],
  ["Our own code", "Decides"],
];
