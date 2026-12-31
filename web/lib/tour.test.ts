import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { api, apiHere, ApiError, askForSound, loadSound, ownApi } from "./api.ts";
import { CALL_LANGUAGE } from "./call-languages.ts";
import { ALL_LANGUAGES, type Language } from "./languages.ts";
import { madeUp, onTour, showMadeUp } from "./made-up.ts";
import { ABOUT, AGREED, madeUpSpace, NOT_YET } from "./made-up-people.ts";
import {
  answered,
  type Box,
  cameBackTo,
  dark,
  GAP,
  GROUP,
  goesBack,
  insteadOf,
  notThere,
  offered,
  offersTour,
  place,
  rememberStop,
  ROUND,
  scrollBy,
  sizeFor,
  someoneNeedsThem,
  startedFrom,
  STOPS,
  stopAfter,
  stoppedAt,
  thatFit,
} from "./tour.ts";
import { bn } from "./words/bn.ts";
import { en } from "./words/en.ts";
import { type Flat, fromFlat } from "./words/flat.ts";
import { localeOf, type Words } from "./words/index.ts";

const web = new URL("../", import.meta.url);
const read = (path: string) => readFileSync(new URL(path, web), "utf8").replace(/\s+/g, " ");
function wordsOf(language: Language): Words {
  if (language === "en" || language === "bn") return { en, bn }[language];
  const file = readFileSync(new URL(`lib/words/more/${language}.json`, web), "utf8");
  return fromFlat(JSON.parse(file) as Flat, language, localeOf(language));
}
const screen = read("app/tour/tour-screen.tsx");

type Fake = { location: { pathname: string } };
const browser = globalThis as unknown as { window?: Fake; fetch: unknown };
const at = (pathname: string) => {
  browser.window = { location: { pathname } };
};

const stores = { local: new Map<string, string>(), visit: new Map<string, string>() };
const storage = (kept: Map<string, string>) => ({
  getItem: (key: string) => kept.get(key) ?? null,
  setItem: (key: string, value: string) => void kept.set(key, value),
  removeItem: (key: string) => void kept.delete(key),
});

let asked: string[] = [];
beforeEach(() => {
  asked = [];
  browser.fetch = async (path: string) => {
    asked.push(path);
    return new Response("{}");
  };
  stores.local.clear();
  stores.visit.clear();
  Object.assign(globalThis, {
    localStorage: storage(stores.local),
    sessionStorage: storage(stores.visit),
  });
});

test("on the tour no screen reaches the server, whatever it asks for or changes", async () => {
  at("/tour");
  showMadeUp((path) => (path === "/api/today" ? { made: "up" } : undefined));
  assert.deepEqual(await api("/api/today"), { made: "up" });
  const refused = (error: unknown) => error instanceof ApiError && error.status === 403;
  await assert.rejects(api("/api/nobody-thought-of-this"), refused);
  for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
    await assert.rejects(api("/api/today", { method }), refused);
  }
  await assert.rejects(loadSound("/api/me/voices/warm"), refused);
  await assert.rejects(askForSound("/api/x", {}), refused);
  assert.deepEqual(asked, []);
});

test("anywhere else nothing is made up, also after the tour", async () => {
  showMadeUp(() => ({ made: "up" }));
  for (const path of ["/", "/people/1", "/guide", "/tour-de-france"]) {
    at(path);
    assert.equal(onTour(), false, path);
    assert.deepEqual(await api("/api/today"), {});
  }
  assert.equal(asked.length, 4);
  at("/tour/");
  assert.equal(onTour(), true);
});

test("only what stands around the screens may still ask the server from there", async () => {
  at("/tour");
  await ownApi("/api/me");
  assert.deepEqual(asked, ["/api/me"]);
  const who = globSync("{app,components,lib}/**/*.{ts,tsx}", { cwd: web })
    .filter((path) => !path.endsWith(".test.ts") && read(path).includes("ownApi"))
    .sort();
  assert.deepEqual(who, [
    "app/tour/real-life.ts",
    "components/phone-app.tsx",
    "components/screens.tsx",
    "components/try-it.tsx",
    "lib/api.ts",
  ]);
  // What looks for a ring or an emergency only reads.
  assert.doesNotMatch(read("app/tour/real-life.ts"), /method|POST|PUT|PATCH|DELETE/);
});

