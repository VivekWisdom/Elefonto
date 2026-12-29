import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { doIt, takeBack, whatToDo } from "./at-once.ts";
import { hush, isQuiet, LINES, say, setQuiet, unlock, whileRinging } from "./elephant-voice.ts";
import { goOn } from "./hear-yes.ts";
import { type Card, lineFor, mayListen, type Someone } from "./tell.ts";

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), "utf8").replace(/\s+/g, " ");
const screen = read("app/(app)/tell-screen.tsx");

const nani: Someone = { id: 3, name: "Nani" };
const ravi: Someone = { id: 4, name: "Ravi" };
const card = (values: Partial<Card>): Card => ({ outcome: "card", checked: true, ...values });

// --- a browser, as far as he needs one

type Asked = { path: string; method: string; body: unknown; signal?: AbortSignal };
let asked: Asked[] = [];
let answers: (asked: Asked) => Response | Promise<Response>;
const players: Player[] = [];
let plays: () => Promise<void>;

class Player {
  src = "";
  paused = true;
  onended?: () => void;
  constructor() {
    players.push(this);
  }
  play() {
    this.paused = false;
    return plays();
  }
  pause() {
    this.paused = true;
  }
}

const kept = new Map<string, string>();
const page = { visibilityState: "visible", addEventListener: () => {} };
Object.assign(globalThis, {
  Audio: Player,
  document: page,
  window: {
    location: { pathname: "/" },
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => true,
  },
  location: { pathname: "/" },
  fetch: async (path: string, init: RequestInit = {}) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    const one = { path, method: init.method ?? "GET", body, signal: init.signal ?? undefined };
    asked.push(one);
    return answers(one);
  },
});
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
    removeItem: (key: string) => void kept.delete(key),
  },
});

const sound = () => new Response(new Blob(["sound"]));
const settle = () => new Promise((done) => setTimeout(done, 40));

beforeEach(() => {
  hush();
  asked = [];
  answers = sound;
  plays = async () => {};
  kept.clear();
  whileRinging(false);
  page.visibilityState = "visible";
});

// --- what he says

test("he knows the lines that the server has", () => {
  const shape = readFileSync(
    new URL("../../backend/src/elefonto/core/words/shape.py", import.meta.url),
    "utf8",
  );
  const listed = shape.split("class Answer(StrEnum):")[1].split("\n\n\n")[0];
  const names = [...listed.matchAll(/^ {4}[A-Z_]+ = "(\w+)"/gm)].map((found) => found[1]);
  assert.deepEqual([...LINES].sort(), names.sort());
});

test("danger is said before anything else, also when nobody could tell", () => {
  assert.deepEqual(lineFor(card({ outcome: "danger" }), nani), { line: "danger" });
  for (const task of ["call", "remind", "not_today", "last_time", "open"] as const) {
    assert.deepEqual(lineFor(card({ checked: false, task, person: nani }), nani), { line: "danger" });
  }
});

test("he asks what is missing", () => {
  const remind = (draft: Card["draft"], word?: string) =>
    lineFor(card({ task: "remind", draft, word }), null)?.line;
  assert.equal(remind({ date: "2026-12-27", time: "18:00" }), "who");
  assert.equal(remind({ date: "2026-12-27", time: "18:00" }, "Sunita"), "unknown");
  assert.equal(remind({ person_id: 3, time: "18:00" }), "which_day");
  assert.equal(remind({ person_id: 3, date: "2026-12-27" }), "what_time");
  assert.equal(remind({ person_id: 3, date: "2026-12-27", time: "18:00" }), "check");
});

test("asked who is meant, he says a name only where it helps", () => {
  const who = (could_be: Someone[], task: Card["task"] = "call") =>
    lineFor(card({ outcome: "who", task, could_be }), null);
  assert.deepEqual(who([nani, { id: 9, name: "Nani" }]), { line: "which", person_id: 3 });
  assert.deepEqual(who([nani, ravi]), { line: "who" });
  assert.deepEqual(who([]), { line: "who" });
  assert.deepEqual(who([nani]), { line: "call", person_id: 3 });
  assert.deepEqual(who([nani], "remind"), { line: "is_it", person_id: 3 });
  assert.deepEqual(who([nani], "talked"), { line: "talked", person_id: 3 });
  assert.deepEqual(who([{ ...nani, is_practice: true }], "not_today"), { line: "who" });
});

