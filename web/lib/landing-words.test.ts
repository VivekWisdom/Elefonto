import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
import { en } from "../components/landing/page-words/en.ts";
import { isLanguage, type Language } from "./languages.ts";

/**
 * The landing page in each language, compared with the English. Every file in the folder is checked,
 * so a new one needs no change here. To see only yours, in web/:
 *   node --test --test-name-pattern="^ta " lib/landing-words.test.ts
 */
const FOLDER = new URL("../components/landing/page-words/", import.meta.url);
const HERE = readdirSync(FOLDER).map((name) => name.replace(".ts", "")).filter(isLanguage);

const SCRIPT: Partial<Record<Language, RegExp>> = {
  hi: /[ऀ-ॿ]/, mr: /[ऀ-ॿ]/, bn: /[ঀ-৿]/, pa: /[਀-੿]/, gu: /[઀-૿]/,
  od: /[଀-୿]/, ta: /[஀-௿]/, te: /[ఀ-౿]/, kn: /[ಀ-೿]/, ml: /[ഀ-ൿ]/,
};
const INDIC = /[ऀ-ॣ०-ൿ]/g; // without the full stop that several scripts share
/** What stays in Latin letters, as in the app. Anything else is English that was left in. */
const LATIN = ["AI", "Sarvam", "Android", "iPhone", "Play", "Store", "Google", app.name];
/** Names of their own, which need no letter of the language. */
const NAMES = ["title", "places.android.0", "places.iPhone.0"];

function texts(words: object, path = ""): [string, string][] {
  return Object.entries(words).flatMap(([key, value]) =>
    typeof value === "object" ? texts(value, `${path}${key}.`) : [[path + key, value] as [string, string]],
  );
}

const english = new Map(texts(en));

test("the English has every text", () => {
  for (const [key, text] of english) if (key !== "end.isNew") assert.ok(text, key);
});

test("every language file is on the page, and no other is offered", () => {
  const index = readFileSync(new URL("index.ts", FOLDER), "utf8");
  const listed = [...index.matchAll(/^ {2}(\w\w): \(\) => import\("\.\/(\w\w)\.ts"\)\.then\(\(file\) => file\.(\w\w)\),$/gm)];
  for (const [, ...codes] of listed) assert.equal(new Set(codes).size, 1);
  assert.deepEqual(listed.map(([, code]) => code).sort(), HERE.filter((language) => language !== "en").sort());
  assert.match(index, /import \{ en, type PageWords \} from "\.\/en\.ts";/);
  assert.doesNotMatch(index, /^import (?!type).*"\.\/(?!en\b)\w+\.ts";$/m); // or it would load for everyone
});

for (const language of HERE.filter((one) => one !== "en")) {
  const file = new URL(`${language}.ts`, FOLDER);
  assert.ok(existsSync(file));
  const words = new Map(texts((await import(file.href))[language]));

  test(`${language} has every text and no other`, () => {
    assert.deepEqual([...words.keys()].sort(), [...english.keys()].sort());
    for (const [key, text] of words) assert.ok(text.trim(), key);
  });

  test(`${language} is in its own letters`, () => {
    for (const [key, text] of words) {
      if (!NAMES.includes(key)) assert.match(text, SCRIPT[language]!, key);
      for (const letter of text.match(INDIC) ?? []) assert.match(letter, SCRIPT[language]!, `${key}: ${text}`);
      for (const word of key === "title" ? [] : text.match(/[A-Za-z]+/g) ?? []) assert.ok(LATIN.includes(word), `${key}: ${word}`);
    }
  });

  test(`${language} says the same numbers`, () => {
    // Bengali screens have Bengali digits, but 112 is what someone has to press.
    const digits = (text: string) =>
      text.replace(/[০-৯]/g, (digit) => String("০১২৩৪৫৬৭৮৯".indexOf(digit))).match(/\d+/g);
    assert.match(words.get("limits.help.1")!, /112/);
    assert.deepEqual(digits(words.get("how.off")!), ["18"]); // "adults" in English
    for (const key of ["film.label", "limits.help.1", "limits.language.1"]) {
      assert.deepEqual(digits(words.get(key)!), digits(english.get(key)!), key);
    }
  });

  test(`${language} says what is in English, and that it is new`, () => {
    for (const key of ["promises.all", "limits.all"]) assert.match(words.get(key)!, /\(.+\)$/, key);
    assert.ok(words.get("end.isNew"));
  });

  test(`${language} doesn't show whether the user is a man or a woman`, () => {
    // Endings that change with the speaker, in the languages where verbs do.
    const SHOWS: Partial<Record<Language, RegExp>> = {
      hi: /(ऊँगा|ऊँगी|ूँगा|ूँगी|ोगे|ोगी|(ता|ती|ते|रहा|रही|रहे|गया|गई|गए) (हूँ|हो)(?![ऀ-ॿ])|आप[^।?]*(ते|ती|रहे|रही|गए|गई|एँगे|एँगी|ेंगे|ेंगी) ?(हैं|हों)?[।?])/,
      mr: /(तो आहे|ते आहे|णारा|णारी|तोस|तेस|शील का रे)/,
      gu: /(રહ્યો|રહી|વાનો|વાની) (છું|છો)/,
      pa: /(ਾਂਗਾ|ਾਂਗੀ|ਦਾ ਹਾਂ|ਦੀ ਹਾਂ|(ਰਿਹਾ|ਰਹੀ|ਰਹੇ) (ਹਾਂ|ਹੋ))/,
    };
    const shows = SHOWS[language];
    if (shows) for (const [key, text] of words) assert.doesNotMatch(text, shows, `${key}: ${text}`);
  });
}
