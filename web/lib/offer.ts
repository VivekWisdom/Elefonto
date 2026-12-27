import { ALL_LANGUAGES, htmlLang, type Language } from "./languages.ts";

/**
 * Which language the landing page offers someone new. The browser's own languages come first,
 * because people set those themselves. Where they are is only a guess.
 */

/** How long it may take to find out. After that nothing is offered. */
export const WAIT_MS = 2000;

/** For how long after it appears a press does nothing: it was meant for what stood there before. */
export const SETTLE_MS = 500;

/** The address that answers with a language for the state someone is in, or with nothing. */
export const SUGGEST = "/suggest-language";

/** What the states are called in ISO 3166-2:IN. Four of them have an older code too. */
const STATES: Partial<Record<Language, string[]>> = {
  ta: ["TN", "PY"],
  kn: ["KA"],
  ml: ["KL"],
  te: ["AP", "TS", "TG"],
  mr: ["MH"],
  gu: ["GJ"],
  pa: ["PB"],
  od: ["OD", "OR"],
  bn: ["WB", "TR"],
  hi: ["UP", "BR", "MP", "RJ", "HR", "DL", "UK", "UT", "HP", "JH", "CG", "CT"],
};

/** The first of the browser's languages that we have, other than English. */
export function fromBrowser(languages: readonly string[]): Language | undefined {
  for (const tag of languages) {
    const found = ALL_LANGUAGES.find((one) => htmlLang(one) === tag.toLowerCase().split("-")[0]);
    if (found && found !== "en") return found;
  }
}

/** The usual language of a state in India. Nothing for anywhere else. */
export function fromPlace(country: string | null, state: string | null): Language | undefined {
  if (country !== "IN" || !state) return;
  return ALL_LANGUAGES.find((language) => STATES[language]?.includes(state));
}
