import { existsSync } from "node:fs";
import { ALL_LANGUAGES } from "../languages.ts";

/**
 * The languages that `scripts/practice_sounds.py` has made the sound for. Read once, when the site is
 * built, so that the page never asks for a file that isn't there. For `next.config.ts` only.
 */
export const withSound = (folder: string) =>
  ALL_LANGUAGES.filter((language) => existsSync(`${folder}/${language}`));
