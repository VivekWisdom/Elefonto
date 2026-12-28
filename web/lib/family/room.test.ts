import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Language } from "../languages.ts";
import {
  addLine,
  aiIs,
  asName,
  lastSpeaker,
  type Line,
  LONGEST_NAME,
  MOST,
  needsAi,
  type Place,
  places,
  plays,
  readNews,
  readStatus,
  type Someone,
  type Sound,
  tidied,
  WHY,
  whyClosed,
} from "./room.ts";

const python = (path: string) => readFileSync(new URL(`../../../backend/src/elefonto/${path}`, import.meta.url), "utf8");

const voice = (from: string): Sound => ({ from, isAgent: false, name: "microphone" });
const agent = (name: string): Sound => ({ from: "agent-x", isAgent: true, name });
const someone = (identity: string, more: Partial<Someone> = {}): Someone => ({
  identity, name: identity, language: "hi", host: false, speaking: false, muted: false, ...more,
});

// Two who speak Tamil, one Hindi, one English. The AI translates each into the other languages.
const LANGUAGES = new Map<string, Language | null>([["amma", "ta"], ["appa", "ta"], ["papa", "hi"], ["ria", "en"]]);
const SOUNDS = [
  ...[...LANGUAGES.keys()].map(voice),
  ...[...LANGUAGES].flatMap(([who, own]) =>
    ["ta", "hi", "en"].filter((one) => one !== own).map((one) => agent(`t:${who}:${one}`)),
  ),
  ...[...LANGUAGES.keys()].map((who) => agent(`a:${who}`)),
];
const heardBy = (identity: string, sounds = SOUNDS, together = false) =>
  sounds
    .filter((one) => one.from !== identity)
    .filter((one) => plays(one, { identity, language: LANGUAGES.get(identity)! }, LANGUAGES, sounds, together))
    .map((one) => (one.isAgent ? one.name : one.from))
    .sort();

test("everyone hears each of the others once: their own voice in a shared language, else the translation", () => {
  assert.deepEqual(heardBy("amma"), ["a:amma", "appa", "t:papa:ta", "t:ria:ta"]);
  assert.deepEqual(heardBy("papa"), ["a:papa", "t:amma:hi", "t:appa:hi", "t:ria:hi"]);
  assert.deepEqual(heardBy("ria"), ["a:ria", "t:amma:en", "t:appa:en", "t:papa:en"]);
});

test("whoever has no translation is heard in their own voice, and never both", () => {
  const without = SOUNDS.filter(({ name }) => name !== "t:papa:ta");
  assert.deepEqual(heardBy("amma", without), ["a:amma", "appa", "papa", "t:ria:ta"]);
});

test("when nobody translates everyone is heard as they are, whatever tracks are still there", () => {
  assert.deepEqual(heardBy("amma", SOUNDS, true), ["a:amma", "appa", "papa", "ria"]);
  assert.deepEqual(heardBy("amma", SOUNDS.filter((one) => !one.isAgent)), ["appa", "papa", "ria"]);
});

test("nobody hears their own words back, or what the AI says to somebody else", () => {
  for (const who of LANGUAGES.keys()) {
    for (const one of heardBy(who)) assert.doesNotMatch(one, new RegExp(`^t:${who}:`));
    assert.deepEqual(heardBy(who).filter((one) => one.startsWith("a:")), [`a:${who}`]);
  }
});

test("someone in the room can't pass for the AI with a track of that name", () => {
  const fake: Sound = { from: "ria", isAgent: false, name: "t:papa:ta" };
  assert.ok(heardBy("amma", [voice("papa"), fake]).includes("papa"));
});

test("someone whose language isn't known is still heard", () => {
  const languages = new Map<string, Language | null>([["new", null]]);
  assert.ok(plays(voice("new"), { identity: "amma", language: "ta" }, languages, [voice("new")]));
});

