import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { EXAMPLES } from "../components/landing/examples.ts";
import { LIMITS, PLACES, PROMISES } from "../components/landing/words.ts";
import { ALL_LANGUAGES, type Language } from "./languages.ts";
import { CALL_PAGE } from "./to-them.ts";

const file = (name: string) => readFileSync(new URL(`../components/landing/${name}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const SCRIPTS: Record<Language, RegExp> = {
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

test("every language has every example, in its own script", () => {
  const shape = Object.entries(EXAMPLES.en).map(([key, value]) => [key, Array.isArray(value) ? value.length : 1]);
  for (const language of ALL_LANGUAGES) {
    const example = EXAMPLES[language];
    assert.deepEqual(Object.entries(example).map(([key, value]) => [key, Array.isArray(value) ? value.length : 1]), shape, language);
    const others = Object.values(SCRIPTS).filter((script) => String(script) !== String(SCRIPTS[language]));
    for (const line of Object.values(example).flat()) {
      assert.match(line, SCRIPTS[language], `${language}: ${line}`);
      const rest = line.replaceAll("AI", "");
      for (const other of others) assert.doesNotMatch(rest, other, `${language}: ${line}`);
    }
  }
  const chats = ALL_LANGUAGES.map((language) => EXAMPLES[language].chat.join());
  assert.equal(new Set(chats).size, ALL_LANGUAGES.length);
});

test("what she sees in the pretend call is what the app shows", () => {
  for (const language of ALL_LANGUAGES) {
    const { ready, aiWillTalk, talk } = CALL_PAGE[language];
    const { ready: r, aiWillTalk: a, talk: t } = EXAMPLES[language];
    assert.deepEqual([r, a, t], [ready, aiWillTalk, talk], language);
  }
});

test("the user's own lines don't show whether they are a man or a woman", () => {
  // Endings that change with the speaker, in the languages where verbs do.
  const SHOWS: Partial<Record<Language, RegExp>> = {
    hi: /(ऊँगा|ऊँगी|ूँगा|ूँगी|ता हूँ|ती हूँ|रहा|रही|गया|गई)/,
    mr: /(तो आहे|ते आहे|लो|ले आहे|णारा|णारी)/,
    gu: /(રહ્યો|રહી|ગયો|ગઈ|વાનો|વાની)/,
    pa: /(ਾਂਗਾ|ਾਂਗੀ|ਦਾ ਹਾਂ|ਦੀ ਹਾਂ|ਰਿਹਾ|ਰਹੀ|ਗਿਆ|ਗਈ)/,
  };
  for (const [language, shows] of Object.entries(SHOWS)) {
    const { chat } = EXAMPLES[language as Language];
    for (const line of [chat[1], chat[3]]) assert.doesNotMatch(line, shows, line);
  }
});

test("the translation is labelled as an example, off until switched on, and for adults", () => {
  assert.match(file("translated.tsx"), /An example\..*Off until you switch it on for someone\. For adults only\./);
  assert.match(file("both.tsx"), /lang=\{htmlLang\(first\[0\]\)\}.*lang=\{htmlLang\(second\[0\]\)\}/);
});

test("the language is chosen once, at the top, and how it works follows it", () => {
  assert.match(file("landing.tsx"), /<header .*<OpeningWordmark .*<Menu inside=\{inside\} \/> <\/header>/);
  for (const name of ["landing.tsx", "how.tsx"]) assert.doesNotMatch(file(name), /LanguageChoice|type="radio"|<select/, name);
  const how = file("how.tsx");
  // All in English with English. Only a translated call needs a second language.
  assert.match(how, /const chosen = useChosenLanguage\(\);/);
  assert.match(how, /<TryACall key=\{chosen\} theirs=\{chosen\} \/>/);
  assert.match(how, /chosen === "en" \? "hi" : chosen/);
  assert.match(file("both.tsx"), /second\[0\] !== first\[0\] &&/);
  const menu = file("menu.tsx");
  const to = /href="#([\w-]+)"/.exec(menu)![1];
  assert.ok(how.includes(`id="${to}"`));
});

test("the phone line is told as it is, and nobody is invited to ring", () => {
  const text = file("answers.tsx");
  for (const line of [
    "Can’t pick up? {app.name} answers your phone.",
    "Decline a call, and it takes a message and sends you a summary.",
    "It says that it’s an AI and that the call is recorded.",
    "For now this works on the maker’s phone only. Sarvam keeps the recording for a day.",
  ]) assert.ok(text.includes(line), line);
  assert.doesNotMatch(text, /tel:|\bring (it|us|me)\b|\bcall (it|us|me)\b|<button|<a /i);
});

test("what happens when the user is busy, the copied voice and who Rohan is need no press", () => {
  const hero = file("landing.tsx");
  assert.match(hero, /An AI says hello, in a copy of your voice if you like, and leaves when you join\. Busy\? It chats with them and sends you a summary\./);
  const first = file("try-a-call.tsx").split('{scene === "sent" && (')[1].split('{scene === "answered" && (')[0];
  assert.match(first, /You’re Rohan\..*Nobody is really called\./);
});

test("without JavaScript the week is there as still pictures", () => {
  assert.match(file("story.tsx"), /<noscript> <style>\{"\.story-track\{display:none\}"\}<\/style> <Still \/> <\/noscript>/);
  assert.match(file("story.tsx"), /className="story-track"/);
});

test("no iPhone app is promised", () => {
  const [, iPhone] = PLACES.find(([where]) => where === "iPhone")!;
  assert.match(iPhone, /browser.*no iPhone app/);
  for (const name of ["words.ts", "landing.tsx"]) assert.doesNotMatch(file(name), /soon/i, name);
});

test("three promises, three limits, and the way to all of them", () => {
  assert.deepEqual([PROMISES.length, LIMITS.length], [3, 3]);
  assert.match(LIMITS[2].rest, /not every newer text/);
  const readme = readFileSync(new URL("../../README.md", import.meta.url), "utf8");
  const anchors = [...readme.matchAll(/^## (.+)$/gm)].map(([, name]) => name.toLowerCase().replace(/[^\w -]/g, "").replaceAll(" ", "-"));
  const links = [...file("promises.tsx").matchAll(/<All to="([^"]+)"/g)].map(([, to]) => to);
  assert.equal(links.length, 2);
  for (const link of links) assert.ok(anchors.includes(link), link);
});
