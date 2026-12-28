import type { Language } from "../../languages.ts";
import { en, type FamilyWords } from "./en.ts";

export type { FamilyWords };

const loaded: Partial<Record<Language, FamilyWords>> = { en };

/** Each is fetched only when somebody chooses it. */
const FILES: Record<Exclude<Language, "en">, () => Promise<{ words: FamilyWords }>> = {
  hi: () => import("./hi.ts"),
  bn: () => import("./bn.ts"),
  ta: () => import("./ta.ts"),
  te: () => import("./te.ts"),
  kn: () => import("./kn.ts"),
  ml: () => import("./ml.ts"),
  mr: () => import("./mr.ts"),
  gu: () => import("./gu.ts"),
  pa: () => import("./pa.ts"),
  od: () => import("./od.ts"),
};

/** The words in a language, or nothing while they are still to be fetched. */
export function familyWords(language: Language) {
  return loaded[language];
}

export async function loadFamilyWords(language: Language) {
  if (loaded[language] || language === "en") return;
  loaded[language] = (await FILES[language]()).words;
}