test("the tracks and notes are called as in rooms.py", () => {
  const rooms = python("rooms.py");
  assert.match(rooms, /return f"t:\{speaker\}:\{language\}"/);
  assert.match(rooms, /return f"a:\{identity\}"/);
  assert.match(rooms, /FAMILY_TOPIC = "family"/);
  assert.match(python("core/family.py"), new RegExp(`LARGEST = ${MOST} `));
  const notes = rooms.split("class FamilyNote(StrEnum):")[1].split("@dataclass")[0];
  const known = [...notes.matchAll(/= "(\w+)"/g)].map(([, one]) => one);
  // Said in another way, or not at all: nobody is there to read that everyone has gone.
  assert.deepEqual(known.filter((one) => !["captions", "empty"].includes(one)).sort(), [...WHY].sort());
});

const send = (message: unknown) => new TextEncoder().encode(typeof message === "string" ? message : JSON.stringify(message));
const ai = { identity: "agent-x", isAgent: true };
const ria = { identity: "ria", isAgent: false };

test("a line is read only from the AI, and only in the reader's language", () => {
  const line = { kind: "line", id: 4, from: "papa", lang: "ta", text: "சாப்பிட்டாச்சா?", original: "खाना खाया?", original_lang: "hi" };
  assert.deepEqual(readNews(send(line), ai, "ta"), {
    kind: "line", id: "4", from: "papa", text: "சாப்பிட்டாச்சா?", original: "खाना खाया?", originalLanguage: "hi",
  });
  assert.equal(readNews(send(line), ai, "en"), null);
  assert.equal(readNews(send(line), ria, "ta"), null);
  assert.equal(readNews(send(line), undefined, "ta"), null);
});

test("a line in the speaker's own language shows no second text, and one that failed shows only theirs", () => {
  const same = readNews(send({ kind: "line", id: "1", from: "amma", lang: "ta", text: "சரி", original: "சரி", original_lang: "ta" }), ai, "ta");
  assert.ok(same?.kind === "line" && same.original === null);
  const failed = readNews(send({ kind: "line", id: "2", from: "papa", lang: "ta", text: null, original: "सवा तीन", original_lang: "hi" }), ai, "ta");
  assert.ok(failed?.kind === "line" && failed.text === null && failed.original === "सवा तीन");
  assert.equal(readNews(send({ kind: "line", id: "3", from: "papa", lang: "ta", text: null }), ai, "ta"), null);
});

test("only the AI can say that someone may need help, but anyone may ask to hear it again", () => {
  assert.deepEqual(readNews(send({ kind: "help", from: "amma" }), ai, "hi"), { kind: "help", from: "amma" });
  assert.equal(readNews(send({ kind: "help", from: "amma" }), ria, "hi"), null);
  assert.deepEqual(readNews(send({ kind: "again", to: "papa", from: "amma" }), ria, "hi"), { kind: "again", to: "papa", from: "ria" });
  assert.deepEqual(readNews(send({ kind: "again", to: "papa" }), ai, "hi"), { kind: "again", to: "papa", from: null });
});

test("anything else in the room is ignored", () => {
  for (const odd of ["", "{", "null", "[]", "3", { kind: "stop" }, { kind: "again" }, { kind: "help", from: 3 }]) {
    assert.equal(readNews(send(odd), ai, "hi"), null);
  }
  for (const odd of [undefined, "", "{", "null", "{}", '{"state":"?"}']) assert.equal(readStatus(odd), null);
});

test("the label says whether the AI translates", () => {
  const status = (more: object) => readStatus(JSON.stringify({ state: "together_only", ai: false, note: null, help: null, ...more }));
  assert.equal(aiIs(status({ state: "talking", ai: true }), true), "here");
  assert.equal(aiIs(status({ ai: true }), false), "coming");
  assert.equal(aiIs(status({ ai: true }), true), "coming");
  assert.equal(aiIs(status({ ai: true, note: "one_language" }), true), "away");
  assert.equal(aiIs(status({ note: "stopped" }), false), "away");
  assert.equal(aiIs(null, false), "away");
  assert.equal(status({ note: "something new" })?.why, null);
  assert.equal(status({ state: "talking", note: "captions" })?.onlyWritten, true);
});

