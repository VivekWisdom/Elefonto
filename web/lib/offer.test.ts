import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ALL_LANGUAGES } from "./languages.ts";
import { fromBrowser, fromPlace, SUGGEST, WAIT_MS } from "./offer.ts";

const read = (name: string) => readFileSync(new URL(`../${name}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const offer = read("components/landing/offer.tsx");
const route = read("app/suggest-language/route.ts");

test("the browser's own languages come first, and English is never offered", () => {
  assert.equal(fromBrowser(["ta-IN", "en-IN"]), "ta");
  assert.equal(fromBrowser(["en-IN", "en", "mr"]), "mr"); // set by them, after English
  assert.equal(fromBrowser(["or-IN"]), "od");
  assert.equal(fromBrowser(["HI"]), "hi");
  for (const none of [[], ["en-GB", "en"], ["fr", "de-DE"], ["tamil"]]) assert.equal(fromBrowser(none), undefined);
  assert.match(offer, /let language = fromBrowser\(navigator\.languages\); if \(!language\) \{ const answer = await fetch\(SUGGEST/);
});

test("each state offers its language, and anywhere else nothing", () => {
  const states = {
    ta: "TN PY", kn: "KA", ml: "KL", te: "AP TS TG", mr: "MH", gu: "GJ", pa: "PB", od: "OD OR", bn: "WB TR",
    hi: "UP BR MP RJ HR DL UK UT HP JH CG CT",
  };
  for (const [language, codes] of Object.entries(states)) {
    for (const code of codes.split(" ")) assert.equal(fromPlace("IN", code), language, code);
  }
  assert.deepEqual(Object.keys(states).sort(), ALL_LANGUAGES.filter((one) => one !== "en").sort());
  for (const code of ["GA", "AS", "JK", "", "XX", null]) assert.equal(fromPlace("IN", code), undefined, String(code));
  for (const country of ["US", "PK", "", null]) assert.equal(fromPlace(country, "MH"), undefined, String(country));
  assert.equal(fromPlace("US", "OR"), undefined); // Oregon isn't Odisha
});

test("the server answers with a language only, and neither keeps nor logs anything", () => {
  assert.equal(SUGGEST, "/suggest-language");
  assert.match(route, /new Response\(language \?\? null, \{ status: language \? 200 : 204/);
  assert.match(route, /"Cache-Control": "private, no-store"/);
  assert.doesNotMatch(route, /console|process|import\(|node:|cookie|x-forwarded-for|x-real-ip|city|fetch\(/i);
  assert.deepEqual([...route.matchAll(/headers\.get\("([^"]+)"\)/g)].map(([, name]) => name), [
    "x-vercel-ip-country",
    "x-vercel-ip-country-region",
  ]);
  assert.match(read("app/privacy/page.tsx"), /the state that your internet address points to is used to suggest a language, each time the front page needs to know\. It’s never kept or logged\./);
});

test("nothing is offered late, twice, in an unfinished language, or once the page is in use", () => {
  assert.ok(WAIT_MS <= 2000);
  assert.match(offer, /if \(hasChosen\(\) \|\| window\.scrollY > 0\) return;/);
  assert.match(offer, /setTimeout\(stop, WAIT_MS\)/);
  assert.match(offer, /for \(const touch of \["pointerdown", "scroll"\]\) \{ window\.addEventListener\(touch, stop/);
  assert.match(offer, /if \(!language \|\| signal\.aborted \|\| hasChosen\(\)\) return; setOffered\(language\);/);
  assert.match(offer, /if \(!language \|\| language === "en" \|\| !isFinished\(language\)\) return;/);
  // And a press that was on its way to what it moves down does nothing.
  assert.match(offer, /capture: true, signal: AbortSignal\.timeout\(SETTLE_MS\) \}; window\.addEventListener\("click", ignore, press\);/);
  assert.match(offer, /function ignore\(event: Event\) \{ event\.preventDefault\(\); event\.stopPropagation\(\); \}/);
  // Both answers go through `remember`, which notes that a language was chosen, English too.
  assert.match(read("components/screens.tsx"), /export function remember\(language: Language\) \{ try \{ localStorage\.setItem\(CHOSEN, "1"\);/);
});

test("the page changes only after a press, and a signed-in user is offered nothing", () => {
  // `switchTo` is what changes it, and only `choose` calls it.
  const [before, after] = offer.split("function choose(language: Language)");
  assert.doesNotMatch(before.split("export function Offer")[1], /switchTo\(|remember\(/);
  assert.equal(after.match(/switchTo\(|remember\(/g)?.length, 1);
  assert.deepEqual(offer.match(/on\w+=\{[^}]*choose[^}]*\}/g), [
    'onKeyDown={(event) => event.key === "Escape" && choose("en")}',
    "onClick={() => choose(offered)}",
    'onClick={() => choose("en")}',
    "onChoose={choose}",
  ]);
  assert.match(read("components/landing/landing.tsx"), /\{!inside && <Offer \/>\}/);
});

test("the list in the offer doesn't choose by an arrow key alone", () => {
  assert.match(offer, /<Languages [^>]*careful/);
  const list = read("components/landing/languages.tsx");
  assert.match(list, /if \(careful && event\.timeStamp - key\.current < AT_ONCE_MS\) setOn\(language\); else onChoose\(language\);/);
  assert.match(list, /if \(event\.key === "Enter"\) decide\(\);/);
  assert.match(list, /if \(document\.activeElement !== event\.target\) decide\(\);/);
});

test("the offer lies in the page and covers nothing, and says it in both languages", () => {
  assert.doesNotMatch(offer, /\b(fixed|absolute|sticky)\b/);
  assert.match(offer, /<div aria-live="polite">/);
  assert.match(offer, /<section lang=\{htmlLang\(offered\)\}/);
  assert.match(offer, /lang="en" className="block text-lg text-muted"> See this page in \{en\.callLanguages\[offered\]\}\?/);
  assert.match(offer, /Stay in English/);
});
