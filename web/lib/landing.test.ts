import config from "../../app.config.json" with { type: "json" };
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";
import { EXAMPLES } from "../components/landing/examples.ts";
import { en } from "../components/landing/page-words/en.ts";
import { ALL_LANGUAGES, type Language } from "./languages.ts";
import { CALL_PAGE } from "./to-them.ts";
import { en as app } from "./words/en.ts";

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

test("the translation is labelled as an example, on until switched off, and for adults", () => {
  assert.match(en.how.translates, /^An example\./);
  assert.equal(en.how.off, "On when your languages differ, until you switch it off for someone. For adults only.");
  assert.match(file("translated.tsx"), /\{how\.translates\}.*\{how\.off\}/);
  assert.match(file("both.tsx"), /lang=\{htmlLang\(first\[0\]\)\}.*lang=\{htmlLang\(second\[0\]\)\}/);
});

test("the language is chosen once, at the top, and how it works follows it", () => {
  assert.match(file("landing.tsx"), /<header .*<OpeningWordmark .*<Menu inside=\{inside\} \/> <\/header>/);
  for (const name of ["landing.tsx", "how.tsx"]) assert.doesNotMatch(file(name), /LanguageChoice|type="radio"|<select/, name);
  const how = file("how.tsx");
  // All in English with English. Only a translated call needs a second language.
  assert.match(how, /<TryACall key=\{language\} theirs=\{language\} \/>/);
  assert.match(how, /language === "en" \? "hi" : language/);
  assert.match(file("both.tsx"), /second\[0\] !== first\[0\] &&/);
  assert.match(file("menu.tsx"), /href="\/guide"/);
});

test("the phone line is told as it is, and nobody is invited to ring", () => {
  const { title, what, limit } = en.line;
  assert.match(title, /^Can’t pick up\? \w+ answers your phone\.$/);
  assert.equal(what, "Decline a call, and it takes a message and sends you a summary. It says that it’s an AI and that the call is recorded.");
  assert.equal(limit, "For now this is open to invited accounts only. Sarvam keeps the recording for a day.");
  const text = file("answers.tsx");
  for (const shown of ["{line.title}", "{line.what}", "{line.limit}"]) assert.ok(text.includes(shown), shown);
  assert.doesNotMatch(text + Object.values(en.line).join(" "), /tel:|\bring (it|us|me)\b|\bcall (it|us|me)\b|<button|<a /i);
});