test("the AI is asked for with two languages, but not once it was sent away or its time is up", () => {
  const status = (note: string | null) => readStatus(JSON.stringify({ state: "together_only", ai: false, note }));
  assert.ok(needsAi(status(null), false, ["hi", "ta"]));
  assert.ok(needsAi(status("no_place"), false, ["hi", "ta"]));
  assert.ok(!needsAi(status(null), false, ["hi", "hi", null]));
  assert.ok(!needsAi(status(null), true, ["hi", "ta"]));
  assert.ok(!needsAi(status("stopped"), false, ["hi", "ta"]));
  assert.ok(!needsAi(status("rest"), false, ["hi", "ta"]));
});

const line = (id: string, from = "papa"): Line => ({ id, from, name: from, text: id, original: null, originalLanguage: null });

test("lines stay in order, a repeated one takes its own place, and old ones go", () => {
  let lines = ["1", "2", "3"].reduce<Line[]>((all, id) => addLine(all, line(id)), []);
  lines = addLine(lines, { ...line("2"), text: "better" });
  assert.deepEqual(lines.map((one) => one.text), ["1", "better", "3"]);
  for (let at = 4; at < 200; at++) lines = addLine(lines, line(String(at)));
  assert.equal(lines.at(-1)?.id, "199");
  assert.ok(lines.length <= 60);
});

const who = (all: Place[]) => all.map((one) => (one.here ? one.identity : `(${one.identity})`));

test("nobody moves when someone comes or goes, and the next one takes the free place", () => {
  let all = tidied(places([], ["a", "b", "c", "d"].map((one) => someone(one))));
  all = tidied(places(all, ["d", "a", "c"].map((one) => someone(one))));
  assert.deepEqual(who(all), ["a", "(b)", "c", "d"]);
  all = tidied(places(all, ["a", "c", "d", "e"].map((one) => someone(one))));
  assert.deepEqual(who(all), ["a", "e", "c", "d"]);
  all = tidied(places(all, ["a"].map((one) => someone(one))));
  assert.deepEqual(who(all), ["a"]);
});

test("whoever comes back has their old place, and nobody speaks once they have gone", () => {
  let all = places([], [someone("a"), someone("b", { speaking: true }), someone("c")]);
  all = places(all, [someone("a"), someone("c")]);
  assert.equal(all[1].speaking, false);
  assert.deepEqual(who(places(all, [someone("b"), someone("a"), someone("c")])), ["a", "b", "c"]);
});

test("twelve people never need more places than twelve", () => {
  let all: Place[] = [];
  const names = Array.from({ length: 40 }, (_, at) => `p${at}`);
  for (let at = 0; at + 11 <= names.length; at++) {
    all = tidied(places(all, names.slice(at, at + 11).map((one) => someone(one))));
    assert.ok(all.length <= 11, `${all.length}`);
  }
});

test("“say it again” goes to the last one who spoke and is still here, never to oneself", () => {
  const all = places([], [someone("papa"), someone("ria")]);
  const said = [line("1", "ria"), line("2", "papa"), line("3", "me")];
  assert.equal(lastSpeaker(said, null, "me", all)?.identity, "papa");
  assert.equal(lastSpeaker(said, "ria", "me", all)?.identity, "ria");
  assert.equal(lastSpeaker([], null, "me", all), null);
  assert.equal(lastSpeaker(said, "gone", "me", places(all, [someone("ria")])), null);
});

test("what the API answers at the door becomes a sentence they can use", () => {
  assert.equal(whyClosed(409, "full"), "full");
  assert.equal(whyClosed(409, "out"), "out");
  assert.equal(whyClosed(404, "over"), "over");
  assert.equal(whyClosed(404, undefined), "over");
  assert.equal(whyClosed(429, "everyone_limit"), "busy");
  assert.equal(whyClosed(500, undefined), "failed");
});

test("a name can be typed only as the API takes it", () => {
  assert.equal(asName("Dr. Rao!"), "Dr Rao");
  assert.equal(asName("<b>[मम्मी]।"), "bमम्मी");
  assert.equal(asName("a".repeat(90)).length, LONGEST_NAME);
});