test("what waits before it asks the server decides at the press which one it asks", () => {
  const first: Record<string, [string, string]> = {
    "components/screens.tsx": ["async function choose(", "await loadWords("],
    "components/keep-space.tsx": ["async function signOut(", "await stopHere("],
    "components/from-contacts.tsx": ["async function add(", "await addTicked("],
    "lib/notify.ts": ["export async function startHere(", "await Notification"],
  };
  for (const [path, [from, wait]] of Object.entries(first)) {
    const body = read(path).split(from)[1];
    const took = body.indexOf("const send = apiHere();");
    assert.ok(took > 0 && took < body.indexOf(wait), path);
  }
  at("/guide");
  assert.equal(apiHere(), ownApi);
  at("/tour");
  assert.notEqual(apiHere(), ownApi);
});

/** Every file of ours that a file brings in, and what those bring in. */
function broughtIn(path: string, seen = new Set<string>()) {
  if (seen.has(path)) return seen;
  seen.add(path);
  const text = readFileSync(new URL(path, web), "utf8");
  for (const [, from] of text.matchAll(/^(?:import|export)\b[^"]*?from "([.@][^"]+)"/gm)) {
    const target = from.startsWith("@/") ? from.slice(2) : new URL(from, new URL(path, web)).href.slice(web.href.length);
    if (target.endsWith(".json")) continue;
    const found = globSync([target, `${target}.ts`, `${target}.tsx`, `${target}/index.ts`], { cwd: web });
    for (const one of found) if (/\.tsx?$/.test(one)) broughtIn(one, seen);
  }
  return seen;
}

test("no screen of the tour goes to the server by a way of its own", () => {
  const files = [...broughtIn("app/tour/tour-screen.tsx")];
  assert.ok(files.length > 60, String(files.length));
  const direct = files.filter((path) => /\bfetch\(|XMLHttpRequest|sendBeacon/.test(read(path)));
  // `lib/call.ts` can send the interpreter away, which only a page of a call asks for. So is `lib/direct.ts`:
  // it hangs up as that page closes.
  assert.deepEqual(direct.sort(), ["lib/api.ts", "lib/call.ts", "lib/direct.ts"]);
  for (const path of files) {
    if (path !== "lib/call.ts") assert.doesNotMatch(read(path), /talkWithoutAi/, path);
  }
});

test("the screens under the dark layer can't be pressed or reached, and nothing is pressed for the user", () => {
  assert.match(screen, /ref=\{page\} inert /);
  const under = screen.slice(screen.indexOf("ref={page} inert"), screen.indexOf('role="dialog"'));
  assert.match(under, /<Shown .*<Nav /);
  assert.doesNotMatch(screen, /\.click\(|requestSubmit|dispatchEvent|getUserMedia/);
});

test("each stop has a text, and its things are marked on the real screens", () => {
  const files = globSync("{app/(app),components}/**/*.tsx", { cwd: web }).map(read).join(" ");
  const ids = STOPS.map(({ id }) => id);
  assert.equal(new Set(ids).size, ids.length);
  assert.ok(ids.length <= 8, "short is better than complete");
  const texts: Record<string, unknown> = en.tour;
  for (const { id, lit } of STOPS) {
    assert.ok(texts[id], id);
    for (const thing of lit) {
      assert.match(files, new RegExp(`data-tour=("${thing}"|\\{open \\? "${thing}")`), thing);
    }
  }
});

test("a stop says one short sentence, or two, in every language", () => {
  for (const language of ALL_LANGUAGES) {
    const { tour } = wordsOf(language);
    for (const { id } of STOPS) {
      assert.ok(tour[id].length <= 90, `${language} ${id}`);
      assert.ok((tour[id].match(/[.।?!](?=\s|$)/g) ?? []).length <= 2, `${language} ${id}`);
    }
  }
});

/** The first three of the sample chats that every new space gets, as the API has them. */
function samples() {
  const source = readFileSync(
    new URL("../backend/src/elefonto/core/words/samples.py", web),
    "utf8",
  );
  const lines = (text: string) => [...text.matchAll(/^ +"(.*)",$/gm)].slice(0, 3).map(([, line]) => line);
  const names: Record<string, Language> = {
    HINDI: "hi", BENGALI: "bn", TAMIL: "ta", TELUGU: "te", KANNADA: "kn", MALAYALAM: "ml",
    MARATHI: "mr", GUJARATI: "gu", PUNJABI: "pa", ODIA: "od",
  };
  const others = [...source.matchAll(/Language\.(\w+): \(([\s\S]*?)\n {4}\)/g)];
  return new Map<Language, string[]>([
    ["en", lines(source.slice(source.indexOf("ENGLISH = (")))],
    ...others.map(([, name, text]) => [names[name], lines(text)] as [Language, string[]]),
  ]);
}

test("the recap is the sample one, word for word, and is labelled", () => {
  const theirs = samples();
  assert.equal(theirs.size, ALL_LANGUAGES.length);
  for (const language of ALL_LANGUAGES) {
    const { tour } = wordsOf(language);
    assert.deepEqual([tour.flowers, tour.askFlowers, tour.umbrella], theirs.get(language), language);
  }
  const { recaps } = madeUpSpace(en)(`/api/people/${AGREED}`) as {
    recaps: { is_sample: boolean }[];
  };
  assert.ok(recaps.length && recaps.every((recap) => recap.is_sample));
  assert.match(screen, /\{t\.madeUp\}/);
});

test("everyone on the tour is made up, and only who said yes can be called", () => {
  const space = madeUpSpace(wordsOf("hi"));
  const people = space("/api/people?x=1") as { name: string; consent_at: string | null; cannot_ring: string | null }[];
  assert.deepEqual(people.map(({ name }) => name), [CALL_LANGUAGE.hi.them, wordsOf("hi").tour.other]);
  for (const { consent_at, cannot_ring } of people) assert.equal(cannot_ring === null, consent_at !== null);
  assert.deepEqual(ABOUT, { recap: AGREED, person: NOT_YET });
  assert.equal(space("/api/people/3"), undefined);
  assert.equal(space("/toString"), undefined);
  assert.equal(madeUp("/api/me", "DELETE"), undefined);
});

test("Next and Back go in order, and leave out what wasn't on the screen", () => {
  assert.equal(stopAfter("today", 1), "call");
  assert.equal(stopAfter("today", -1), null);
  assert.equal(stopAfter(STOPS.at(-1)!.id, 1), null);
  assert.equal(stopAfter("call", 1, ["tell", "recap", "write", "calendar"]), "person");
  assert.equal(stopAfter("person", -1, ["tell", "recap", "write", "calendar"]), "call");
  // Going back to a first stop that isn't there goes on instead of out.
  assert.equal(insteadOf("today", -1, ["today"]), "call");
  assert.equal(insteadOf("settings", 1, ["settings"]), null);
});

test("a stop without its button is left out as soon as its screen is there", () => {
  const today = ["who", "call", "elephant"];
  assert.deepEqual(notThere("today", (thing) => today.includes(thing)), []);
  assert.deepEqual(notThere("today", (thing) => today.slice(0, 2).includes(thing)), ["tell"]);
  assert.equal(notThere("today", () => false), null); // still loading
  assert.equal(notThere("today", (thing) => thing === "elephant"), null); // the menu is there first
  assert.deepEqual(notThere("person", (thing) => thing === "yes"), []); // one of two is enough
});

const VIEW = { top: 48, bottom: 676 }; // a phone of 360 by 740, between the line above and the tabs
const box = (top: number, bottom: number): Box => ({ left: 24, right: 336, top, bottom });

test("the bubble never covers what it means, wherever that is and however tall", () => {
  for (const group of [120, 170, 220, 260]) {
    for (let top = 48; top < 660; top += 12) {
      for (const height of [40, 56, 200, 400, 700]) {
        const here = place([box(top, top + height)], VIEW, group);
        const said = `${top} ${height} ${group}`;
        assert.ok(here.top >= VIEW.top && here.top + group <= VIEW.bottom, said);
        for (const lit of here.lit) {
          assert.ok(lit.bottom <= here.top || lit.top >= here.top + group, said);
        }
        // After the scroll that is asked for first, some of it always shows.
        const by = scrollBy([box(top, top + height)], VIEW, group);
        assert.equal(place([box(top - by, top - by + height)], VIEW, group).lit.length, 1, said);
      }
    }
  }
});

test("it stands under a thing, or above it at the bottom of the screen", () => {
  assert.equal(place([box(100, 200)], VIEW, 170).top, 200 + ROUND + GAP);
  assert.equal(place([box(400, 660)], VIEW, 170).top, 400 - ROUND - GAP - 170);
  assert.equal(scrollBy([box(100, 200)], VIEW, 170), 0);
  // Up to where both fit, or to its beginning if it is too tall for that.
  assert.equal(scrollBy([box(600, 900)], VIEW, 170), 900 + ROUND + GAP + 170 - VIEW.bottom);
  assert.equal(scrollBy([box(600, 1200)], VIEW, 170), 600 - ROUND - VIEW.top);
});

const WIDE = { top: 48, bottom: 768, width: 1366 }; // a computer, where the menu is at the side
const area = (left: number, right: number, top: number, bottom: number): Box => ({ left, right, top, bottom });

test("in the wide layout it stands beside a thing, on the side that has room", () => {
  const elephant = place([area(12, 244, 116, 168)], WIDE, 150); // in the menu
  assert.deepEqual([elephant.side, elephant.left, elephant.top], ["right", 244 + ROUND, 116 - ROUND]);
  const add = place([area(980, 1320, 500, 740)], WIDE, 150); // in the right column
  assert.deepEqual([add.side, add.left, add.top], ["left", 980 - ROUND - GROUP, 492]);
  // Low on the page, it goes up until all of it is in the window.
  assert.equal(place([area(292, 922, 700, 750)], WIDE, 150).top, 768 - 150);
  // Two things over both columns leave no room beside them.
  const both = place([area(292, 922, 100, 300), area(980, 1320, 200, 260)], WIDE, 150);
  assert.deepEqual([both.side, both.top], [null, 300 + ROUND + GAP]);
});

test("in the wide layout nothing is covered either, and all of the group is in the window", () => {
  for (const width of [1024, 1100, 1280, 1366, 1920]) {
    const view = { ...WIDE, width, size: sizeFor(width, 1080) };
    const across = GROUP * view.size;
    for (const [left, right] of [[12, 244], [292, width - 32], [292, width * 0.62], [width * 0.7, width - 32]]) {
      for (let top = 48; top < 740; top += 20) {
        for (const height of [48, 200, 500, 900]) {
          for (const group of [130, 260]) {
            const thing = area(left, right, top, top + height);
            const by = scrollBy([thing], view, group);
            const here = place([{ ...thing, top: top - by, bottom: top + height - by }], view, group);
            const said = `${width} ${left} ${top} ${height} ${group}`;
            assert.ok(here.left >= 0 && here.left + across <= width, said);
            assert.ok(here.top >= view.top && here.top + group <= view.bottom, said);
            assert.equal(here.lit.length, 1, said);
            const [lit] = here.lit;
            const beside = lit.right <= here.left || lit.left >= here.left + across;
            assert.ok(beside || lit.bottom <= here.top || lit.top >= here.top + group, said);
          }
        }
      }
    }
  }
});

test("on a large screen the elephant's group grows with the window, and never on a small one", () => {
  assert.equal(sizeFor(1024, 768), 1);
  assert.ok(sizeFor(1366, 768) > 1.05 && sizeFor(1440, 900) > sizeFor(1366, 768));
  assert.ok(sizeFor(1920, 1080) > 1.5);
  assert.equal(sizeFor(3840, 2160), 1.6); // no larger than it can be read in one look
  assert.equal(sizeFor(1920, 600), 1); // a low window has no room for it
  const { side, left } = place([area(1400, 1700, 500, 740)], { ...WIDE, width: 1920, size: 1.5 }, 200);
  assert.deepEqual([side, left], ["left", 1400 - ROUND - GROUP * 1.5]);
  assert.match(screen, /const size = wide \? grown : 1;/); // on a phone it fills the window already
});

test("on a phone it can stand above something in the tabs", () => {
  const { top, side, lit } = place([box(684, 732)], { top: 48, bottom: 740 }, 170);
  assert.deepEqual([top, side, lit.length], [684 - ROUND - GAP - 170, null, 1]);
  assert.match(screen, /wide \? ROUND : inTabs \? 0 :/);
});

test("everything the tour's screens read at once has an answer, so nothing on them has failed", () => {
  const space = madeUpSpace(en);
  const asks = ["/api/people", "/api/words", "/api/words/about-me", "/api/me/line", "/api/today", "/api/calendar", "/api/month"];
  for (const id of [AGREED, NOT_YET]) {
    for (const path of ["", "/chat", "/chat/help", "/thread", "/moments"]) asks.push(`/api/people/${id}${path}`);
  }
  for (const path of asks) assert.notEqual(space(`${path}?timezone=Asia%2FKolkata`), undefined, path);
  const { entries } = space(`/api/people/${AGREED}/chat`) as { entries: { kind: string }[] };
  assert.deepEqual(entries.map(({ kind }) => kind), ["recap", "talked"]);
  // He stands in the menu, and nothing is spoken.
  const me = space("/api/me") as { tell_stays: boolean; tell_speaks: boolean };
  assert.deepEqual([me.tell_stays, me.tell_speaks], [true, false]);
});

test("of two things, the second is lit only if both fit", () => {
  const [yes, times] = [box(100, 300), box(350, 420)];
  assert.deepEqual(thatFit([yes, times], VIEW, 170), [yes, times]);
  assert.deepEqual(thatFit([yes, box(700, 760)], VIEW, 170), [yes]);
  assert.deepEqual(thatFit([box(0, 900)], VIEW, 170), [box(0, 900)]);
});

test("the dark layer has one hole for each thing", () => {
  assert.equal(dark(360, 740, []), "M0 0H360V740H0Z");
  assert.equal(dark(360, 740, [box(1, 90), box(100, 190)]).match(/Z/g)?.length, 3);
});

test("a ring or an emergency ends the tour, and an ordinary day doesn't", () => {
  const day = { suggestion: { reason: "overdue" } };
  assert.equal(someoneNeedsThem({ call: null }, day, [{ urgent: false }]), false);
  assert.equal(someoneNeedsThem(null, null, null), false);
  assert.equal(someoneNeedsThem({ call: {} }, day, []), true);
  assert.equal(someoneNeedsThem(null, { suggestion: { reason: "emergency" } }, null), true);
  assert.equal(someoneNeedsThem(null, null, [{ urgent: false }, { urgent: true }]), true);
  assert.match(screen, /useRealLife\(me, useCallback\(\(\) => router\.replace\("\/"\)/);
});

test("it goes on from where they stopped, unless that was the start or is gone", () => {
  assert.equal(stoppedAt(), null);
  rememberStop("calendar");
  assert.equal(stoppedAt(), "calendar");
  rememberStop("today");
  assert.equal(stoppedAt(), null);
  stores.local.set("tour-at", "a stop of last year");
  assert.equal(stoppedAt(), null);
  rememberStop(null);
  assert.equal(stores.local.size, 0);
});

test("Today offers it in one visit, and never again after an answer", () => {
  assert.equal(offersTour(), true);
  offered();
  assert.equal(offersTour(), true); // they went to another page and came back
  answered();
  assert.equal(offersTour(), false);
  stores.local.clear();
  offered();
  stores.visit.clear(); // the next visit
  assert.equal(offersTour(), false);
});

test("a browser that keeps nothing is never asked", () => {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    get: () => {
      throw new Error("blocked");
    },
  });
  offered();
  answered();
  rememberStop("call");
  assert.equal(offersTour(), false);
  assert.equal(stoppedAt(), null);
  Object.defineProperty(globalThis, "localStorage", { configurable: true, writable: true, value: undefined });
});

test("it is offered only after setup, and never beside a call, a ring or someone who may need help", () => {
  const today = read("app/(app)/today-screen.tsx");
  const offers = [...today.matchAll(/(\{[^{}]*)<TourOffer \/>/g)].map(([, before]) => before);
  assert.deepEqual(offers, ['{data.setup !== "open" && ', '{!urgent && !calling && data.setup !== "open" && ']);
  const css = read("app/globals.css");
  assert.match(
    css,
    /main:has\(\[data-urgent\]\) :is\(\.hello, \.tour-offer\), body:has\(> \[data-urgent\]\) :is\(\.hello, \.tour-offer\), \[data-screens\]:has\(> \[role="alertdialog"\]\) \.tour-offer \{ display: none; \}/,
  );
});

test("Settings and the guide start it, and whoever comes back goes on there", () => {
  assert.match(read("app/(app)/settings/settings-screen.tsx"), /<TourLink from="settings">/);
  assert.match(read("app/guide/guide-screen.tsx"), /<TourLink from="guide">/);
  assert.equal(goesBack(), false); // opened by its address
  startedFrom("guide");
  assert.equal(cameBackTo("guide"), false); // not back yet
  assert.equal(goesBack(), true);
  assert.equal(cameBackTo("settings"), false);
  assert.equal(cameBackTo("guide"), true);
  assert.equal(cameBackTo("guide"), false);
});

test("with less motion nobody walks", () => {
  const css = read("app/globals.css");
  for (const name of ["tour-moves", "tour-elephant", "tour-steps", "tour-says", "tour-light"]) {
    const first = css.indexOf(`.${name} {`);
    assert.ok(first > 0, name);
    const before = css.slice(0, first);
    const media = before.lastIndexOf("@media (prefers-reduced-motion: no-preference) {");
    const inside = before.slice(media);
    assert.ok(inside.split("{").length > inside.split("}").length, name);
  }
});
