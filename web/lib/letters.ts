import type { Language } from "./languages";

/** The letters each language is written in. */
const SCRIPT: Record<Language, RegExp> = {
  en: /\p{Script=Latin}/u,
  hi: /\p{Script=Devanagari}/u,
  mr: /\p{Script=Devanagari}/u,
  bn: /\p{Script=Bengali}/u,
  ta: /\p{Script=Tamil}/u,
  te: /\p{Script=Telugu}/u,
  kn: /\p{Script=Kannada}/u,
  ml: /\p{Script=Malayalam}/u,
  gu: /\p{Script=Gujarati}/u,
  pa: /\p{Script=Gurmukhi}/u,
  od: /\p{Script=Oriya}/u,
};

/**
 * Whether a name is typed in other letters than calls in that language use. The AI may then say it
 * oddly, so only then does the page give advice about it.
 */
export function inOtherLetters(name: string, language: Language) {
  return (name.match(/\p{L}/gu) ?? []).some((letter) => !SCRIPT[language].test(letter));
}
