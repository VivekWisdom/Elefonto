import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ALL_LANGUAGES, type Language } from "../languages.ts";
import { linesIn } from "./lines.ts";
import {
  ahead,
  aiHere,
  answer,
  CAST,
  isSpoken,
  join,
  JOIN_MS,
  leave,
  type Line,
  type Lines,
  notNow,
  otherWay,
  pass,
  readingMs,
  ring,
  START,
  type State,
} from "./story.ts";

const LONG = 60_000;
/** On until someone has to press something, or the call is over. Every step goes to `seen`. */
function run(state: State, seen: (state: State) => void = () => {}) {
  for (;;) {
    seen(state);
    if (state.scene === "asking" || state.choice) return state;
    const next = pass(state, LONG, "nothing", "");
    if (next === state) return state;
    state = next;
  }
}
const asked = () => run(ring(START));

/** Every way through the two of them talking. */
function talks(state: State): State[] {
  const now = run(state);
  return now.choice ? now.choice.flatMap((line) => talks(answer(now, line))) : [now];
}

test("the AI opens, she says yes, and then it is up to the visitor", () => {
  const state = asked();
  assert.equal(state.scene, "asking");
  assert.deepEqual(state.said, ["opening", "yes", "hold"]);
});

test("whatever the visitor answers, the two of them talk for four turns and say goodbye", () => {
  const ends = talks(join(asked()));
  assert.equal(ends.length, 16);
  for (const { scene, said, seen } of ends) {
    assert.equal(scene, "talked");
    assert.equal(said.filter((line) => CAST[line] === "you").length, 4);
    assert.equal(CAST[said.at(-1)!], "mammi");
    assert.deepEqual(seen, { together: true, company: false });
  }
});

test("once the AI has handed over, it says nothing more", () => {
  const spoke: Line[] = [];
  run(join(asked()), (state) => {
    assert.equal(aiHere(state), state.said.at(-1) === "handover");
  });
  for (const { said } of talks(join(asked()))) spoke.push(...said.slice(said.indexOf("handover") + 1));
  assert.ok(spoke.every((line) => ["mammi", "you"].includes(CAST[line])));
});

test("not now, and no answer in 25 seconds, both lead to a chat and a recap", () => {
  const page = readFileSync(new URL("../../app/ring/ring-screen.tsx", import.meta.url), "utf8");
  assert.equal(JOIN_MS, 1000 * Number(/JOIN_SECONDS = (\d+)/.exec(page)![1]));
  assert.equal(pass(asked(), JOIN_MS - 1, "nothing", "").scene, "asking");
  const late = pass(asked(), JOIN_MS, "nothing", "");
  assert.ok(late.ranOut && !notNow(asked()).ranOut);
  for (const state of [late, notNow(asked())]) {
    const end = run(state, (now) => assert.ok(now.scene === "recap" || aiHere(now)));
    assert.equal(end.scene, "recap");
    assert.ok(end.said.includes("ticket")); // the private thing was said
  }
});

test("the visitor can still join while the AI chats, and stop at any time", () => {
  const chat = notNow(asked());
  assert.equal(join(chat).scene, "together");
  assert.equal(leave(chat).scene, "recap");
  assert.equal(leave(join(chat)).scene, "talked");
  assert.equal(join(START), START);
  assert.equal(notNow(join(chat)).scene, "together");
});

test("the other way starts where they were asked", () => {
  const talked = talks(join(asked()))[0];
  const other = otherWay(talked);
  assert.deepEqual([other.scene, other.said], ["company", ["intro"]]);
  assert.equal(otherWay(run(notNow(asked()))).scene, "together");
  assert.deepEqual(run(other).seen, { together: true, company: true });
  assert.deepEqual(ring(run(other)).seen, { together: true, company: true });
});

test("a line lasts as long as its sound, or as long as it takes to read", () => {
  const state = pass(ring(START), LONG, "nothing", "");
  const text = linesIn("en")!.opening;
  assert.ok(readingMs(text) > 3_000 && readingMs(text) < 6_000);
  assert.equal(pass(state, readingMs(text) - 1, "nothing", text), state);
  assert.notEqual(pass(state, readingMs(text), "nothing", text), state);
  for (const heard of ["waiting", "playing"] as const) assert.equal(pass(state, readingMs(text) + 1, heard, text), state);
  assert.notEqual(pass(state, 1, "over", text), state);
  assert.notEqual(pass(state, LONG, "playing", text), state); // stuck
  assert.equal(readingMs("नमस्ते".repeat(9)), readingMs("नमसत".repeat(9))); // signs aren't letters
});

test("it rings until the words are here", () => {
  assert.equal(pass(ring(START), LONG, "nothing", "", false).scene, "ringing");
});

test("the sound of every line is fetched before the line comes", () => {
  const known = new Set<Line>();
  const follow = (state: State) => {
    run(state, (now) => {
      const line = now.said.at(-1);
      if (now.saying && line && isSpoken(line)) assert.ok(known.has(line), line);
      ahead(now).forEach((one) => known.add(one));
    });
  };
  follow(ring(START));
  const together = [join(asked())];
  while (together.length) {
    const state = together.pop()!;
    follow(state);
    const now = run(state);
    ahead(now).forEach((one) => known.add(one));
    now.choice?.forEach((line) => together.push(answer(now, line)));
  }
  follow(notNow(asked()));
  assert.ok([...known].every(isSpoken));
});

const SCRIPT: Record<Language, RegExp> = {
  en: /\p{Script=Latin}/u, hi: /\p{Script=Devanagari}/u, mr: /\p{Script=Devanagari}/u,
  bn: /\p{Script=Bengali}/u, ta: /\p{Script=Tamil}/u, te: /\p{Script=Telugu}/u,
  kn: /\p{Script=Kannada}/u, ml: /\p{Script=Malayalam}/u, gu: /\p{Script=Gujarati}/u,
  pa: /\p{Script=Gurmukhi}/u, od: /\p{Script=Oriya}/u,
};

test("each language has every line, in its own script", () => {
  for (const language of ALL_LANGUAGES) {
    const lines: Lines = JSON.parse(readFileSync(new URL(`lines/${language}.json`, import.meta.url), "utf8"));
    assert.deepEqual(Object.keys(lines), Object.keys(CAST), language);
    for (const [key, text] of Object.entries(lines)) {
      const letters = text.replaceAll("AI", "").replace("{app}", "").match(/\p{L}/gu)!;
      assert.ok(letters.every((letter) => SCRIPT[language].test(letter)), `${language} ${key}: ${text}`);
    }
  }
});

test("her secret isn't in the recap, and nothing there hints at it", () => {
  const english = linesIn("en")!;
  const recap = (Object.keys(CAST) as Line[]).filter((line) => CAST[line] === "recap");
  assert.equal(recap.length, 4);
  assert.match(english.ticket, /don’t tell him/);
  for (const line of recap) assert.doesNotMatch(english[line], /ticket|surprise|secret|visit Rohan/i);
  const page = readFileSync(new URL("../../components/practice/practice-call.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(page, /lines\.(ticket|wont)/);
});
