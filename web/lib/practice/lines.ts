import app from "../../../app.config.json" with { type: "json" };
import type { Language } from "../languages.ts";
import english from "./lines/en.json" with { type: "json" };
import type { Lines } from "./story.ts";

/** The app's name is written out only in other scripts. */
const named = (lines: Lines): Lines =>
  Object.fromEntries(Object.entries(lines).map(([key, text]) => [key, text.replaceAll("{app}", app.name)])) as Lines;

const loaded: Partial<Record<Language, Lines>> = { en: named(english) };

const FILES: Record<Exclude<Language, "en">, () => Promise<{ default: Lines }>> = {
  hi: () => import("./lines/hi.json"),
  bn: () => import("./lines/bn.json"),
  ta: () => import("./lines/ta.json"),
  te: () => import("./lines/te.json"),
  kn: () => import("./lines/kn.json"),
  ml: () => import("./lines/ml.json"),
  mr: () => import("./lines/mr.json"),
  gu: () => import("./lines/gu.json"),
  pa: () => import("./lines/pa.json"),
  od: () => import("./lines/od.json"),
};

/** The call in a language, or nothing while it is still to be fetched. */
export const linesIn = (language: Language): Lines | undefined => loaded[language];

export async function loadLines(language: Language) {
  if (loaded[language] || language === "en") return;
  loaded[language] = named((await FILES[language]()).default);
}