test("the first part fills the window with one short line, the buttons and the notice about the cookie", () => {
  const page = file("landing.tsx");
  const first = page.slice(page.indexOf('<div className="first pull">'), page.indexOf("<Story />"));
  for (const part of ["<header", "<h1", "<Start inside={inside} line={t.top.line} note={words.welcome.kept} />", "<SarvamMark"]) {
    assert.ok(first.includes(part), part);
  }
  assert.ok(first.indexOf("<Start") < first.indexOf("<SarvamMark")); // it must never push the buttons down
  assert.equal(page.split("<Start ").length, 3); // the same buttons again at the end
  assert.match(page, /\{line\}.*\{note\}.*<TryIt to="\/" \/> <GoogleSignIn /);
  assert.match(readFileSync(new URL("../app/globals.css", import.meta.url), "utf8"), /\.first \{[^}]*min-height: min\(100svh, /);
  assert.equal(en.top.line, "Talk to family. Busy? An\u00a0AI keeps them company.");
  assert.ok(en.top.line.split(" ").length <= 10);
});

test("the copied voice and who Rohan is need no press", () => {
  assert.equal(en.how.voice, `If you like, ${config.name} AI says hello in a copy of your voice. Only your own.`);
  assert.match(file("how.tsx"), /\{t\.how\.voice\}/);
  const first = file("try-a-call.tsx").split('{scene === "sent" && (')[1].split('{scene === "answered" && (')[0];
  assert.match(first, /\{how\.sent\}.*\{how\.nobody\}/);
  assert.match(en.how.sent, /^You’re Rohan\./);
  assert.match(en.how.nobody, /Nobody is really called\.$/);
});

test("without JavaScript the week is there as still pictures", () => {
  assert.match(file("story.tsx"), /<noscript> <style>\{"\.story-track\{display:none\}"\}<\/style> <Still \/> <\/noscript>/);
  assert.match(file("story.tsx"), /className="story-track"/);
});

test("no iPhone app is promised", () => {
  assert.equal(en.places.iPhone[0], "iPhone");
  assert.match(en.places.iPhone[1], /browser.*no iPhone app/);
  for (const name of ["page-words/en.ts", "landing.tsx"]) assert.doesNotMatch(file(name), /soon/i, name);
});

test("three promises, three limits, and nothing that leads away", () => {
  const page = file("promises.tsx");
  assert.ok(page.includes("[promises.who, promises.secret, promises.listening]"));
  assert.ok(page.includes("[limits.help, limits.recap, limits.language]"));
  assert.match(en.limits.language[2], /not every newer text/);
});

test("the page follows the language of its reader, and only their space is asked for it", () => {
  const wrapper = file("in-language.tsx");
  assert.match(wrapper, /<Screens space=\{inside === true\} more=\{PAGE\}>/);
  assert.match(wrapper, /document\.documentElement\.lang = htmlLang\(language\);/);
  assert.match(wrapper, /document\.title = title;/);
  assert.match(file("landing.tsx"), /<InLanguage inside=\{inside\}> <Page inside=\{inside\} \/> <\/InLanguage>/);
  assert.match(file("menu.tsx"), /\{!inside && \( <Languages /);
  // The choice comes before its words are fetched: the newest one wins, and the main button opens the app in it.
  assert.match(wrapper, /remember\(language\); await Promise\.all\(\[loadPageWords\(language\), loadWords\(language\)\]\)\.catch\(\(\) => \{\}\); \}/);
  assert.match(file("menu.tsx"), /value=\{chosen\} onChoose=\{switchTo\}/);
});

test("the page is never half in each language, and never empty for long", () => {
  const screens = file("../screens.tsx");
  // Until all words are here the page stays in the one before. What `useWords` gives follows the same rule.
  assert.match(screens, /const here = \(language: Language\) => wordsIn\(language\) && more\.here\(language\); return \[remembered\(\), last\]\.find\(here\) \?\? "en";/);
  assert.match(screens, /const \{ screens, more \} = useContext\(Inside\); const language = useShownLanguage\(more\);/);
  assert.match(screens, /<Inside value=\{\{ screens: true, me, more[^}]*\}\}>/);
  // English is hidden at first, also after a link in the app, but for 3 seconds at most.
  assert.match(screens, /const SLOW_MS = 3000;/);
  assert.match(screens, /s\.style\.visibility="hidden";setTimeout\(\(\)=>\{s\.dataset\.late="1";s\.style\.visibility=""\},\$\{SLOW_MS\}\)/);
  assert.match(screens, /root\.current\.style\.visibility = "hidden"; const late = setTimeout\(show, SLOW_MS\);/);
  assert.match(screens, /\.then\(tell, show\);/);
});

test("the lines that claim something are what was checked, and each is on the page", () => {
  const { how, film, places, promises, limits, end } = en;
  assert.equal(app.welcome.kept, "Your space uses a cookie. Deleted after three days unless you sign in.");
  assert.equal(how.madeUp, "Made-up people, and a stock AI voice.");
  assert.equal(how.leaves, `${config.name} AI says this, then leaves.`);
  assert.equal(how.chats, "It chats, as an AI and never as you. Then you get a recap:");
  assert.equal(film.what, "Calls on the app, cut short. Made-up names, AI voices.");
  assert.deepEqual(places.android, ["Android", "An early app, not in the Play Store yet."]);
  assert.equal(promises.title, "An elephant can keep a secret");
  // Notes go only with the person or with everything. Sarvam may keep what it hears, so nothing here or on /privacy may promise more.
  assert.equal(promises.what, "We never keep recordings of calls. Delete a person, and our notes go too.");
  const privacy = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8").replace(/\s+/g, " ");
  assert.ok(privacy.includes(promises.title));
  assert.match(privacy, /It may keep them with no end date, and the app can’t delete them there\./);
  assert.doesNotMatch(privacy + JSON.stringify(en), /under your control/i);
  assert.deepEqual(promises.who.slice(1), ["I’m an AI.", "No AI can skip this line."]);
  assert.deepEqual(promises.secret.slice(1), ["Then it won’t.", "In doubt, it’s left out."]);
  assert.deepEqual(promises.listening.slice(1), ["No, it has left.", "It stays only to translate."]);
  assert.deepEqual(limits.help.slice(1), ["Call 112 now.", "It tries to alert you, but can’t send help."]);
  assert.deepEqual(limits.recap.slice(1), ["No.", "About one in seven has a mistake."]);
  assert.deepEqual(limits.language.slice(1), ["Yes, and 10 more.", "Fluent speakers checked them, but not every newer text."]);
  assert.equal(end.careful, "Please use made-up names, and nothing private.");
  const page = file("landing.tsx");
  for (const shown of ["note={words.welcome.kept}", "{t.film.what}", "places.android", "note={t.end.careful}"]) assert.ok(page.includes(shown), shown);
  const call = file("try-a-call.tsx");
  for (const shown of ["{how.madeUp}", "{how.leaves}", "{how.chats}"]) assert.ok(call.includes(shown), shown);
  assert.match(file("promises.tsx"), /\{said\}.*\{words\}.*\{rest\}/);
});

test("no text of the page is left in a component", () => {
  // Names, and what is said in English beside another language. Everything else is in page-words.
  const STAYS = ["Powered by", "Sarvam AI", "Sarvam Year-End Hackathon", "See this page in", "Stay in English", "AI:", "English", "YouTube"];
  const SAID = ["aria-label", "alt", "title", "label"];
  for (const name of ["landing", "menu", "offer", "answers", "how", "joys", "promises", "story", "translated", "try-a-call", "watch", "hello"]) {
    const code = readFileSync(new URL(`../components/landing/${name}.tsx`, import.meta.url), "utf8");
    const look = (node: ts.Node) => {
      const said = ts.isJsxText(node)
        ? node.text
        : ts.isJsxAttribute(node) && SAID.includes(node.name.getText()) && node.initializer && ts.isStringLiteral(node.initializer)
          ? node.initializer.text
          : "";
      if (/[A-Za-z]/.test(said)) assert.ok(STAYS.includes(said.trim()), `${name}: ${said.trim()}`);
      ts.forEachChild(node, look);
    };
    look(ts.createSourceFile(name, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX));
  }
});

test("the film is on YouTube, and nothing is asked of YouTube before a press", () => {
  assert.match(config.film, /^[\w-]{11}$/);
  const watch = file("watch.tsx");
  const [player, before] = watch.split("if (plays) {")[1]!.split("return ( <a");
  assert.ok(player!.includes("https://www.youtube-nocookie.com/embed/${app.film}"));
  assert.ok(before!.includes('src="/how-it-works.jpg"'));
  assert.ok(!/youtube-nocookie|ytimg|<iframe|<script/.test(before!));
  assert.ok(watch.includes("useState(false)"));
  const privacy = readFileSync(new URL("../app/privacy/page.tsx", import.meta.url), "utf8");
  assert.ok(privacy.includes("Nothing is loaded from there before you press play."));
  assert.ok(!existsSync(new URL("../public/how-it-works.mp4", import.meta.url)));
});