test("he never reads out a recap, and says where it is only once there is one", () => {
  assert.equal(lineFor(card({ task: "last_time", person: nani }), null), null);
  assert.match(screen, /\{last && \( <> \{speaks && <Say line="on_screen" \/>\}/);
  assert.match(screen, /<LastTime person=\{person\} speaks=\{speaks && card\.checked\} listen=\{listen\}>/);
});

test("the rest of the cards", () => {
  const line = (values: Partial<Card>, today: Someone | null = null) => lineFor(card(values), today);
  assert.deepEqual(line({ task: "call", person: nani }), { line: "call", person_id: 3 });
  const stopped: Someone = { ...nani, cannot_ring: "stopped" };
  assert.deepEqual(line({ task: "call", person: stopped }), { line: "cannot_call", person_id: 3 });
  assert.deepEqual(line({ task: "talked", person: nani }), { line: "talked", person_id: 3 });
  assert.deepEqual(line({ task: "not_today" }, ravi), { line: "not_today", person_id: 4 });
  assert.equal(line({ task: "not_today" }), null);
  assert.deepEqual(line({ task: "suggest" }, ravi), { line: "suggest", person_id: 4 });
  assert.deepEqual(line({ outcome: "by_hand", page: "settings" }), { line: "by_hand" });
  assert.deepEqual(line({ outcome: "missed" }), { line: "missed" });
});

// --- how he says it

test("a request names a line, and never words", async () => {
  const saying = say({ line: "call", person_id: 3 });
  for (let tries = 0; !players.length && tries < 50; tries++) await settle(); // a busy computer
  assert.deepEqual(asked.map(({ path, body }) => [path, body]), [
    ["/api/tell/speak", { line: "call", person_id: 3 }],
  ]);
  players[0].onended?.();
  assert.equal(await saying, true);
});

test("switched off, while a call rings or on a hidden page he asks for no sound", async () => {
  setQuiet(true);
  assert.equal(isQuiet(), true);
  assert.equal(await say({ line: "who" }), false);
  unlock();
  setQuiet(false);
  assert.equal(kept.size, 0);
  whileRinging(true);
  assert.equal(await say({ line: "who" }), false);
  whileRinging(false);
  page.visibilityState = "hidden";
  assert.equal(await say({ line: "who" }), false);
  assert.equal(asked.length, 0);
});

test("no voice, a limit, or a browser that refuses to play: he is silent and nothing breaks", async () => {
  for (const status of [404, 409, 429, 502]) {
    answers = () => new Response("{}", { status });
    assert.equal(await say({ line: "who" }), false);
  }
  answers = () => Promise.reject(new TypeError("offline"));
  assert.equal(await say({ line: "who" }), false);
  answers = sound;
  plays = () => Promise.reject(new DOMException("no", "NotAllowedError"));
  assert.equal(await say({ line: "who" }), false);
});

test("hushed, he stops at once, and a sound that comes late is never played", async () => {
  const saying = say({ line: "who" });
  await settle();
  const [player] = players;
  assert.equal(player.paused, false);
  hush();
  assert.equal(player.paused, true);
  assert.equal(await saying, false);

  let arrive: (found: Response) => void = () => {};
  answers = () => new Promise((resolve) => (arrive = resolve));
  const late = say({ line: "who" });
  await settle();
  hush();
  assert.equal(asked.at(-1)?.signal?.aborted, true);
  arrive(sound());
  assert.equal(await late, false);
  assert.equal(player.paused, true);
});

test("a new line replaces the one before", async () => {
  const first = say({ line: "who" });
  await settle();
  const second = say({ line: "missed" });
  assert.equal(await first, false);
  await settle();
  players[0].onended?.();
  assert.equal(await second, true);
});

test("the microphone never records him: every recording hushes him first", () => {
  const recorder = read("lib/recorder.ts");
  const starts = recorder.slice(recorder.indexOf("async function startRecording"));
  assert.ok(starts.indexOf("hush();") > 0);
  assert.ok(starts.indexOf("hush();") < starts.indexOf("getUserMedia("));
  for (const path of ["components/record.tsx", "lib/hear-yes.ts"]) {
    assert.ok(!read(path).includes("getUserMedia"), path);
  }
});

test("he stops when the screen goes, and when a call rings", () => {
  assert.match(screen, /return \(\) => \{ here = false; setAside\([^;]*\); [^;]*hush\(\); \};/);
  assert.match(read("app/(app)/tell-done.tsx"), /void say\([^)]*\); return hush;/);
  assert.match(read("components/incoming-call.tsx"), /whileRinging\(rings\)/);
  // Someone who may need help takes the place of the whole screen.
  const today = read("app/(app)/today-screen.tsx");
  assert.match(today, /telling === "now" && !helpFirst/);
  assert.match(
    today,
    /helpFirst = data\?\.suggestion\?\.reason === "emergency" \|\| onTheLine\.help\.length > 0/,
  );
});

test("112 is on the screen before any sound is fetched", () => {
  // `say` is only ever called by an effect, which runs once the card is there.
  const effect = screen.slice(screen.indexOf("if (!speaks || !card) return;"), screen.indexOf("function show("));
  assert.match(effect, /await say\(line\)/);
  const rest = screen.replace(effect, "");
  assert.doesNotMatch(rest, /\bsay\(/);
});

// --- a spoken yes

test("only a call to someone certain waits for a yes", () => {
  const call = { task: "call", person: nani } as const;
  assert.equal(mayListen(card(call)), true);
  assert.equal(mayListen(card({ ...call, checked: false })), false);
  assert.equal(mayListen(card({ ...call, person: { ...nani, cannot_ring: "stopped" } })), false);
  assert.equal(mayListen(card({ ...call, outcome: "who", person: undefined, could_be: [nani] })), true);
  assert.equal(mayListen(card({ ...call, outcome: "who", person: undefined, could_be: [nani, nani] })), false);
  assert.equal(mayListen(card({ ...call, outcome: "unknown", could_be: [nani] })), false);
  for (const task of ["talked", "remind", "not_today", "suggest", "last_time", "open"] as const) {
    assert.equal(mayListen(card({ task, person: nani })), false, task);
  }
});

test("a yes opens the page that the press opens, and danger comes first", () => {
  const after = screen.slice(screen.indexOf("await hearYes("), screen.indexOf("void answer(card)"));
  const at = (text: string) => {
    assert.ok(after.includes(text), text);
    return after.indexOf(text);
  };
  const yes = at('if (found.checked && found.answer === "yes") {');
  assert.match(after, /"yes"\) \{\s*pressed\(\);\s*return router\.push\(callPath\(asked\)\);\s*\}/);
  assert.ok(at('answer === "danger") return setCard({ outcome: "danger", checked: true })') < yes);
  assert.ok(at(".catch(() => null)") < yes);
  assert.equal([...after.matchAll(/router\.push/g)].length, 1);
  // He listens only if his question was heard to its end.
  const guard = screen.indexOf('if (!heard) return setAside("unasked")');
  assert.ok(guard > 0 && guard < screen.indexOf("await hearYes("));
});

test("silence never leaves the browser, and words are sent after a pause", () => {
  const quiet = (steps: number) => Array(steps).fill(0.002);
  const words = (steps: number) => Array(steps).fill(0.05);
  assert.equal(goOn([]), "on");
  assert.equal(goOn(quiet(49)), "on");
  assert.equal(goOn(quiet(50)), "drop");
  assert.equal(goOn([0, 0, ...quiet(48)]), "drop");
  assert.equal(goOn([...quiet(5), ...words(4), ...quiet(5)]), "on");
  assert.equal(goOn([...quiet(5), ...words(4), ...quiet(9)]), "send");
  // A television goes on talking in the next room.
  assert.equal(goOn([...quiet(5), ...words(6), ...Array(9).fill(0.01)]), "send");
  // A door, and then somebody who speaks softly.
  assert.equal(goOn([...quiet(5), ...Array(3).fill(0.3), ...Array(12).fill(0.06)]), "on");
  assert.equal(goOn([...words(3), ...quiet(9)]), "on"); // the server wants a full second
  assert.equal(goOn([...quiet(5), ...words(45)]), "send");
  // A browser that no longer says how loud it is could send a silence.
  assert.equal(goOn([null]), "drop");
  assert.equal(goOn([...quiet(5), ...words(4), null]), "drop");
});

// --- without a press

const complete = card({
  task: "remind",
  at_once: true,
  person: nani,
  draft: { person_id: 3, date: "2026-12-27", time: "18:00" },
});

test("only what the server is certain of is done without a press", () => {
  assert.equal(whatToDo(complete, null)?.path, "/api/reminders");
  assert.equal(whatToDo(card({ task: "not_today", at_once: true }), ravi)?.path, "/api/people/4/not-today");
  assert.equal(whatToDo({ ...complete, at_once: undefined }, null), null);
  assert.equal(whatToDo({ ...complete, checked: false }, null), null);
  assert.equal(whatToDo({ ...complete, outcome: "who" }, null), null);
  assert.equal(whatToDo({ ...complete, person: ravi }, null), null);
  for (const missing of [{ date: undefined }, { time: undefined }, { person_id: undefined }]) {
    assert.equal(whatToDo({ ...complete, draft: { ...complete.draft, ...missing } }, null), null);
  }
  assert.equal(whatToDo({ ...complete, draft: { ...complete.draft, repeat: "weekly" } }, null), null);
  // It could be any words, so it is always looked at first.
  assert.equal(whatToDo({ ...complete, draft: { ...complete.draft, note: "her knee" } }, null), null);
  assert.equal(whatToDo(card({ task: "not_today", at_once: true }), null), null);
});

test("we talked, a call and all the rest are never done without a press", () => {
  for (const task of ["talked", "call", "last_time", "suggest", "open", "help"] as const) {
    assert.equal(whatToDo({ ...complete, task }, nani), null, task);
  }
  assert.doesNotMatch(read("lib/at-once.ts"), /"talked"/);
});

test("it is said only once it is saved, and undo undoes", async () => {
  answers = ({ path, method }) => {
    if (method === "DELETE") return new Response(null, { status: 204 });
    if (path === "/api/reminders") return Response.json({ id: 7 }, { status: 201 });
    return Response.json({ text: "Done. Tomorrow at 6 PM, call Nani." });
  };
  const done = await doIt(whatToDo(complete, null)!);
  assert.deepEqual(asked.map(({ path }) => path), ["/api/reminders", "/api/tell/line"]);
  assert.equal((asked[0].body as { note: null }).note, null);
  assert.deepEqual(done.spoken, { line: "saved", reminder_id: 7 });
  assert.equal(done.text, "Done. Tomorrow at 6 PM, call Nani.");
  await takeBack(done);
  assert.deepEqual([asked[2].method, asked[2].path], ["DELETE", "/api/reminders/7"]);
});

test("not today is taken back where it was saved", async () => {
  answers = ({ path, method }) => {
    if (path === "/api/tell/line") return new Response("{}", { status: 502 });
    return method === "DELETE" ? new Response(null, { status: 204 }) : Response.json({ already: false });
  };
  const done = await doIt(whatToDo(card({ task: "not_today", at_once: true }), ravi)!);
  assert.deepEqual(done.spoken, { line: "put_aside", person_id: 4 });
  assert.equal(done.text, null); // then the app's own words stand there
  await takeBack(done);
  assert.deepEqual([asked[2].method, asked[2].path], ["DELETE", "/api/people/4/not-today"]);
});

test("if saving fails nothing is said to be done", async () => {
  answers = () => new Response("{}", { status: 503 });
  await assert.rejects(doIt(whatToDo(complete, null)!));
  assert.deepEqual(asked.map(({ path }) => path), ["/api/reminders"]);
  assert.match(screen, /setFailed\(true\); show\(found\);/);
  assert.match(screen, /failed \? \(\{ line: "didnt_save" \} as const\) : stays && isOpened/);
});

// --- off, and the claims

test("while it is off nothing speaks, saves by itself or mentions it", () => {
  assert.match(screen, /const speaks = useMe\(\)\?\.tell_speaks \?\? false;/);
  assert.match(screen, /const doing = speaks && whatToDo\(/);
  assert.match(screen, /onStart=\{speaks \? unlock : undefined\}/);
  assert.match(read("app/(app)/settings/settings-screen.tsx"), /\{me\.tell_speaks && <SpokenAnswers \/>\}/);
  assert.match(read("app/guide/guide-screen.tsx"), /me\?\.tell_speaks \? <>\{t\.remindSpoken\}<\/> : <>\{t\.remindText\}<\/>/);
  assert.match(read("lib/made-up-people.ts"), /tell_speaks: false/); // the tour is silent
});

test("the privacy page asks the server nothing, and is true with the switch on or off", () => {
  const page = read("app/privacy/page.tsx");
  assert.match(page, /"If the elephant answers you aloud", "Then Sarvam speaks his answers/);
  assert.match(page, /your browser can’t tell, nothing is sent/);
  const parts = [...page.matchAll(/from "\.\/(\w+)"/g)].map((found) => found[1]);
  assert.deepEqual(parts, ["promises"]);
  for (const source of [page, read("app/privacy/promises.tsx")]) {
    assert.doesNotMatch(source, /use client|useLoad|useMe|fetch\(|@\/lib\/api/);
  }
});

test("in Telugu he speaks of himself as elsewhere", () => {
  const { "tell.aloudAbout": about } = JSON.parse(read("lib/words/more/te.json"));
  assert.match(about, /వినిపించం\.$/);
});

test("a long name breaks, and an old note goes with the next button", () => {
  const today = read("app/(app)/today-screen.tsx");
  assert.match(today, /<p role="status" className="text-xl wrap-anywhere"> \{noted\}/);
  assert.match(today, /async function send\([^)]*\) \{[^}]*setNoted\(undefined\);/);
  assert.match(screen, /wrap-anywhere">\{words\.setupReady\.see\(person\.name\)\}/);
  assert.match(screen, /wrap-anywhere">\{yes\}/);
});
