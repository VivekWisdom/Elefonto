/**
 * The languages the app works in, for calls and for the user's screens, in the order they are
 * offered. The two are chosen apart. `core/language.py` has the same ones.
 */
export const LANGUAGES = {
  en: { own: "English", english: "English" },
  hi: { own: "हिन्दी", english: "Hindi" },
  bn: { own: "বাংলা", english: "Bengali" },
  ta: { own: "தமிழ்", english: "Tamil" },
  te: { own: "తెలుగు", english: "Telugu" },
  kn: { own: "ಕನ್ನಡ", english: "Kannada" },
  ml: { own: "മലയാളം", english: "Malayalam" },
  mr: { own: "मराठी", english: "Marathi" },
  gu: { own: "ગુજરાતી", english: "Gujarati" },
  pa: { own: "ਪੰਜਾਬੀ", english: "Punjabi" },
  od: { own: "ଓଡ଼ିଆ", english: "Odia" },
} as const;

export type Language = keyof typeof LANGUAGES;
export const ALL_LANGUAGES = Object.keys(LANGUAGES) as Language[];

/** In a list: in its own letters, and in English for someone who can't read those. */
export function nameInList(language: Language) {
  const { own, english } = LANGUAGES[language];
  return language === "en" ? own : `${own} (${english})`;
}

export function isLanguage(value: unknown): value is Language {
  return typeof value === "string" && Object.hasOwn(LANGUAGES, value);
}

/** For text from a call: a line that couldn't be translated is still in English. */
export function langOf(text: string) {
  return /[\u0900-\u0d7f]/.test(text) ? undefined : "en";
}

/** What browsers call it. Sarvam's code for Odia is its own. */
export function htmlLang(language: Language) {
  return language === "od" ? "or" : language;
}
