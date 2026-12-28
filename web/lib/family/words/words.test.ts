import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import app from "../../../../app.config.json" with { type: "json" };
import { ALL_LANGUAGES, type Language } from "../../languages.ts";
import { CALL_PAGE } from "../../to-them.ts";
import { MOST, WHY } from "../room.ts";
import { en } from "./en.ts";
import { familyWords, type FamilyWords, loadFamilyWords } from "./index.ts";

const SCRIPT: Partial<Record<Language, RegExp>> = {
  hi: /[ऀ-ॿ]/, mr: /[ऀ-ॿ]/, bn: /[ঀ-৿]/, pa: /[਀-੿]/, gu: /[઀-૿]/,
  od: /[଀-୿]/, ta: /[஀-௿]/, te: /[ఀ-౿]/, kn: /[ಀ-೿]/, ml: /[ഀ-ൿ]/,
};
const INDIC = /[ऀ-ॣ०-ൿ]/g; // without the full stop that several scripts share
/** What stays in Latin letters. Anything else is English that was left in. */
const LATIN = ["AI", "Chrome", "Safari"];

for (const language of ALL_LANGUAGES) await loadFamilyWords(language);
const inEach = ALL_LANGUAGES.map((one) => [one, familyWords(one)!] as [Language, FamilyWords]);

function texts(words: object, path = ""): [string, unknown][] {
  return Object.entries(words).flatMap(([key, value]) =>
    typeof value === "object" ? texts(value, `${path}${key}.`) : [[path + key, value] as [string, unknown]],
  );
}
const said = (text: unknown) => String(typeof text === "function" ? text("41") : text);
const english = new Map(texts(en));

for (const [language, words] of inEach.filter(([one]) => one !== "en")) {
  const own = new Map(texts(words));

  test(`${language} has every text of a family call and no other`, () => {
    assert.deepEqual([...own.keys()].sort(), [...english.keys()].sort());
    for (const [key, text] of own) assert.equal(typeof text, typeof english.get(key), key);
  });

  test(`${language} says a family call in its own letters`, () => {
    for (const [key, text] of own) {
      assert.match(said(text), SCRIPT[language]!, key);
      for (const letter of said(text).match(INDIC) ?? []) assert.match(letter, SCRIPT[language]!, key);
      for (const word of said(text).match(/[A-Za-z]+/g) ?? []) assert.ok(LATIN.includes(word), `${key}: ${word}`);
    }
  });

  test(`${language} mentions the same names and numbers`, () => {
    for (const [key, text] of own) {
      const digits = (one: unknown) => [...new Set(said(one).match(/\d+/g))].sort();
      assert.deepEqual(digits(text), digits(english.get(key)), key);
    }
  });
}

test("112 is said as on every other call", () => {
  for (const [language, { callNow112, call112 }] of inEach) {
    assert.equal(callNow112, CALL_PAGE[language].callNow112);
    assert.equal(call112, CALL_PAGE[language].call112);
  }
});

test("each reason why the AI isn't there is said, and that voices are then heard as they are", () => {
  assert.deepEqual(Object.keys(en.why).sort(), [...WHY].sort());
  for (const [language, { why, aiAwayAbout }] of inEach) {
    // The second sentence is the same everywhere: what changes for whoever listens.
    const heard = aiAwayAbout.split(/(?<=[.।]) /)[1];
    assert.ok(heard, language);
    for (const text of Object.values(why)) assert.ok(text.endsWith(heard), `${language}: ${text}`);
  }
});

test("the number of people is the one that the call takes", () => {
  for (const [language, words] of inEach) {
    for (const text of [words.everyoneOwn, words.fullAbout]) assert.ok(text.includes(String(MOST)), language);
  }
});

test("the AI is said to translate for as long as it does, and its button is called what it says", () => {
  const code = readFileSync(new URL("../../../../backend/src/elefonto/core/family.py", import.meta.url), "utf8");
  const minutes = /^MINUTES = (\d+)/m.exec(code)?.[1];
  for (const [language, words] of inEach) {
    assert.ok(minutes && words.halfHour.includes(minutes), language);
    assert.ok(words.mayStop.includes(`“${words.withoutAi}”`), language);
  }
});

test("nobody's page has to fetch the words of every language, and the app has one name", () => {
  const index = readFileSync(new URL("index.ts", import.meta.url), "utf8");
  assert.doesNotMatch(index, /^import (?!type).*"\.\/(?!en\b)\w+\.ts";$/m);
  for (const [, words] of inEach) for (const [, text] of texts(words)) assert.ok(!said(text).includes(app.name));
});
