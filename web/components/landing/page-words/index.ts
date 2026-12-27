import type { Language } from "../../../lib/languages.ts";
import { en, type PageWords } from "./en.ts";

export type { PageWords };

/** The languages the page is finished in, besides English. Each is fetched only when it is wanted. */
const FILES: Partial<Record<Language, () => Promise<PageWords>>> = {
  hi: () => import("./hi.ts").then((file) => file.hi),
  bn: () => import("./bn.ts").then((file) => file.bn),
};

const loaded: Partial<Record<Language, PageWords>> = { en };

export function isFinished(language: Language) {
  return language === "en" || language in FILES;
}

/** The page's words, in English while a language isn't finished. Nothing while they are still to be fetched. */
export function pageWordsIn(language: Language): PageWords | undefined {
  return isFinished(language) ? loaded[language] : en;
}

export async function loadPageWords(language: Language) {
  loaded[language] ??= await FILES[language]?.();
}
